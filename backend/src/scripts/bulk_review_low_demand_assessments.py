"""Review pending global assessments whose five regions all score at most 3."""

import argparse
import getpass
import os
import sys
from collections.abc import Mapping
from typing import Any

import httpx

REGION_CODES = {"shoulder", "lumbar_spine", "cervical_spine", "knee", "elbow"}
DEFAULT_BASE_URL = "http://127.0.0.1:8000"


def is_eligible(detail: Mapping[str, Any]) -> tuple[bool, str]:
    if detail.get("review_status") != "pending":
        return False, "já não está pendente"
    if detail.get("validation_errors") != []:
        return False, "possui erros de validação"

    regions = detail.get("regions")
    if not isinstance(regions, list) or len(regions) != len(REGION_CODES):
        return False, "não contém exatamente cinco regiões"
    if any(not isinstance(region, dict) for region in regions):
        return False, "formato de região inválido"
    region_codes = [region.get("region_code") for region in regions]
    if any(not isinstance(code, str) for code in region_codes):
        return False, "código de região inválido"
    if set(region_codes) != REGION_CODES:
        return False, "regiões ausentes ou duplicadas"

    for region in regions:
        if not isinstance(region, dict) or region.get("assessment_status") != "assessed":
            return False, "possui região sem avaliação"
        score = region.get("demand_score")
        if type(score) is not int or not 0 <= score <= 3:
            return False, "possui nota ausente, inválida ou acima de 3"
    return True, "elegível"


def request_json(client: httpx.Client, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
    response = client.request(method, path, **kwargs)
    if response.is_error:
        try:
            body = response.json()
        except ValueError:
            body = None
        detail = body.get("detail") if isinstance(body, dict) else response.text
        message = f"HTTP {response.status_code}"
        if isinstance(detail, str) and detail:
            message += f": {detail[:500]}"
        raise httpx.HTTPStatusError(message, request=response.request, response=response)
    result = response.json()
    if not isinstance(result, dict):
        raise ValueError(f"Resposta inesperada da API em {path}.")
    return result


def get_pending_assessments(client: httpx.Client) -> list[dict[str, Any]]:
    pending: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    page = 1
    total_pages: int | None = None
    while total_pages is None or page <= total_pages:
        result = request_json(
            client,
            "GET",
            "/biomechanical-assessments",
            params={"review_status": "pending", "page": page, "page_size": 100},
        )
        items = result.get("items")
        if not isinstance(items, list):
            raise ValueError("A listagem da API não contém uma lista de avaliações.")
        pages = result.get("total_pages")
        if type(pages) is not int or pages < 0:
            raise ValueError("A listagem da API contém total_pages inválido.")
        if total_pages is None:
            total_pages = pages
        elif pages != total_pages:
            raise ValueError("A listagem mudou durante a paginação; execute novamente.")
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                raise ValueError("A listagem contém uma avaliação sem identificador válido.")
            if item["id"] not in seen_ids:
                pending.append(item)
                seen_ids.add(item["id"])
        page += 1
    return pending


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base-url",
        default=os.getenv("WORKOUT_API_URL", DEFAULT_BASE_URL),
        help="URL base da API (ou WORKOUT_API_URL); padrão: %(default)s",
    )
    parser.add_argument(
        "--email",
        default=os.getenv("WORKOUT_ADMIN_EMAIL"),
        help="E-mail do administrador (ou WORKOUT_ADMIN_EMAIL)",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Registra a revisão; sem esta opção, apenas lista os candidatos",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Não solicita confirmação adicional (exige --apply)",
    )
    args = parser.parse_args()
    if args.yes and not args.apply:
        parser.error("--yes só pode ser usado junto com --apply.")
    if not args.base_url.startswith(("http://", "https://")):
        parser.error("--base-url deve começar com http:// ou https://.")
    return args


def main() -> int:
    args = parse_args()
    email = args.email or input("E-mail do administrador: ").strip()
    password = getpass.getpass("Senha do administrador: ")
    if not email or not password:
        print("E-mail e senha são obrigatórios.", file=sys.stderr)
        return 2

    base_url = args.base_url.rstrip("/")
    try:
        with httpx.Client(base_url=base_url, timeout=30.0) as client:
            request_json(
                client,
                "POST",
                "/auth/login",
                json={"email": email, "password": password},
            )
            pending = get_pending_assessments(client)
            candidates: list[tuple[dict[str, Any], dict[str, Any]]] = []
            skipped = 0
            failures = 0
            for item in pending:
                try:
                    detail = request_json(client, "GET", f"/biomechanical-assessments/{item['id']}")
                except (httpx.HTTPError, ValueError) as error:
                    print(f"ERRO {item['id']}: falha ao consultar detalhe: {error}")
                    failures += 1
                    continue
                eligible, reason = is_eligible(detail)
                if eligible:
                    candidates.append((item, detail))
                    scores = ", ".join(
                        f"{region['region_code']}={region['demand_score']}"
                        for region in detail["regions"]
                    )
                    print(f"CANDIDATO {detail['exercise_name']} ({item['id']}): {scores}")
                else:
                    skipped += 1
                    print(f"PULADO {item.get('exercise_name', item['id'])}: {reason}")

            print(
                f"\nPendentes: {len(pending)}; candidatos: {len(candidates)}; "
                f"ignorados: {skipped}; erros: {failures}."
            )
            if not args.apply:
                print("Simulação: nenhuma revisão foi registrada. Use --apply para aplicar.")
                return 1 if failures else 0
            if not candidates:
                return 1 if failures else 0
            if not args.yes:
                confirmation = input(
                    f"Para registrar {len(candidates)} revisões, digite APROVAR {len(candidates)}: "
                )
                if confirmation != f"APROVAR {len(candidates)}":
                    print("Cancelado; nenhuma revisão foi registrada.")
                    return 1 if failures else 0

            approved = 0
            for item, detail in candidates:
                try:
                    request_json(
                        client,
                        "POST",
                        f"/biomechanical-assessments/{item['id']}/review",
                        json={
                            "decision": "reviewed",
                            "notes": "",
                            "content_hash": detail["content_hash"],
                        },
                    )
                    approved += 1
                    print(f"APROVADO {detail['exercise_name']} ({item['id']})")
                except (httpx.HTTPError, KeyError, ValueError) as error:
                    failures += 1
                    print(f"ERRO {item['id']}: revisão não registrada: {error}")

            print(f"\nRevisões registradas: {approved}; erros: {failures}.")
            return 1 if failures else 0
    except (httpx.HTTPError, ValueError) as error:
        print(f"Falha ao comunicar com a API: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
