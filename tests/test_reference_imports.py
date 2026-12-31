from pathlib import Path

import pytest
from sqlalchemy import text

from app.repositories.reference_data import ReferenceRepository
from app.schemas.reference_data import (
    Dataset,
    ImportProblem,
    ImportReport,
    MappingRequest,
    Observation,
    ParsedFile,
)
from app.services.reference_imports import ReferenceImportService
from app.services.reference_parsers import parse

FILES = Path("tests/reference_files")


@pytest.fixture
def service(database_session, tmp_path):
    from app.services.reference_uploads import UploadStore

    return ReferenceImportService(ReferenceRepository(database_session), UploadStore(tmp_path))


async def test_alias_precedence(service, database_session):
    power = parse(FILES / "doing_business.xlsx", Dataset.doing_business, None)
    report = await service.preview(power, {})
    assert (report.rows_read, report.matched, report.excluded) == (12, 4, 2)
    assert len(report.rows) == 12
    for table, summary in report.tables.items():
        assert (summary.years, summary.with_value, summary.without_value) == ([2018, 2019], 3, 244)
        old = await database_session.execute(
            text(
                f"select iso_3,year,value from {table} "
                "where iso_3 in ('AFG','ROU','BGD') and year>=2018"
            )
        )
        assert {(r.identifier, r.year, r.value) for r in report.rows if r.table == table} == set(
            old
        )
        assert (
            summary.changed
            == (await database_session.scalar(text(f"select count(distinct iso_3) from {table}")))
            - 3
        )


async def test_mapping(service, database_session):
    parsed = parse(FILES / "labour.csv", Dataset.labour, None)
    parsed.identifiers.update({"?", "!"})
    for selections in ({}, {"?": "ALB"}, {"?": "BAD", "!": None}):
        result = await service.preview(parsed, selections)
        assert isinstance(result, MappingRequest)
    result = await service.preview(parsed, {"?": "ALB", "!": None})
    assert [r.value for r in result.rows] == [44.49]
    assert await database_session.scalar(text("select count(*) from country_alias")) == 314
    assert await database_session.scalar(text("select count(*) from reference_data_import")) == 8


@pytest.mark.parametrize(
    ("dataset", "name", "years", "count"),
    [
        (Dataset.gdp, "gdp.zip", [2022, 2025], 4),
        (Dataset.pop_growth, "growth.zip", [2022, 2025], 4),
        (Dataset.inflation, "inflation.zip", [2020, 2025], 6),
        (Dataset.household, "households.xlsx", [2010, 2015], 4),
        (Dataset.corp_tax, "tax.xlsx", [], 2),
        (Dataset.population, "population.csv.gz", [2025, 2025], 21),
    ],
)
async def test_retention(service, dataset, name, years, count):
    report = await service.preview(parse(FILES / name, dataset, 2025), {})
    assert len(report.rows) == count
    assert report.tables[dataset.tables[0]].years == years


async def test_report(service, database_session):
    await database_session.execute(text("delete from wb_gdp_cap where iso_3!='CAN'"))
    rows = [
        Observation("wb_gdp_cap", k, v, y)
        for k, v, y in [("NZL", 1, 2026), ("USA", 2, 2022), ("AFE", 3, 2030)]
    ]
    parsed = ParsedFile(Dataset.gdp, 3, {"NZL", "USA", "AFE"}, rows)
    report = await service.preview(parsed, {})
    assert (report.matched, report.excluded) == (2, 1)
    info = report.tables["wb_gdp_cap"]
    assert (info.with_value, info.without_value, info.changed) == (1, 246, 2)
    assert info.years == [2026, 2026]
    with pytest.raises(ImportProblem, match="no_values"):
        await service.preview(ParsedFile(Dataset.gdp, 1, {"AFE"}, rows[-1:]), {})


async def upload(service, dataset, filename):
    data = (FILES / filename).read_bytes()

    async def chunks():
        yield (
            b'--x\r\nContent-Disposition: form-data; name="label"\r\n\r\nRelease\r\n'
            b'--x\r\nContent-Disposition: form-data; name="file"; filename="publisher"\r\n\r\n'
            + data
            + b"\r\n--x--\r\n"
        )

    return await service.uploads.receive(dataset, chunks(), b"x")


async def test_confirm_and_reuse(service, database_session):
    from hashlib import sha256

    ds = Dataset.doing_business
    await database_session.execute(text("delete from country_alias where identifier='ROM'"))
    for action in ["cancel", "discard", "confirm"]:
        pending = await upload(service, ds, "doing_business.xlsx")
        result = await service.review(ds, pending)
        assert result.identifiers == ["ROM"]
        assert isinstance(await service.map_places(ds, pending.id, {}), MappingRequest)
        await service.map_places(ds, pending.id, {"ROM": "ROU"})
        assert "ROM" not in await service.repository.aliases(ds)
        if action == "cancel":
            await service.cancel(ds, pending.id)
            assert not service.uploads.path(ds, pending).exists()
    await service.confirm(ds, pending.id, "admin@example.com")
    assert not service.uploads.path(ds, pending).exists()
    with pytest.raises(ImportProblem, match="expired"):
        await service.confirm(ds, pending.id, "admin@example.com")
    history = await service.repository.history()
    assert len(history) == 9
    latest = history[0]
    assert (latest.email, latest.filename, latest.label) == (
        "admin@example.com",
        "publisher",
        "Release",
    )
    assert latest.checksum == sha256((FILES / "doing_business.xlsx").read_bytes()).hexdigest()
    for table in ds.tables:
        assert (
            latest.stats[table].rows
            == await database_session.scalar(text(f"select count(*) from {table}"))
            == 6
        )
    assert (await service.repository.aliases(ds))["ROM"] == "ROU"
    pending = await upload(service, ds, "doing_business.xlsx")
    assert not isinstance(await service.review(ds, pending), MappingRequest)


@pytest.mark.parametrize("target", ["wb_power_install", "reference_data_import"])
async def test_failed_confirmation(service, database_session, target):
    from sqlalchemy.exc import IntegrityError

    ds = Dataset.doing_business
    await database_session.execute(text("delete from country_alias where identifier='ROM'"))
    await database_session.execute(
        text(f"""CREATE TEMP TRIGGER fail BEFORE INSERT ON {target}
        BEGIN SELECT RAISE(ABORT,'test failure'); END""")
    )
    pending = await upload(service, ds, "doing_business.xlsx")
    await service.map_places(ds, pending.id, {"ROM": "ROU"})

    async def snapshot():
        return [
            list(await database_session.execute(text(f"select * from {table}")))
            for table in (*ds.tables, "country_alias", "reference_data_import")
        ]

    before = await snapshot()
    with pytest.raises(IntegrityError, match="test failure"):
        async with database_session.begin_nested():
            await service.confirm(ds, pending.id, "admin@example.com")
    assert await snapshot() == before


async def test_mapping_cannot_change_under_an_open_report(service, database_session):
    ds = Dataset.doing_business
    await database_session.execute(text("delete from country_alias where identifier='ROM'"))
    pending = await upload(service, ds, "doing_business.xlsx")
    await service.map_places(ds, pending.id, {"ROM": "ROU"})
    with pytest.raises(ImportProblem, match="expired"):
        await service.map_places(ds, pending.id, {"ROM": "NZL"})
    await service.confirm(ds, pending.id, "admin@example.com")
    assert (await service.repository.aliases(ds))["ROM"] == "ROU"


@pytest.mark.parametrize("code", ["", None, "not assigned"])
async def test_household_preview_missing_numeric_codes(service, database_session, code):
    await database_session.execute(
        text("UPDATE countries SET iso_code=:code WHERE iso_3='NZL'"), {"code": code}
    )
    parsed = parse(FILES / "households.xlsx", Dataset.household, None)
    report = await service.preview(parsed, {})
    assert isinstance(report, ImportReport)
    assert [row.identifier for row in report.rows] == ["AFG", "AFG", "BEL", "BEL"]
    assert report.tables["un_hh_size"].without_value == 245

    parsed.identifiers.add("0")
    mapping = await service.preview(parsed, {})
    assert isinstance(mapping, MappingRequest)
    assert mapping.identifiers == ["0"]
    assert "NZL" in {country.iso_3 for country in mapping.countries}
