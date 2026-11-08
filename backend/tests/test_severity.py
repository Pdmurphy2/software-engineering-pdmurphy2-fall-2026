import pytest

from app.weather import severity


def _slot(**overrides) -> dict:
    """Build a clear weather code with optional measurements missing, then apply overrides."""
    default_values = {
        "weather_code": 0,
        "wind_gust_kmh": None,
        "precip_rate_mm_h": None,
        "visibility_m": None,
        "temperature_c": None,
    }
    return {**default_values, **overrides}


def test_fr22_clear_weather_code_is_severity_0():
    assert severity.score(_slot(weather_code=0), mode="driving") == 0


def test_fr22_thunderstorm_is_severity_4_both_modes():
    assert severity.score(_slot(weather_code=95), mode="driving") == 4
    assert severity.score(_slot(weather_code=95), mode="hiking") == 4


def test_fr29_fog_is_worse_for_driving_than_hiking():
    # design.md §5.2: fog is severity 1 generally, but 2 for driving specifically
    assert severity.score(_slot(weather_code=45), mode="hiking") == 1
    assert severity.score(_slot(weather_code=45), mode="driving") == 2


def test_fr22_same_wind_gust_scores_higher_for_hiking_than_driving():
    # 70 km/h clears hiking's 40mph(~64.4kmh) threshold but not driving's
    # 50mph(~80.5kmh) one — hiking's thresholds are stricter (design.md §5.2)
    assert severity.score(_slot(wind_gust_kmh=70), mode="driving") == 2
    assert severity.score(_slot(wind_gust_kmh=70), mode="hiking") == 3


def test_fr22_precip_rate_above_threshold_is_severity_3():
    assert severity.score(_slot(precip_rate_mm_h=10.0), mode="driving") == 3
    assert severity.score(_slot(precip_rate_mm_h=2.0), mode="driving") == 0


def test_fr22_severity_is_the_max_of_every_matching_rule_not_the_first():
    # weather_code alone would say 1 (light rain), but wind gust alone
    # independently says 3 -- the slot's severity should be 3, not 1
    slot = _slot(weather_code=61, wind_gust_kmh=90)  # light rain + strong gust
    assert severity.score(slot, mode="driving") == 3


def test_extreme_cold_escalates_hiking_severity_more_than_driving():
    # -20C (~-4F) is past both modes' <=0F band -- driving's only band is
    # severity 2, but hiking has a stricter <=0F band worth severity 3
    temperature_c = -20.0
    assert severity.score(_slot(temperature_c=temperature_c), mode="driving") == 2
    assert severity.score(_slot(temperature_c=temperature_c), mode="hiking") == 3


def test_mild_temperature_does_not_trigger_any_band():
    assert severity.score(_slot(temperature_c=15.0), mode="hiking") == 0


def test_missing_optional_variables_do_not_prevent_scoring():
    # only weather_code present -- should score off that alone, not crash
    assert severity.score(_slot(weather_code=65), mode="driving") == 3


@pytest.mark.parametrize(
    ("mode", "visibility_m", "expected_severity"),
    [
        # Driving cutoffs: below 1 mile (1609.34 m) and below 1/4 mile (402.335 m).
        ("driving", 1609.34, 0),
        ("driving", 1609.0, 2),
        ("driving", 402.335, 2),
        ("driving", 402.0, 3),
        # Hiking cutoff: below 1/10 mile (160.934 m); zero is a real measurement.
        ("hiking", 160.934, 0),
        ("hiking", 160.0, 3),
        ("hiking", 0.0, 3),
    ],
)
def test_visibility_only_escalates_below_each_modes_cutoffs(mode, visibility_m, expected_severity):
    assert severity.score(_slot(visibility_m=visibility_m), mode=mode) == expected_severity
