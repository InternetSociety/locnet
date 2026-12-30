import logging
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import httpx
import pytest
import requests
from fastapi import HTTPException

from app.routers import lookups
from app.routers.builder import modeler_logic
from app.services import power
from app.services.geospatial import (
    GEOSPATIAL_API_ERROR_DETAIL,
    GeospatialClient,
    GeospatialServiceError,
)


@pytest.fixture(autouse=True)
def capture_info(caplog):
    caplog.set_level(logging.INFO)


def assert_private(caplog, *markers):
    assert not any(marker in caplog.text for marker in ("private-detail", *markers))


def assert_failure(caplog, service, error):
    assert any(service in message and error in message for message in caplog.messages)


@pytest.fixture
def tile_key(monkeypatch):
    key = uuid4().hex
    monkeypatch.setattr(lookups, "MAPTILER_API_KEY", key)
    monkeypatch.setattr(lookups, "MAP_TILE_BASE_URL", "https://tiles.invalid")
    return key


async def test_tile_key_reaches_provider_but_not_logs(client, tile_key, caplog):
    def provider(request):
        assert request.url.params.get("key") == tile_key
        return httpx.Response(200, content=b"tile")

    upstream = httpx.AsyncClient(transport=httpx.MockTransport(provider))
    with patch("app.routers.lookups.httpx.AsyncClient", return_value=upstream):
        response = await client.get(
            "/web/api/tiles/tiles/v4/tiles.json", headers={"Sec-Fetch-Site": "same-origin"}
        )
    assert response.status_code == 200
    assert response.content == b"tile"
    assert_private(caplog, tile_key, "tiles.invalid")


async def test_tile_error_logs_status_and_preserves_response(client, tile_key, caplog):
    def provider(request):
        received_key = request.url.params.get("key") == tile_key
        assert received_key
        return httpx.Response(403, json={"detail": "private-detail"})

    upstream = httpx.AsyncClient(transport=httpx.MockTransport(provider))
    with patch("app.routers.lookups.httpx.AsyncClient", return_value=upstream):
        response = await client.get(
            "/web/api/tiles/tiles/v4/tiles.json", headers={"Sec-Fetch-Site": "same-origin"}
        )
    assert response.status_code == 403
    assert response.json() == {"detail": "private-detail"}
    assert_private(caplog, tile_key, "tiles.invalid")
    assert_failure(caplog, "MapTiler", "403")


async def test_tile_timeout_logs_only_safe_diagnostics(client, tile_key, caplog):
    def timeout(request):
        raise httpx.ReadTimeout(f"private-detail {request.url}", request=request)

    upstream = httpx.AsyncClient(transport=httpx.MockTransport(timeout))
    with patch("app.routers.lookups.httpx.AsyncClient", return_value=upstream):
        response = await client.get(
            "/web/api/tiles/tiles/v4/tiles.json", headers={"Sec-Fetch-Site": "same-origin"}
        )
    assert response.status_code == 502
    assert response.json() == {"detail": "Error fetching map tiles."}
    assert_private(caplog, tile_key, "tiles.invalid")
    assert_failure(caplog, "MapTiler", "ReadTimeout")


async def test_invalid_tile_url_keeps_server_error_private(application, tile_key, caplog):
    def invalid_url(request):
        raise httpx.InvalidURL(f"private-detail {request.url}")

    upstream = httpx.AsyncClient(transport=httpx.MockTransport(invalid_url))
    transport = httpx.ASGITransport(app=application, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        with patch("app.routers.lookups.httpx.AsyncClient", return_value=upstream):
            response = await client.get(
                "/web/api/tiles/tiles/v4/tiles.json", headers={"Sec-Fetch-Site": "same-origin"}
            )
    assert response.status_code == 500
    assert response.text == "Internal Server Error"
    assert_private(caplog, tile_key, "tiles.invalid")
    assert_failure(caplog, "MapTiler", "InvalidURL")


def geospatial_client(handler):
    return GeospatialClient(
        httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        glo30_url="https://terrain.invalid",
        esawc_url="https://cover.invalid",
        wpop_url="https://population.invalid",
        glo30_token=uuid4().hex,
        esawc_token=uuid4().hex,
        wpop_token=uuid4().hex,
    )


async def viewshed(client):
    return await client.viewshed(
        longitude=174.76,
        latitude=-36.85,
        radius_m=2500,
        observer_height_agl_m=30,
        target_height_agl_m=2,
    )


async def test_geospatial_success_omits_all_upstream_addresses(caplog):
    feature = {"type": "Feature", "geometry": {}, "properties": {"visible_area_sq_km": 7.5}}
    replies = {
        "terrain.invalid": feature,
        "cover.invalid": {"10": 0.25},
        "population.invalid": {"pop": 456},
    }

    def provider(request):
        return httpx.Response(200, json=replies[request.url.host])

    async with geospatial_client(provider) as client:
        assert await viewshed(client) == feature
        assert await client.land_cover_fractions(feature) == {"10": 0.25}
        assert await client.population("NZL", feature) == 456
    assert_private(caplog, *replies)


@pytest.mark.parametrize("service", ["GLO-30", "ESA WorldCover", "WorldPop"])
async def test_geospatial_timeouts_identify_the_failing_service(caplog, service):
    def timeout(request):
        raise httpx.ReadTimeout(f"private-detail {request.url}", request=request)

    async with geospatial_client(timeout) as client:
        with pytest.raises(GeospatialServiceError):
            if service == "GLO-30":
                await viewshed(client)
            elif service == "ESA WorldCover":
                await client.land_cover_fractions({})
            else:
                await client.population("NZL", {})
    assert_private(caplog, ".invalid")
    assert_failure(caplog, service, "ReadTimeout")


@pytest.mark.parametrize("service", ["GLO-30", "ESA WorldCover", "WorldPop"])
async def test_coverage_error_logs_service_status_and_safe_detail(caplog, service):
    detail = "No population data for this country"

    def provider(request):
        return httpx.Response(422, json={"detail": detail, "debug": "private-detail"})

    async with geospatial_client(provider) as client:
        with pytest.raises(GeospatialServiceError):
            if service == "GLO-30":
                await viewshed(client)
            elif service == "ESA WorldCover":
                await client.land_cover_fractions({})
            else:
                await client.population("NZL", {})
    assert any(
        service in message and "422" in message and detail in message for message in caplog.messages
    )
    assert_private(caplog, ".invalid")


@pytest.mark.parametrize(
    "body", [b"private-detail", b'{"message":"private-detail"}'], ids=["non-json", "no-detail"]
)
async def test_coverage_error_without_detail_still_logs_status(caplog, body):
    def provider(request):
        return httpx.Response(400, content=body)

    async with geospatial_client(provider) as client:
        with pytest.raises(GeospatialServiceError):
            await viewshed(client)
    assert_failure(caplog, "GLO-30", "400")
    assert_private(caplog, ".invalid")


@pytest.mark.parametrize(
    ("failure", "status", "detail"),
    [
        ("HTTPStatusError", 502, GEOSPATIAL_API_ERROR_DETAIL),
        ("credential", 502, GEOSPATIAL_API_ERROR_DETAIL),
        ("ascii-host", 502, GEOSPATIAL_API_ERROR_DETAIL),
        ("decoder-recursion", 502, GEOSPATIAL_API_ERROR_DETAIL),
        ("InvalidURL", 500, "Internal server error"),
    ],
)
async def test_provider_error_detail_cannot_reach_builder_logs(caplog, failure, status, detail):
    def error(request):
        if failure == "InvalidURL":
            raise httpx.InvalidURL(f"private-detail {request.url}")
        if failure == "decoder-recursion":
            response = httpx.Response(422)
            response.json = Mock(side_effect=RecursionError("private-detail"))
            return response
        value = request.url
        if failure == "credential":
            value = request.headers["Authorization"].removeprefix("Bearer ")
        elif failure == "ascii-host":
            value = request.url.raw_host.decode("ascii")
        return httpx.Response(422, json={"detail": f"private-detail {value} private-suffix"})

    provider = geospatial_client(error)
    if failure == "ascii-host":
        provider.wpop_url = "https://täst.invalid"

    async def model(*args):
        async with provider as client:
            await client.population("NZL", {})

    input_data = Mock()
    input_data.model_dump_json.return_value = "{}"
    with patch("app.routers.builder.modeler", model), pytest.raises(HTTPException) as raised:
        await modeler_logic(input_data, Mock())
    assert raised.value.status_code == status
    assert raised.value.detail == detail
    assert_private(caplog, ".invalid", provider.wpop_token, "private-suffix")
    if failure == "InvalidURL":
        assert_failure(caplog, "WorldPop", "InvalidURL")
    else:
        assert_failure(caplog, "WorldPop", "HTTPStatusError")
        assert_failure(caplog, "WorldPop", "422")
    if failure in {"HTTPStatusError", "credential", "ascii-host"}:
        assert any(
            "WorldPop" in message and "422" in message and "withheld" in message
            for message in caplog.messages
        )


@pytest.mark.parametrize("echo", ["original-host", "original-credential", "redirect-host"])
async def test_coverage_redirect_withholds_sensitive_detail(caplog, echo):
    def provider(request):
        if request.url.host == "terrain.invalid":
            return httpx.Response(307, headers={"Location": "https://redirect.invalid/terrain"})
        sensitive = {
            "original-host": "TERRAIN.INVALID",
            "original-credential": client.glo30_token,
            "redirect-host": request.url.host,
        }
        return httpx.Response(422, json={"detail": f"private-detail {sensitive[echo]}"})

    async with geospatial_client(provider) as client:
        client.http_client.follow_redirects = True
        with pytest.raises(GeospatialServiceError):
            await viewshed(client)
    assert_private(caplog, ".invalid", "TERRAIN.INVALID", client.glo30_token)
    assert_failure(caplog, "GLO-30", "withheld")


@pytest.mark.parametrize(
    ("fetch", "status"),
    [
        (power.get_solar_statistics, 422),
        (power.get_mains_solar_statistics, 502),
        (power.get_hybrid_solar_statistics, 502),
    ],
)
async def test_nasa_timeout_preserves_cache_info_and_hides_address(caplog, fetch, status):
    repository = Mock(get_solar_cache_records=AsyncMock(return_value=[]))

    def timeout(url, **kwargs):
        raise requests.Timeout(f"private-detail {url}")

    with patch("app.services.power.requests.get", timeout), pytest.raises(HTTPException) as raised:
        await fetch(repository, -36.85, 174.76)
    assert raised.value.status_code == status
    assert any(
        record.levelno == logging.INFO and "requesting NASA POWER" in record.getMessage()
        for record in caplog.records
    )
    assert_private(caplog, power.NASA_POWER_URL)
    assert_failure(caplog, "NASA POWER", "Timeout")


@pytest.mark.parametrize(
    ("fetch", "status"),
    [
        (power.get_solar_statistics, 422),
        (power.get_mains_solar_statistics, 502),
        (power.get_hybrid_solar_statistics, 502),
    ],
)
async def test_nasa_status_logs_upstream_code_without_response_text(caplog, fetch, status):
    repository = Mock(get_solar_cache_records=AsyncMock(return_value=[]))

    def provider(url, **kwargs):
        response = requests.Response()
        response.status_code = 500
        response.url = url
        response.reason = "private-detail"
        return response

    with patch("app.services.power.requests.get", provider), pytest.raises(HTTPException) as raised:
        await fetch(repository, -36.85, 174.76)
    assert raised.value.status_code == status
    assert_private(caplog, power.NASA_POWER_URL)
    assert_failure(caplog, "NASA POWER", "500")
    assert_failure(caplog, "NASA POWER", "HTTPError")
