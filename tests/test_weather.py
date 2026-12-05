"""Tests for the WeatherModule (Open-Meteo client)."""

from __future__ import annotations

import httpx
import pytest

from backend.modules.base import clear_registry, register_module
from backend.modules.weather import OPEN_METEO_URL, WeatherModule


@pytest.fixture(autouse=True)
def _reset_registry():
    clear_registry()
    register_module(WeatherModule)
    yield
    clear_registry()


_FAKE_RESPONSE = {
    "current_units": {"temperature_2m": "°C", "wind_speed_10m": "km/h"},
    "hourly_units": {"precipitation_probability": "%"},
    "current": {
        "time": "2026-05-10T14:00",
        "temperature_2m": 18.4,
        "apparent_temperature": 17.0,
        "relative_humidity_2m": 62,
        "weather_code": 3,
        "wind_speed_10m": 12.5,
        "wind_direction_10m": 220,
        "is_day": 1,
    },
    "hourly": {
        "time": ["2026-05-10T14:00", "2026-05-10T15:00"],
        "temperature_2m": [18.4, 18.9],
        "weather_code": [3, 2],
        "precipitation_probability": [10, 5],
    },
    "daily": {
        "time": ["2026-05-10"],
        "temperature_2m_min": [11.2],
        "temperature_2m_max": [19.5],
        "weather_code": [3],
        "precipitation_probability_max": [40],
        "sunrise": ["2026-05-10T06:11"],
        "sunset": ["2026-05-10T20:42"],
    },
}


def _mock_transport(handler):
    return httpx.MockTransport(handler)


@pytest.mark.asyncio
async def test_poll_returns_normalised_payload(monkeypatch):
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        return httpx.Response(200, json=_FAKE_RESPONSE)

    transport = _mock_transport(handler)

    real_client = httpx.AsyncClient

    def patched_client(*args, **kwargs):
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    monkeypatch.setattr("backend.modules.weather.httpx.AsyncClient", patched_client)

    mod = WeatherModule({
        "lat": 49.9667,
        "lon": 8.05,
        "name": "Ingelheim am Rhein",
        "interval": 600,
    })
    data = await mod.poll()

    assert data["available"] is True
    assert data["stale"] is False
    assert data["location"]["name"] == "Ingelheim am Rhein"
    assert data["location"]["lat"] == pytest.approx(49.9667)
    assert data["current"]["temperature"] == 18.4
    assert data["daily"]["temperature_max"] == [19.5]
    # The day strip's chance of rain is asked for and passed on.
    assert data["daily"]["precipitation_probability_max"] == [40]
    assert "precipitation_probability_max" in captured["url"]
    assert data["units"]["temperature"] == "°C"
    assert OPEN_METEO_URL in captured["url"]


def test_location_name_defaults_to_empty_string():
    mod = WeatherModule({})
    assert mod.location_name == ""


@pytest.mark.asyncio
async def test_poll_returns_stale_when_fetch_fails_after_success(monkeypatch):
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(200, json=_FAKE_RESPONSE)
        return httpx.Response(503, json={"error": "down"})

    transport = _mock_transport(handler)
    real_client = httpx.AsyncClient

    def patched_client(*args, **kwargs):
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    monkeypatch.setattr("backend.modules.weather.httpx.AsyncClient", patched_client)

    mod = WeatherModule({"lat": 1.0, "lon": 2.0})
    first = await mod.poll()
    assert first["stale"] is False
    assert first["current"]["temperature"] == 18.4

    second = await mod.poll()
    assert second["available"] is True
    assert second["stale"] is True
    assert "error" in second
    # Stale payload should still hold the previous numbers
    assert second["current"]["temperature"] == 18.4


@pytest.mark.asyncio
async def test_poll_unavailable_when_no_prior_success(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    transport = _mock_transport(handler)
    real_client = httpx.AsyncClient

    def patched_client(*args, **kwargs):
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    monkeypatch.setattr("backend.modules.weather.httpx.AsyncClient", patched_client)

    mod = WeatherModule({})
    data = await mod.poll()
    assert data["available"] is False
    assert "error" in data


def test_metric_imperial_units_in_request_params():
    mod_metric = WeatherModule({"units": "metric"})
    p = mod_metric._params
    assert p["temperature_unit"] == "celsius"
    assert p["wind_speed_unit"] == "kmh"

    mod_imperial = WeatherModule({"units": "imperial"})
    p = mod_imperial._params
    assert p["temperature_unit"] == "fahrenheit"
    assert p["wind_speed_unit"] == "mph"


# ------------------------------------------------------------ place search

from backend.modules.weather import GEOCODING_URL, POSTCODE_URL, search_places  # noqa: E402

_PLACES = {
    "results": [
        {"name": "Bloomington", "admin1": "Minnesota", "admin2": "Hennepin", "country": "United States",
         "country_code": "US", "latitude": 44.8408, "longitude": -93.2983, "timezone": "America/Chicago",
         "population": 89987, "feature_code": "PPL"},
        {"name": "Bloomington", "admin1": "Indiana", "admin2": "Monroe", "country": "United States",
         "country_code": "US", "latitude": 39.1653, "longitude": -86.5264, "timezone": "America/Indiana/Indianapolis",
         "population": 80405, "feature_code": "PPLA2"},
        {"name": "Bloomington Park", "admin1": "Illinois", "admin2": "McLean", "country": "United States",
         "country_code": "US", "latitude": 40.5, "longitude": -89.0, "timezone": "America/Chicago",
         "feature_code": "PRK"},
        {"name": "Bloomington", "admin1": "Illinois", "admin2": "McLean", "country": "United States",
         "country_code": "US", "latitude": 40.484203, "longitude": -88.993687, "timezone": "America/Chicago",
         "population": 78005, "feature_code": "PPLA2"},
    ]
}


@pytest.fixture
def geocoder(monkeypatch):
    """Answers every place search with `_PLACES` and records what was asked."""
    asked: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url).startswith(POSTCODE_URL):
            return httpx.Response(404, json={})       # Zippopotam knows none of these
        assert str(request.url).startswith(GEOCODING_URL)
        asked.append(dict(request.url.params))
        return httpx.Response(200, json=_PLACES)

    real_client = httpx.AsyncClient

    def patched_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_client(*args, **kwargs)

    monkeypatch.setattr("backend.modules.weather.httpx.AsyncClient", patched_client)
    return asked


_MAINZ = {"results": [
    {"name": "Mainz", "admin1": "Bayern", "country_code": "DE", "latitude": 47.839, "longitude": 11.958},
    {"name": "Mainz", "admin1": "Rheinland-Pfalz", "admin2": "Mainz", "country_code": "DE",
     "latitude": 49.98419, "longitude": 8.2791, "timezone": "Europe/Berlin"},
]}


@pytest.mark.asyncio
async def test_broken_coordinates_are_taken_from_open_meteo_in_the_right_state(postcodes):
    place = (await search_places("55116", language="de"))[0]
    assert (place["label"], place["lat"], place["lon"]) == ("Mainz, Rheinland-Pfalz", 49.9842, 8.2791)
    assert place["timezone"] == "Europe/Berlin"


@pytest.mark.asyncio
async def test_city_and_state_abbreviation_pick_the_right_one(geocoder):
    places = await search_places("Bloomington, IL")
    assert geocoder[-1]["name"] == "Bloomington"
    # The town first, the park after it, and no Bloomington from another state.
    assert [p["label"] for p in places] == ["Bloomington, IL", "Bloomington Park, IL"]
    assert places[0]["lat"] == 40.4842 and places[0]["lon"] == -88.9937
    assert places[0]["timezone"] == "America/Chicago"


@pytest.mark.asyncio
async def test_state_written_out_or_abbreviated(geocoder):
    assert [p["admin1"] for p in await search_places("Bloomington, Indiana")] == ["Indiana"]
    # "IN" is Indiana and nothing that merely starts with "in".
    assert [p["admin1"] for p in await search_places("bloomington, in")] == ["Indiana"]


@pytest.mark.asyncio
async def test_postal_code_is_what_gets_searched(geocoder):
    places = await search_places("Bloomington, IL, 61701")
    assert geocoder[-1]["name"] == "61701"
    assert places[0]["label"] == "Bloomington, IL"
    await search_places("61701-1234")
    assert geocoder[-1]["name"] == "61701"


@pytest.mark.asyncio
async def test_unqualified_name_lists_towns_before_other_places(geocoder):
    places = await search_places("Bloomington")
    # Open-Meteo's order among the towns, the park last.
    assert [p["label"] for p in places] == [
        "Bloomington, MN",
        "Bloomington, IN",
        "Bloomington, IL",
        "Bloomington Park, IL",
    ]


@pytest.mark.asyncio
async def test_a_qualifier_nothing_fits_does_not_empty_the_list(geocoder):
    assert len(await search_places("Bloomington, TX")) == 4


@pytest.mark.asyncio
async def test_too_short_asks_nothing(geocoder):
    assert await search_places("a") == []
    assert await search_places(" , ") == []
    assert geocoder == []


_ZIPPO = {
    "de/10115": {"country": "Germany", "country abbreviation": "DE", "places": [
        {"place name": "Berlin", "state": "Berlin", "latitude": "52.532", "longitude": "13.3922"}]},
    # Zippopotam's own data: latitude and longitude broken for Dresden.
    "de/01067": {"country": "Germany", "country abbreviation": "DE", "places": [
        {"place name": "Dresden", "state": "Sachsen", "latitude": "14612", "longitude": "51.05"}]},
    "de/55116": {"country": "Germany", "country abbreviation": "DE", "places": [
        {"place name": "Mainz", "state": "Rheinland-Pfalz", "latitude": "07315", "longitude": "50.001"}]},
    "us/10115": {"country": "United States", "country abbreviation": "US", "places": [
        {"place name": "New York City", "state": "New York", "latitude": "40.8111", "longitude": "-73.9642"}]},
    "us/19901": {"country": "United States", "country abbreviation": "US", "places": [
        {"place name": "Dover", "state": "Delaware", "latitude": "39.1564", "longitude": "-75.4955"}]},
}


@pytest.fixture
def postcodes(monkeypatch):
    """Zippopotam with `_ZIPPO`, Open-Meteo with `_PLACES`; records the URLs asked."""
    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        if str(request.url).startswith(POSTCODE_URL):
            key = request.url.path.strip("/")
            return httpx.Response(200, json=_ZIPPO[key]) if key in _ZIPPO else httpx.Response(404, json={})
        if request.url.params.get("name") == "Mainz":
            return httpx.Response(200, json=_MAINZ)
        return httpx.Response(200, json=_PLACES)

    real_client = httpx.AsyncClient

    def patched_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_client(*args, **kwargs)

    monkeypatch.setattr("backend.modules.weather.httpx.AsyncClient", patched_client)
    return asked


@pytest.mark.asyncio
async def test_a_german_postal_code_finds_the_german_town(postcodes):
    places = await search_places("10115", language="de")
    assert [(p["label"], p["country_code"], p["lat"]) for p in places] == [("Berlin", "DE", 52.532)]
    assert not any(url.startswith(GEOCODING_URL) for url in postcodes)
    # In English the country has to be named, and "Deutschland" counts too.
    for query in ("10115, DE", "10115, Deutschland", "10115, Germany"):
        assert (await search_places(query, language="en"))[0]["label"] == "Berlin"


@pytest.mark.asyncio
async def test_a_state_abbreviation_asks_the_us_first_in_english(postcodes):
    places = await search_places("Dover, DE, 19901", language="en")
    assert places[0]["label"] == "Dover, DE"
    assert postcodes[0].endswith("/us/19901")


@pytest.mark.asyncio
async def test_broken_or_unknown_postal_codes_fall_back_to_open_meteo(postcodes):
    await search_places("01067", language="de")
    assert postcodes[-1].startswith(GEOCODING_URL)
    await search_places("61701", language="en")
    assert postcodes[-1].startswith(GEOCODING_URL)


def test_places_route(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from backend import main as main_mod

    seen: dict[str, str] = {}

    async def fake_search(query: str, language: str = "en", limit: int = 8):
        seen.update(query=query, language=language)
        return [{"label": "Bloomington, IL", "lat": 40.4842, "lon": -88.9937}]

    monkeypatch.setattr(main_mod, "search_places", fake_search)
    monkeypatch.setattr(main_mod, "LOCAL_CONFIG", tmp_path / "config.local.yaml")
    cfg = tmp_path / "c.yaml"
    cfg.write_text("server: { host: 127.0.0.1, port: 8765 }\nmodules: {}\npages: []\n")
    with TestClient(main_mod.create_app(cfg)) as client:
        r = client.get("/api/weather/places", params={"q": " Bloomington, IL ", "lang": "xx-evil"})
        assert r.status_code == 200
        assert r.json()["results"][0]["label"] == "Bloomington, IL"
    assert seen == {"query": "Bloomington, IL", "language": "en"}


# ------------------------------------------------------------ hours ahead


def test_two_spare_hours_are_fetched_and_the_count_asked_for_is_passed_on():
    # Open-Meteo starts at the current hour, which the tile drops once it is
    # half gone; with exactly the hours asked for the tile showed one short.
    mod = WeatherModule({"forecast_hours": 8})
    assert mod._params["forecast_hours"] == 10
    assert mod._normalize(_FAKE_RESPONSE)["hours_ahead"] == 8
    # 0 still asks Open-Meteo for its own default, as before.
    assert WeatherModule({"forecast_hours": 0})._params["forecast_hours"] == 0


@pytest.mark.asyncio
async def test_only_ascii_digits_are_a_postal_code(postcodes):
    # Arabic-Indic digits pass str.isdigit(); they are a name to Open-Meteo, not a code.
    await search_places("\u0661\u0660\u0661\u0661\u0665", language="de")
    assert not any(url.startswith(POSTCODE_URL) for url in postcodes)
