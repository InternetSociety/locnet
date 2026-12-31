import csv
from pathlib import Path
from zipfile import ZipFile

from app.schemas.reference_data import Dataset, ImportProblem, Observation, ParsedFile

from .readers import check_archive, integer, number, text_stream


def parse(path: Path, dataset: Dataset, year: int | None) -> ParsedFile:
    result = ParsedFile(dataset)
    with ZipFile(path) as archive:
        check_archive(archive)
        files = [n for n in archive.namelist() if n.startswith("API_") and n.endswith(".csv")]
        if len(files) != 1:
            raise ImportProblem("format")
        if not files[0].startswith("API_" + dataset.indicator):
            raise ImportProblem("indicator")
        with archive.open(files[0]) as raw, text_stream(raw) as stream:
            for _ in range(4):
                stream.readline()
            reader = csv.reader(stream, strict=True)
            header = next(reader, [])
            if header[:4] != ["Country Name", "Country Code", "Indicator Name", "Indicator Code"]:
                raise ImportProblem("missing")
            columns = header[4:]
            if columns and not columns[-1]:
                columns.pop()
            if not columns or not all(columns):
                raise ImportProblem("missing")
            years = [integer(v) for v in columns]
            for row in reader:
                if not row:
                    continue
                if len(row) < 4 + len(years):
                    raise ImportProblem("missing")
                if row[3] != dataset.indicator:
                    raise ImportProblem("indicator")
                result.record(row[1])
                for index, y in enumerate(years, 4):
                    if row[index]:
                        result.rows.append(
                            Observation(dataset.tables[0], row[1], number(row[index]), y)
                        )
    return result
