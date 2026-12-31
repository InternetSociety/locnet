"""Back up and normalise runtime reference data and record its releases."""

import json
import logging
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile

import sqlalchemy as sa
from alembic import op

revision = "20261231_0004"
down_revision = "20261231_0003"

YEAR_TABLES = {
    "wb_gdp_cap": ("wb_gdp_cap", 2020, 2023),
    "wb_pop_growth": ("wb_pop_growth", 2020, 2023),
    "imf_inf": ("imf_inf_2024", 2019, 2024),
    "wb_power_price": ("wb_power_price", 2014, 2019),
    "wb_power_install": ("wb_power_install", 2009, 2019),
    "ilo_labour_share": ("undesa_labour_share_gdp", 2024, 2024),
}

RELEASES = (
    ("GDP per capita", "World Bank, data to 2023", ["wb_gdp_cap"]),
    ("Population growth", "World Bank, data to 2023", ["wb_pop_growth"]),
    ("Inflation", "World Bank, data to 2024", ["imf_inf"]),
    ("Doing Business", "Doing Business 2020", ["wb_power_price", "wb_power_install"]),
    ("Population by age", "World Population Prospects 2024, year 2025", ["unpop"]),
    ("Household size", "Household Size and Composition 2022", ["un_hh_size"]),
    ("Labour share", "UN SDG database, data to 2024", ["ilo_labour_share"]),
    ("Corporate tax", "Damodaran, data to 31 December 2025", ["damodaran_corp_tax"]),
)

CORRECTIONS = (
    ("BRN", 0.050199999999999995, 0.1468),
    ("DZA", 0.10070000000000001, 0.26),
    ("GIN", 0.159, 0.2759),
    ("GMB", 0.11359999999999999, 0.27),
    ("GNB", 0.13949999999999999, 0.2759),
    ("GUY", 0.0631, 0.2713),
    ("HTI", 0.17190000000000003, 0.1771),
    ("IRN", 0.13949999999999999, 0.1468),
    ("LBR", 0.159, 0.2759),
    ("LBY", 0.08140000000000001, 0.24),
    ("MDG", 0.1265, 0.2),
    ("MMR", 0.1978, 0.22),
    ("MWI", 0.17190000000000003, 0.3),
    ("PRK", 0.1978, 0.2405),
    ("RUS", 0.08140000000000001, 0.2),
    ("SDN", 0.309, 0.35),
    ("SLE", 0.1265, 0.25),
    ("SOM", 0.17190000000000003, 0.2759),
    ("SYR", 0.1978, 0.28),
    ("YEM", 0.1978, 0.2759),
    ("ZWE", 0.159, 0.2472),
)

ALIASES = (
    ("GDP per capita", "AFE", ""),
    ("GDP per capita", "AFW", ""),
    ("GDP per capita", "ARB", ""),
    ("GDP per capita", "CEB", ""),
    ("GDP per capita", "CHI", ""),
    ("GDP per capita", "CSS", ""),
    ("GDP per capita", "EAP", ""),
    ("GDP per capita", "EAR", ""),
    ("GDP per capita", "EAS", ""),
    ("GDP per capita", "ECA", ""),
    ("GDP per capita", "ECS", ""),
    ("GDP per capita", "EMU", ""),
    ("GDP per capita", "EUU", ""),
    ("GDP per capita", "FCV", ""),
    ("GDP per capita", "HIC", ""),
    ("GDP per capita", "HPC", ""),
    ("GDP per capita", "IBD", ""),
    ("GDP per capita", "IBT", ""),
    ("GDP per capita", "IDA", ""),
    ("GDP per capita", "IDB", ""),
    ("GDP per capita", "IDX", ""),
    ("GDP per capita", "INX", ""),
    ("GDP per capita", "LAC", ""),
    ("GDP per capita", "LCN", ""),
    ("GDP per capita", "LDC", ""),
    ("GDP per capita", "LIC", ""),
    ("GDP per capita", "LMC", ""),
    ("GDP per capita", "LMY", ""),
    ("GDP per capita", "LTE", ""),
    ("GDP per capita", "MEA", ""),
    ("GDP per capita", "MIC", ""),
    ("GDP per capita", "MNA", ""),
    ("GDP per capita", "NAC", ""),
    ("GDP per capita", "OED", ""),
    ("GDP per capita", "OSS", ""),
    ("GDP per capita", "PRE", ""),
    ("GDP per capita", "PSS", ""),
    ("GDP per capita", "PST", ""),
    ("GDP per capita", "SAS", ""),
    ("GDP per capita", "SSA", ""),
    ("GDP per capita", "SSF", ""),
    ("GDP per capita", "SST", ""),
    ("GDP per capita", "TEA", ""),
    ("GDP per capita", "TEC", ""),
    ("GDP per capita", "TLA", ""),
    ("GDP per capita", "TMN", ""),
    ("GDP per capita", "TSA", ""),
    ("GDP per capita", "TSS", ""),
    ("GDP per capita", "UMC", ""),
    ("GDP per capita", "WLD", ""),
    ("GDP per capita", "XKX", ""),
    ("Population growth", "AFE", ""),
    ("Population growth", "AFW", ""),
    ("Population growth", "ARB", ""),
    ("Population growth", "CEB", ""),
    ("Population growth", "CHI", ""),
    ("Population growth", "CSS", ""),
    ("Population growth", "EAP", ""),
    ("Population growth", "EAR", ""),
    ("Population growth", "EAS", ""),
    ("Population growth", "ECA", ""),
    ("Population growth", "ECS", ""),
    ("Population growth", "EMU", ""),
    ("Population growth", "EUU", ""),
    ("Population growth", "FCV", ""),
    ("Population growth", "HIC", ""),
    ("Population growth", "HPC", ""),
    ("Population growth", "IBD", ""),
    ("Population growth", "IBT", ""),
    ("Population growth", "IDA", ""),
    ("Population growth", "IDB", ""),
    ("Population growth", "IDX", ""),
    ("Population growth", "INX", ""),
    ("Population growth", "LAC", ""),
    ("Population growth", "LCN", ""),
    ("Population growth", "LDC", ""),
    ("Population growth", "LIC", ""),
    ("Population growth", "LMC", ""),
    ("Population growth", "LMY", ""),
    ("Population growth", "LTE", ""),
    ("Population growth", "MEA", ""),
    ("Population growth", "MIC", ""),
    ("Population growth", "MNA", ""),
    ("Population growth", "NAC", ""),
    ("Population growth", "OED", ""),
    ("Population growth", "OSS", ""),
    ("Population growth", "PRE", ""),
    ("Population growth", "PSS", ""),
    ("Population growth", "PST", ""),
    ("Population growth", "SAS", ""),
    ("Population growth", "SSA", ""),
    ("Population growth", "SSF", ""),
    ("Population growth", "SST", ""),
    ("Population growth", "TEA", ""),
    ("Population growth", "TEC", ""),
    ("Population growth", "TLA", ""),
    ("Population growth", "TMN", ""),
    ("Population growth", "TSA", ""),
    ("Population growth", "TSS", ""),
    ("Population growth", "UMC", ""),
    ("Population growth", "WLD", ""),
    ("Population growth", "XKX", ""),
    ("Inflation", "AFE", ""),
    ("Inflation", "AFW", ""),
    ("Inflation", "ARB", ""),
    ("Inflation", "CEB", ""),
    ("Inflation", "CHI", ""),
    ("Inflation", "CSS", ""),
    ("Inflation", "EAP", ""),
    ("Inflation", "EAR", ""),
    ("Inflation", "EAS", ""),
    ("Inflation", "ECA", ""),
    ("Inflation", "ECS", ""),
    ("Inflation", "EMU", ""),
    ("Inflation", "EUU", ""),
    ("Inflation", "FCV", ""),
    ("Inflation", "HIC", ""),
    ("Inflation", "HPC", ""),
    ("Inflation", "IBD", ""),
    ("Inflation", "IBT", ""),
    ("Inflation", "IDA", ""),
    ("Inflation", "IDB", ""),
    ("Inflation", "IDX", ""),
    ("Inflation", "INX", ""),
    ("Inflation", "LAC", ""),
    ("Inflation", "LCN", ""),
    ("Inflation", "LDC", ""),
    ("Inflation", "LIC", ""),
    ("Inflation", "LMC", ""),
    ("Inflation", "LMY", ""),
    ("Inflation", "LTE", ""),
    ("Inflation", "MEA", ""),
    ("Inflation", "MIC", ""),
    ("Inflation", "MNA", ""),
    ("Inflation", "NAC", ""),
    ("Inflation", "OED", ""),
    ("Inflation", "OSS", ""),
    ("Inflation", "PRE", ""),
    ("Inflation", "PSS", ""),
    ("Inflation", "PST", ""),
    ("Inflation", "SAS", ""),
    ("Inflation", "SSA", ""),
    ("Inflation", "SSF", ""),
    ("Inflation", "SST", ""),
    ("Inflation", "TEA", ""),
    ("Inflation", "TEC", ""),
    ("Inflation", "TLA", ""),
    ("Inflation", "TMN", ""),
    ("Inflation", "TSA", ""),
    ("Inflation", "TSS", ""),
    ("Inflation", "UMC", ""),
    ("Inflation", "WLD", ""),
    ("Inflation", "XKX", ""),
    ("Population by age", "XKX", ""),
    ("Labour share", "CHA", ""),
    ("Labour share", "X01", ""),
    ("Labour share", "X02", ""),
    ("Labour share", "X03", ""),
    ("Labour share", "X04", ""),
    ("Labour share", "X05", ""),
    ("Labour share", "X06", ""),
    ("Labour share", "X07", ""),
    ("Labour share", "X08", ""),
    ("Labour share", "X09", ""),
    ("Labour share", "X10", ""),
    ("Labour share", "X11", ""),
    ("Labour share", "X12", ""),
    ("Labour share", "X13", ""),
    ("Labour share", "X14", ""),
    ("Labour share", "X15", ""),
    ("Labour share", "X16", ""),
    ("Labour share", "X17", ""),
    ("Labour share", "X18", ""),
    ("Labour share", "X19", ""),
    ("Labour share", "X20", ""),
    ("Labour share", "X21", ""),
    ("Labour share", "X23", ""),
    ("Labour share", "X24", ""),
    ("Labour share", "X25", ""),
    ("Labour share", "X26", ""),
    ("Labour share", "X28", ""),
    ("Labour share", "X29", ""),
    ("Labour share", "X30", ""),
    ("Labour share", "X31", ""),
    ("Labour share", "X32", ""),
    ("Labour share", "X33", ""),
    ("Labour share", "X34", ""),
    ("Labour share", "X35", ""),
    ("Labour share", "X36", ""),
    ("Labour share", "X37", ""),
    ("Labour share", "X39", ""),
    ("Labour share", "X40", ""),
    ("Labour share", "X41", ""),
    ("Labour share", "X42", ""),
    ("Labour share", "X43", ""),
    ("Labour share", "X44", ""),
    ("Labour share", "X45", ""),
    ("Labour share", "X47", ""),
    ("Labour share", "X48", ""),
    ("Labour share", "X49", ""),
    ("Labour share", "X51", ""),
    ("Labour share", "X52", ""),
    ("Labour share", "X53", ""),
    ("Labour share", "X54", ""),
    ("Labour share", "X55", ""),
    ("Labour share", "X56", ""),
    ("Labour share", "X58", ""),
    ("Labour share", "X59", ""),
    ("Labour share", "X60", ""),
    ("Labour share", "X61", ""),
    ("Labour share", "X62", ""),
    ("Labour share", "X63", ""),
    ("Labour share", "X64", ""),
    ("Labour share", "X65", ""),
    ("Labour share", "X66", ""),
    ("Labour share", "X67", ""),
    ("Labour share", "X68", ""),
    ("Labour share", "X69", ""),
    ("Labour share", "X70", ""),
    ("Labour share", "X72", ""),
    ("Labour share", "X73", ""),
    ("Labour share", "X74", ""),
    ("Labour share", "X75", ""),
    ("Labour share", "X76", ""),
    ("Labour share", "X77", ""),
    ("Labour share", "X78", ""),
    ("Labour share", "X79", ""),
    ("Labour share", "X82", ""),
    ("Labour share", "X83", ""),
    ("Labour share", "X84", ""),
    ("Labour share", "X85", ""),
    ("Labour share", "X87", ""),
    ("Labour share", "X88", ""),
    ("Labour share", "X89", ""),
    ("Labour share", "X90", ""),
    ("Labour share", "X91", ""),
    ("Labour share", "X92", ""),
    ("Labour share", "X94", ""),
    ("Labour share", "X97", ""),
    ("Labour share", "X98", ""),
    ("Labour share", "X99", ""),
    ("Labour share", "XA1", ""),
    ("Doing Business", "BANG", "BGD"),
    ("Doing Business", "BGD", ""),
    ("Doing Business", "BGD_Chit", ""),
    ("Doing Business", "BRA", ""),
    ("Doing Business", "BRAZ", "BRA"),
    ("Doing Business", "BRA_Rio", ""),
    ("Doing Business", "CHIN", "CHN"),
    ("Doing Business", "CHN", ""),
    ("Doing Business", "CHN_Beij", ""),
    ("Doing Business", "IDN", ""),
    ("Doing Business", "IDN_Sura", ""),
    ("Doing Business", "IND", ""),
    ("Doing Business", "INDI", "IND"),
    ("Doing Business", "INDO", "IDN"),
    ("Doing Business", "IND_Delh", ""),
    ("Doing Business", "JAP", "JPN"),
    ("Doing Business", "JPN", ""),
    ("Doing Business", "JPN_Osak", ""),
    ("Doing Business", "KSV", ""),
    ("Doing Business", "MEX", ""),
    ("Doing Business", "MEXI", "MEX"),
    ("Doing Business", "MEX_Mont", ""),
    ("Doing Business", "NGA", ""),
    ("Doing Business", "NGA_Kano", ""),
    ("Doing Business", "NIGE", "NGA"),
    ("Doing Business", "PAK", ""),
    ("Doing Business", "PAKI", "PAK"),
    ("Doing Business", "PAK_Laho", ""),
    ("Doing Business", "ROM", "ROU"),
    ("Doing Business", "RUS", ""),
    ("Doing Business", "RUSS", "RUS"),
    ("Doing Business", "RUS_Sai", ""),
    ("Doing Business", "TMP", "TLS"),
    ("Doing Business", "US", "USA"),
    ("Doing Business", "USA", ""),
    ("Doing Business", "USA_Losa", ""),
    ("Doing Business", "WBG", "PSE"),
    ("Doing Business", "ZAR", "COD"),
    ("Household size", "412", ""),
    ("Household size", "830", ""),
    ("Corporate tax", "Abu Dhabi", ""),
    ("Corporate tax", "Andorra (Principality of)", "AND"),
    ("Corporate tax", "Bolivia", "BOL"),
    ("Corporate tax", "Brunei", "BRN"),
    ("Corporate tax", "Cape Verde", "CPV"),
    ("Corporate tax", "Congo (Democratic Republic of)", "COD"),
    ("Corporate tax", "Congo (Republic of)", "COG"),
    ("Corporate tax", "Curacao", "CUW"),
    ("Corporate tax", "Czech Republic", "CZE"),
    ("Corporate tax", "Guernsey (States of)", "GGY"),
    ("Corporate tax", "Iran", "IRN"),
    ("Corporate tax", "Jersey (States of)", "JEY"),
    ("Corporate tax", "Korea", "KOR"),
    ("Corporate tax", "Korea, D.P.R.", "PRK"),
    ("Corporate tax", "Laos", "LAO"),
    ("Corporate tax", "Macedonia", "MKD"),
    ("Corporate tax", "Moldova", "MDA"),
    ("Corporate tax", "Netherlands", "NLD"),
    ("Corporate tax", "Ras Al Khaimah (Emirate of)", ""),
    ("Corporate tax", "Russia", "RUS"),
    ("Corporate tax", "Sharjah", ""),
    ("Corporate tax", "St. Maarten", "SXM"),
    ("Corporate tax", "St. Vincent & the Grenadines", "VCT"),
    ("Corporate tax", "Swaziland", "SWZ"),
    ("Corporate tax", "Syria", "SYR"),
    ("Corporate tax", "Tanzania", "TZA"),
    ("Corporate tax", "Turkey", "TUR"),
    ("Corporate tax", "United Kingdom", "GBR"),
    ("Corporate tax", "United States", "USA"),
    ("Corporate tax", "Venezuela", "VEN"),
    ("Corporate tax", "Vietnam", "VNM"),
    ("Corporate tax", "Yemen, Republic", "YEM"),
)

TEXT = (
    ("refdata_title", "Reference Data", "Datos de referencia"),
    ("refdata_dataset", "Dataset", "Conjunto de datos"),
    ("refdata_tables", "Tables", "Tablas"),
    ("refdata_publisher_file", "Publisher file", "Archivo de la fuente"),
    ("refdata_release_in_use", "Release in use", "Versión en uso"),
    ("refdata_release_label", "Release label", "Etiqueta de la versión"),
    ("refdata_data_years", "Years of the data", "Años de los datos"),
    ("refdata_data_year", "Year of the data", "Año de los datos"),
    ("refdata_imported_at", "Imported", "Importado"),
    ("refdata_imported_by", "Imported by", "Importado por"),
    ("refdata_file_name", "File name", "Nombre del archivo"),
    ("refdata_checksum", "SHA-256 checksum", "Suma de comprobación SHA-256"),
    ("refdata_rows", "Rows", "Filas"),
    ("refdata_earlier_imports", "Earlier imports", "Importaciones anteriores"),
    ("refdata_included", "Included with LocNet", "Incluido con LocNet"),
    ("refdata_no_import", "This table has no import.", "Esta tabla no tiene importación."),
    ("refdata_file", "File", "Archivo"),
    ("refdata_upload", "Upload", "Subir"),
    ("refdata_mapping_title", "Match places to countries", "Asignar lugares a países"),
    (
        "refdata_mapping_intro",
        "The file names these places. Select a country or territory for each one, or "
        'select "Not a country or territory".',
        "El archivo nombra estos lugares. Seleccione un país o territorio para cada "
        "uno, o seleccione «No es un país ni un territorio».",
    ),
    ("refdata_not_listed", "Not a country or territory", "No es un país ni un territorio"),
    ("refdata_continue", "Continue", "Continuar"),
    ("refdata_report_title", "Import report", "Informe de importación"),
    ("refdata_report_rows_read", "Rows read", "Filas leídas"),
    ("refdata_report_years", "Years kept", "Años conservados"),
    (
        "refdata_report_countries",
        "Identifiers that are a country or territory",
        "Identificadores que son un país o territorio",
    ),
    (
        "refdata_report_not_countries",
        "Identifiers that are not a country or territory",
        "Identificadores que no son un país ni un territorio",
    ),
    ("refdata_report_with_value", "Countries with a value", "Países con valor"),
    ("refdata_report_without_value", "Countries without a value", "Países sin valor"),
    (
        "refdata_report_changed",
        "Countries whose default value changes",
        "Países cuyo valor predeterminado cambia",
    ),
    ("refdata_confirm", "Replace", "Reemplazar"),
    ("refdata_cancel", "Cancel", "Cancelar"),
    ("refdata_done", "The import is complete.", "La importación está completa."),
    (
        "refdata_error_format",
        "The file is not in the expected format.",
        "El archivo no tiene el formato esperado.",
    ),
    (
        "refdata_error_unpacked_size",
        "The file unpacks to more than 300 MB.",
        "El archivo descomprimido supera los 300 MB.",
    ),
    (
        "refdata_error_missing",
        "The file lacks a sheet or a column that the import needs.",
        "Al archivo le falta una hoja o una columna que la importación necesita.",
    ),
    (
        "refdata_error_indicator",
        "The file is for a different indicator.",
        "El archivo corresponde a otro indicador.",
    ),
    (
        "refdata_error_number",
        "The file holds a value that is not a number.",
        "El archivo contiene un valor que no es un número.",
    ),
    (
        "refdata_error_year",
        "The file does not hold the year that you entered.",
        "El archivo no contiene el año que usted indicó.",
    ),
    (
        "refdata_error_no_values",
        "The file holds no value for any country.",
        "El archivo no contiene ningún valor para ningún país.",
    ),
    (
        "refdata_error_label",
        "Enter a release label of 1 to 100 characters.",
        "Escriba una etiqueta de versión de 1 a 100 caracteres.",
    ),
    (
        "refdata_error_expired",
        "The upload is no longer available. Upload the file again.",
        "La carga ya no está disponible. Suba el archivo de nuevo.",
    ),
    ("refdata_ds_gdp", "GDP per capita", "PIB per cápita"),
    ("refdata_ds_pop_growth", "Population growth", "Crecimiento de la población"),
    ("refdata_ds_inflation", "Inflation", "Inflación"),
    ("refdata_ds_doing_business", "Doing Business", "Doing Business"),
    ("refdata_ds_population", "Population by age", "Población por edad"),
    ("refdata_ds_household", "Household size", "Tamaño del hogar"),
    ("refdata_ds_labour", "Labour share", "Participación del trabajo"),
    ("refdata_ds_corp_tax", "Corporate tax", "Impuesto corporativo"),
    ("sources_title", "Data sources", "Fuentes de datos"),
    (
        "sources_intro",
        "LocNet takes the default values of a country from these sources.",
        "LocNet toma los valores predeterminados de un país de estas fuentes.",
    ),
    ("sources_default", "Default value", "Valor predeterminado"),
    ("sources_publisher", "Publisher", "Fuente"),
    ("sources_release", "Release", "Versión"),
    ("sources_years", "Years of the data", "Años de los datos"),
    ("sources_def_gdp", "GDP per capita", "PIB per cápita"),
    ("sources_def_labour", "Labour share of GDP", "Participación del trabajo en el PIB"),
    (
        "hh_size_desc",
        "Default value sourced from the United Nations Department of Economic and Social Affairs",
        "Valor predeterminado obtenido del Departamento de Asuntos Económicos y "
        "Sociales de las Naciones Unidas",
    ),
)


def _paths() -> tuple[Path, Path]:
    path = Path(
        op.get_bind()
        .exec_driver_sql("SELECT file FROM pragma_database_list WHERE name='main'")
        .scalar_one()
    )
    return path, path.with_name(path.name + ".before-reference-data-imports")


def _backup() -> None:
    path, backup = _paths()
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        copy = Path(tmp.name)
    try:
        with (
            closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as source,
            closing(sqlite3.connect(copy)) as destination,
        ):
            source.backup(destination)
        copy.replace(backup)
    finally:
        copy.unlink(missing_ok=True)


def _finish_move(db: sa.Connection, source: str, target: str, old: str) -> None:
    # A single source row can supply several years in the destination.
    retained = "COUNT(DISTINCT iso_3)" if target in YEAR_TABLES else "COUNT(*)"
    omitted = db.exec_driver_sql(
        f"SELECT (SELECT COUNT(*) FROM {old}) - (SELECT {retained} FROM {target})"
    ).scalar_one()
    logging.getLogger("alembic.reference_data").info(
        "Source rows omitted from %s: %d", source, omitted
    )
    db.exec_driver_sql(f"DROP TABLE {old}")


def _move_tables(db: sa.Connection) -> None:
    sql = db.exec_driver_sql
    for table, (source, first, last) in YEAR_TABLES.items():
        sql(f"ALTER TABLE {source} RENAME TO old_{table}")
        sql(f"""CREATE TABLE {table} (id INTEGER PRIMARY KEY, iso_3 TEXT NOT NULL,
            year INTEGER NOT NULL, value REAL NOT NULL, UNIQUE(iso_3,year))""")
        if table == "ilo_labour_share":
            key, match = "GeoAreaCode", "CAST(c.iso_code AS INTEGER)=s.GeoAreaCode"
        else:
            key, match = "iso_3", "c.iso_3=s.iso_3"
        for year in range(first, last + 1):
            sql(f"""INSERT INTO {table}(iso_3,year,value)
                SELECT c.iso_3,{year},s.cy{year} FROM old_{table} s
                JOIN countries c ON {match}
                WHERE s.rowid IN (SELECT MIN(rowid) FROM old_{table} GROUP BY {key})
                AND TRIM(s.cy{year}) <> ''""")
        _finish_move(db, source, table, f"old_{table}")

    sql("""CREATE TABLE unpop (id INTEGER PRIMARY KEY, iso_3 TEXT NOT NULL,
        age_start INTEGER NOT NULL, age_end INTEGER, people REAL NOT NULL,
        UNIQUE(iso_3,age_start))""")
    sql("""INSERT INTO unpop(iso_3,age_start,age_end,people)
        SELECT iso_3,AgeStart,NULLIF(AgeEnd,'null'),Value FROM unpop_2024
        WHERE iso_3 IN (SELECT iso_3 FROM countries)
        AND rowid IN (SELECT MIN(rowid) FROM unpop_2024 GROUP BY iso_3, AgeStart)
        AND TRIM(AgeStart) <> '' AND TRIM(Value) <> ''""")
    _finish_move(db, "unpop_2024", "unpop", "unpop_2024")
    sql("ALTER TABLE un_hh_size RENAME TO old_un_hh_size")
    sql("""CREATE TABLE un_hh_size (id INTEGER PRIMARY KEY, iso_3 TEXT NOT NULL,
        data_source TEXT, ref_date INTEGER NOT NULL, avg_size REAL NOT NULL)""")
    sql("""INSERT INTO un_hh_size(iso_3,data_source,ref_date,avg_size)
        SELECT c.iso_3,s.data_source,s.ref_date,s.avg_size FROM old_un_hh_size s
        JOIN countries c ON CAST(c.iso_code AS INTEGER)=s.iso_code
        WHERE TRIM(s.ref_date) <> '' AND TRIM(s.avg_size) <> '' ORDER BY s.rowid""")
    _finish_move(db, "un_hh_size", "un_hh_size", "old_un_hh_size")
    sql("""CREATE TABLE damodaran_corp_tax(id INTEGER PRIMARY KEY,
        iso_3 TEXT NOT NULL UNIQUE, corp_tax_rate REAL NOT NULL)""")
    sql("""INSERT INTO damodaran_corp_tax(iso_3,corp_tax_rate)
        SELECT iso_3,corp_tax_rate FROM damodaran_risk
        WHERE iso_3 IN (SELECT iso_3 FROM countries)
        AND rowid IN (SELECT MIN(rowid) FROM damodaran_risk GROUP BY iso_3)
        AND TRIM(corp_tax_rate) <> ''""")
    _finish_move(db, "damodaran_risk", "damodaran_corp_tax", "damodaran_risk")
    db.execute(
        sa.text("""UPDATE damodaran_corp_tax SET corp_tax_rate=:rate
        WHERE iso_3=:code AND abs(corp_tax_rate-:seed)<1e-12"""),
        [dict(code=c, seed=s, rate=r) for c, s, r in CORRECTIONS],
    )
    sql("UPDATE defaults SET step=0.01 WHERE variable='corp_tax' AND step=1")


def _history(db: sa.Connection) -> None:
    sql = db.exec_driver_sql
    sql("""CREATE TABLE country_alias(id INTEGER PRIMARY KEY, dataset TEXT NOT NULL,
        identifier TEXT NOT NULL, iso_3 TEXT, UNIQUE(dataset,identifier))""")
    db.execute(
        sa.text("""INSERT INTO country_alias(dataset,identifier,iso_3)
        VALUES(:dataset,:identifier,:code)"""),
        [dict(dataset=d, identifier=i, code=c or None) for d, i, c in ALIASES],
    )
    sql("""CREATE TABLE reference_data_import(id INTEGER PRIMARY KEY,dataset TEXT NOT NULL,
        label TEXT NOT NULL, imported_at TEXT, email TEXT, filename TEXT, checksum TEXT,
        stats TEXT NOT NULL)""")
    for dataset, label, tables in RELEASES:
        stats = {}
        for table in tables:
            count = sql(f"SELECT count(*) FROM {table}").scalar_one()
            years = []
            if table == "unpop":
                years = [2025, 2025]
            elif table != "damodaran_corp_tax" and count:
                year = (
                    "CAST(strftime('%Y',ref_date,'unixepoch') AS INTEGER)"
                    if table == "un_hh_size"
                    else "year"
                )
                years = list(sql(f"SELECT min({year}),max({year}) FROM {table}").one())
            stats[table] = dict(rows=count, years=years)
        db.execute(
            sa.text("""INSERT INTO reference_data_import(dataset,label,stats)
            VALUES (:dataset,:label,:stats)"""),
            dict(dataset=dataset, label=label, stats=json.dumps(stats)),
        )


def upgrade() -> None:
    _backup()
    db = op.get_bind()
    # Start SQLite's write transaction before the first DDL statement.
    db.exec_driver_sql("UPDATE alembic_version SET version_num=version_num WHERE 0")
    _move_tables(db)
    _history(db)
    db.execute(
        sa.text("""INSERT INTO text(element,en,es) SELECT :key,:en,:es
        WHERE NOT EXISTS (SELECT 1 FROM text WHERE element=:key)"""),
        [dict(key=k, en=en, es=es) for k, en, es in TEXT],
    )
    _, en, es = TEXT[-1]
    for column, old, new in [
        ("en", "Default value sourced from UNDESA PD 2022", en),
        ("es", "Valor predeterminado obtenido de UNDESA PD 2022", es),
    ]:
        db.execute(
            sa.text(f"""UPDATE text SET {column}=:new
            WHERE element='hh_size_desc' AND {column}=:old"""),
            dict(new=new, old=old),
        )


def downgrade() -> None:
    raise RuntimeError(f"Restore the database from {_paths()[1]}")
