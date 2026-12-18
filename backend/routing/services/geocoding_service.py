
import requests
from django.conf import settings


GEOCODING_URL = "https://api.heigit.org/pelias/v1/search"


class GeocodingServiceError(Exception):
    pass


def geocode_location(query):
    query = query.strip()

    if not query:
        raise GeocodingServiceError(
            "Please enter a location."
        )

    api_key = settings.ORS_API_KEY

    if not api_key:
        raise GeocodingServiceError(
            "OpenRouteService API key is missing. "
            "Check backend/.env."
        )

    try:
        response = requests.get(
            GEOCODING_URL,
            params={
                "text": query,
                "size": 1,
            },
            headers={
                "Authorization": api_key,
            },
            timeout=20,
        )

        if response.status_code in (401, 403):
            raise GeocodingServiceError(
                "Location search was denied. "
                "Check your HeiGIT API key and geocoding access."
            )

        if response.status_code == 429:
            raise GeocodingServiceError(
                "Location search rate limit reached. "
                "Please try again later."
            )

        if not response.ok:
            raise GeocodingServiceError(
                f"Location search failed with HTTP "
                f"{response.status_code}."
            )

        data = response.json()

    except requests.Timeout as exc:
        raise GeocodingServiceError(
            "Location search timed out. Please try again."
        ) from exc

    except requests.RequestException as exc:
        raise GeocodingServiceError(
            "Backend could not connect to the location service."
        ) from exc

    except ValueError as exc:
        raise GeocodingServiceError(
            "Location service returned invalid JSON."
        ) from exc

    features = data.get("features", [])

    if not features:
        raise GeocodingServiceError(
            f'Could not find "{query}". '
            "Try a more specific location."
        )

    feature = features[0]
    geometry = feature.get("geometry", {})
    coordinates = geometry.get("coordinates", [])
    properties = feature.get("properties", {})

    if (
        not isinstance(coordinates, list)
        or len(coordinates) < 2
    ):
        raise GeocodingServiceError(
            "Location service returned invalid coordinates."
        )

    longitude, latitude = coordinates[:2]

    if (
        not isinstance(longitude, (int, float))
        or isinstance(longitude, bool)
        or not isinstance(latitude, (int, float))
        or isinstance(latitude, bool)
        or not -180 <= longitude <= 180
        or not -90 <= latitude <= 90
    ):
        raise GeocodingServiceError(
            "Location service returned invalid coordinates."
        )

    name = (
        properties.get("label")
        or properties.get("name")
        or properties.get("locality")
        or query
    )

    return {
        "name": name,
        "coordinates": [longitude, latitude],
    }
