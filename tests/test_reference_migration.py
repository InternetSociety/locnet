import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from app.config import settings

CORRECTIONS = {
    "BRN": 0.1468,
    "DZA": 0.26,
    "GIN": 0.2759,
    "GMB": 0.27,
    "GNB": 0.2759,
    "GUY": 0.2713,
    "HTI": 0.1771,
    "IRN": 0.1468,
    "LBR": 0.2759,
    "LBY": 0.24,
    "MDG": 0.2,
    "MMR": 0.22,
    "MWI": 0.3,
    "PRK": 0.2405,
    "RUS": 0.2,
    "SDN": 0.35,
    "SLE": 0.25,
    "SOM": 0.2759,
    "SYR": 0.28,
    "YEM": 0.2759,
    "ZWE": 0.2472,
}


@pytest.fixture
def original(tmp_path, monkeypatch):
    path = tmp_path / "reference.db"
    shutil.copyfile(settings.seed_database_path, path)
    monkeypatch.setattr(settings, "database_url", f"sqlite+aiosqlite:///{path}")
    config = Config()
    config.set_main_option("script_location", "migrations")
    command.upgrade(config, "20261231_0003")
    return config, path, path.with_name(path.name + ".before-reference-data-imports")


def contents(path: Path) -> dict[str, list[tuple]]:
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as db:
        tables = db.execute("SELECT name FROM sqlite_master WHERE type='table'")
        return {
            name: db.execute(f'SELECT * FROM "{name}" ORDER BY rowid').fetchall()
            for (name,) in tables
        }


def test_backup_includes_committed_wal_changes(original):
    config, path, backup = original
    backup.write_bytes(b"outdated backup")
    with closing(sqlite3.connect(path)) as writer:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("UPDATE wb_gdp_cap SET cy2023=12345 WHERE iso_3='NZL'")
        writer.commit()
        before = contents(path)
        command.upgrade(config, "head")
        with closing(sqlite3.connect(backup)) as snapshot:
            assert snapshot.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            assert snapshot.execute(
                "SELECT cy2023 FROM wb_gdp_cap WHERE iso_3='NZL'"
            ).fetchone() == (12345,)
        assert contents(backup) == before


def test_backup(original):
    config, path, backup = original
    with sqlite3.connect(path) as db:
        db.execute("update wb_gdp_cap set cy2023=0 where iso_3='NZL'")
    before = contents(path)
    command.upgrade(config, "head")
    assert contents(backup) == before
    with sqlite3.connect(path) as db:
        assert db.execute(
            "select value from wb_gdp_cap where iso_3='NZL' and year=2023"
        ).fetchone() == (0,)
    with pytest.raises(RuntimeError, match=backup.name):
        command.downgrade(config, "20261231_0003")


def test_unwritable_backup(original):
    config, path, backup = original
    backup.mkdir()
    before = path.read_bytes()
    with pytest.raises(OSError):
        command.upgrade(config, "head")
    assert path.read_bytes() == before
    assert set(path.parent.iterdir()) == {path, backup}


def test_migrated_tables(original):
    config, path, backup = original
    command.upgrade(config, "head")
    with sqlite3.connect(path) as db, sqlite3.connect(backup) as old:
        q = db.execute
        countries = {int(n): c for n, c in q("select iso_code,iso_3 from countries")}
        codes = set(countries.values())
        assert len(codes) == 247
        for table, source, first, last in [
            ("wb_gdp_cap", "wb_gdp_cap", 2020, 2023),
            ("wb_pop_growth", "wb_pop_growth", 2020, 2023),
            ("imf_inf", "imf_inf_2024", 2019, 2024),
            ("wb_power_price", "wb_power_price", 2014, 2019),
            ("wb_power_install", "wb_power_install", 2009, 2019),
            ("ilo_labour_share", "undesa_labour_share_gdp", 2024, 2024),
        ]:
            key = "GeoAreaCode" if first == 2024 else "iso_3"
            expected = {
                (countries.get(k, k), year, v)
                for year in range(first, last + 1)
                for k, v in old.execute(f"select {key},cy{year} from {source}")
                if countries.get(k, k) in codes and v is not None
            }
            assert set(q(f"select iso_3,year,value from {table}")) == expected
        assert set(q("select iso_3,age_start,age_end,people from unpop")) == {
            (k, a, None if e == "null" else e, v)
            for k, a, e, v in old.execute("select iso_3,AgeStart,AgeEnd,Value from unpop_2024")
            if k in codes
        }
        assert list(
            q("select iso_3,data_source,ref_date,avg_size from un_hh_size order by id")
        ) == [
            (countries[k], s, d, v)
            for k, s, d, v in old.execute(
                "select iso_code,data_source,ref_date,avg_size from un_hh_size"
            )
            if k in countries
        ]
        assert not set(row[0] for row in q("select lower(name) from sqlite_master")) & {
            "imf_inf_2024",
            "undesa_labour_share_gdp",
            "unpop_2024",
            "damodaran_risk",
        }
        assert q("select count(*) from country_alias").fetchone() == (314,)
        log = list(
            q(
                "select dataset,label,stats,imported_at,email,filename,checksum "
                "from reference_data_import"
            )
        )
        assert len(log) == 8
        spec = Path("docs/features/reference-data-imports.md").read_text()
        for dataset, label, stats, *metadata in log:
            assert f"| {dataset} | {label} |" in spec
            assert metadata == [None] * 4
            for table, facts in json.loads(stats).items():
                assert facts["rows"] == q(f"select count(*) from {table}").fetchone()[0]
                if table == "unpop":
                    assert facts["years"] == [2025, 2025]
                elif table == "un_hh_size":
                    assert facts["years"] == [1960, 2021]
                elif table == "damodaran_corp_tax":
                    assert facts["years"] == []
                else:
                    assert facts["years"] == list(
                        q(f"select min(year),max(year) from {table}").fetchone()
                    )


@pytest.mark.parametrize("custom", [False, True])
def test_migrated_defaults_and_text(original, custom):
    config, path, backup = original
    if custom:
        with sqlite3.connect(path) as db:
            db.execute("update defaults set step=0.5 where variable='corp_tax'")
            db.execute("update damodaran_risk set corp_tax_rate=0.31 where iso_3='BRN'")
            db.execute("update text set es='personalizado' where element='hh_size_desc'")
            db.execute("insert into text(element,en,es) values('refdata_title','Custom','Nombre')")
    command.upgrade(config, "head")
    with sqlite3.connect(path) as db, sqlite3.connect(backup) as old:
        expected = dict(old.execute("select iso_3,corp_tax_rate from damodaran_risk")) | CORRECTIONS
        if custom:
            expected["BRN"] = 0.31
        assert dict(db.execute("select iso_3,corp_tax_rate from damodaran_corp_tax")) == expected
        assert db.execute("select step from defaults where variable='corp_tax'").fetchone() == (
            0.5 if custom else 0.01,
        )
        spec = Path("docs/features/reference-data-imports.md").read_text()
        for line in spec.splitlines():
            if line.startswith(("| `refdata_", "| `sources_", "| `hh_size_desc`")):
                key, en, es = line.strip("| ").split(" | ")
                key = key.strip("`")
                if custom and key == "hh_size_desc":
                    es = "personalizado"
                if custom and key == "refdata_title":
                    en, es = "Custom", "Nombre"
                assert db.execute("select en,es from text where element=?", (key,)).fetchall() == [
                    (en, es)
                ]


def test_duplicate_country_rows(original):
    config, path, _ = original
    with sqlite3.connect(path) as db:
        db.execute("UPDATE wb_gdp_cap SET cy2021=NULL WHERE iso_3='ALB'")
        db.execute("INSERT INTO wb_gdp_cap (iso_3, cy2021, cy2023) VALUES ('ALB', 200, 300)")
        db.execute("INSERT INTO undesa_labour_share_gdp (GeoAreaCode, cy2024) VALUES (8, 60)")
        db.execute(
            "INSERT INTO damodaran_risk (iso_3, corp_tax_rate) VALUES ('ALB', 0.4), ('BRN', 0.5)"
        )
    command.upgrade(config, "head")
    with sqlite3.connect(path) as db:
        gdp = dict(db.execute("SELECT year, value FROM wb_gdp_cap WHERE iso_3='ALB'"))
        assert 2021 not in gdp
        assert round(gdp[2023], 4) == 8575.1711
        assert db.execute(
            "SELECT year, value FROM ilo_labour_share WHERE iso_3='ALB'"
        ).fetchall() == [(2024, 47.3)]
        tax = dict(db.execute("SELECT iso_3, corp_tax_rate FROM damodaran_corp_tax"))
        assert tax["ALB"] == 0.15
        assert tax["BRN"] == 0.1468


@pytest.mark.parametrize("empty", [None, ""])
def test_duplicate_age_and_empty_values(original, empty):
    config, path, _ = original
    with sqlite3.connect(path) as db:
        db.executemany(
            "INSERT INTO unpop_2024 (iso_3, AgeStart, Value) VALUES ('ALB', ?, ?)",
            [(0, 5), (empty, 42), (101, empty)],
        )
        db.executemany(
            "INSERT INTO un_hh_size (iso_code, ref_date, avg_size) VALUES (56, ?, ?)",
            [(empty, 2.5), (1900000000, empty)],
        )
        db.execute("UPDATE damodaran_risk SET corp_tax_rate=? WHERE iso_3='ALB'", (empty,))
        db.execute("UPDATE wb_gdp_cap SET cy2022=?, cy2023=0 WHERE iso_3='ALB'", (empty,))
    command.upgrade(config, "head")
    with sqlite3.connect(path) as db:
        ages = db.execute(
            "SELECT age_start,age_end,people FROM unpop WHERE iso_3='ALB' ORDER BY age_start"
        ).fetchall()
        assert len(ages) == 21
        assert ages[0] == (0, 4, 138029)
        assert ages[-1][:2] == (100, None)
        assert db.execute(
            "SELECT avg_size FROM un_hh_size WHERE iso_3='BEL' ORDER BY ref_date DESC,id"
        ).fetchall() == [(2.32,), (2.36,), (2.36,), (2.4,)]
        assert db.execute("SELECT * FROM damodaran_corp_tax WHERE iso_3='ALB'").fetchone() is None
        assert db.execute(
            "SELECT year,value FROM wb_gdp_cap WHERE iso_3='ALB' AND year>=2022"
        ).fetchall() == [(2023, 0)]


@pytest.mark.parametrize("extra", [0, 1])
def test_omission_log(original, caplog, extra):
    config, path, _ = original
    if extra:
        with sqlite3.connect(path) as db:
            db.execute("INSERT INTO wb_gdp_cap (iso_3,cy2020,cy2023) VALUES ('ALB', 1, 2)")
            db.execute("INSERT INTO un_hh_size (iso_code,ref_date,avg_size) VALUES (56,123,NULL)")
            db.execute("INSERT INTO unpop_2024 (iso_3,AgeStart,Value) VALUES ('ALB',101,NULL)")
            db.execute("INSERT INTO damodaran_risk (iso_3,corp_tax_rate) VALUES ('ALB', 0.4)")
            db.execute("INSERT INTO undesa_labour_share_gdp (GeoAreaCode,cy2024) VALUES (8, 60)")
    caplog.set_level("INFO", logger="alembic")
    command.upgrade(config, "head")
    # Count source rows once, including unknown codes and countries with no annual value.
    expected = {
        "wb_gdp_cap": 57 + extra,
        "wb_pop_growth": 51,
        "imf_inf_2024": 83,
        "wb_power_install": 1,
        "wb_power_price": 1,
        "undesa_labour_share_gdp": extra,
        "unpop_2024": 21 + extra,
        "un_hh_size": 2 + extra,
        "damodaran_risk": extra,
    }
    for source, omitted in expected.items():
        assert f"Source rows omitted from {source}: {omitted}" in caplog.messages
