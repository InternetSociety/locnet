import asyncio
import hmac
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from time import monotonic
from urllib.parse import urlsplit

from fastapi import HTTPException, Request, Response, status

from app.config import settings

AUTHENTICATION_MINIMUM_RESPONSE_SECONDS = 1.0


@asynccontextmanager
async def minimum_authentication_response_time() -> AsyncIterator[None]:
    """Prevent authentication outcomes from returning observably early."""
    started_at = monotonic()
    try:
        yield
    finally:
        remaining = AUTHENTICATION_MINIMUM_RESPONSE_SECONDS - (monotonic() - started_at)
        if remaining > 0:
            await asyncio.sleep(remaining)


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def verify_csrf_token(request: Request, submitted_token: str | None) -> None:
    cookie_token = request.cookies.get(settings.csrf_cookie_name)
    if (
        not cookie_token
        or not submitted_token
        or not hmac.compare_digest(cookie_token, submitted_token)
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid CSRF token")


def require_api_csrf(request: Request) -> None:
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    verify_csrf_token(request, request.headers.get("x-csrf-token"))


def public_origin(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-proto")
    scheme = forwarded.split(",")[0].strip() if forwarded else request.url.scheme
    return f"{scheme}://{request.headers.get('host', '')}"


def _http_origin(url: str) -> tuple[str, str, int] | None:
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or "@" in parsed.netloc:
            return None
        port = parsed.port
    except ValueError:
        return None
    if port is None:
        port = 443 if parsed.scheme == "https" else 80
    return parsed.scheme, parsed.hostname, port


def require_map_origin(request: Request) -> None:
    site = request.headers.get("sec-fetch-site")
    if site is not None:
        if site == "same-origin":
            return
    else:
        source = _http_origin(request.headers.get("referer", ""))
        if source and source == _http_origin(
            settings.map_public_base_url or public_origin(request)
        ):
            return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid map origin")


def require_same_origin(request: Request) -> None:
    """Use Referer only when the browser did not send Origin."""
    origin = request.headers.get("origin")
    source = origin if origin is not None else request.headers.get("referer")
    if not source:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid origin")

    try:
        parsed = urlsplit(source)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid origin") from exc
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
        or (origin is not None and origin != f"{parsed.scheme}://{parsed.netloc}")
        or f"{parsed.scheme}://{parsed.netloc}" != public_origin(request)
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid origin")


def set_csrf_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        settings.csrf_cookie_name,
        token,
        max_age=settings.session_max_age_seconds,
        httponly=False,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/",
    )


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=settings.session_max_age_seconds,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/",
    )


def clear_authentication_cookies(response: Response) -> None:
    response.delete_cookie(
        settings.session_cookie_name,
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
        path="/",
    )
    response.delete_cookie(
        settings.csrf_cookie_name,
        secure=settings.session_cookie_secure,
        httponly=False,
        samesite="lax",
        path="/",
    )
