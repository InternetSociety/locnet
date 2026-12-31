"""Remove obsolete area, household and debt inputs from the model form."""

from alembic import op

revision = "20261231_0005"
down_revision = "20261231_0004"

DEFAULTS = [
    (29, 29, "debt_proportion", 50, 0, 100, 1, "percent", "business_cat", 10, 75),
    (42, 42, "area_sqkm", 1, 0.1, 10000, 0.1, "sqkm", "community_cat", 1, 0),
    (43, 43, "households_total", 100, 5, 100000, 1, "", "community_cat", 2, 5),
]

TEXT = [
    (213, 213, "households_total", "Total number of Households", "Número total de hogares"),
    (
        227,
        227,
        "debt_proportion",
        "Proportion of capital funded by debt",
        "Proporción del capital financiado con deuda",
    ),
    (
        247,
        247,
        "debt_proportion_desc",
        "The proportion of Capital Expenditure that is funded by debt.",
        "la proporción del gasto de capital que se financia con deuda.",
    ),
    (265, 265, "area_sqkm", "Area in km²", "Área en km²"),
    (
        276,
        276,
        "area_sqkm_desc",
        "The total area in square kilometers targeted for coverage.",
        "El área total en kilómetros cuadrados que se pretende cubrir.",
    ),
    (
        277,
        277,
        "households_total_desc",
        "The total number of households in the target coverage area.",
        "El número total de hogares en el área de cobertura objetivo.",
    ),
]


def upgrade() -> None:
    db = op.get_bind()
    db.exec_driver_sql("DELETE FROM defaults WHERE variable = ?", [(row[2],) for row in DEFAULTS])
    db.exec_driver_sql("DELETE FROM text WHERE element = ?", [(row[2],) for row in TEXT])


def downgrade() -> None:
    db = op.get_bind()
    db.exec_driver_sql(
        "INSERT INTO defaults (id, manualSort, variable, value, min, max, step, unit, category, "
        "seq, alt) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        DEFAULTS,
    )
    db.exec_driver_sql(
        "INSERT INTO text (id, manualSort, element, en, es) VALUES (?, ?, ?, ?, ?)",
        TEXT,
    )
