from unittest.mock import patch

import httpx
import pytest

from app.repositories import UserRepository
from app.routers import lookups
from app.services.users import UserService

TILE = "/tiles/maps/hybrid-v4/style.json"
SEARCH = "/place_search?q=Bali&iso_3=IDN&lang=en"
SAME = {"Sec-Fetch-Site": "same-origin"}


@pytest.fixture
def provider(client):
    calls = []

    def respond(request):
        calls.append(request)
        return httpx.Response(200, json={"type": "FeatureCollection", "features": []})

    client_type = httpx.AsyncClient

    def make_client(**kwargs):
        return client_type(transport=httpx.MockTransport(respond), **kwargs)

    with patch("httpx.AsyncClient", side_effect=make_client):
        yield calls


@pytest.mark.parametrize("route", [TILE, SEARCH])
@pytest.mark.parametrize(
    ("headers", "override", "expected"),
    [
        (SAME, "", 200),
        *[
            ({"Sec-Fetch-Site": site, "Referer": "http://test/"}, "", 403)
            for site in ("cross-site", "same-site", "none", "")
        ],
        ({"Referer": "http://test/page"}, "", 200),
        ({"Referer": "http://test:80/"}, "", 200),
        ({"Referer": "https://test/"}, "", 403),
        ({"Referer": "http://other/"}, "", 403),
        ({"Referer": "http://test:8080/"}, "", 403),
        ({"Referer": "http://test:invalid/"}, "", 403),
        ({"Referer": "http://user@test/"}, "", 403),
        ({"Origin": "http://test"}, "", 403),
        ({"Referer": "https://test/", "X-Forwarded-Proto": "https"}, "", 200),
        ({"Referer": "http://other/", "X-Forwarded-Host": "other"}, "", 403),
        ({"Referer": "https://public/"}, "https://public/", 200),
        ({"Referer": "http://test/"}, "https://public/", 403),
    ],
)
async def test_map_origin(client, provider, monkeypatch, route, headers, override, expected):
    monkeypatch.setattr("app.config.settings.map_public_base_url", override)
    response = await client.get("/web/api" + route, headers=headers)
    assert response.status_code == expected
    assert len(provider) == int(expected == 200)


@pytest.mark.parametrize("route", [TILE, SEARCH])
async def test_map_access(client, database_session, provider, route):
    service = UserService(UserRepository(database_session))
    user = await service.create_user("map@example.com", "test password")
    issued = await service.enable_api_access(user.id)
    assert (await client.get("/api" + route, headers=SAME)).status_code == 401
    for prefix, headers in [
        ("/web/api", {}),
        ("/api", {"Authorization": f"Bearer {issued.token}"}),
    ]:
        endpoint = prefix + route
        before = len(provider)
        assert (await client.get(endpoint, headers=headers)).status_code == 403
        assert len(provider) == before
        assert (await client.get(endpoint, headers=headers | SAME)).status_code == 200
        assert len(provider) == before + 1


@pytest.mark.parametrize(
    ("path", "status"),
    [
        ("maps/hybrid-v4/style.json", 200),
        ("tiles/v4/tiles.json", 200),
        ("fonts/Open%20Sans/0-255.pbf", 200),
        ("sprites/general/sprite.png", 200),
        ("resources/logo.svg", 200),
        ("geocoding/place.json", 404),
        ("maps/other/style.json", 404),
        ("resources/other.svg", 404),
        ("tiles/a//b", 404),
        ("tiles/", 404),
        ("tiles/%2e/b", 404),
        ("tiles/%2E%2E/b", 404),
    ],
)
async def test_tile_paths(client, provider, path, status):
    response = await client.get("/web/api/tiles/" + path, headers=SAME)
    assert response.status_code == status
    assert len(provider) == int(status == 200)
    if provider:
        assert provider[0].url.raw_path.split(b"?")[0] == b"/" + path.encode()


@pytest.mark.parametrize("status", [200, 403])
async def test_tile_response_keeps_key_private(client, monkeypatch, status):
    monkeypatch.setattr(lookups, "MAPTILER_API_KEY", "private-key")

    def respond(request):
        if status == 403:
            return httpx.Response(403, text="invalid key private-key")
        return httpx.Response(
            200, json={"url": f"{lookups.MAP_TILE_BASE_URL}/tiles/v4/tiles.json?key=private-key"}
        )

    upstream = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    with patch("httpx.AsyncClient", return_value=upstream):
        response = await client.get("/web/api" + TILE, headers=SAME)
    assert response.status_code == status
    assert "private-key" not in response.text
    if status == 200:
        assert response.json() == {"url": "http://test/web/api/tiles/tiles/v4/tiles.json"}
