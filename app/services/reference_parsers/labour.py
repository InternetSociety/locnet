import csv
from pathlib import Path

from app.schemas.reference_data import Dataset, ImportProblem, Observation, ParsedFile

from .readers import integer, number, require


def parse(path: Path, dataset: Dataset, year: int | None) -> ParsedFile:
    result = ParsedFile(dataset)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        require(
            reader.fieldnames, "ref_area", "source", "indicator", "time", "obs_value", "obs_status"
        )
        for row in reader:
            if row["indicator"] != dataset.indicator:
                raise ImportProblem("indicator")
            if row["obs_status"] == "I":
                continue
            code = row["ref_area"]
            result.record(code)
            result.rows.append(
                Observation(dataset.tables[0], code, number(row["obs_value"]), integer(row["time"]))
            )
    return result
