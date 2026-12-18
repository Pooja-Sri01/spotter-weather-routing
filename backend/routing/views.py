
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from routing.serializers import RouteRequestSerializer

from routing.services.routing_service import (
    generate_routes,
    RoutingServiceError,
)

from routing.services.route_analysis_service import (
    analyze_routes_weather,
)

from routing.services.weather_service import WeatherServiceError
from routing.services.route_ranking_service import rank_routes

from routing.services.geocoding_service import (
    geocode_location,
    GeocodingServiceError,
)


class GenerateRoutesView(APIView):

    def post(self, request):
        serializer = RouteRequestSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(
                {
                    "success": False,
                    "errors": serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        data = serializer.validated_data

        try:
            routing_result = generate_routes(
                data["origin"],
                data["destination"],
            )

            analyzed_routes = analyze_routes_weather(
                routes=routing_result["routes"],
                departure_time=data["departure_time"],
                load_weight_lb=data["load_weight_lb"],
                interval_miles=int(
                    data["checkpoint_interval_miles"]
                ),
            )

            ranked_routes = rank_routes(analyzed_routes)

            recommended_route = next(
                (
                    route for route in ranked_routes
                    if route["recommended"]
                ),
                None,
            )

            return Response(
                {
                    "success": True,
                    "message": (
                        "Routes analyzed successfully."
                        if recommended_route
                        else (
                            "Routes analyzed, but no route "
                            "is safe to recommend."
                        )
                    ),
                    "data": {
                        "route_count": len(ranked_routes),
                        "requested_route_count": 3,
                        "has_three_routes": (
                            len(ranked_routes) == 3
                        ),
                        "provider": routing_result["provider"],
                        "profile": routing_result["profile"],
                        "departure_time": (
                            data["departure_time"].isoformat()
                        ),
                        "load_weight_lb": data["load_weight_lb"],
                        "checkpoint_interval_miles": int(
                            data["checkpoint_interval_miles"]
                        ),
                        "recommended_route_id": (
                            recommended_route["route_id"]
                            if recommended_route
                            else None
                        ),
                        "routes": ranked_routes,
                    },
                },
                status=status.HTTP_200_OK,
            )

        except RoutingServiceError as exc:
            return Response(
                {"success": False, "error": str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        except WeatherServiceError as exc:
            return Response(
                {"success": False, "error": str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        except ValueError as exc:
            return Response(
                {"success": False, "error": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )


class GeocodeView(APIView):

    def get(self, request):
        query = request.query_params.get("q", "").strip()

        if not query:
            return Response(
                {
                    "success": False,
                    "error": "Please enter a location.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            place = geocode_location(query)

            return Response(
                {
                    "success": True,
                    "place": place,
                },
                status=status.HTTP_200_OK,
            )

        except GeocodingServiceError as exc:
            return Response(
                {
                    "success": False,
                    "error": str(exc),
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )
