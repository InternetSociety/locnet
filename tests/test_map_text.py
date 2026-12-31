import shutil
import sqlite3

import pytest
from alembic import command
from alembic.config import Config

from app.config import settings


@pytest.mark.parametrize("custom", [False, True])
def test_map_text_upgrade(tmp_path, monkeypatch, custom):
    path = tmp_path / "map.db"
    shutil.copyfile(settings.seed_database_path, path)
    monkeypatch.setattr(settings, "database_url", f"sqlite+aiosqlite:///{path}")
    config = Config()
    config.set_main_option("script_location", "migrations")
    command.upgrade(config, "20260904_0002")
    expected = [
        ("map_zoom_in", "Zoom in", "Acercar"),
        ("map_zoom_out", "Zoom out", "Alejar"),
        ("place_search_button", "Search", "Buscar"),
        ("place_search_label", "Search for a place", "Buscar un lugar"),
        ("place_search_no_results", "No places found.", "No se encontraron lugares."),
        (
            "place_search_unavailable",
            "Place search is not available.",
            "La búsqueda de lugares no está disponible.",
        ),
    ]
    query = "SELECT element, en, es FROM text ORDER BY element, en, es"
    with sqlite3.connect(path) as db:
        original = db.execute(query).fetchall()
        if custom:
            expected[0] = ("map_zoom_in", "Custom", "Personalizado")
            db.execute("INSERT INTO text (element, en, es) VALUES (?, ?, ?)", expected[0])

    command.upgrade(config, "20261231_0003")
    with sqlite3.connect(path) as db:
        assert db.execute(query).fetchall() == sorted(original + expected)
    command.downgrade(config, "20260904_0002")
    with sqlite3.connect(path) as db:
        assert db.execute(query).fetchall() == original
