"""Weather module — Open-Meteo (no API key) with 10-minute cache.

Resilient by design: any fetch error keeps serving the previous response
with ``stale: true``, so a transient outage doesn't blank the widget.
"""

from __future__ import annotations

import re
import time
from typing import Any, ClassVar

import httpx
from loguru import logger

from .base import Module, SettingField, register_module

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
#: Open-Meteo's place search: names and postal codes, no key either.
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"

# Hours fetched beyond "hours ahead" (see `_params`).
HOUR_HEADROOM = 2

#: US states and territories by their postal abbreviation, so that
#: "Bloomington, IL" can be told apart from Bloomington, Indiana.
US_STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas",
    "CA": "California", "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware",
    "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii",
    "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
    "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah",
    "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
    "WI": "Wisconsin", "WY": "Wyoming", "PR": "Puerto Rico", "GU": "Guam",
    "VI": "U.S. Virgin Islands", "AS": "American Samoa", "MP": "Northern Mariana Islands",
}
_STATE_ABBREVIATION = {name.lower(): code for code, name in US_STATES.items()}
#: Other ways people write a country than its name and ISO code.
_COUNTRY_ALIASES = {"usa": "us", "u.s.": "us", "u.s.a.": "us", "america": "us", "uk": "gb"}

_POSTCODE = re.compile(r"\d{5}(?:-\d{4})?|[A-Za-z]\d[A-Za-z] ?\d[A-Za-z]\d|\d{4,6}")


def _place_label(place: dict[str, Any]) -> str:
    """How a place reads on the tile: "Bloomington, IL", "Mainz, Rhineland-Palatinate"."""
    name = place.get("name") or ""
    region = place.get("admin1") or ""
    if place.get("country_code") == "US":
        region = _STATE_ABBREVIATION.get(region.lower(), region)
    return ", ".join(part for part in (name, region) if part)


def _matches(token: str, place: dict[str, Any]) -> bool:
    """Whether one qualifier ("IL", "Illinois", "McLean", "US") fits a place."""
    token = token.strip().lower().rstrip(".")
    if not token:
        return True
    token = _COUNTRY_ALIASES.get(token, token)
    region = str(place.get("admin1") or "")
    fields = [
        place.get("name"),
        region,
        place.get("admin2"),
        place.get("admin3"),
        place.get("country"),
        place.get("country_code"),
        _STATE_ABBREVIATION.get(region.lower()) if place.get("country_code") == "US" else None,
    ]
    if any(str(f).lower() == token for f in fields if f):
        return True
    # Prefixes only from three letters on: "IN" is Indiana, not every "Indian...".
    return len(token) >= 3 and any(str(f).lower().startswith(token) for f in fields if f)


async def search_places(query: str, language: str = "en", limit: int = 8) -> list[dict[str, Any]]:
    """Places for a postal code or a name, the most likely first.

    Open-Meteo searches one name at a time, so "Bloomington, IL, 61701" is
    taken apart here: a postal code among the parts is the most precise thing
    to search for, otherwise the first part is. Every other part has to fit
    the place (a state, its abbreviation, a county, a country), which is what
    tells the Bloomingtons apart. When nothing fits, the unfiltered results
    come back rather than none, and towns come before parks and airports.
    """
    parts = [part.strip() for part in query.split(",") if part.strip()]
    if not parts or len(" ".join(parts)) < 2:
        return []
    postcodes = [part for part in parts if _POSTCODE.fullmatch(part)]
    search = postcodes[0] if postcodes else parts[0]
    qualifiers = [part for part in parts if part != search]
    if postcodes:
        search = search.split("-")[0]

    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.get(
            GEOCODING_URL,
            params={"name": search, "count": 30, "language": language, "format": "json"},
        )
        r.raise_for_status()
        found = r.json().get("results") or []

    fitting = [p for p in found if all(_matches(q, p) for q in qualifiers)]
    places = fitting or found
    # Stable: Open-Meteo's own order (by size) stays within each group.
    places.sort(key=lambda p: 0 if str(p.get("feature_code", "")).startswith("PPL") else 1)
    return [
        {
            "label": _place_label(p),
            "name": p.get("name") or "",
            "admin1": p.get("admin1") or "",
            "admin2": p.get("admin2") or "",
            "country": p.get("country") or "",
            "country_code": p.get("country_code") or "",
            "lat": round(float(p["latitude"]), 4),
            "lon": round(float(p["longitude"]), 4),
            "timezone": p.get("timezone") or "",
            "population": p.get("population"),
        }
        for p in places[:limit]
        if p.get("latitude") is not None and p.get("longitude") is not None
    ]


@register_module
class WeatherModule(Module):
    name = "weather"
    default_interval = 600  # 10 minutes
    # The place itself (name, lat, lon) is chosen with a search in the
    # settings window, which writes all three at once; see WeatherPlace.tsx.
    settings_schema: ClassVar[list[SettingField]] = [
        SettingField(
            key="units",
            type="select",
            label_key="settings.mod.weather.units",
            default="metric",
            options=["metric", "imperial"],
            option_label_keys=[
                "settings.mod.weather.units_metric",
                "settings.mod.weather.units_imperial",
            ],
        ),
        SettingField(
            key="forecast_hours",
            type="int",
            label_key="settings.mod.weather.forecast_hours",
            default=24,
            min=0,
            max=48,
            step=1,
        ),
        SettingField(
            key="forecast_days",
            type="int",
            label_key="settings.mod.weather.forecast_days",
            default=7,
            min=1,
            max=16,
            step=1,
        ),
    ]

    def __init__(self, config: dict[str, Any]) -> None:
        super().__init__(config)
        self.lat: float = float(config.get("lat", 52.52))
        self.lon: float = float(config.get("lon", 13.41))
        self.location_name: str = str(config.get("name", "")).strip()
        self.timezone: str = str(config.get("timezone", "auto"))
        self.units: str = str(config.get("units", "metric")).lower()
        self.forecast_hours: int = int(config.get("forecast_hours", 24))
        self.forecast_days: int = int(config.get("forecast_days", 7))

        self._last_payload: dict[str, Any] | None = None
        self._last_fetch_ts: float = 0.0
        self._last_error: str | None = None

    @property
    def _params(self) -> dict[str, Any]:
        is_metric = self.units == "metric"
        return {
            "latitude": self.lat,
            "longitude": self.lon,
            "current": ",".join([
                "temperature_2m",
                "apparent_temperature",
                "relative_humidity_2m",
                "weather_code",
                "wind_speed_10m",
                "wind_direction_10m",
                "is_day",
            ]),
            "hourly": ",".join([
                "temperature_2m",
                "weather_code",
                "precipitation_probability",
            ]),
            "daily": ",".join([
                "temperature_2m_min",
                "temperature_2m_max",
                "weather_code",
                "precipitation_probability_max",
                "sunrise",
                "sunset",
            ]),
            # Open-Meteo's hours start at the current one, which the tile
            # drops once it is half gone, and the fetch then ages until the
            # next poll: two more than asked keep the tile at its full count.
            "forecast_hours": self.forecast_hours + HOUR_HEADROOM if self.forecast_hours > 0 else 0,
            "forecast_days": self.forecast_days,
            "timezone": self.timezone,
            "temperature_unit": "celsius" if is_metric else "fahrenheit",
            "wind_speed_unit": "kmh" if is_metric else "mph",
            "precipitation_unit": "mm" if is_metric else "inch",
        }

    async def poll(self) -> dict[str, Any]:
        try:
            payload = await self._fetch()
        except Exception as exc:
            self._last_error = str(exc)
            logger.warning(f"weather fetch failed: {exc}")
            if self._last_payload is not None:
                return {
                    "available": True,
                    "stale": True,
                    "error": self._last_error,
                    "fetched_at": self._last_fetch_ts,
                    **self._last_payload,
                }
            return {"available": False, "error": self._last_error}

        self._last_payload = payload
        self._last_fetch_ts = time.time()
        self._last_error = None
        return {
            "available": True,
            "stale": False,
            "fetched_at": self._last_fetch_ts,
            **payload,
        }

    async def _fetch(self) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.get(OPEN_METEO_URL, params=self._params)
            r.raise_for_status()
            return self._normalize(r.json())

    def _normalize(self, raw: dict[str, Any]) -> dict[str, Any]:
        """Trim Open-Meteo's response to the fields the frontend uses."""
        cur = raw.get("current") or {}
        hourly = raw.get("hourly") or {}
        daily = raw.get("daily") or {}

        return {
            "location": {
                "lat": self.lat,
                "lon": self.lon,
                "name": self.location_name,
            },
            "units": {
                "temperature": raw.get("current_units", {}).get("temperature_2m", "°C"),
                "wind": raw.get("current_units", {}).get("wind_speed_10m", "km/h"),
                "precipitation": raw.get("hourly_units", {}).get("precipitation_probability", "%"),
            },
            "current": {
                "temperature": cur.get("temperature_2m"),
                "apparent_temperature": cur.get("apparent_temperature"),
                "humidity": cur.get("relative_humidity_2m"),
                "weather_code": cur.get("weather_code"),
                "wind_speed": cur.get("wind_speed_10m"),
                "wind_direction": cur.get("wind_direction_10m"),
                "is_day": bool(cur.get("is_day")),
                "time": cur.get("time"),
            },
            # How many hours the tile shows: what was asked for, not fetched.
            "hours_ahead": self.forecast_hours,
            "hourly": {
                "time": hourly.get("time", []),
                "temperature": hourly.get("temperature_2m", []),
                "weather_code": hourly.get("weather_code", []),
                "precipitation_probability": hourly.get("precipitation_probability", []),
            },
            "daily": {
                "time": daily.get("time", []),
                "temperature_min": daily.get("temperature_2m_min", []),
                "temperature_max": daily.get("temperature_2m_max", []),
                "weather_code": daily.get("weather_code", []),
                "precipitation_probability_max": daily.get("precipitation_probability_max", []),
                "sunrise": daily.get("sunrise", []),
                "sunset": daily.get("sunset", []),
            },
        }
