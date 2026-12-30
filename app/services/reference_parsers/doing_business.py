from pathlib import Path

from app.schemas.reference_data import Dataset, ImportProblem, Observation, ParsedFile

from .readers import integer, number, require, workbook


def parse(path: Path, dataset: Dataset, year: int | None) -> ParsedFile:
    result = ParsedFile(dataset)
    with workbook(path) as book:
        if "All Data" not in book.sheetnames:
            raise ImportProblem("missing")
        rows = book["All Data"].iter_rows(min_row=3, values_only=True)
        topics = next(rows, ())
        header = next(rows, ())
        require(header, "Country code", "DB Year")
        code = header.index("Country code")
        date = header.index("DB Year")
        columns = {}
        topic = None
        for i, label in enumerate(header):
            topic = topics[i] or topic
            if topic == "Getting electricity":
                if label == "Cost (% of income per capita)":
                    columns["wb_power_install"] = i
                elif str(label).startswith("Price of electricity (US cents per kWh)"):
                    columns["wb_power_price"] = i
        if len(columns) != 2:
            raise ImportProblem("missing")
        for row in rows:
            if not any(row) or str(row[code]).startswith("Note:"):
                continue
            key = str(row[code] or "").strip()
            result.record(key)
            y = integer(row[date]) - 1
            for table, index in columns.items():
                cell = row[index]
                if cell in (None, "", "No Practice"):
                    continue
                result.rows.append(Observation(table, key, number(cell), y))
    return result
