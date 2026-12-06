from collections.abc import Mapping


def guideline_citation_id(claim_id: str) -> str:
    return f"G:{claim_id}"


def guideline_reference_payload(
    claim: Mapping, sources_by_id: Mapping[str, Mapping]
) -> dict[str, str | None]:
    claim_id = claim["id"]
    source_citations = []
    linked_sources = []
    for reference in claim["sources"]:
        source_id = reference["source_id"]
        source = sources_by_id.get(source_id)
        if source is None:
            raise ValueError(f"Claim {claim_id!r} references unknown source {source_id!r}.")
        linked_sources.append(source)
        authors = ", ".join(source["authors"])
        author_prefix = f"{authors} " if authors else ""
        citation = f"{author_prefix}({source['year']}). {source['title']}."
        journal_parts = [
            source.get("volume"),
            f"({source['issue']})" if source.get("issue") else None,
            source.get("pages"),
        ]
        journal_details = " ".join(part for part in journal_parts if part)
        journal = source.get("journal")
        if journal:
            citation += f" {journal}"
            if journal_details:
                citation += f", {journal_details}"
            citation += "."
        if source.get("doi"):
            citation += f" https://doi.org/{source['doi']}."
        elif source.get("url"):
            citation += f" {source['url']}."
        locator = reference.get("locator")
        if locator:
            citation += f" Localizador: {locator}."
        source_citations.append(citation)

    population = claim["population"]["description"]
    limitations = claim["limitations"]
    population_note = f"População: {population}."
    if limitations:
        population_note += " Limitações: " + " ".join(limitations)

    doi = linked_sources[0].get("doi") if len(linked_sources) == 1 else None
    return {
        "id": guideline_citation_id(claim_id),
        "text": " ".join(source_citations),
        "kind": "Diretriz recuperada",
        "doi": doi,
        "population_note": population_note,
    }
