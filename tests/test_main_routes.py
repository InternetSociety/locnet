import unittest
from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient, MockTransport, Response

from app.dependencies import get_current_api_principal
from app.main import app
from app.routers import lookups


@pytest.mark.parametrize(
    ("prefix", "scheme", "override", "expected"),
    [
        ("/web", "https", "", "https://public.example:8443/web/api/tiles/style"),
        ("", None, "", "http://public.example:8443/api/tiles/style"),
        ("/web", "https", "https://maps.example/", "https://maps.example/web/api/tiles/style"),
    ],
)
async def test_tile_addresses_ignore_forwarded_host(
    application, client, monkeypatch, prefix, scheme, override, expected
):
    application.dependency_overrides[get_current_api_principal] = lambda: object()
    monkeypatch.setattr(lookups, "MAP_PUBLIC_BASE_URL", override)
    headers = {"Host": "public.example:8443", "X-Forwarded-Host": "other.example"}
    headers["Sec-Fetch-Site"] = "same-origin"
    if scheme:
        headers["X-Forwarded-Proto"] = scheme

    def tile_provider(request):
        return Response(200, json={"url": f"{lookups.MAP_TILE_BASE_URL}/style"})

    upstream = AsyncClient(transport=MockTransport(tile_provider))
    with patch("app.routers.lookups.httpx.AsyncClient", return_value=upstream):
        response = await client.get(
            f"{prefix}/api/tiles/maps/hybrid-v4/style.json", headers=headers
        )
    assert response.status_code == 200
    assert response.json() == {"url": expected}


class MainPageRouteTests(unittest.IsolatedAsyncioTestCase):
    async def test_home_page_renders_with_the_current_template_api(self) -> None:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertIn("Community Network Builder", response.text)
        self.assertIn('id="root"', response.text)
        self.assertIn('id="current_user"', response.text)
        self.assertNotIn('href="/login"', response.text)


if __name__ == "__main__":
    unittest.main()
