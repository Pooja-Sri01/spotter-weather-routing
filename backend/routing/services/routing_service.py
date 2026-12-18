
import requests
from django.conf import settings


ORS_BASE_URL = "https://api.heigit.org/openrouteservice"


class RoutingServiceError(Exception):
    pass


def _get_error_details(response):
    try:
        return response.json()
    except ValueError:
        return response.text


def generate_routes(origin, destination):

    api_key = settings.ORS_API_KEY

    if not api_key:
        raise RoutingServiceError(
            "OpenRouteService API key is missing. "
            "Configure ORS_API_KEY in backend/.env."
        )

    _validate_coordinates(origin, "origin")
    _validate_coordinates(destination, "destination")

    url = f"{ORS_BASE_URL}/v2/directions/driving-hgv/geojson"

    headers = {
        "Authorization": api_key,
        "Content-Type": "application/json",
    }

    payload = {
        "coordinates": [origin, destination],
        "alternative_routes": {
            "target_count": 3,
            "share_factor": 0.6,
            "weight_factor": 1.6,
        },
        "instructions": False,
        "geometry": True,
    }

    alternatives_requested = True

    try:
        response = requests.post(
            url,
            json=payload,
            headers=headers,
            timeout=40,
        )

        # If the provider rejects alternative routes because
        # the journey exceeds its 100 km limit, retry with
        # a normal truck route without alternatives.
        if response.status_code == 400:
            error_details = _get_error_details(response)

            error = (
                error_details.get("error", {})
                if isinstance(error_details, dict)
                else {}
            )

            error_code = error.get("code")

            if error_code == 2004:
                payload.pop("alternative_routes", None)
                alternatives_requested = False

                response = requests.post(
                    url,
                    json=payload,
                    headers=headers,
                    timeout=40,
                )

        if response.status_code == 401:
            raise RoutingServiceError(
                "Invalid OpenRouteService API key. "
                "Please check your API key."
            )

        if response.status_code == 403:
            raise RoutingServiceError(
                "OpenRouteService access denied. "
                "Check your account and API permissions."
            )

        if response.status_code == 429:
            raise RoutingServiceError(
                "OpenRouteService rate limit reached. "
                "Try again later."
            )

        if not response.ok:
            error_details = _get_error_details(response)

            raise RoutingServiceError(
                f"OpenRouteService returned HTTP "
                f"{response.status_code}: {error_details}"
            )

        data = response.json()

    except requests.Timeout as exc:
        raise RoutingServiceError(
            "Routing service timed out. Please try again."
        ) from exc

    except requests.RequestException as exc:
        raise RoutingServiceError(
            f"Routing service request failed: {exc}"
        ) from exc

    except ValueError as exc:
        raise RoutingServiceError(
            "OpenRouteService returned an invalid JSON response."
        ) from exc

    features = data.get("features", [])

    if not features:
        raise RoutingServiceError(
            "No routes were found for the given locations."
        )

    routes = []

    for index, feature in enumerate(features[:3]):

        properties = feature.get("properties", {})
        summary = properties.get("summary", {})
        geometry = feature.get("geometry", {})
        coordinates = geometry.get("coordinates", [])

        if not coordinates:
            continue

        distance_m = summary.get("distance")
        duration_s = summary.get("duration")

        if distance_m is None or duration_s is None:
            continue

        routes.append({
            "route_id": f"route_{index + 1}",
            "route_name": f"Route {index + 1}",
            "distance_meters": round(distance_m, 2),
            "distance_miles": round(
                distance_m / 1609.344, 2
            ),
            "duration_seconds": round(duration_s, 2),
            "duration_hours": round(
                duration_s / 3600, 2
            ),
            "geometry": {
                "type": "LineString",
                "coordinates": coordinates,
            },
            "bbox": feature.get("bbox"),
        })

    if not routes:
        raise RoutingServiceError(
            "The routing provider returned no usable "
            "route geometries."
        )

    return {
        "route_count": len(routes),
        "requested_route_count": 3,
        "has_three_routes": len(routes) == 3,
        "routes": routes,
        "provider": "OpenRouteService",
        "profile": "driving-hgv",
        "alternative_routes_used": alternatives_requested,
    }


def _validate_coordinates(coordinates, field_name):

    if (
        not isinstance(coordinates, (list, tuple))
        or len(coordinates) != 2
    ):
        raise ValueError(
            f"{field_name} must contain [longitude, latitude]."
        )

    longitude, latitude = coordinates

    for value in coordinates:
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
        ):
            raise ValueError(
                f"{field_name} coordinates must be numeric."
            )

    if not -180 <= longitude <= 180:
        raise ValueError(
            f"{field_name} longitude must be between -180 and 180."
        )

    if not -90 <= latitude <= 90:
        raise ValueError(
            f"{field_name} latitude must be between -90 and 90."
        )
