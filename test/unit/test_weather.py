"""Weather without the network."""

import io
import json
import time
import unittest
import urllib.error
from unittest import mock

from robot import weather

NOW = {"weather": [{"description": "light rain"}], "wind": {"speed": 5},
       "main": {"temp": 19.4, "feels_like": 20.1, "humidity": 90}}


def step(hours: int, temp: float, rain: float) -> dict:
    return {"dt": time.time() + hours * 3600, "main": {"temp": temp}, "pop": rain,
            "weather": [{"description": "clouds"}]}


FORECAST = {"city": {"timezone": 21600}, "list": [step(24, 18, 0.2), step(24, 27, 0.8)]}


def replies(*bodies):
    return [mock.MagicMock(**{"__enter__.return_value": io.BytesIO(json.dumps(b).encode())})
            for b in bodies]


class WeatherTest(unittest.TestCase):
    def report(self, place, *bodies):
        with mock.patch("urllib.request.urlopen", side_effect=replies(*bodies)) as opened:
            result = weather.report(place, key="k")
        self.asked = [call[0][0].full_url for call in opened.call_args_list]
        return result

    def test_home_needs_no_lookup(self):
        result = self.report("", NOW, FORECAST)
        self.assertIn("lat=24.85", self.asked[0])
        self.assertIn("wind 18 km/h", result)
        self.assertIn("Tomorrow: clouds, 18 to 27°C, chance of rain 80%", result)

    def test_other_places_try_bangladesh_first(self):
        result = self.report("London", [], [{"name": "London", "country": "GB",
                                             "lat": 51.5, "lon": -0.1}], NOW, FORECAST)
        self.assertIn("q=London%2CBD", self.asked[0])
        self.assertIn("Weather in London, GB", result)

    def test_failures_are_told_to_the_model(self):
        self.assertIn("no place", self.report("Nowhere", [], []))
        refused = urllib.error.HTTPError(weather.API, 401, "", {}, None)
        with mock.patch("urllib.request.urlopen", side_effect=refused):
            result = weather.report(key="secret")
        self.assertIn("key was refused", result)
        self.assertNotIn("secret", result)


if __name__ == "__main__":
    unittest.main()
