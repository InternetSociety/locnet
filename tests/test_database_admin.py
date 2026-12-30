import gzip
import logging
import tempfile
from pathlib import Path

import httpx
import pytest

from app.config import settings
from app.dependencies import get_database_editor_client
from app.repositories import UserRepository
from app.services.users import UserService
from database_admin.locnet_sqlite_web import _authorize, _require_runtime_database

EDITOR = "/admin/database/"
ASSET = f"{EDITOR}static/css/bootstrap.min.css"


@pytest.fixture
def editor_requests(application):
    requests = []

    def editor(request):
        requests.append(request)
        if request.url.path.endswith("/timeout"):
            raise httpx.ReadTimeout(f"private-detail {request.url}")
        if request.url.path.endswith("/offline"):
            raise httpx.ConnectError("connection refused")
        if request.url.path.endswith("/missing"):
            return httpx.Response(404, stream=httpx.ByteStream(b"missing table"))
        if request.url.path.endswith("/import/"):
            return httpx.Response(
                302,
                headers=[
                    ("Location", f"{EDITOR}Power/content/"),
                    ("Set-Cookie", "editor=a; Path=/admin/database/"),
                    ("Set-Cookie", "display=b; Path=/admin/database/"),
                    ("Content-Type", "application/octet-stream"),
                    ("Content-Encoding", "gzip"),
                    ("Connection", "X-Internal"),
                    ("X-Internal", "private"),
                ],
                stream=httpx.ByteStream(gzip.compress(b"\x00response\xff")),
            )
        return httpx.Response(200, stream=httpx.ByteStream(b"editor"))

    async def mock_client():
        async with httpx.AsyncClient(transport=httpx.MockTransport(editor)) as client:
            yield client

    application.dependency_overrides[get_database_editor_client] = mock_client
    return requests


async def _sign_in(client, database_session, *, is_admin):
    user = await UserService(UserRepository(database_session)).create_user(
        "person@example.com", "test password", is_admin=is_admin
    )
    page = await client.get("/login")
    response = await client.post(
        "/login",
        data={
            "email": user.email,
            "password": "test password",
            "csrf_token": page.cookies[settings.csrf_cookie_name],
        },
    )
    assert response.status_code == 303
    return user


@pytest.fixture
async def admin(client, database_session):
    return await _sign_in(client, database_session, is_admin=True)


@pytest.mark.parametrize("path", [EDITOR, ASSET])
async def test_editor_requires_admin_even_for_assets(
    client, database_session, editor_requests, path
):
    for method in ("GET", "POST"):
        response = await client.request(method, path)
        assert response.status_code == 303
        assert response.headers["location"] == "/login"

    await _sign_in(client, database_session, is_admin=False)
    assert (await client.get(path)).status_code == 403
    assert editor_requests == []


@pytest.mark.parametrize("path", [EDITOR, ASSET])
async def test_disabled_administrator_loses_access(
    client, database_session, admin, editor_requests, path
):
    assert (await client.get(path)).status_code == 200
    admin.is_active = False
    await database_session.flush()
    response = await client.get(path)
    assert response.status_code == 303
    assert response.headers["location"] == "/login"
    assert len(editor_requests) == 1


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
async def test_editor_checks_actual_method_and_origin(client, admin, editor_requests, method):
    headers = {"X-Original-Method": "GET", "X-Forwarded-Host": "other.example"}
    referer = {"Referer": "http://test/admin/database/Power/content/"}
    for invalid in (
        {},
        {"Origin": "http://other.example", **referer},
        {"Origin": "", **referer},
        {"Referer": "https://["},
    ):
        response = await client.request(method, EDITOR, headers=headers | invalid)
        assert response.status_code == 403
    assert editor_requests == []

    for valid in ({"Origin": "http://test"}, referer):
        response = await client.request(method, EDITOR, headers=headers | valid)
        assert response.status_code == 200
    assert [request.method for request in editor_requests] == [method, method]


async def test_editor_forwards_request_and_response(
    client, database_session, editor_requests, monkeypatch
):
    monkeypatch.setattr(settings, "session_cookie_name", "custom_session")
    monkeypatch.setattr(settings, "csrf_cookie_name", "custom_csrf")
    await _sign_in(client, database_session, is_admin=True)
    client.cookies.set("editor_pref", "compact")
    path = f"{EDITOR}Table%20Name/import/?field=a%2Fb&field=a+b"
    response = await client.post(
        path,
        content=b"\x00upload\xff",
        headers={
            "Origin": "http://test",
            "Content-Type": "application/octet-stream",
            "Connection": "X-Internal",
            "X-Internal": "private",
            "Authorization": "Bearer unused",
            "X-Forwarded-Host": "other.example",
        },
    )

    assert response.status_code == 302
    assert response.headers["location"] == f"{EDITOR}Power/content/"
    assert response.headers["content-type"] == "application/octet-stream"
    assert response.headers["content-encoding"] == "gzip"
    assert response.content == b"\x00response\xff"
    assert response.cookies["editor"] == "a"
    assert response.cookies["display"] == "b"
    assert "x-internal" not in response.headers
    (request,) = editor_requests
    assert str(request.url) == f"http://sqlite-web:8080{path}"
    assert request.method == "POST"
    assert request.content == b"\x00upload\xff"
    assert request.headers["content-type"] == "application/octet-stream"
    assert request.headers["cookie"] == "editor_pref=compact"
    for name in ("authorization", "x-forwarded-host", "x-internal"):
        assert name not in request.headers


async def test_editor_success_omits_upstream_address(client, admin, editor_requests, caplog):
    caplog.set_level(logging.INFO)
    response = await client.get(EDITOR)
    assert response.status_code == 200
    (request,) = editor_requests
    assert request.url.host not in caplog.text


async def test_editor_404_is_forwarded_without_logging(client, admin, editor_requests, caplog):
    caplog.set_level(logging.INFO)
    caplog.clear()
    response = await client.get(EDITOR + "missing")
    assert len(editor_requests) == 1
    assert response.status_code == 404
    assert response.content == b"missing table"
    assert not any(caplog.messages)


@pytest.mark.parametrize(
    "failure, error", [("timeout", "ReadTimeout"), ("offline", "ConnectError")]
)
async def test_editor_failure_is_isolated(client, admin, editor_requests, failure, error, caplog):
    caplog.set_level(logging.INFO)
    response = await client.get(EDITOR + failure)
    assert response.status_code == 502
    assert len(editor_requests) == 1
    assert (await client.get("/health")).status_code == 200
    assert any("sqlite-web" in message and error in message for message in caplog.messages)
    assert not any(
        marker in caplog.text for marker in ("private-detail", settings.database_editor_url)
    )


@pytest.mark.parametrize("streamed", [False, True])
async def test_editor_body_limit_before_forwarding(client, admin, editor_requests, streamed):
    limit = b"x" * 1_000_000

    async def chunks(data):
        yield data[:500_000]
        yield data[500_000:]

    for data, expected in [(limit, 200), (limit + b"x", 413)]:
        response = await client.post(
            EDITOR,
            headers={"Origin": "http://test"},
            content=chunks(data) if streamed else data,
        )
        assert ("content-length" in response.request.headers) is not streamed
        assert response.status_code == expected
    assert len(editor_requests) == 1
    assert editor_requests[0].content == limit


async def test_old_authorization_endpoint_is_gone(client):
    response = await client.get(
        "/_internal/database-authorize",
        headers={"X-Database-Auth-Request": "1", "X-Original-URI": EDITOR},
    )
    assert response.status_code == 404


def test_sqlite_web_authorizer_allows_application_data_but_not_credentials_or_ddl():
    import sqlite3

    assert _authorize(sqlite3.SQLITE_READ, "defaults", "value") == sqlite3.SQLITE_OK
    assert _authorize(sqlite3.SQLITE_UPDATE, "defaults", "value") == sqlite3.SQLITE_OK
    assert _authorize(sqlite3.SQLITE_READ, "users", "password_hash") == sqlite3.SQLITE_DENY
    assert _authorize(sqlite3.SQLITE_CREATE_TABLE, "other", None) == sqlite3.SQLITE_DENY
    assert _authorize(sqlite3.SQLITE_CREATE_VTABLE, "other", None) == sqlite3.SQLITE_DENY
    assert _authorize(sqlite3.SQLITE_ALTER_TABLE, "main", "defaults") == sqlite3.SQLITE_DENY


def test_sqlite_web_refuses_to_create_a_missing_runtime_database():
    with tempfile.TemporaryDirectory() as temporary_directory:
        database_path = Path(temporary_directory) / "app.db"

        with pytest.raises(FileNotFoundError, match="Runtime database not found"):
            _require_runtime_database(database_path)

        assert not database_path.exists()
