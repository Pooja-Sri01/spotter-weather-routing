import math

"""
Weather risk calculation engine for Spotter AI assessment.

All weather measurements:
- Wind: mph
- Rain: inches/hour
- Snow: inches/hour
- Load: pounds
"""

RISK_LEVELS = {
    "LOW": 1,
    "MODERATE": 2,
    "HIGH": 3,
    "SEVERE": 4,
    "NO_TRAVEL": 5,
}


def classify_wind(wind_mph):
    """Classify wind speed using assessment thresholds."""

    if wind_mph < 25:
        return "LOW"
    elif wind_mph < 35:
        return "MODERATE"
    elif wind_mph < 45:
        return "HIGH"
    elif wind_mph < 55:
        return "SEVERE"
    return "NO_TRAVEL"


def classify_rain(rain_in_per_hour):
    """Classify hourly rainfall intensity."""

    if rain_in_per_hour < 0.10:
        return "LOW"
    elif rain_in_per_hour < 0.25:
        return "MODERATE"
    elif rain_in_per_hour < 0.50:
        return "HIGH"
    elif rain_in_per_hour <= 1.00:
        return "SEVERE"
    return "NO_TRAVEL"


def classify_snow(snow_in_per_hour):
    """Classify hourly snowfall intensity."""

    if snow_in_per_hour < 0.5:
        return "LOW"
    elif snow_in_per_hour < 1.0:
        return "MODERATE"
    elif snow_in_per_hour < 2.0:
        return "HIGH"
    elif snow_in_per_hour <= 3.0:
        return "SEVERE"
    return "NO_TRAVEL"


def calculate_checkpoint_risk(
    wind_mph,
    rain_in_per_hour,
    snow_in_per_hour,
    load_weight_lb
):
    """
    Calculate overall checkpoint risk.

    The highest individual weather risk determines the
    initial risk. Truck-load restrictions are then applied.
    """

    values = {
        "wind_mph": wind_mph,
        "rain_in_per_hour": rain_in_per_hour,
        "snow_in_per_hour": snow_in_per_hour,
        "load_weight_lb": load_weight_lb,
    }

    for name, value in values.items():
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError(f"{name} must be a finite number.")

        if value < 0:
            raise ValueError(f"{name} cannot be negative.")

    wind_risk = classify_wind(wind_mph)
    rain_risk = classify_rain(rain_in_per_hour)
    snow_risk = classify_snow(snow_in_per_hour)

    weather_risks = {
        "wind": wind_risk,
        "rain": rain_risk,
        "snow": snow_risk,
    }

    overall_risk = max(
        weather_risks.values(),
        key=lambda risk: RISK_LEVELS[risk]
    )

    # Apply the assessment's additional load rules.
    if wind_mph >= 55:
        overall_risk = "NO_TRAVEL"

    elif 45 <= wind_mph < 55 and load_weight_lb > 30000:
        overall_risk = "NO_TRAVEL"

    elif 35 <= wind_mph < 45 and load_weight_lb > 40000:
        if RISK_LEVELS[overall_risk] < RISK_LEVELS["SEVERE"]:
            overall_risk = "SEVERE"

    return {
        "wind_risk": wind_risk,
        "rain_risk": rain_risk,
        "snow_risk": snow_risk,
        "overall_risk": overall_risk,
        "risk_score": RISK_LEVELS[overall_risk],
        "is_no_travel": overall_risk == "NO_TRAVEL",
        "weather": {
            "wind_mph": wind_mph,
            "rain_in_per_hour": rain_in_per_hour,
            "snow_in_per_hour": snow_in_per_hour,
        },
        "load_weight_lb": load_weight_lb,
    }
