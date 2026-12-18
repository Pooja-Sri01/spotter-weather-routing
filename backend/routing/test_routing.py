
from unittest.mock import Mock, patch

from django.test import SimpleTestCase, override_settings

from routing.services.routing_service import (
    generate_routes,
    RoutingServiceError,
)


class RoutingServiceTests(SimpleTestCase):

    def test_invalid_coordinates(self):
        with self.assertRaises(ValueError):
            generate_routes([200, 10], [80, 13])

    @override_settings(ORS_API_KEY="")
    def test_missing_api_key(self):
        with self.assertRaises(RoutingServiceError):
            generate_routes([80, 13], [77, 12])

    @override_settings(ORS_API_KEY="test-key")
    @patch("routing.services.routing_service.requests.post")
    def test_three_routes_returned(self, mock_post):

        mock_response = Mock()
        mock_response.status_code = 200

        mock_response.json.return_value = {
            "features": [
                {
                    "properties": {
                        "summary": {
                            "distance": 16093.44,
                            "duration": 3600
                        }
                    },
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [
                            [80.0, 13.0],
                            [79.0, 12.0]
                        ]
                    }
                }
                for _ in range(3)
            ]
        }

        mock_response.raise_for_status.return_value = None
        mock_post.return_value = mock_response

        result = generate_routes([80, 13], [77, 12])

        self.assertEqual(result["route_count"], 3)
        self.assertTrue(result["has_three_routes"])
        self.assertAlmostEqual(
            result["routes"][0]["distance_miles"], 10
        )

    @override_settings(ORS_API_KEY="test-key")
    @patch("routing.services.routing_service.requests.post")
    def test_fewer_than_three_routes(self, mock_post):

        mock_response = Mock()
        mock_response.status_code = 200

        mock_response.json.return_value = {
            "features": [
                {
                    "properties": {
                        "summary": {
                            "distance": 10000,
                            "duration": 2000
                        }
                    },
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [
                            [80.0, 13.0],
                            [79.0, 12.0]
                        ]
                    }
                }
            ]
        }

        mock_response.raise_for_status.return_value = None
        mock_post.return_value = mock_response

        result = generate_routes([80, 13], [77, 12])

        self.assertEqual(result["route_count"], 1)
        self.assertFalse(result["has_three_routes"])
