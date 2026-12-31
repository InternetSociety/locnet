from pathlib import Path

from app.schemas.reference_data import Dataset, ImportProblem, Observation, ParsedFile

from .readers import optional_number, require, workbook


def parse(path: Path, dataset: Dataset, year: int | None) -> ParsedFile:
    result = ParsedFile(dataset)
    with workbook(path) as book:
        if "PRS Worksheet" not in book.sheetnames:
            raise ImportProblem("missing")
        rows = book["PRS Worksheet"].iter_rows(values_only=True)
        header = next(rows, ())
        require(header, "Country", "Tax Rate")
        country = header.index("Country")
        tax = header.index("Tax Rate")
        for row in rows:
            if not row[country] and row[tax] is None:
                continue
            name = str(row[country] or "").strip()
            result.record(name)
            value = optional_number(row[tax])
            if value is not None:
                result.rows.append(Observation(dataset.tables[0], name, value))
    return result
