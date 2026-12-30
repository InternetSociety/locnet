import csv
import gzip
from pathlib import Path

from app.schemas.reference_data import Dataset, ImportProblem, Observation, ParsedFile

from .readers import integer, number, require, text_stream


def parse(path: Path, dataset: Dataset, year: int | None) -> ParsedFile:
    result = ParsedFile(dataset)
    with gzip.open(path, "rb") as raw, text_stream(raw) as stream:
        reader = csv.reader(stream, strict=True)
        header = next(reader, [])
        fields = (
            "Variant",
            "LocTypeName",
            "Time",
            "ISO3_code",
            "AgeGrpStart",
            "AgeGrpSpan",
            "PopTotal",
        )
        require(header, *fields)
        variant, kind, time, iso, start, span, total = map(header.index, fields)
        for row in reader:
            if (
                row[variant] != "Medium"
                or row[kind] != "Country/Area"
                or integer(row[time]) != year
            ):
                continue
            code = row[iso]
            result.record(code)
            first = integer(row[start])
            width = integer(row[span])
            last = None if width == -1 else first + width - 1
            result.rows.append(
                Observation(
                    dataset.tables[0], code, round(number(row[total]) * 1000), year, first, last
                )
            )
    if not result.rows:
        raise ImportProblem("year")
    return result
