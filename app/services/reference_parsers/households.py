from datetime import UTC, datetime
from pathlib import Path

from app.schemas.reference_data import Dataset, ImportProblem, Observation, ParsedFile

from .readers import integer, number, workbook

HEADER = (
    "Country or area",
    "ISO Code",
    "Data source category",
    "Reference date (dd/mm/yyyy)",
    "Average household size (number of members)",
)


def parse(path: Path, dataset: Dataset, year: int | None) -> ParsedFile:
    result = ParsedFile(dataset)
    with workbook(path) as book:
        for sheet in book:
            rows = sheet.iter_rows(values_only=True)
            if not any(row[:5] == HEADER for row in rows):
                continue
            for row in rows:
                if not any(row[:5]) or row[4] == "..":
                    continue
                key = str(integer(row[1]))
                result.record(key)
                date = row[3]
                if not isinstance(date, datetime):
                    date = datetime.strptime(str(date), "%d/%m/%Y")
                result.rows.append(
                    Observation(
                        dataset.tables[0],
                        key,
                        number(row[4]),
                        ref_date=int(date.replace(tzinfo=UTC).timestamp()),
                        data_source=str(row[2]),
                    )
                )
            return result
    raise ImportProblem("missing")
