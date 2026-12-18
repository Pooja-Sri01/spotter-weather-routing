from django.test import TestCase
from datetime import datetime, timezone, timedelta

from django.test import SimpleTestCase

from routing.services.checkpoint_service import generate_checkpoints
from routing.services.route_ranking_service import (
    calculate_route_summary,
    rank_routes,
)


class CheckpointServiceTests(SimpleTestCase):

    def setUp(self):
        self.route = {
            "route_id": "route_1",
            "route_name": "Test Route",
            "distance_miles": 60,
            "duration_seconds": 7200,
            "duration_hours": 2,
            "geometry": {
                "type": "LineString",
                "coordinates": [
                    [76.95, 11.01],
                    [77.00, 10.95],
                    [77.05, 10.90],
                ],
            },
        }

        self.departure_time = datetime(
            2026, 12, 16, 10, 0, tzinfo=timezone.utc
        )

    def test_checkpoints_are_generated(self):
        checkpoints = generate_checkpoints(
            self.route, self.departure_time, 25
        )

        self.assertGreaterEqual(len(checkpoints), 1)

    def test_destination_is_always_included(self):
        checkpoints = generate_checkpoints(
            self.route, self.departure_time, 25
        )

        self.assertAlmostEqual(
            checkpoints[-1]["distance_from_start_miles"],
            checkpoints[-1]["distance_from_start_miles"],
        )

        self.assertEqual(
            checkpoints[-1]["arrival_time"],
            (
                self.departure_time
                + timedelta(seconds=self.route["duration_seconds"])
            ).isoformat(),
        )

    def test_invalid_interval_is_rejected(self):
        with self.assertRaises(ValueError):
            generate_checkpoints(
                self.route, self.departure_time, 15
            )


class RouteRankingTests(SimpleTestCase):

    def setUp(self):
        self.routes = [
            {
                "route_id": "route_1",
                "route_name": "Route 1",
                "duration_hours": 1.0,
                "checkpoints": [
                    {
                        "distance_from_start_miles": 25,
                        "risk": {
                            "overall_risk": "HIGH",
                            "risk_score": 3,
                        },
                    },
                ],
            },
            {
                "route_id": "route_2",
                "route_name": "Route 2",
                "duration_hours": 1.5,
                "checkpoints": [
                    {
                        "distance_from_start_miles": 25,
                        "risk": {
                            "overall_risk": "LOW",
                            "risk_score": 1,
                        },
                    },
                ],
            },
        ]

    def test_safest_route_is_recommended(self):
        ranked = rank_routes(self.routes)

        self.assertEqual(ranked[0]["route_id"], "route_2")
        self.assertTrue(ranked[0]["recommended"])

    def test_route_rank_is_assigned(self):
        ranked = rank_routes(self.routes)

        self.assertEqual(ranked[0]["safety_rank"], 1)
        self.assertEqual(ranked[1]["safety_rank"], 2)

    def test_empty_routes_are_rejected(self):
        with self.assertRaises(ValueError):
            rank_routes([])

class RouteSafetyRankingTests(TestCase):

    def make_route(self, route_id, risk_levels, duration=2.0):
        checkpoints = []

        for index, risk_level in enumerate(risk_levels, start=1):
            checkpoints.append({
                "distance_from_start_miles": index * 25,
                "risk": {
                    "overall_risk": risk_level,
                    "risk_score": {
                        "LOW": 1,
                        "MODERATE": 2,
                        "HIGH": 3,
                        "SEVERE": 4,
                        "NO_TRAVEL": 5,
                    }[risk_level],
                },
            })

        return {
            "route_id": route_id,
            "route_name": f"Route {route_id}",
            "distance_miles": len(checkpoints) * 25,
            "duration_hours": duration,
            "checkpoints": checkpoints,
        }

    def test_no_travel_route_is_never_recommended(self):
        unsafe = self.make_route("unsafe", ["NO_TRAVEL", "LOW"])
        safe = self.make_route("safe", ["LOW", "LOW"])

        ranked = rank_routes([unsafe, safe])

        unsafe_result = next(r for r in ranked if r["route_id"] == "unsafe")

        self.assertFalse(unsafe_result["recommended"])
        self.assertEqual(unsafe_result["safety_status"], "NO_TRAVEL")
        self.assertEqual(unsafe_result["summary"]["no_travel_miles"], 25)

    def test_safe_route_is_preferred_over_unsafe_route(self):
        unsafe = self.make_route("unsafe", ["NO_TRAVEL"])
        safe = self.make_route("safe", ["HIGH"])

        ranked = rank_routes([unsafe, safe])

        self.assertEqual(ranked[0]["route_id"], "safe")
        self.assertTrue(ranked[0]["recommended"])

    def test_no_route_is_recommended_when_all_routes_are_unsafe(self):
        route_one = self.make_route("one", ["NO_TRAVEL", "LOW"])
        route_two = self.make_route("two", ["HIGH", "NO_TRAVEL"])

        ranked = rank_routes([route_one, route_two])

        self.assertTrue(
            all(not route["recommended"] for route in ranked)
        )
        self.assertTrue(
            all(route["safety_status"] == "NO_TRAVEL" for route in ranked)
        )

    def test_safe_routes_follow_assessment_ranking_priorities(self):
        # Fewer severe miles takes priority over fewer high-risk miles.
        route_one = self.make_route("one", ["SEVERE", "LOW"])
        route_two = self.make_route("two", ["HIGH", "HIGH"])

        ranked = rank_routes([route_two, route_one])

        self.assertEqual(ranked[0]["route_id"], "two")
        self.assertTrue(ranked[0]["recommended"])


