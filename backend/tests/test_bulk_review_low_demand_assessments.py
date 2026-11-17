from src.scripts.bulk_review_low_demand_assessments import REGION_CODES, is_eligible


def assessment_detail() -> dict:
    return {
        "review_status": "pending",
        "validation_errors": [],
        "regions": [
            {
                "region_code": region,
                "assessment_status": "assessed",
                "demand_score": 3,
            }
            for region in REGION_CODES
        ],
    }


def test_eligible_when_all_five_regions_are_assessed_at_three_or_below():
    eligible, reason = is_eligible(assessment_detail())

    assert eligible
    assert reason == "elegível"


def test_skips_assessment_with_score_above_three():
    detail = assessment_detail()
    detail["regions"][0]["demand_score"] = 4

    eligible, reason = is_eligible(detail)

    assert not eligible
    assert reason == "possui nota ausente, inválida ou acima de 3"


def test_skips_assessment_with_unassessed_region():
    detail = assessment_detail()
    detail["regions"][0]["assessment_status"] = "unassessed"
    detail["regions"][0]["demand_score"] = None

    eligible, reason = is_eligible(detail)

    assert not eligible
    assert reason == "possui região sem avaliação"


def test_skips_assessment_with_validation_errors_or_prior_decision():
    detail = assessment_detail()
    detail["validation_errors"] = ["Dados incompletos"]
    eligible_with_errors, _ = is_eligible(detail)

    detail = assessment_detail()
    detail["review_status"] = "reviewed"
    eligible_with_decision, _ = is_eligible(detail)

    assert not eligible_with_errors
    assert not eligible_with_decision
