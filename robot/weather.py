"""Weather from OpenWeatherMap: now, and the coming days.

    python3 -m robot.weather [place]      # needs OPENWEATHERMAP_API_KEY in .env

https://openweathermap.org/current, /forecast5 and /api/geocoding-api
"""

import os
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone

from .fetch import Failed, get_json

API = "https://api.openweathermap.org"
# The school. Other places are looked up by name.
HOME = ("Bogura, Bangladesh", 24.85, 89.37)
DAYS = 4


def find(place: str, key: str) -> tuple:
    """(name, latitude, longitude). A place in Bangladesh wins over its namesakes."""
    if place.casefold().split(",")[0].strip() in ("", "bogura", "bogra", "বগুড়া"):
        return HOME
    for query in (f"{place},BD", place):
        if found := get_json(f"{API}/geo/1.0/direct",
                             {"q": query, "limit": 1, "appid": key}, "weather"):
            spot = found[0]
            return f"{spot['name']}, {spot['country']}", spot["lat"], spot["lon"]
    raise Failed(f"no place called {place} was found")


def now_line(now: dict) -> str:
    main, sky = now["main"], now["weather"][0]["description"]
    return (f"Now: {sky}, {main['temp']:.0f}°C, feels like {main['feels_like']:.0f}°C, "
            f"humidity {main['humidity']}%, wind {now['wind']['speed'] * 3.6:.0f} km/h.")


def day_lines(forecast: dict) -> list:
    """One line a day, from the three-hour steps, in the place's own time."""
    zone = timezone(timedelta(seconds=forecast["city"]["timezone"]))
    days = {}
    for step in forecast["list"]:
        days.setdefault(datetime.fromtimestamp(step["dt"], zone).date(), []).append(step)
    today = datetime.now(zone).date()
    lines = []
    for date, steps in list(days.items())[:DAYS]:
        name = {today: "Rest of today", today + timedelta(1): "Tomorrow"}.get(
            date, f"{date:%A}")
        temps = [step["main"]["temp"] for step in steps]
        rain = max(step.get("pop", 0) for step in steps)
        # A day that may rain is described by its wet hours, not its clear ones
        wet = [step for step in steps if step.get("pop", 0) >= 0.5]
        sky = Counter(s["weather"][0]["description"] for s in wet or steps).most_common(1)[0][0]
        lines.append(f"{name}: {sky}, {min(temps):.0f} to {max(temps):.0f}°C, "
                     f"chance of rain {rain:.0%}.")
    return lines


def report(place: str = "", key: str = "") -> str:
    """The reply for the model. Failures come back as text it can act on."""
    key = key or os.environ.get("OPENWEATHERMAP_API_KEY", "")
    try:
        name, lat, lon = find(" ".join(place.split()), key)
        where = {"lat": lat, "lon": lon, "units": "metric", "appid": key}
        now = now_line(get_json(f"{API}/data/2.5/weather", where, "weather"))
        days = day_lines(get_json(f"{API}/data/2.5/forecast", where, "weather"))
    except Failed as error:
        return f"Failed: {error}"
    except (KeyError, IndexError, TypeError, AttributeError):
        return "Failed: the weather reply could not be read"
    return "\n".join([f"Weather in {name}.", now] + days)


if __name__ == "__main__":
    from .config import load_env

    load_env()
    sys.stdout.reconfigure(encoding="utf-8")
    print(report(" ".join(sys.argv[1:])))
