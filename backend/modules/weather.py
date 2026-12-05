"""Weather module — Open-Meteo (no API key) with 10-minute cache.

Resilient by design: any fetch error keeps serving the previous response
with ``stale: true``, so a transient outage doesn't blank the widget.
"""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any, ClassVar

import httpx
from loguru import logger

from .base import Module, SettingField, register_module

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
#: Open-Meteo's place search: names and postal codes, no key either.
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
#: Postal codes, by country: https://api.zippopotam.us/de/10115. No key.
#: Open-Meteo knows only the few postal codes GeoNames attaches to a town:
#: 10115 (Berlin) or 55116 (Mainz) gave a town in the US there.
POSTCODE_URL = "https://api.zippopotam.us"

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
#: Country names a postal code may come with, for the postal code search.
_COUNTRY_NAMES = {
    "deutschland": "de", "germany": "de", "österreich": "at", "austria": "at",
    "schweiz": "ch", "switzerland": "ch", "united states": "us",
}
#: Where a bare postal code is looked for first, by the window's language.
_LANGUAGE_COUNTRIES = {"de": ("de", "at", "ch"), "en": ("us", "gb", "ca", "au")}

_POSTCODE = re.compile(r"\d{5}(?:-\d{4})?|[A-Za-z]\d[A-Za-z] ?\d[A-Za-z]\d|\d{4,6}", re.ASCII)


def _place_label(place: dict[str, Any]) -> str:
    """How a place reads on the tile: "Bloomington, IL", "Mainz, Rhineland-Palatinate"."""
    name = place.get("name") or ""
    region = place.get("admin1") or ""
    if place.get("country_code") == "US":
        region = _STATE_ABBREVIATION.get(region.lower(), region)
    if region == name:                                   # Berlin, Hamburg, Wien
        region = ""
    return ", ".join(part for part in (name, region) if part)


def _matches(token: str, place: dict[str, Any]) -> bool:
    """Whether one qualifier ("IL", "Illinois", "McLean", "US") fits a place."""
    token = token.strip().lower().rstrip(".")
    if not token:
        return True
    token = _COUNTRY_ALIASES.get(token, _COUNTRY_NAMES.get(token, token))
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


def _country(token: str) -> str | None:
    """The country code a qualifier names ("DE", "Deutschland", "USA"), if any."""
    token = token.strip().lower().rstrip(".")
    token = _COUNTRY_ALIASES.get(token, _COUNTRY_NAMES.get(token, token))
    return token if re.fullmatch(r"[a-z]{2}", token) else None


async def _postcode_places(
    client: httpx.AsyncClient, code: str, countries: list[str], qualifiers: list[str]
) -> list[dict[str, Any]]:
    """Places for a postal code from Zippopotam, the first country that knows it.

    A country counts only when its places fit the other parts of the query:
    "10115, DE" in English asks the US first (DE could be Delaware), where
    10115 is New York, which does not fit. Any failure counts as not found,
    so the search falls back to Open-Meteo.
    """
    async def lookup(country: str) -> dict[str, Any] | None:
        try:
            r = await client.get(f"{POSTCODE_URL}/{country}/{code}", timeout=6.0)
            return r.json() if r.status_code == 200 else None
        except (httpx.HTTPError, ValueError):
            return None

    # All countries at once, so a slow answer costs one wait and not three;
    # the order of `countries` still decides which one wins.
    answers = await asyncio.gather(*(lookup(c) for c in countries))
    for country, data in zip(countries, answers, strict=True):
        if not isinstance(data, dict):
            continue
        cc = str(data.get("country abbreviation") or country).upper()
        candidates = []
        for p in (data.get("places") or [])[:4]:
            place = {
                "name": p.get("place name") or "",
                "admin1": p.get("state") or "",
                "country": data.get("country") or "",
                "country_code": cc,
                "feature_code": "PPL",
            }
            if all(_matches(q, place) for q in qualifiers):
                candidates.append((place, _coordinates(p)))
        located = await asyncio.gather(
            *(_as_found(xy) if xy else _locate(client, place) for place, xy in candidates)
        )
        places = [{**place, **where} for (place, _), where in zip(candidates, located, strict=True) if where]
        if places:
            return places
    return []


async def _as_found(where: dict[str, Any]) -> dict[str, Any]:
    return where


def _coordinates(p: dict[str, Any]) -> dict[str, float] | None:
    try:
        lat, lon = float(p["latitude"]), float(p["longitude"])
    except (KeyError, TypeError, ValueError):
        return None
    # About half the German cities carry a district key as their latitude
    # and the latitude as their longitude (55116 Mainz: 07315, 50.001).
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return {"latitude": lat, "longitude": lon}


#: The language a country's states are written in, for `_locate`.
_LOCAL_LANGUAGE = {
    "DE": "de", "AT": "de", "CH": "de", "LI": "de", "FR": "fr", "IT": "it",
    "ES": "es", "NL": "nl", "PL": "pl", "PT": "pt",
}


def _same_region(a: str, b: str) -> bool:
    """"Hamburg" and "Freie und Hansestadt Hamburg", "Kanton Zürich" and "Zürich"."""
    a, b = (x.casefold().removeprefix("kanton ").strip() for x in (a, b))
    return not a or not b or a in b or b in a


async def _locate(client: httpx.AsyncClient, place: dict[str, Any]) -> dict[str, Any] | None:
    """Coordinates and time zone from Open-Meteo, for a town Zippopotam named.

    Tried by its whole name, then by its first word ("Hamburg Sankt Georg"
    is a district Open-Meteo knows as Hamburg); the state has to fit.
    """
    names = dict.fromkeys([place["name"], place["name"].split(" ")[0]])
    # Zippopotam writes states the local way; Open-Meteo answers in the
    # language asked for ("Rhineland-Palatinate" unless asked in German).
    language = _LOCAL_LANGUAGE.get(place["country_code"], "en")
    for name in names:
        try:
            r = await client.get(
                GEOCODING_URL,
                params={
                    "name": name,
                    "count": 10,
                    "countryCode": place["country_code"],
                    "language": language,
                    "format": "json",
                },
            )
            r.raise_for_status()
            found = r.json().get("results") or []
        except (httpx.HTTPError, ValueError):
            return None
        for p in found:
            if not _same_region(place["admin1"], p.get("admin1") or ""):
                continue
            if p.get("latitude") is not None and p.get("longitude") is not None:
                return {
                    "latitude": p["latitude"],
                    "longitude": p["longitude"],
                    "timezone": p.get("timezone") or "",
                    "admin2": p.get("admin2") or "",
                }
    return None


async def search_places(query: str, language: str = "en", limit: int = 8) -> list[dict[str, Any]]:
    """Places for a postal code or a name, the most likely first.

    Open-Meteo searches one name at a time, so "Bloomington, IL, 61701" is
    taken apart here: a postal code among the parts is the most precise thing
    to search for, otherwise the first part is. Every other part has to fit
    the place (a state, its abbreviation, a county, a country), which is what
    tells the Bloomingtons apart. When nothing fits, the unfiltered results
    come back rather than none, and towns come before parks and airports.

    A postal code of digits goes to Zippopotam first: in the country a part
    names ("10115, DE"), else in the countries of the window's language.
    Only when none of them knows it does Open-Meteo search for it.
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
        found: list[dict[str, Any]] = []
        if postcodes and search.isdigit():
            named = [c for c in map(_country, qualifiers) if c]
            # "DE" may be Delaware and "CA" California: in English a state
            # abbreviation asks the US first. The language's countries follow.
            if language == "en" and any(q.strip().upper() in US_STATES for q in qualifiers):
                named.insert(0, "us")
            countries = list(dict.fromkeys([*named, *_LANGUAGE_COUNTRIES.get(language, ("us",))]))
            found = await _postcode_places(client, search, countries, qualifiers)
            if found:
                qualifiers = []                          # already fitted above
        if not found:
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
