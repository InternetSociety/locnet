import logging
from unittest.mock import patch

import httpx
import pytest

from app.config import settings

SEARCH = "/web/api/place_search"
HEADERS = {"Sec-Fetch-Site": "same-origin"}
VALID = {"q": "Bali", "iso_3": "IDN", "lang": "es"}
KEY = "synthetic-map-key"
BASE = "https://places.invalid"


@pytest.fixture
def geocoder(client, monkeypatch, caplog):
    monkeypatch.setattr(settings, "maptiler_api_key", KEY)
    monkeypatch.setattr(settings, "map_tile_base_url", BASE)
    monkeypatch.setattr(settings, "map_tile_referer", "https://origin.example")
    caplog.set_level(logging.INFO)
    calls = []

    def respond(request):
        calls.append(request)
        if request.url.path.endswith("/Timeout.json"):
            raise httpx.ReadTimeout(f"private {request.url}", request=request)
        if request.url.path.endswith("/Error.json"):
            return httpx.Response(429, text=f"private {request.url}")
        if request.url.path.endswith("/Echo.json"):
            return httpx.Response(
                200,
                json={"features": [{"place_name": f"private {request.url}", "center": [1, 2]}]},
            )
        features = [
            {"place_name": "Bali", "place_name_es": "Balí", "center": [115.125, -8.25]},
            {"place_name": "Bali, Indonesia", "center": [120.5, -10.2]},
        ]
        if request.url.path.endswith("/Empty.json"):
            features = []
        return httpx.Response(200, json={"type": "FeatureCollection", "features": features})

    upstream = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    with patch("httpx.AsyncClient", return_value=upstream):
        yield calls


async def test_search_request(client, geocoder, caplog):
    params = VALID | {"q": "  Río / Sol?#  "}
    response = await client.get(SEARCH, params=params, headers=HEADERS)
    assert response.status_code == 200
    (request,) = geocoder
    assert request.method == "GET"
    assert request.url.host == "places.invalid"
    assert request.url.raw_path.split(b"?")[0] == b"/geocoding/R%C3%ADo%20%2F%20Sol%3F%23.json"
    assert dict(request.url.params) == {
        "key": KEY,
        "country": "id",
        "language": "es",
        "limit": "5",
        "types": (
            "region,subregion,county,joint_municipality,joint_submunicipality,"
            "municipality,municipal_district,locality,neighbourhood,place,major_landform"
        ),
    }
    assert request.headers["origin"] == request.headers["referer"] == "https://origin.example"
    assert KEY not in response.text + caplog.text
    assert BASE not in response.text + caplog.text


@pytest.mark.parametrize(("lang", "name"), [("es", "Balí"), ("en", "Bali")])
async def test_search_results(client, geocoder, lang, name):
    response = await client.get(SEARCH, params=VALID | {"lang": lang}, headers=HEADERS)
    assert response.status_code == 200
    assert response.json() == {
        "results": [
            {"name": name, "latitude": -8.25, "longitude": 115.125},
            {"name": "Bali, Indonesia", "latitude": -10.2, "longitude": 120.5},
        ]
    }


async def test_search_empty(client, geocoder):
    response = await client.get(SEARCH, params=VALID | {"q": "Empty"}, headers=HEADERS)
    assert response.status_code == 200
    assert response.json() == {"results": []}


@pytest.mark.parametrize(
    ("params", "status"),
    [
        ({}, 422),
        (VALID | {"q": " x  "}, 422),
        (VALID | {"q": " ab "}, 200),
        (VALID | {"q": " " + "a" * 100}, 200),
        (VALID | {"q": "a" * 101}, 422),
        (VALID | {"lang": "fr"}, 422),
        (VALID | {"iso_3": "ID"}, 422),
        (VALID | {"iso_3": "ZZZ"}, 404),
    ],
)
async def test_search_validation(client, geocoder, params, status):
    response = await client.get(SEARCH, params=params, headers=HEADERS)
    assert response.status_code == status
    assert len(geocoder) == int(status == 200)


@pytest.mark.parametrize(
    ("q", "diagnostic"), [("Error", "429"), ("Timeout", "ReadTimeout"), ("Echo", "ValueError")]
)
async def test_search_failure(client, geocoder, caplog, q, diagnostic):
    response = await client.get(SEARCH, params=VALID | {"q": q}, headers=HEADERS)
    assert response.status_code == 502
    assert response.json() == {"detail": "Place search is not available."}
    assert any("MapTiler" in msg and diagnostic in msg for msg in caplog.messages)
    for marker in (KEY, BASE, "private"):
        assert marker not in response.text + caplog.text


async def test_map_routes_hidden_from_openapi(application):
    paths = application.openapi()["paths"]
    assert "/api/place_search" not in paths
    assert "/api/tiles/{path}" not in paths
    assert not any(path.startswith("/web/api/") for path in paths)
