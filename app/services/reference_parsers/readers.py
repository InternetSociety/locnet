"""Bound decompression and decode publisher fields without extracting files."""

import io
import math
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from zipfile import ZipFile

from openpyxl import Workbook, load_workbook

from app.schemas.reference_data import ImportProblem

LIMIT = 300_000_000


class LimitedReader(io.RawIOBase):
    def __init__(self, stream: io.Reader[bytes]):
        self.stream = stream
        self.remaining = LIMIT

    def readable(self) -> bool:
        return True

    def readinto(self, buffer):
        data = self.stream.read(min(len(buffer), self.remaining + 1))
        self.remaining -= len(data)
        if self.remaining < 0:
            raise ImportProblem("unpacked_size")
        buffer[: len(data)] = data
        return len(data)


def text_stream(stream: io.Reader[bytes]) -> io.TextIOWrapper:
    return io.TextIOWrapper(
        io.BufferedReader(LimitedReader(stream)), encoding="utf-8-sig", newline=""
    )


def check_archive(archive: ZipFile) -> None:
    if any(member.flag_bits & 1 for member in archive.infolist()):
        raise ImportProblem("format")
    if sum(member.file_size for member in archive.infolist()) > LIMIT:
        raise ImportProblem("unpacked_size")


@contextmanager
def workbook(path: Path) -> Iterator[Workbook]:
    with ZipFile(path) as archive:
        check_archive(archive)
        remaining = LIMIT
        for member in archive.infolist():
            with archive.open(member) as stream:
                while chunk := stream.read(min(65536, remaining + 1)):
                    remaining -= len(chunk)
                    if remaining < 0:
                        raise ImportProblem("unpacked_size")
    with path.open("rb") as source:
        try:
            book = load_workbook(source, read_only=True, data_only=True, keep_links=False)
        except OSError as exc:
            # openpyxl uses IOError for Office packages without a workbook part.
            if exc.errno is not None:
                raise
            raise ImportProblem("format") from exc
        try:
            yield book
        finally:
            book.close()


def number(value: object) -> float:
    try:
        result = float(str(value))
    except ValueError as exc:
        raise ImportProblem("number") from exc
    if not math.isfinite(result):
        raise ImportProblem("number")
    return result


def optional_number(value: object) -> float | None:
    """Electricity and tax workbooks use nonnumeric text for missing values."""
    if value is None:
        return None
    try:
        return number(value)
    except ImportProblem:
        if isinstance(value, str):
            return None
        raise


def integer(value: object) -> int:
    result = number(value)
    if not result.is_integer():
        raise ImportProblem("number")
    return int(result)


def require(header, *fields: str) -> None:
    if not header or not set(fields).issubset(header):
        raise ImportProblem("missing")
