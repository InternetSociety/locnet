import unittest
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException, Request
from httpx import AsyncClient

from app.config import settings
from app.security import minimum_authentication_response_time, require_same_origin


def test_same_origin_uses_host_and_forwarded_scheme_only():
    headers = [
        (b"host", b"public.example:8443"),
        (b"x-forwarded-proto", b"https"),
        (b"x-forwarded-host", b"other.example"),
    ]

    def request(origin):
        return Request(
            {
                "type": "http",
                "scheme": "http",
                "path": "/",
                "headers": [*headers, (b"origin", origin)],
            }
        )

    require_same_origin(request(b"https://public.example:8443"))
    with pytest.raises(HTTPException) as denied:
        require_same_origin(request(b"https://other.example"))
    assert denied.value.status_code == 403


class AuthenticationResponseTimingTests(unittest.IsolatedAsyncioTestCase):
    async def test_waits_until_the_minimum_response_time(self):
        with (
            patch(
                "app.security.AUTHENTICATION_MINIMUM_RESPONSE_SECONDS",
                1.0,
            ),
            patch("app.security.monotonic", side_effect=(10.0, 10.25)),
            patch("app.security.asyncio.sleep", new_callable=AsyncMock) as sleep,
        ):
            async with minimum_authentication_response_time():
                pass

        sleep.assert_awaited_once_with(0.75)


async def test_authentication_forms_apply_the_minimum_response_time(
    client: AsyncClient,
    monkeypatch,
):
    monkeypatch.setattr(
        "app.security.AUTHENTICATION_MINIMUM_RESPONSE_SECONDS",
        1.0,
    )
    submissions = (
        (
            "/login",
            {
                "email": "unknown@example.com",
                "password": "not the password",
            },
        ),
        ("/forgot-password", {"email": "unknown@example.com"}),
        (
            "/reset-password",
            {
                "code": "not a valid code",
                "password": "a valid new password",
            },
        ),
    )

    for path, data in submissions:
        page = await client.get(path)
        data["csrf_token"] = page.cookies[settings.csrf_cookie_name]
        with (
            patch("app.security.monotonic", side_effect=(10.0, 10.25)),
            patch("app.security.asyncio.sleep", new_callable=AsyncMock) as sleep,
        ):
            await client.post(path, data=data)

        sleep.assert_awaited_once_with(0.75)


if __name__ == "__main__":
    unittest.main()
