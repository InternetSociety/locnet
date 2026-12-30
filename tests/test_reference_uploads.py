from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.config import settings
from app.repositories import UserRepository
from app.services import UserService

BASE = "/admin/reference-data"
UPLOAD = BASE + "/labour/upload"
HEADERS = {"Origin": "http://test"}
CSV = Path("tests/reference_files/labour.csv").read_bytes()


async def login(client, session, admin=True):
    user = await UserService(UserRepository(session)).create_user(
        "person@example.com", "test password", is_admin=admin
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


async def test_upload_access(client, database_session):
    async def forbidden():
        pytest.fail("body read before authentication or CSRF check")
        yield b""

    assert (await client.post(UPLOAD, content=forbidden())).status_code == 303
    user = await login(client, database_session, False)
    assert (await client.post(UPLOAD, content=forbidden(), headers=HEADERS)).status_code == 403
    user.is_admin = True
    for headers in ({}, {"Origin": "https://other.example"}):
        assert (await client.post(UPLOAD, content=forbidden(), headers=headers)).status_code == 403
    user.is_active = False
    assert (await client.post(UPLOAD, content=forbidden())).status_code == 303


@pytest.mark.parametrize("streamed", [True, False])
async def test_upload_bytes(client, database_session, tmp_path, monkeypatch, streamed):
    monkeypatch.setattr(settings, "database_url", f"sqlite+aiosqlite:///{tmp_path}/test.db")
    await login(client, database_session)
    prefix = (
        b'--abc\r\nContent-Disposition: form-data; name="label"\r\n\r\n New \r\n'
        b'--abc\r\nContent-Disposition: form-data; name="file"; filename="../file.csv"\r\n\r\n'
    )
    suffix = b"\r\n--abc--\r\n"
    headers = {**HEADERS, "Content-Type": "multipart/form-data; boundary=abc"}
    for size, status in [(1000001, 303), (100000000, 303), (100000001, 413)]:

        async def chunks(size=size):
            yield prefix[:3]
            yield prefix[3:] + CSV
            left = size - len(prefix + CSV + suffix)
            while left:
                n = min(left, 500000)
                yield b"\n" * n
                left -= n
            yield suffix

        if not streamed:
            headers["Content-Length"] = str(size)
        response = await client.post(UPLOAD, headers=headers, content=chunks())
        assert response.status_code == status
        if status == 303:
            files = list(tmp_path.rglob("*.upload"))
            assert len(files) == 1 and files[0].stat().st_size == size - len(prefix + suffix)
            assert not (tmp_path / "file.csv").exists()
    assert (await client.post(BASE + "/bad/upload", content=b"x" * 1000001)).status_code == 413


async def test_stale_upload(client, database_session, tmp_path, monkeypatch):
    from app.schemas.reference_data import Dataset, ImportProblem
    from app.services.reference_uploads import UploadStore

    monkeypatch.setattr(settings, "database_url", f"sqlite+aiosqlite:///{tmp_path}/test.db")
    await login(client, database_session)
    store = UploadStore(tmp_path)

    async def receive():
        response = await client.post(
            UPLOAD, headers=HEADERS, data={"label": " New "}, files={"file": ("data.csv", CSV)}
        )
        assert response.status_code == 303
        return response.headers["location"].split("?")[0].split("/")[-1]

    first = await receive()
    second = await receive()
    with pytest.raises(ImportProblem, match="expired"):
        await store.discard(Dataset.labour, first)
    assert (await store.load(Dataset.labour, second)).label == "New"
    assert [p.read_bytes() for p in tmp_path.rglob("*.upload")] == [CSV]
    await store.expire(datetime.now(UTC) + timedelta(hours=24))
    assert not list(tmp_path.rglob("*.upload"))
    with pytest.raises(ImportProblem, match="expired"):
        await store.load(Dataset.labour, second)


async def test_disconnected_upload(tmp_path):
    from app.schemas.reference_data import Dataset
    from app.services.reference_uploads import UploadStore

    async def chunks():
        yield b'--x\r\nContent-Disposition: form-data; name="file"; filename="f"\r\n\r\ndata'
        raise ConnectionError

    with pytest.raises(ConnectionError):
        await UploadStore(tmp_path).receive(Dataset.labour, chunks(), b"x")
    assert not list(tmp_path.rglob("*.upload"))


async def test_streamed_limit_even_on_bad_form(client, database_session):
    await login(client, database_session)

    async def chunks():
        part = b"x" * 1000000
        for _ in range(101):
            yield part

    response = await client.post(UPLOAD, headers=HEADERS, content=chunks())
    assert response.status_code == 413
