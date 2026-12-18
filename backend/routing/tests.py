
from django.test import SimpleTestCase

from routing.services.risk_engine import (
    classify_wind,
    classify_rain,
    classify_snow,
    calculate_checkpoint_risk,
)


class WeatherClassificationTests(SimpleTestCase):

    def test_wind_thresholds(self):
        self.assertEqual(classify_wind(24.9), "LOW")
        self.assertEqual(classify_wind(25), "MODERATE")
        self.assertEqual(classify_wind(35), "HIGH")
        self.assertEqual(classify_wind(45), "SEVERE")
        self.assertEqual(classify_wind(55), "NO_TRAVEL")

    def test_rain_thresholds(self):
        self.assertEqual(classify_rain(0.09), "LOW")
        self.assertEqual(classify_rain(0.10), "MODERATE")
        self.assertEqual(classify_rain(0.25), "HIGH")
        self.assertEqual(classify_rain(0.50), "SEVERE")
        self.assertEqual(classify_rain(1.01), "NO_TRAVEL")

    def test_snow_thresholds(self):
        self.assertEqual(classify_snow(0.49), "LOW")
        self.assertEqual(classify_snow(0.5), "MODERATE")
        self.assertEqual(classify_snow(1.0), "HIGH")
        self.assertEqual(classify_snow(2.0), "SEVERE")
        self.assertEqual(classify_snow(3.01), "NO_TRAVEL")


class TruckLoadRiskTests(SimpleTestCase):

    def test_high_wind_no_travel_for_any_load(self):
        result = calculate_checkpoint_risk(
            55, 0, 0, 10000
        )
        self.assertEqual(result["overall_risk"], "NO_TRAVEL")

    def test_heavy_load_and_severe_wind(self):
        result = calculate_checkpoint_risk(
            45, 0, 0, 35000
        )
        self.assertEqual(result["overall_risk"], "NO_TRAVEL")

    def test_load_boundary_at_30000(self):
        result = calculate_checkpoint_risk(
            45, 0, 0, 30000
        )
        self.assertEqual(result["overall_risk"], "SEVERE")

    def test_heavy_load_and_high_wind(self):
        result = calculate_checkpoint_risk(
            35, 0, 0, 45000
        )
        self.assertEqual(result["overall_risk"], "SEVERE")

    def test_load_boundary_at_40000(self):
        result = calculate_checkpoint_risk(
            35, 0, 0, 40000
        )
        self.assertEqual(result["overall_risk"], "HIGH")

    def test_no_load_override_for_light_truck(self):
        result = calculate_checkpoint_risk(
            35, 0, 0, 20000
        )
        self.assertEqual(result["overall_risk"], "HIGH")

    def test_invalid_negative_weather(self):
        with self.assertRaises(ValueError):
            calculate_checkpoint_risk(
                -5, 0, 0, 10000
            )
