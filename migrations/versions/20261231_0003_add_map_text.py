"""Add English and Spanish map controls and place search text."""

import sqlalchemy as sa
from alembic import op

revision = "20261231_0003"
down_revision = "20260904_0002"

MAP_TEXT = (
    ("map_zoom_in", "Zoom in", "Acercar"),
    ("map_zoom_out", "Zoom out", "Alejar"),
    ("place_search_label", "Search for a place", "Buscar un lugar"),
    ("place_search_button", "Search", "Buscar"),
    ("place_search_no_results", "No places found.", "No se encontraron lugares."),
    (
        "place_search_unavailable",
        "Place search is not available.",
        "La búsqueda de lugares no está disponible.",
    ),
)


def upgrade() -> None:
    op.get_bind().execute(
        sa.text(
            "INSERT INTO text (element, en, es) SELECT :element, :en, :es "
            "WHERE NOT EXISTS (SELECT 1 FROM text WHERE element = :element)"
        ),
        [{"element": element, "en": en, "es": es} for element, en, es in MAP_TEXT],
    )


def downgrade() -> None:
    op.get_bind().execute(
        sa.text("DELETE FROM text WHERE element = :element"),
        [{"element": element} for element, _, _ in MAP_TEXT],
    )
