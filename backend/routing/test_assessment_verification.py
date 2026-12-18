from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIClient

from routing.services.risk_engine import (
    RISK_LEVELS,
    calculate_checkpoint_risk,
    classify_rain,
    classify_snow,
    classify_wind,
)
from routing.services.route_ranking_service import rank_routes


class AssessmentRiskBoundaryTests(SimpleTestCase):
    """Comprehensive threshold, load-rule, combination, and validation tests."""

    def test_wind_all_boundaries(self):
        cases = [
            (0.0, "LOW"),
            (24.99, "LOW"),
            (25.0, "MODERATE"),
            (34.0, "MODERATE"),
            (34.99, "MODERATE"),
            (35.0, "HIGH"),
            (44.0, "HIGH"),
            (44.99, "HIGH"),
            (45.0, "SEVERE"),
            (54.0, "SEVERE"),
            (54.99, "SEVERE"),
            (55.0, "NO_TRAVEL"),
            (75.0, "NO_TRAVEL"),
        ]
        for wind, expected in cases:
            with self.subTest(wind=wind):
                self.assertEqual(classify_wind(wind), expected)

    def test_rain_all_boundaries(self):
        cases = [
            (0.0, "LOW"),
            (0.099, "LOW"),
            (0.10, "MODERATE"),
            (0.249, "MODERATE"),
            (0.25, "HIGH"),
            (0.499, "HIGH"),
            (0.50, "SEVERE"),
            (1.00, "SEVERE"),
            (1.001, "NO_TRAVEL"),
            (2.0, "NO_TRAVEL"),
        ]
        for rain, expected in cases:
            with self.subTest(rain=rain):
                self.assertEqual(classify_rain(rain), expected)

    def test_snow_all_boundaries(self):
        cases = [
            (0.0, "LOW"),
            (0.499, "LOW"),
            (0.5, "MODERATE"),
            (0.999, "MODERATE"),
            (1.0, "HIGH"),
            (1.999, "HIGH"),
            (2.0, "SEVERE"),
            (3.0, "SEVERE"),
            (3.001, "NO_TRAVEL"),
            (5.0, "NO_TRAVEL"),
        ]
        for snow, expected in cases:
            with self.subTest(snow=snow):
                self.assertEqual(classify_snow(snow), expected)

    def test_truck_load_rules_and_boundaries(self):
        # Wind >= 55 mph is NO_TRAVEL for every load.
        for load in (0, 10000, 30000, 40000, 80000):
            with self.subTest(rule="wind>=55", load=load):
                res = calculate_checkpoint_risk(55, 0, 0, load)
                self.assertEqual(res["overall_risk"], "NO_TRAVEL")
                self.assertTrue(res["is_no_travel"])
                self.assertEqual(res["risk_score"], 5)

        # Wind 45-54 mph and load > 30,000 lb -> NO_TRAVEL; <= 30,000 -> SEVERE.
        for wind in (45, 50, 54.9):
            res_at_30k = calculate_checkpoint_risk(wind, 0, 0, 30000)
            self.assertEqual(res_at_30k["overall_risk"], "SEVERE")
            self.assertFalse(res_at_30k["is_no_travel"])

            res_over_30k = calculate_checkpoint_risk(wind, 0, 0, 30000.1)
            self.assertEqual(res_over_30k["overall_risk"], "NO_TRAVEL")
            self.assertTrue(res_over_30k["is_no_travel"])

        # Wind 35-44 mph and load > 40,000 lb -> SEVERE; <= 40,000 -> HIGH.
        for wind in (35, 40, 44.9):
            res_at_40k = calculate_checkpoint_risk(wind, 0, 0, 40000)
            self.assertEqual(res_at_40k["overall_risk"], "HIGH")

            res_over_40k = calculate_checkpoint_risk(wind, 0, 0, 40000.1)
            self.assertEqual(res_over_40k["overall_risk"], "SEVERE")
            self.assertFalse(res_over_40k["is_no_travel"])

        # Wind below 35 mph does not trigger load escalation.
        res_mod_heavy = calculate_checkpoint_risk(34.9, 0, 0, 80000)
        self.assertEqual(res_mod_heavy["overall_risk"], "MODERATE")

        # Load escalation at 35-44 mph must not downgrade a NO_TRAVEL rain/snow hazard.
        res_no_travel_rain = calculate_checkpoint_risk(38, 1.2, 0, 50000)
        self.assertEqual(res_no_travel_rain["overall_risk"], "NO_TRAVEL")
        self.assertTrue(res_no_travel_rain["is_no_travel"])

    def test_combined_conditions_select_highest_risk(self):
        # Moderate wind + High rain + Severe snow -> SEVERE.
        res = calculate_checkpoint_risk(28, 0.30, 2.5, 20000)
        self.assertEqual(res["wind_risk"], "MODERATE")
        self.assertEqual(res["rain_risk"], "HIGH")
        self.assertEqual(res["snow_risk"], "SEVERE")
        self.assertEqual(res["overall_risk"], "SEVERE")
        self.assertEqual(res["risk_score"], RISK_LEVELS["SEVERE"])

        # Low wind + Moderate rain + Low snow -> MODERATE.
        res2 = calculate_checkpoint_risk(10, 0.15, 0.2, 25000)
        self.assertEqual(res2["overall_risk"], "MODERATE")
        self.assertEqual(res2["risk_score"], 2)

        # Low wind + Low rain + No-travel snow -> NO_TRAVEL.
        res3 = calculate_checkpoint_risk(5, 0.01, 3.5, 15000)
        self.assertEqual(res3["overall_risk"], "NO_TRAVEL")
        self.assertTrue(res3["is_no_travel"])
        self.assertEqual(res3["risk_score"], 5)

    def test_missing_and_invalid_values_rejected(self):
        invalid_cases = [
            (None, 0, 0, 25000),
            (10, None, 0, 25000),
            (10, 0, None, 25000),
            (10, 0, 0, None),
            ("25", 0, 0, 25000),
            (True, 0, 0, 25000),
            (10, False, 0, 25000),
            (-0.1, 0, 0, 25000),
            (10, -0.01, 0, 25000),
            (10, 0, -0.1, 25000),
            (10, 0, 0, -1),
            (float("nan"), 0, 0, 25000),
            (10, float("inf"), 0, 25000),
            (10, 0, float("-inf"), 25000),
        ]
        for args in invalid_cases:
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    calculate_checkpoint_risk(*args)


class AssessmentApiEndToEndTests(SimpleTestCase):
    """Verify full /api/routes/ pipeline from routing -> checkpoints -> risk -> ranking."""

    @override_settings(ORS_API_KEY="test-ors-key")
    @patch("routing.services.route_analysis_service.get_weather_batch")
    @patch("routing.services.routing_service.requests.post")
    def test_api_ranks_up_to_three_routes_and_excludes_no_travel(
        self, mock_ors_post, mock_weather_batch
    ):
        # Mock ORS returning 3 routes (25 miles each, single checkpoint at destination).
        def make_feature(dist_m, dur_s, end_lon):
            return {
                "properties": {"summary": {"distance": dist_m, "duration": dur_s}},
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[76.95, 11.01], [end_lon, 10.66]],
                },
            }

        ors_resp = Mock()
        ors_resp.status_code = 200
        ors_resp.ok = True
        ors_resp.json.return_value = {
            "features": [
                make_feature(40233.6, 1800, 77.01),  # Route 1: fastest (0.5h) but NO_TRAVEL
                make_feature(40233.6, 3600, 77.05),  # Route 2: slower (1.0h), HIGH risk
                make_feature(40233.6, 5400, 77.10),  # Route 3: slowest (1.5h), LOW risk (safest)
            ]
        }
        mock_ors_post.return_value = ors_resp

        dep = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)

        def weather_entry(wind, rain, snow, hour_wind):
            return {
                "forecast_time": dep.isoformat(),
                "wind_mph": wind,
                "rain_in_per_hour": rain,
                "snow_in_per_hour": snow,
                "weather_provider": "WeatherAPI",
                "hourly_forecasts": [
                    {
                        "forecast_hour": h,
                        "forecast_time": (dep + timedelta(hours=h)).isoformat(),
                        "wind_mph": hour_wind if h == 12 else wind,
                        "rain_in_per_hour": rain,
                        "snow_in_per_hour": snow,
                    }
                    for h in (0, 12, 48)
                ],
            }

        # Load weight 35,000 lb:
        # Route 1 (lon ~77.01) wind=46 + load 35k (>30k) -> NO_TRAVEL
        # Route 2 (lon ~77.05) wind=36 -> HIGH
        # Route 3 (lon ~77.10) wind=12 -> LOW (ETA) / wind=38 at +12h -> HIGH
        def weather_for_requests(requests_list):
            results = []
            for req in requests_list:
                lon = req["longitude"]
                if lon < 77.03:
                    results.append(weather_entry(46.0, 0.0, 0.0, 10.0))
                elif lon < 77.07:
                    results.append(weather_entry(36.0, 0.0, 0.0, 12.0))
                else:
                    results.append(weather_entry(12.0, 0.0, 0.0, 38.0))
            return results

        mock_weather_batch.side_effect = weather_for_requests

        client = APIClient()
        response = client.post(
            "/api/routes/",
            {
                "origin": [76.95, 11.01],
                "destination": [77.01, 10.66],
                "departure_time": dep.isoformat(),
                "load_weight_lb": 35000,
                "checkpoint_interval_miles": 25,
            },
            format="json",
            HTTP_HOST="127.0.0.1:8000",
        )

        self.assertEqual(response.status_code, 200, response.json())
        payload = response.json()
        self.assertTrue(payload["success"])
        data = payload["data"]

        self.assertEqual(data["route_count"], 3)
        self.assertTrue(data["has_three_routes"])
        # Route 3 (LOW) must be recommended over Route 2 (HIGH) and Route 1 (NO_TRAVEL).
        self.assertEqual(data["recommended_route_id"], "route_3")

        routes = data["routes"]
        self.assertEqual([r["route_id"] for r in routes], ["route_3", "route_2", "route_1"])
        self.assertTrue(routes[0]["recommended"])
        self.assertEqual(routes[0]["safety_rank"], 1)
        self.assertEqual(routes[1]["safety_rank"], 2)
        self.assertFalse(routes[2]["recommended"])
        self.assertIsNone(routes[2]["safety_rank"])
        self.assertEqual(routes[2]["safety_status"], "NO_TRAVEL")

        # Verify hourly risk recalculation on Route 3 (+12h wind=38 -> HIGH).
        r3_hourly = {h["forecast_hour"]: h for h in routes[0]["checkpoints"][0]["hourly_forecasts"]}
        self.assertEqual(r3_hourly[0]["risk"]["overall_risk"], "LOW")
        self.assertEqual(r3_hourly[12]["risk"]["overall_risk"], "HIGH")

    def test_tiebreaker_ranking_consistency(self):
        # Same severe_miles (0), same high_miles (25), lower average_risk_score wins.
        r_low_avg = {
            "route_id": "r_low_avg",
            "duration_hours": 3.0,
            "checkpoints": [
                {"distance_from_start_miles": 25, "risk": {"overall_risk": "HIGH", "risk_score": 3}},
                {"distance_from_start_miles": 50, "risk": {"overall_risk": "LOW", "risk_score": 1}},
            ],
        }
        r_high_avg = {
            "route_id": "r_high_avg",
            "duration_hours": 1.0,
            "checkpoints": [
                {"distance_from_start_miles": 25, "risk": {"overall_risk": "HIGH", "risk_score": 3}},
                {"distance_from_start_miles": 50, "risk": {"overall_risk": "MODERATE", "risk_score": 2}},
            ],
        }
        ranked = rank_routes([r_high_avg, r_low_avg])
        self.assertEqual(ranked[0]["route_id"], "r_low_avg")
        self.assertTrue(ranked[0]["recommended"])
