def calculate_route_summary(route_analysis):
    checkpoints = route_analysis.get("checkpoints", [])

    if not checkpoints:
        raise ValueError("Route has no analyzed checkpoints.")

    severe_miles = 0.0
    high_miles = 0.0
    no_travel_miles = 0.0
    total_risk_score = 0.0
    previous_distance = 0.0

    for checkpoint in checkpoints:
        distance = float(checkpoint["distance_from_start_miles"])
        segment_miles = max(0.0, distance - previous_distance)
        previous_distance = distance

        risk = checkpoint["risk"]
        risk_level = risk["overall_risk"]

        total_risk_score += float(risk["risk_score"])

        if risk_level == "NO_TRAVEL":
            no_travel_miles += segment_miles
        elif risk_level == "SEVERE":
            severe_miles += segment_miles
        elif risk_level == "HIGH":
            high_miles += segment_miles

    average_risk = total_risk_score / len(checkpoints)

    return {
        "severe_miles": round(severe_miles, 2),
        "high_miles": round(high_miles, 2),
        "no_travel_miles": round(no_travel_miles, 2),
        "average_risk_score": round(average_risk, 2),
        "travel_time_hours": route_analysis["duration_hours"],
        "is_safe_to_travel": no_travel_miles == 0,
    }


def rank_routes(route_analyses):
    if not route_analyses:
        raise ValueError("No routes available for ranking.")

    ranked_routes = []

    for route in route_analyses:
        summary = calculate_route_summary(route)

        ranked_routes.append({
            **route,
            "summary": summary,
            "recommended": False,
            "safety_rank": None,
        })

    # Safety override: a route containing NO_TRAVEL miles
    # must never be recommended.
    eligible_routes = [
        route
        for route in ranked_routes
        if route["summary"]["is_safe_to_travel"]
    ]

    eligible_routes.sort(
        key=lambda route: (
            route["summary"]["severe_miles"],
            route["summary"]["high_miles"],
            route["summary"]["average_risk_score"],
            route["summary"]["travel_time_hours"],
        )
    )

    for index, route in enumerate(eligible_routes, start=1):
        route["safety_rank"] = index

    if eligible_routes:
        eligible_routes[0]["recommended"] = True

    # Keep unsafe alternatives visible, but do not rank them
    # as eligible recommendations.
    for route in ranked_routes:
        if not route["summary"]["is_safe_to_travel"]:
            route["safety_status"] = "NO_TRAVEL"
            route["safety_warning"] = (
                "This route contains one or more NO_TRAVEL segments. "
                "Do not use this route."
            )
        else:
            route["safety_status"] = "ELIGIBLE"
            route["safety_warning"] = None

    # Return eligible routes first, followed by unsafe alternatives.
    ranked_routes.sort(
        key=lambda route: (
            not route["summary"]["is_safe_to_travel"],
            route["safety_rank"] if route["safety_rank"] is not None else float("inf"),
        )
    )

    return ranked_routes
