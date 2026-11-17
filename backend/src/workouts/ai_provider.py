"""Transportes de IA; a autorização e a validação do domínio ficam no backend."""

import json
from typing import Literal

import httpx
from fastapi import HTTPException
from loguru import logger

from src.auth.models import User
from src.auth.permissions import permissions_for_role
from src.config import get_settings

AiProvider = Literal["gemini", "ollama"]
MAX_RESPONSE_BYTES = 512_000


class AiUnavailableError(RuntimeError):
    pass


class AiInvalidResponseError(RuntimeError):
    pass


def authorize_provider(user: User, provider: AiProvider) -> None:
    if provider == "ollama" and "ai:ollama" not in permissions_for_role(user.role):
        raise HTTPException(403, "O uso do Ollama está disponível somente para administradores.")


def ensure_provider_configured(provider: AiProvider) -> None:
    settings = get_settings()
    if provider == "ollama":
        if not settings.OLLAMA_ENABLED:
            raise AiUnavailableError("O Ollama não foi habilitado pelo administrador no servidor.")
    elif (
        not settings.GEMINI_PERSONAL_DATA_ENABLED
        or not settings.GEMINI_API_KEY
        or not settings.GEMINI_API_KEY.get_secret_value().strip()
    ):
        raise AiUnavailableError("A geração por IA ainda não foi configurada no servidor.")


def invalid_response(reason: str, provider: AiProvider | None = None) -> AiInvalidResponseError:
    logger.warning(
        "Resposta IA rejeitada pela validacao local. provedor={} motivo={}", provider, reason
    )
    if reason == "token_limit":
        name = "Gemini" if provider == "gemini" else "Ollama"
        setting = "GEMINI_MAX_OUTPUT_TOKENS" if provider == "gemini" else "OLLAMA_MAX_OUTPUT_TOKENS"
        return AiInvalidResponseError(
            f"O {name} atingiu o limite de saída antes de concluir a resposta. "
            f"Nenhum treino foi salvo. Verifique {setting} no servidor. Código: token_limit."
        )
    return AiInvalidResponseError(
        "A IA não retornou uma resposta válida. Nenhum treino foi salvo. "
        f"Tente novamente. Código: {reason}."
    )


def _read_response(response: httpx.Response, provider: AiProvider) -> bytes:
    content = bytearray()
    for chunk in response.iter_bytes():
        content.extend(chunk)
        if len(content) > MAX_RESPONSE_BYTES:
            raise invalid_response("response_size", provider)
    return bytes(content)


def _gemini_error(status_code: int) -> AiUnavailableError:
    messages = {
        400: "O Gemini rejeitou a requisição (HTTP 400). Verifique a configuração da integração.",
        401: "O Gemini recusou a autenticação (HTTP 401). Verifique a chave de API no servidor.",
        402: "O Gemini exige créditos ou faturamento (HTTP 402). Verifique o projeto no AI Studio.",
        403: (
            "O Gemini negou acesso (HTTP 403). "
            "Verifique permissões e restrições da chave e do projeto."
        ),
        404: "O modelo Gemini não foi encontrado (HTTP 404). Verifique GEMINI_MODEL no servidor.",
        429: (
            "O limite de uso ou a cota do Gemini foi atingido (HTTP 429). "
            "Verifique a cota no AI Studio."
        ),
    }
    return AiUnavailableError(
        messages.get(
            status_code,
            f"O serviço de IA está indisponível (HTTP {status_code}). Tente mais tarde.",
        )
    )


def request_gemini_json(instruction: str, context: dict, schema: dict) -> object:
    ensure_provider_configured("gemini")
    settings = get_settings()
    key = settings.GEMINI_API_KEY
    if key is None:
        raise AiUnavailableError("A geração por IA ainda não foi configurada no servidor.")
    payload = {
        "systemInstruction": {"parts": [{"text": instruction}]},
        "contents": [
            {"role": "user", "parts": [{"text": json.dumps(context, ensure_ascii=False)}]}
        ],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseJsonSchema": schema,
            "maxOutputTokens": settings.GEMINI_MAX_OUTPUT_TOKENS,
        },
    }
    try:
        with httpx.Client(timeout=settings.GEMINI_TIMEOUT_SECONDS) as client:
            with client.stream(
                "POST",
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"{settings.GEMINI_MODEL}:generateContent",
                headers={"x-goog-api-key": key.get_secret_value()},
                json=payload,
            ) as response:
                if response.status_code != 200:
                    logger.warning("Falha Gemini: HTTP {}.", response.status_code)
                    raise _gemini_error(response.status_code)
                content = _read_response(response, "gemini")
    except httpx.TimeoutException:
        logger.warning("Tempo limite de resposta Gemini excedido.")
        raise AiUnavailableError("A IA demorou demais para responder. Tente novamente.") from None
    except httpx.HTTPError:
        logger.warning("Falha de comunicacao com Gemini.")
        raise AiUnavailableError("Não foi possível conectar ao serviço de IA.") from None

    try:
        body = json.loads(content)
        candidates = body["candidates"]
        if not isinstance(candidates, list):
            raise invalid_response("response_envelope")
        if len(candidates) != 1:
            raise invalid_response("candidate_count")
        finish_reason = candidates[0]["finishReason"]
        if finish_reason == "MAX_TOKENS":
            usage = body.get("usageMetadata")
            counters = {}
            if isinstance(usage, dict):
                counters = {
                    field: usage[field]
                    for field in ("promptTokenCount", "candidatesTokenCount", "thoughtsTokenCount")
                    if type(usage.get(field)) is int and usage[field] >= 0
                }
            logger.warning(
                "Limite Gemini excedido. max_output_tokens={} contadores={}",
                settings.GEMINI_MAX_OUTPUT_TOKENS,
                counters,
            )
            raise invalid_response("token_limit", "gemini")
        if finish_reason != "STOP":
            raise invalid_response("generation_incomplete")
        parts = candidates[0]["content"]["parts"]
        text = "".join(part["text"] for part in parts if not part.get("thought", False))
    except (ValueError, KeyError, TypeError, AttributeError):
        raise invalid_response("response_envelope") from None
    try:
        return json.loads(text)
    except ValueError:
        raise invalid_response("schema_validation") from None


def ollama_input_bytes(instruction: str, context: dict, schema: dict) -> int:
    return (
        len(instruction.encode("utf-8"))
        + len(json.dumps(context, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        + len(json.dumps(schema, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    )


def request_ollama_json(instruction: str, context: dict, schema: dict) -> object:
    ensure_provider_configured("ollama")
    settings = get_settings()
    text = json.dumps(context, ensure_ascii=False, separators=(",", ":"))
    # Budget conservador em bytes, reservando saída e overhead do template.
    input_budget = settings.OLLAMA_CONTEXT_LENGTH - settings.OLLAMA_MAX_OUTPUT_TOKENS - 512
    input_size = ollama_input_bytes(instruction, context, schema)
    if input_size > input_budget:
        logger.warning(
            "Contexto Ollama excede o budget conservador: entrada={} budget={}.",
            input_size,
            input_budget,
        )
        raise AiUnavailableError(
            "O contexto completo excede o orçamento de entrada do Ollama. "
            f"Entrada estimada: {input_size} bytes, incluindo schema; orçamento: "
            f"{input_budget} bytes. Nenhum dado foi truncado ou enviado. "
            "Revise OLLAMA_CONTEXT_LENGTH e "
            "OLLAMA_MAX_OUTPUT_TOKENS no servidor. Código: context_budget."
        )
    payload = {
        "model": settings.OLLAMA_MODEL,
        "stream": False,
        "think": False,
        "messages": [
            {"role": "system", "content": instruction},
            {"role": "user", "content": text},
        ],
        "format": schema,
        "options": {
            "temperature": 0,
            "num_ctx": settings.OLLAMA_CONTEXT_LENGTH,
            "num_predict": settings.OLLAMA_MAX_OUTPUT_TOKENS,
        },
    }
    try:
        with httpx.Client(timeout=settings.OLLAMA_TIMEOUT_SECONDS, trust_env=False) as client:
            with client.stream(
                "POST",
                f"{str(settings.OLLAMA_BASE_URL).rstrip('/')}/api/chat",
                json=payload,
            ) as response:
                if response.status_code != 200:
                    logger.warning("Falha Ollama: HTTP {}.", response.status_code)
                    raise AiUnavailableError(
                        f"O Ollama rejeitou a requisição (HTTP {response.status_code}). "
                        "Verifique o serviço e OLLAMA_MODEL no servidor."
                    )
                content = _read_response(response, "ollama")
    except httpx.TimeoutException:
        logger.warning("Tempo limite de resposta Ollama excedido.")
        raise AiUnavailableError("O Ollama demorou demais para responder.") from None
    except httpx.HTTPError:
        logger.warning("Falha de comunicacao com Ollama.")
        raise AiUnavailableError("Não foi possível conectar ao Ollama.") from None
    try:
        body = json.loads(content)
        if body.get("done_reason") == "length":
            raise invalid_response("token_limit", "ollama")
        if body.get("done") is not True or body.get("done_reason") != "stop":
            raise invalid_response("generation_incomplete", "ollama")
        prompt_tokens = body.get("prompt_eval_count")
        if type(prompt_tokens) is not int or prompt_tokens < 0:
            raise invalid_response("response_envelope", "ollama")
        if prompt_tokens >= settings.OLLAMA_CONTEXT_LENGTH - 64:
            raise invalid_response("context_limit", "ollama")
        message = body["message"]
        if message["role"] != "assistant" or not isinstance(message["content"], str):
            raise invalid_response("response_envelope", "ollama")
        return json.loads(message["content"])
    except (ValueError, KeyError, TypeError, AttributeError):
        raise invalid_response("response_envelope", "ollama") from None


def request_ai_json(
    instruction: str, context: dict, schema: dict, provider: AiProvider = "gemini"
) -> object:
    if provider == "ollama":
        return request_ollama_json(instruction, context, schema)
    if provider == "gemini":
        return request_gemini_json(instruction, context, schema)
    raise ValueError("Provedor de IA desconhecido.")
