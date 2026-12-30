import json
import shutil
import sqlite3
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


def test_backup(original):
    config, path, backup = original
    with sqlite3.connect(path) as db:
        db.execute("update wb_gdp_cap set cy2023=0 where iso_3='NZL'")
    before = path.read_bytes()
    command.upgrade(config, "head")
    assert backup.read_bytes() == before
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
