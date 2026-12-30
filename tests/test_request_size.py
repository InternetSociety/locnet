import pytest

from app.config import settings


@pytest.mark.parametrize("streamed", [False, True])
async def test_body_limit_preserves_valid_json(client, streamed):
    page = await client.get("/")
    headers = {
        "Content-Type": "application/json",
        "X-CSRF-Token": page.cookies[settings.csrf_cookie_name],
    }
    limit = b'{"iso_3":"NZL","lang":"en"}'.ljust(1_000_000)

    async def chunks(data):
        yield data[:10]
        yield data[10:]

    for data, expected in [(limit, 200), (limit + b" ", 413)]:
        response = await client.post(
            "/spa-query", headers=headers, content=chunks(data) if streamed else data
        )
        assert ("content-length" in response.request.headers) is not streamed
        assert response.status_code == expected


async def test_limit_applies_even_if_route_does_not_read_body(client):
    async def chunks():
        yield b"x" * 1_000_000
        yield b"x"

    response = await client.request("GET", "/health", content=chunks())
    assert response.status_code == 413
