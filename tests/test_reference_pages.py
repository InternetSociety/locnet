import asyncio
import re
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import text
from test_reference_uploads import BASE, CSV, HEADERS, UPLOAD, login

from app.config import settings
from database_admin.locnet_sqlite_web import ALLOWED_TABLES


@pytest.fixture(autouse=True)
def runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "database_url", f"sqlite+aiosqlite:///{tmp_path}/test.db")


async def test_reference_access(client, database_session):
    for expected in (303, 403):
        for method, path in [
            ("GET", BASE),
            ("GET", BASE + "/labour/id"),
            *(("POST", BASE + "/labour/id/" + part) for part in ("map", "confirm", "cancel")),
        ]:
            response = await client.request(method, path)
            assert response.status_code == expected
            if expected == 303:
                assert response.headers["location"] == "/login"
        if expected == 303:
            await login(client, database_session, False)


@pytest.mark.parametrize(
    ("lang", "title", "sources"),
    [
        ("es", "Datos de referencia", "Fuentes de datos"),
        ("en", "Reference Data", "Data sources"),
        ("fr", "Reference Data", "Data sources"),
    ],
)
async def test_reference_pages(client, database_session, lang, title, sources):
    selected = "es" if lang == "es" else "en"
    assert sources in (await client.get("/data-sources?lang=" + lang)).text
    assert (
        f"/data-sources?lang={selected}"
        in (await client.get("/documentation?lang=" + selected)).text
    )
    await login(client, database_session)
    page = await client.get(BASE + "?lang=" + lang)
    assert title in page.text
    assert page.text.count('type="file"') == 8
    assert str(date.today().year) in page.text
    assert "countries" in page.text
    assert "World Bank, data to 2023" in page.text
    assert f"/upload?lang={selected}" in page.text
    for url in ("/manage-users", "/docs"):
        assert BASE in (await client.get(url)).text
    for path in ("map", "confirm", "cancel"):
        response = await client.post(BASE + "/labour/id/" + path)
        assert response.status_code == 403
    assert "country_alias" in ALLOWED_TABLES
    assert "reference_data_import" not in ALLOWED_TABLES


async def test_public_sources(client, database_session, tmp_path):
    assert "UN SDG database" in (await client.get("/data-sources")).text
    await login(client, database_session)
    file = CSV.replace(b"X01", b"Unknown")
    response = await client.post(
        UPLOAD + "?lang=es",
        headers=HEADERS,
        data={"label": "  <Release>  "},
        files={"file": ("private.csv", file)},
    )
    assert response.status_code == 303
    location = response.headers["location"]
    assert location.endswith("?lang=es")
    url = location.split("?")[0]
    page = await client.get(location)
    assert "Asignar lugares" in page.text
    assert "Unknown" in page.text
    assert "Informe de importación" not in page.text
    response = await client.post(url + "/map?lang=es", data={"place:Unknown": "-"}, headers=HEADERS)
    assert response.status_code == 303
    report = await client.get(response.headers["location"])
    assert "Informe de importación" in report.text
    assert "Reemplazar ilo_labour_share" in report.text
    assert "Release" not in (await client.get("/data-sources?lang=es")).text
    response = await client.post(url + "/confirm?lang=es", headers=HEADERS)
    assert response.status_code == 303
    page = await client.get(response.headers["location"])
    assert "La importación está completa." in page.text
    assert "UN SDG database" in page.text and "private.csv" in page.text
    assert not list(tmp_path.rglob("*.upload"))
    client.cookies.clear()
    page = await client.get("/data-sources")
    assert "&lt;Release&gt;" in page.text
    assert "ILOSTAT" in page.text and "2026" in page.text
    assert "person@example.com" not in page.text and "private.csv" not in page.text
    assert "UN SDG database" not in page.text


async def test_cancel_and_errors(client, database_session, tmp_path):
    await login(client, database_session)
    for label in ("   ", "x" * 101):
        response = await client.post(
            UPLOAD + "?lang=es", headers=HEADERS, data={"label": label}, files={"file": ("a", CSV)}
        )
        assert "Escriba una etiqueta" in response.text
    for file in [b"bad", CSV]:
        response = await client.post(
            UPLOAD, headers=HEADERS, data={"label": "ok"}, files={"file": ("a", file)}
        )
        assert response.status_code == 303
        url = response.headers["location"].split("?")[0]
        page = await client.get(url)
        if file == b"bad":
            assert "lacks a sheet or a column" in page.text
            assert f'action="{url}/cancel?lang=en"' in page.text
        else:
            assert "Import report" in page.text
        assert (await client.post(url + "/cancel", headers=HEADERS)).status_code == 303
        assert "no longer available" in (await client.get(url)).text
        assert not list(tmp_path.rglob("*.upload"))


async def test_household_import_order(client, database_session):
    await login(client, database_session)
    file = Path("tests/reference_files/households.xlsx")
    response = await client.post(
        BASE + "/household/upload",
        headers=HEADERS,
        data={"label": "hh"},
        files={"file": (file.name, await asyncio.to_thread(file.read_bytes))},
    )
    url = response.headers["location"].split("?")[0]
    await client.get(url)
    assert (await client.post(url + "/confirm", headers=HEADERS)).status_code == 303
    from app.repositories import DataRepository
    from app.services.reference_data import get_hh_size

    assert await get_hh_size(DataRepository(database_session), "BEL") == (2.3, False)


async def test_failed_commit_does_not_redirect_to_success(application, client, database_session):
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import text

    from app.database import get_database_session

    await login(client, database_session)
    response = await client.post(
        UPLOAD, headers=HEADERS, data={"label": "commit test"}, files={"file": ("a", CSV)}
    )
    url = response.headers["location"].split("?")[0]
    assert "Import report" in (await client.get(url)).text

    async def failed_commit():
        async with database_session.begin_nested():
            yield database_session
            if await database_session.scalar(
                text("select count(*) from reference_data_import where label='commit test'")
            ):
                raise OSError("commit failed")

    application.dependency_overrides[get_database_session] = failed_commit
    async with AsyncClient(
        transport=ASGITransport(app=application, raise_app_exceptions=False),
        base_url="http://test",
        cookies=client.cookies,
    ) as browser:
        response = await browser.post(url + "/confirm", headers=HEADERS)
    assert response.status_code == 500
    assert "location" not in response.headers
    assert await database_session.scalar(text("select count(*) from reference_data_import")) == 8


@pytest.mark.parametrize(("lang", "label"), [("en", "Data sources"), ("es", "Fuentes de datos")])
async def test_documentation_renders_headings_and_source_link(
    client, database_session, lang, label
):
    url = f"/documentation?lang={lang}"
    response = await client.get(url)
    assert response.status_code == 200
    for level in (2, 3, 4):
        assert re.search(rf"<h{level}\b", response.text)
    assert not re.search(r"&lt;/?h[1-6]\b", response.text)
    link = f'<a href="/data-sources?lang={lang}">'
    assert response.text.count(link) == 1
    assert f"{link}{label}</a>" in response.text

    await database_session.execute(
        text("UPDATE text SET en=:label, es=:label WHERE element='sources_title'"),
        {"label": "<em>Source</em>"},
    )
    page = await client.get(url)
    assert f"{link}&lt;em&gt;Source&lt;/em&gt;</a>" in page.text
