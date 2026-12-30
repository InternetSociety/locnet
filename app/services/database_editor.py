"""Forward authorized requests to the internal sqlite-web service."""

import httpx
from starlette.requests import Request
from starlette.responses import Response

from app.config import settings

HOP_BY_HOP = frozenset(
    {
        b"connection",
        b"keep-alive",
        b"proxy-authenticate",
        b"proxy-authorization",
        b"proxy-connection",
        b"te",
        b"trailer",
        b"transfer-encoding",
        b"upgrade",
    }
)


def _end_to_end(headers: list[tuple[bytes, bytes]]) -> list[tuple[bytes, bytes]]:
    excluded = {
        token.strip().lower()
        for key, value in headers
        if key.lower() == b"connection"
        for token in value.split(b",")
    }
    excluded.update(HOP_BY_HOP)
    return [(k.lower(), v) for k, v in headers if k.lower() not in excluded]


def _request_headers(request: Request) -> list[tuple[bytes, bytes]]:
    private = {settings.session_cookie_name.encode(), settings.csrf_cookie_name.encode()}
    headers = []
    for name, value in _end_to_end(request.headers.raw):
        if name in {b"authorization", b"x-forwarded-host", b"x-csrf-token", b"content-length"}:
            continue
        if name == b"cookie":
            value = b"; ".join(
                pair.strip()
                for pair in value.split(b";")
                if pair.partition(b"=")[0].strip() not in private
            )
            if not value:
                continue
        headers.append((name, value))
    return headers


async def forward_editor_request(request: Request, client: httpx.AsyncClient) -> Response:
    # Only the path and query come from the request. Keep the destination fixed.
    path = request.scope["raw_path"]
    if query := request.scope["query_string"]:
        path += b"?" + query
    url = httpx.URL(settings.database_editor_url).copy_with(raw_path=path)
    async with client.stream(
        request.method, url, headers=_request_headers(request), content=await request.body()
    ) as upstream:
        # Keep compressed bytes and repeated headers such as Set-Cookie intact.
        body = b"".join([chunk async for chunk in upstream.aiter_raw()])
        response = Response(body, status_code=upstream.status_code)
        response.raw_headers = _end_to_end(upstream.headers.raw)
        return response
