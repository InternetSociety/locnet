import gzip
from pathlib import Path
from zipfile import ZipFile

import pytest
from openpyxl import Workbook, load_workbook

from app.schemas.reference_data import Dataset, ImportProblem
from app.services.reference_parsers import parse, readers

FILES = Path("tests/reference_files")
DATA = dict(
    zip(
        Dataset,
        [
            "gdp.zip",
            "growth.zip",
            "inflation.zip",
            "doing_business.xlsx",
            "population.csv.gz",
            "households.xlsx",
            "labour.csv",
            "tax.xlsx",
        ],
        strict=True,
    )
)


@pytest.mark.parametrize(
    ("dataset", "code", "value"),
    [
        (Dataset.gdp, "NZL", 49591.0405731713),
        (Dataset.pop_growth, "NZL", 0.653812611006536),
        (Dataset.inflation, "NZL", 2.8397963180572),
        (Dataset.doing_business, "BANG", 1745.8),
        (Dataset.population, "NZL", 298316),
        (Dataset.household, "56", 2.32),
        (Dataset.labour, "ALB", 44.49),
        (Dataset.corp_tax, "Canada", 0.2614),
    ],
)
def test_publisher_rows(dataset, code, value):
    parsed = parse(FILES / DATA[dataset], dataset, 2025)
    assert any(
        r.identifier == code and r.value == pytest.approx(value, abs=0.00005) for r in parsed.rows
    )
    if dataset == Dataset.population:
        assert len(parsed.rows) == 42
        assert parsed.rows[-1].age_end is None and parsed.rows[-1].value == 853
    if dataset == Dataset.household:
        assert [r.identifier for r in parsed.rows] == ["4", "4", "56", "56"]
        assert parsed.rows[1].ref_date == 1445212800
        assert parsed.rows[-1].ref_date == parsed.rows[-2].ref_date
    if dataset == Dataset.labour:
        assert [r.identifier for r in parsed.rows] == ["ALB", "ALB", "X01"]
    if dataset == Dataset.doing_business:
        assert len(parsed.rows) == 20
        assert "ERI" in parsed.identifiers
    if dataset == Dataset.corp_tax:
        assert len(parsed.rows) == 3


@pytest.mark.parametrize("dataset", Dataset)
def test_invalid_publisher(tmp_path, dataset):
    path = tmp_path / "input"
    path.write_bytes(b"not a publisher file")
    with pytest.raises(ImportProblem):
        parse(path, dataset, 2025)
    if dataset in (Dataset.household, Dataset.doing_business, Dataset.corp_tax):
        Workbook().save(path)
    elif dataset == Dataset.population:
        path.write_bytes(gzip.compress(b"Time,Variant\n"))
    elif dataset == Dataset.labour:
        path.write_bytes(b"ref_area,source\n")
    else:
        with ZipFile(path, "w") as z:
            z.writestr(f"API_{dataset.indicator}.csv", "\n" * 4 + "Country Name\n")
    with pytest.raises(ImportProblem, match="missing"):
        parse(path, dataset, 2025)


def test_invalid_values(tmp_path):
    with pytest.raises(ImportProblem, match="year"):
        parse(FILES / "population.csv.gz", Dataset.population, 1800)
    with pytest.raises(ImportProblem, match="indicator"):
        parse(FILES / "growth.zip", Dataset.gdp, None)
    path = tmp_path / "labour.csv"
    for value, key in [("NaN", "number"), ("bogus", "number")]:
        path.write_text((FILES / "labour.csv").read_text().replace("44.49", value))
        with pytest.raises(ImportProblem, match=key):
            parse(path, Dataset.labour, None)
    path.write_text(
        (FILES / "labour.csv").read_text().replace("X01,XA:8405,LAP", "X01,XA:8405,BAD")
    )
    with pytest.raises(ImportProblem, match="indicator"):
        parse(path, Dataset.labour, None)


@pytest.mark.parametrize("dataset", [Dataset.gdp, Dataset.population, Dataset.corp_tax])
def test_unpacked_limit(tmp_path, monkeypatch, dataset):
    path = tmp_path / "upload"
    path.write_bytes((FILES / DATA[dataset]).read_bytes())
    monkeypatch.setattr(readers, "LIMIT", 100)
    with pytest.raises(ImportProblem, match="unpacked_size"):
        parse(path, dataset, 2025)
    assert list(tmp_path.iterdir()) == [path]


def test_unpacked_boundary(tmp_path):
    path = tmp_path / "large.gz"
    with gzip.open(path, "wb") as stream:
        chunk = b"0" * 1_000_000
        for _ in range(300):
            stream.write(chunk)
        stream.write(b"1")
    with gzip.open(path, "rb") as source:
        reader = readers.LimitedReader(source)
        block = bytearray(1_000_000)
        for _ in range(300):
            assert reader.readinto(block) == len(block)
        assert list(tmp_path.iterdir()) == [path]
        with pytest.raises(ImportProblem, match="unpacked_size"):
            reader.readinto(block)


def test_late_indicator_and_missing_year_column(tmp_path):
    path = tmp_path / "input"
    start = "\n" * 4 + "Country Name,Country Code,Indicator Name,Indicator Code,"
    for years, key in [("2023,2024,2025", "indicator"), ("2023,,2025", "missing")]:
        with ZipFile(path, "w") as z:
            z.writestr(
                "API_NY.GDP.PCAP.CD.csv",
                start + years + "\n"
                "Canada,CAN,GDP,NY.GDP.PCAP.CD,1,2,3\n"
                "Australia,AUS,GDP,OTHER,4,5,6\n",
            )
        with pytest.raises(ImportProblem, match=key):
            parse(path, Dataset.gdp, None)


def test_household_dates_match(tmp_path):
    from datetime import datetime

    path = tmp_path / "dates.xlsx"
    book = Workbook()
    book.active.append(
        [
            "Country or area",
            "ISO Code",
            "Data source category",
            "Reference date (dd/mm/yyyy)",
            "Average household size (number of members)",
        ]
    )
    for date in [datetime(2015, 10, 19), "19/10/2015"]:
        book.active.append(["Afghanistan", "004", "DHS", date, 8.04])
    book.save(path)
    result = parse(path, Dataset.household, None)
    assert [r.ref_date for r in result.rows] == [1445212800] * 2


def test_non_spreadsheet_office_document(tmp_path):
    path = tmp_path / "document.docx"
    with ZipFile(path, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Override PartName="/word/document.xml" ContentType="application/'
            'vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        )
    with pytest.raises(ImportProblem, match="format"):
        parse(path, Dataset.corp_tax, None)


def test_password_protected_archive(tmp_path):
    path = tmp_path / "locked.zip"
    data = bytearray((FILES / "gdp.zip").read_bytes())
    # The central directory marks the API member as encrypted.
    with ZipFile(FILES / "gdp.zip") as archive:
        member = next(n for n in archive.namelist() if n.startswith("API_"))
    offset = data.index(b"PK\x01\x02")
    while data[offset + 46 : offset + 46 + len(member)] != member.encode():
        offset = data.index(b"PK\x01\x02", offset + 4)
    data[offset + 8] |= 1
    path.write_bytes(data)
    with pytest.raises(ImportProblem, match="format"):
        parse(path, Dataset.gdp, None)


def test_electricity_optional_values(tmp_path):
    path = tmp_path / "power.xlsx"
    book = load_workbook(FILES / "doing_business.xlsx")
    sheet = book["All Data"]
    sheet["AX5"] = "NA"
    sheet["BK6"] = "unavailable"
    sheet["AX8"] = 0
    book.save(path)

    parsed = parse(path, Dataset.doing_business, None)
    values = {(r.identifier, r.year, r.table): r.value for r in parsed.rows}
    assert len(values) == 18
    assert ("AFG", 2019, "wb_power_install") not in values
    assert values["AFG", 2019, "wb_power_price"] == 18
    assert ("AFG", 2018, "wb_power_price") not in values
    assert values["AFG", 2018, "wb_power_install"] == 2448.3
    assert values["BANG", 2019, "wb_power_install"] == 1745.8
    assert values["BANG", 2019, "wb_power_price"] == 9.7
    assert values["BANG", 2018, "wb_power_install"] == 0


def test_tax_optional_values(tmp_path):
    path = tmp_path / "tax.xlsx"
    book = Workbook()
    sheet = book.active
    sheet.title = "PRS Worksheet"
    sheet.append(["Country", "Tax Rate"])
    sheet.append(["Brunei", "0.1468"])
    sheet.append(["Missing", "#N/A"])
    sheet.append(["Blank", None])
    sheet.append(["Canada", 0.2614])
    sheet.append(["Zero", 0])
    book.save(path)

    parsed = parse(path, Dataset.corp_tax, None)
    assert parsed.rows_read == 5
    assert parsed.identifiers == {"Brunei", "Missing", "Blank", "Canada", "Zero"}
    assert [(r.identifier, r.value) for r in parsed.rows] == [
        ("Brunei", 0.1468),
        ("Canada", 0.2614),
        ("Zero", 0),
    ]
