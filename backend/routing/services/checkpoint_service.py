from datetime import timedelta
from math import radians, sin, cos, sqrt, atan2


EARTH_RADIUS_MILES = 3958.8


def haversine_distance(coord1, coord2):
    """
    Calculate distance in miles between two coordinates.
    Coordinates use [longitude, latitude].
    """

    lon1, lat1 = coord1
    lon2, lat2 = coord2

    lat1 = radians(lat1)
    lat2 = radians(lat2)

    delta_lat = lat2 - lat1
    delta_lon = radians(lon2 - lon1)

    a = (
        sin(delta_lat / 2) ** 2
        + cos(lat1) * cos(lat2)
        * sin(delta_lon / 2) ** 2
    )

    return 2 * EARTH_RADIUS_MILES * atan2(
        sqrt(a), sqrt(1 - a)
    )


def generate_checkpoints(route, departure_time, interval_miles=25):
    """
    Generate checkpoints along a route using cumulative geometry distance.
    The final destination is always included.
    """

    if interval_miles not in (10, 25, 50):
        raise ValueError(
            "Checkpoint interval must be 10, 25, or 50 miles."
        )

    if departure_time.tzinfo is None:
        raise ValueError("Departure time must include a timezone.")

    coordinates = route.get("geometry", {}).get("coordinates", [])

    if len(coordinates) < 2:
        raise ValueError(
            "Route must contain at least two coordinates."
        )

    total_distance = 0.0
    cumulative_distances = [0.0]

    for index in range(1, len(coordinates)):
        segment_distance = haversine_distance(
            coordinates[index - 1],
            coordinates[index],
        )

        total_distance += segment_distance
        cumulative_distances.append(total_distance)

    if total_distance <= 0:
        raise ValueError("Route distance must be greater than zero.")

    route_duration_seconds = route["duration_seconds"]

    if route_duration_seconds <= 0:
        raise ValueError("Route duration must be greater than zero.")

    target_distances = []
    distance = interval_miles

    while distance < total_distance:
        target_distances.append(distance)
        distance += interval_miles

    target_distances.append(total_distance)

    checkpoints = []

    for checkpoint_number, target_distance in enumerate(
        target_distances, start=1
    ):
        segment_index = next(
            (
                index
                for index, cumulative in enumerate(cumulative_distances)
                if cumulative >= target_distance
            ),
            len(coordinates) - 1,
        )

        if segment_index == 0:
            coordinate = coordinates[0]
        else:
            previous_distance = cumulative_distances[
                segment_index - 1
            ]
            current_distance = cumulative_distances[
                segment_index
            ]

            segment_length = current_distance - previous_distance

            fraction = (
                0
                if segment_length == 0
                else (
                    target_distance - previous_distance
                ) / segment_length
            )

            lon1, lat1 = coordinates[segment_index - 1]
            lon2, lat2 = coordinates[segment_index]

            coordinate = [
                lon1 + (lon2 - lon1) * fraction,
                lat1 + (lat2 - lat1) * fraction,
            ]

        progress = target_distance / total_distance

        estimated_seconds = (
            route_duration_seconds * progress
        )

        arrival_time = departure_time + timedelta(
            seconds=estimated_seconds
        )

        checkpoints.append({
            "checkpoint_number": checkpoint_number,
            "distance_from_start_miles": round(
                target_distance, 2
            ),
            "coordinates": [
                round(coordinate[0], 6),
                round(coordinate[1], 6),
            ],
            "arrival_time": arrival_time.isoformat(),
            "estimated_travel_minutes": round(
                estimated_seconds / 60, 2
            ),
        })

    return checkpoints
