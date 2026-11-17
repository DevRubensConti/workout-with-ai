import pytest

from src.workouts.generator.rules import REGIONS, RegionalDemand, exercise_allowed


@pytest.mark.parametrize("region", REGIONS)
@pytest.mark.parametrize("score", [0, 1, 2, 3, 4])
def test_reviewed_demand_allows_up_to_three(region, score):
    demand = RegionalDemand(region, "assessed", score, True)
    allowed, reason = exercise_allowed({region: demand}, {region})
    assert allowed is (score <= 3)
    assert bool(reason) is (score == 4)


@pytest.mark.parametrize(
    "demands",
    [
        {},
        {"knee": RegionalDemand("knee", "unassessed", None, True)},
        {"knee": RegionalDemand("knee", "assessed", None, True)},
        {"knee": RegionalDemand("knee", "assessed", 3, False)},
    ],
)
def test_missing_or_unreviewed_demand_still_blocked(demands):
    allowed, reason = exercise_allowed(demands, {"knee"})
    assert not allowed
    assert reason


def test_each_complaint_region_must_pass():
    demands = {
        "knee": RegionalDemand("knee", "assessed", 3, True),
        "elbow": RegionalDemand("elbow", "assessed", 4, True),
    }
    assert exercise_allowed(demands, {"knee"}) == (True, "")
    assert exercise_allowed(demands, set()) == (True, "")
    assert exercise_allowed(demands, {"knee", "elbow"})[0] is False


def test_unknown_region_still_rejected():
    with pytest.raises(ValueError, match="Regiões desconhecidas"):
        exercise_allowed({}, {"unknown"})
