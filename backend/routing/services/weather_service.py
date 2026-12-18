
import os
import time
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests


WEATHER_API_URL = "https://api.weatherapi.com/v1/forecast.json"

WEATHER_CACHE = {}
CACHE_TTL_SECONDS = 900
MAX_CACHE_SIZE = 512

FORECAST_DAYS = 3
FORECAST_HOURS = 48
MAX_WORKERS = 5


class WeatherServiceError(Exception):
    pass


def _normalize_time(arrival_time):
    """
    Normalize datetime values to UTC.
    """

    if isinstance(arrival_time, str):
        arrival_time = datetime.fromisoformat(
            arrival_time.replace("Z", "+00:00")
        )

    if arrival_time.tzinfo is None:
        arrival_time = arrival_time.replace(
            tzinfo=timezone.utc
        )

    return arrival_time.astimezone(timezone.utc)


def _cache_key(
    latitude,
    longitude,
    arrival_time,
    forecast_start_time=None,
):
    """
    Create a cache key using location, ETA and departure time.
    """

    arrival_hour = _normalize_time(arrival_time).replace(
        minute=0,
        second=0,
        microsecond=0,
    )

    if forecast_start_time is not None:
        start_hour = _normalize_time(
            forecast_start_time
        ).replace(
            minute=0,
            second=0,
            microsecond=0,
        )
        start_key = start_hour.isoformat()
    else:
        start_key = None

    return (
        round(float(latitude), 2),
        round(float(longitude), 2),
        arrival_hour.isoformat(),
        start_key,
    )


def _request_weather_location(latitude, longitude):
    """
    Request a three-day hourly forecast for a location.
    """

    api_key = os.getenv("WEATHERAPI_KEY")

    if not api_key:
        raise WeatherServiceError(
            "WEATHERAPI_KEY is missing. Check your backend .env file."
        )

    params = {
        "key": api_key,
        "q": f"{latitude},{longitude}",
        "days": FORECAST_DAYS,
        "aqi": "no",
        "alerts": "no",
    }

    try:
        response = requests.get(
            WEATHER_API_URL,
            params=params,
            timeout=30,
        )

        try:
            payload = response.json()
        except ValueError:
            payload = {}

        if response.status_code != 200:
            error_message = (
                payload.get("error", {}).get("message")
                or f"HTTP {response.status_code}"
            )

            if response.status_code == 401:
                raise WeatherServiceError(
                    "WeatherAPI rejected the API key. Check WEATHERAPI_KEY."
                )

            if response.status_code == 429:
                raise WeatherServiceError(
                    "WeatherAPI request limit reached. Please try again later."
                )

            raise WeatherServiceError(
                f"WeatherAPI error: {error_message}"
            )

        if (
            not isinstance(payload, dict)
            or "forecast" not in payload
        ):
            raise WeatherServiceError(
                "WeatherAPI returned an invalid forecast response."
            )

        return payload

    except requests.Timeout as exc:
        raise WeatherServiceError(
            "WeatherAPI request timed out."
        ) from exc

    except requests.RequestException as exc:
        raise WeatherServiceError(
            f"WeatherAPI connection failed: {exc}"
        ) from exc


def _get_hourly_entries(data):
    """
    Collect hourly entries from all available forecast days.
    """

    forecast_days = data.get(
        "forecast", {}
    ).get("forecastday", [])

    hourly_entries = []

    for forecast_day in forecast_days:
        hourly_entries.extend(
            forecast_day.get("hour", [])
        )

    return [
        entry
        for entry in hourly_entries
        if entry.get("time_epoch") is not None
    ]


def _weather_values(entry):
    """
    Convert a WeatherAPI hourly entry into application values.
    """

    try:
        wind = entry["wind_mph"]
        rain = entry["precip_in"]
        snowfall_cm = entry["snow_cm"]

        if (
            wind is None
            or rain is None
            or snowfall_cm is None
        ):
            return None

        return {
            "wind_mph": float(wind),
            "rain_in_per_hour": float(rain),
            "snow_in_per_hour": float(snowfall_cm) / 2.54,
        }

    except (KeyError, TypeError, ValueError):
        return None


def _extract_forecast(
    data,
    latitude,
    longitude,
    arrival_time,
):
    """
    Extract the closest hourly forecast to the truck's ETA.

    This forecast continues to be used for route ranking
    and the original safety recommendation.
    """

    target_time = _normalize_time(arrival_time)
    valid_entries = _get_hourly_entries(data)

    if not valid_entries:
        raise WeatherServiceError(
            "WeatherAPI returned no valid hourly forecast."
        )

    closest_entry = min(
        valid_entries,
        key=lambda entry: abs(
            int(entry["time_epoch"])
            - target_time.timestamp()
        ),
    )

    forecast_time = datetime.fromtimestamp(
        int(closest_entry["time_epoch"]),
        tz=timezone.utc,
    )

    difference_hours = abs(
        (forecast_time - target_time).total_seconds()
    ) / 3600

    if difference_hours > 1:
        raise WeatherServiceError(
            "No suitable hourly forecast is available for "
            "this checkpoint arrival time. The requested time "
            "may be outside WeatherAPI forecast coverage."
        )

    values = _weather_values(closest_entry)

    if values is None:
        raise WeatherServiceError(
            "WeatherAPI returned incomplete hourly weather data."
        )

    return {
        "latitude": latitude,
        "longitude": longitude,
        "forecast_time": forecast_time.isoformat(),
        **values,
        "weather_provider": "WeatherAPI",
    }


def _extract_hourly_forecasts(
    data,
    start_time,
    hours=FORECAST_HOURS,
):
    """
    Extract hourly weather forecasts from departure time
    through the selected 0-48 hour forecast window.

    Missing hours are omitted instead of generating fake data.
    The frontend can display 'Forecast unavailable' for them.
    """

    start_time = _normalize_time(start_time)
    valid_entries = _get_hourly_entries(data)

    if not valid_entries:
        return []

    # Sort forecast records by their actual timestamp.
    valid_entries = sorted(
        valid_entries,
        key=lambda entry: int(entry["time_epoch"]),
    )

    forecast_lookup = {
        int(entry["time_epoch"]): entry
        for entry in valid_entries
    }

    available_epochs = list(forecast_lookup.keys())

    forecasts = []

    for hour in range(hours + 1):
        target_time = start_time + timedelta(hours=hour)
        target_epoch = target_time.timestamp()

        closest_epoch = min(
            available_epochs,
            key=lambda epoch: abs(epoch - target_epoch),
        )

        difference_hours = abs(
            closest_epoch - target_epoch
        ) / 3600

        # Do not use weather data if the nearest record
        # is more than one hour away.
        if difference_hours > 1:
            continue

        entry = forecast_lookup[closest_epoch]
        values = _weather_values(entry)

        if values is None:
            continue

        forecast_time = datetime.fromtimestamp(
            closest_epoch,
            tz=timezone.utc,
        )

        forecasts.append({
            "forecast_hour": hour,
            "forecast_time": forecast_time.isoformat(),
            **values,
        })

    return forecasts


def _store_cache(key, weather):
    """
    Store forecast data with a TTL.
    """

    if len(WEATHER_CACHE) >= MAX_CACHE_SIZE:
        oldest_key = min(
            WEATHER_CACHE,
            key=lambda item: WEATHER_CACHE[item][0],
        )

        WEATHER_CACHE.pop(oldest_key, None)

    WEATHER_CACHE[key] = (
        time.time(),
        weather,
    )


def get_weather_batch(checkpoint_requests):
    """
    Fetch weather for multiple checkpoints.

    Each request must contain:
        latitude
        longitude
        arrival_time

    Optional:
        forecast_start_time

    When forecast_start_time is supplied, the result also
    includes hourly_forecasts for hours 0 through 48.

    Results maintain the same order as the input requests.
    """

    if not checkpoint_requests:
        return []

    normalized = []

    for item in checkpoint_requests:
        arrival_time = _normalize_time(
            item["arrival_time"]
        )

        forecast_start_time = item.get(
            "forecast_start_time"
        )

        if forecast_start_time is not None:
            forecast_start_time = _normalize_time(
                forecast_start_time
            )

        normalized.append({
            "latitude": float(item["latitude"]),
            "longitude": float(item["longitude"]),
            "arrival_time": arrival_time,
            "forecast_start_time": forecast_start_time,
        })

    results = [None] * len(normalized)
    missing_locations = {}

    now = time.time()

    # Check cache first.
    for index, item in enumerate(normalized):
        latitude = item["latitude"]
        longitude = item["longitude"]

        key = _cache_key(
            latitude,
            longitude,
            item["arrival_time"],
            item["forecast_start_time"],
        )

        cached = WEATHER_CACHE.get(key)

        if (
            cached
            and now - cached[0] < CACHE_TTL_SECONDS
        ):
            results[index] = {
                **cached[1],
                "latitude": latitude,
                "longitude": longitude,
                "cache_hit": True,
            }
            continue

        if cached:
            WEATHER_CACHE.pop(key, None)

        location_key = (
            round(latitude, 2),
            round(longitude, 2),
        )

        if location_key not in missing_locations:
            missing_locations[location_key] = []

        missing_locations[location_key].append(
            (index, key, item)
        )

    # Fetch each unique location only once.
    if missing_locations:
        forecasts = {}

        with ThreadPoolExecutor(
            max_workers=MAX_WORKERS
        ) as executor:

            future_locations = {
                executor.submit(
                    _request_weather_location,
                    latitude,
                    longitude,
                ): (latitude, longitude)
                for latitude, longitude in missing_locations
            }

            try:
                for future in as_completed(future_locations):
                    location = future_locations[future]
                    forecasts[location] = future.result()

            except WeatherServiceError:
                for future in future_locations:
                    future.cancel()

                raise

            except Exception as exc:
                for future in future_locations:
                    future.cancel()

                raise WeatherServiceError(
                    f"Unexpected weather service error: {exc}"
                ) from exc

        # Extract the ETA forecast and optional 48-hour
        # forecast for every checkpoint at this location.
        for location, requests_for_location in missing_locations.items():
            forecast_data = forecasts[location]

            for index, key, item in requests_for_location:
                weather = _extract_forecast(
                    forecast_data,
                    item["latitude"],
                    item["longitude"],
                    item["arrival_time"],
                )

                if item["forecast_start_time"] is not None:
                    weather["hourly_forecasts"] = (
                        _extract_hourly_forecasts(
                            forecast_data,
                            item["forecast_start_time"],
                        )
                    )

                _store_cache(key, weather)

                results[index] = {
                    **weather,
                    "cache_hit": False,
                }

    if any(result is None for result in results):
        raise WeatherServiceError(
            "WeatherAPI did not return every checkpoint forecast."
        )

    return results


def get_weather(
    latitude,
    longitude,
    arrival_time,
    forecast_start_time=None,
):
    """
    Backward-compatible single-checkpoint weather function.
    """

    request = {
        "latitude": latitude,
        "longitude": longitude,
        "arrival_time": arrival_time,
    }

    if forecast_start_time is not None:
        request["forecast_start_time"] = forecast_start_time

    return get_weather_batch([request])[0]
