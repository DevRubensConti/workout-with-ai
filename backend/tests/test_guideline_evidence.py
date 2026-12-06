import copy
import json
from pathlib import Path

import pytest

from src.scripts.validate_workout_templates import validate_guidelines
from src.workouts.generator.evidence import (
    guideline_citation_id,
    guideline_reference_payload,
)

DATA_DIR = Path(__file__).parents[1] / "data"


def test_guidelines_validate_against_declared_schema_and_are_approved():
    guidelines, errors = validate_guidelines(DATA_DIR / "guidelines.json")

    assert errors == []
    assert len(guidelines["claims"]) == 25
    assert all(claim["review"]["status"] == "approved" for claim in guidelines["claims"])


def test_guidelines_schema_rejects_pending_review_claim(tmp_path):
    guidelines = json.loads((DATA_DIR / "guidelines.json").read_text(encoding="utf-8"))
    guidelines["claims"][0]["review"]["status"] = "pending_review"
    (tmp_path / "schema.json").write_text(
        (DATA_DIR / "schema.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    guidelines_path = tmp_path / "guidelines.json"
    guidelines_path.write_text(json.dumps(guidelines), encoding="utf-8")

    _, errors = validate_guidelines(guidelines_path)

    assert any("review/status" in error for error in errors)


def test_guidelines_validation_rejects_unknown_claim_source(tmp_path):
    guidelines = json.loads((DATA_DIR / "guidelines.json").read_text(encoding="utf-8-sig"))
    guidelines["claims"][0]["sources"][0]["source_id"] = "missing-source"
    (tmp_path / "schema.json").write_text(
        (DATA_DIR / "schema.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    guidelines_path = tmp_path / "guidelines.json"
    guidelines_path.write_text(json.dumps(guidelines), encoding="utf-8")

    _, errors = validate_guidelines(guidelines_path)

    assert any("references unknown source 'missing-source'" in error for error in errors)


def test_guideline_claim_ids_map_to_displayable_references():
    guidelines = json.loads((DATA_DIR / "guidelines.json").read_text(encoding="utf-8"))
    sources = {source["id"]: source for source in guidelines["sources"]}
    claim = guidelines["claims"][0]

    reference = guideline_reference_payload(claim, sources)

    assert reference["id"] == guideline_citation_id(claim["id"])
    assert reference["id"].startswith("G:")
    assert sources[claim["sources"][0]["source_id"]]["title"] in reference["text"]
    assert reference["population_note"].startswith("População:")


def test_guideline_reference_fails_for_unknown_source():
    claim = copy.deepcopy(
        json.loads((DATA_DIR / "guidelines.json").read_text(encoding="utf-8"))["claims"][0]
    )
    claim["sources"][0]["source_id"] = "unknown-source"

    with pytest.raises(ValueError, match="unknown source"):
        guideline_reference_payload(claim, {})
