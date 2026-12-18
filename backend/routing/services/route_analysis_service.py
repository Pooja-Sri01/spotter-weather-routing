
from datetime import datetime

from routing.services.checkpoint_service import generate_checkpoints
from routing.services.weather_service import get_weather_batch
from routing.services.risk_engine import calculate_checkpoint_risk


def analyze_routes_weather(
    routes,
    departure_time,
    load_weight_lb,
    interval_miles=25,
):
    """
    Analyze weather and risk for every checkpoint.

    Original ETA weather is used for route ranking.
    Hourly forecasts are attached separately for the
    interactive 0-48 hour forecast slider.
    """

    if isinstance(departure_time, str):
        departure_time = datetime.fromisoformat(
            departure_time.replace("Z", "+00:00")
        )

    route_data = []
    all_weather_requests = []

    # Generate checkpoints for all routes.
    for route in routes:
        checkpoints = generate_checkpoints(
            route,
            departure_time,
            interval_miles,
        )

        route_data.append({
            "route": route,
            "checkpoints": checkpoints,
            "weather_start": len(all_weather_requests),
        })

        for checkpoint in checkpoints:
            longitude, latitude = checkpoint["coordinates"]

            all_weather_requests.append({
                "latitude": latitude,
                "longitude": longitude,
                "arrival_time": datetime.fromisoformat(
                    checkpoint["arrival_time"]
                ),
                "forecast_start_time": departure_time,
            })

    # Fetch ETA and 0-48 hour forecasts in batches.
    all_weather = get_weather_batch(
        all_weather_requests
    )

    analyzed_routes = []

    for item in route_data:
        route = item["route"]
        checkpoints = item["checkpoints"]

        start = item["weather_start"]
        end = start + len(checkpoints)

        route_weather = all_weather[start:end]

        analyzed_checkpoints = []

        for checkpoint, weather in zip(
            checkpoints,
            route_weather,
        ):
            # Original ETA weather risk.
            # This remains the basis for route ranking.
            risk = calculate_checkpoint_risk(
                wind_mph=weather["wind_mph"],
                rain_in_per_hour=weather["rain_in_per_hour"],
                snow_in_per_hour=weather["snow_in_per_hour"],
                load_weight_lb=load_weight_lb,
            )

            # Extract hourly forecasts for the slider.
            hourly_forecasts = weather.get(
                "hourly_forecasts",
                [],
            )

            # Recalculate risk for every forecast hour.
            analyzed_hourly_forecasts = []

            for forecast in hourly_forecasts:
                hourly_risk = calculate_checkpoint_risk(
                    wind_mph=forecast["wind_mph"],
                    rain_in_per_hour=forecast["rain_in_per_hour"],
                    snow_in_per_hour=forecast["snow_in_per_hour"],
                    load_weight_lb=load_weight_lb,
                )

                analyzed_hourly_forecasts.append({
                    **forecast,
                    "risk": hourly_risk,
                })

            analyzed_checkpoints.append({
                **checkpoint,

                # ETA weather and risk remain unchanged.
                "weather": weather,
                "risk": risk,

                # New time-dependent forecast information.
                "hourly_forecasts": analyzed_hourly_forecasts,
            })

        analyzed_routes.append({
            **route,
            "checkpoint_count": len(
                analyzed_checkpoints
            ),
            "checkpoints": analyzed_checkpoints,
        })

    return analyzed_routes


def analyze_route_weather(
    route,
    departure_time,
    load_weight_lb,
    interval_miles=25,
):
    """
    Backward-compatible single-route analysis.
    """

    return analyze_routes_weather(
        [route],
        departure_time,
        load_weight_lb,
        interval_miles,
    )[0]
