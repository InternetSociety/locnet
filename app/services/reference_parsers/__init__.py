import csv
import gzip
import zlib
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from openpyxl.utils.exceptions import InvalidFileException

from app.schemas.reference_data import Dataset, ImportProblem, ParsedFile

from . import doing_business, households, labour, population, tax, world_bank


def parse(path: Path, dataset: Dataset, year: int | None) -> ParsedFile:
    parser = {
        Dataset.gdp: world_bank.parse,
        Dataset.pop_growth: world_bank.parse,
        Dataset.inflation: world_bank.parse,
        Dataset.doing_business: doing_business.parse,
        Dataset.population: population.parse,
        Dataset.household: households.parse,
        Dataset.labour: labour.parse,
        Dataset.corp_tax: tax.parse,
    }[dataset]
    try:
        result = parser(path, dataset, year)
    except (
        BadZipFile,
        gzip.BadGzipFile,
        zlib.error,
        csv.Error,
        InvalidFileException,
        ParseError,
        ValueError,
        EOFError,
        IndexError,
        KeyError,
        OverflowError,
    ) as exc:
        raise ImportProblem("format") from exc
    if not result.rows:
        raise ImportProblem("no_values")
    return result
