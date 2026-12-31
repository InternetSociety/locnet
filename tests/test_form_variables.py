import shutil
import sqlite3
from contextlib import closing

from alembic import command
from alembic.config import Config

from app.config import settings

VARIABLES = {"area_sqkm", "households_total", "debt_proportion"}
ELEMENTS = VARIABLES | {f"{name}_desc" for name in VARIABLES}


def test_form_variable_migration(tmp_path, monkeypatch):
    path = tmp_path / "form.db"
    shutil.copyfile(settings.seed_database_path, path)
    monkeypatch.setattr(settings, "database_url", f"sqlite+aiosqlite:///{path}")
    config = Config()
    config.set_main_option("script_location", "migrations")
    command.upgrade(config, "20261231_0004")

    seed = f"file:{settings.seed_database_path}?mode=ro"
    with closing(sqlite3.connect(path)) as db, closing(sqlite3.connect(seed, uri=True)) as original:
        db.execute("UPDATE defaults SET value=8.5 WHERE variable='wacc'")
        db.execute("UPDATE text SET es='Personalizado' WHERE element='hh_size_desc'")
        db.commit()

        remaining = {}
        restored = {}
        for table, keys in (("defaults", VARIABLES), ("text", ELEMENTS)):
            query = f"SELECT * FROM {table} ORDER BY id"
            seed_rows = [row for row in original.execute(query) if row[2] in keys]
            assert len(seed_rows) == (3 if table == "defaults" else 6)
            remaining[table] = [row for row in db.execute(query) if row[2] not in keys]
            restored[table] = sorted(remaining[table] + seed_rows)

        command.upgrade(config, "head")
        for table, rows in remaining.items():
            assert db.execute(f"SELECT * FROM {table} ORDER BY id").fetchall() == rows

        command.downgrade(config, "20261231_0004")
        for table, rows in restored.items():
            assert db.execute(f"SELECT * FROM {table} ORDER BY id").fetchall() == rows


async def test_served_defaults_omit_removed_variables(client):
    response = await client.get("/web/api/defaults")
    assert response.status_code == 200
    names = {row["variable"] for row in response.json()}
    assert {"finance_cost", "wacc", "users_per_household", "paf_usd_hour"} <= names
    assert names.isdisjoint(VARIABLES)
