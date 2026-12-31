"""Store a single raw upload per dataset alongside the runtime database."""

import asyncio
import fcntl
import hashlib
import os
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import BinaryIO

from pydantic import BaseModel, Field
from python_multipart import MultipartParser
from python_multipart.exceptions import MultipartParseError
from python_multipart.multipart import parse_options_header

from app.schemas.reference_data import Dataset, ImportProblem

MAX_UPLOAD_BYTES = 100_000_000


class PendingUpload(BaseModel):
    id: str
    filename: str
    label: str
    year: int | None
    checksum: str
    created: datetime
    selections: dict[str, str | None] = Field(default_factory=dict)


class _Parts:
    """Feed only file chunks to disk. Bound the other parts and headers."""

    def __init__(self, file: BinaryIO, boundary: bytes):
        self.file = file
        self.digest = hashlib.sha256()
        self.fields: dict[bytes, bytearray] = {}
        self.filename = ""
        self.name = b""
        self.header = bytearray()
        self.value = bytearray()
        self.complete = False
        self.parser = MultipartParser(
            boundary,
            {
                "on_header_field": self._field,
                "on_header_value": self._value,
                "on_header_end": self._header,
                "on_part_data": self._data,
                "on_part_end": self._end,
                "on_end": self._complete,
            },
        )

    def _field(self, data: bytes, start: int, end: int) -> None:
        self.header.extend(data[start:end])
        if len(self.header) > 1024:
            raise ImportProblem("format")

    def _value(self, data: bytes, start: int, end: int) -> None:
        self.value.extend(data[start:end])
        if len(self.value) > 8192:
            raise ImportProblem("format")

    def _header(self) -> None:
        if self.header.lower() == b"content-disposition":
            _, params = parse_options_header(bytes(self.value))
            self.name = params.get(b"name", b"")
            if self.name not in (b"file", b"year", b"label") or self.name in self.fields:
                raise ImportProblem("format")
            self.fields[self.name] = bytearray()
            if self.name == b"file":
                self.filename = Path(params.get(b"filename", b"").decode()).name
        self.header.clear()
        self.value.clear()

    def _data(self, data: bytes, start: int, end: int) -> None:
        if self.name == b"file":
            chunk = memoryview(data)[start:end]
            self.digest.update(chunk)
            self.file.write(chunk)
        elif self.name:
            field = self.fields[self.name]
            if len(field) + end - start > 4096:
                raise ImportProblem("label" if self.name == b"label" else "format")
            field.extend(data[start:end])
        else:
            raise ImportProblem("format")

    def _end(self) -> None:
        self.name = b""

    def _complete(self) -> None:
        self.complete = True

    def finish(self, dataset: Dataset, uid: str) -> PendingUpload:
        self.parser.finalize()
        if not self.complete or not self.filename:
            raise ImportProblem("format")
        label = self.fields.get(b"label", bytearray()).decode().strip()
        if not 1 <= len(label) <= 100:
            raise ImportProblem("label")
        year = None
        if dataset is Dataset.population:
            try:
                year = int(self.fields.get(b"year", b""))
            except ValueError as exc:
                raise ImportProblem("year") from exc
        return PendingUpload(
            id=uid,
            filename=self.filename,
            label=label,
            year=year,
            checksum=self.digest.hexdigest(),
            created=datetime.now(UTC),
        )


class UploadStore:
    def __init__(self, root: Path):
        self.root = root / "reference-uploads"

    def path(self, dataset: Dataset, upload: PendingUpload) -> Path:
        return self.root / dataset.name / (upload.id + ".upload")

    @contextmanager
    def _lock(self, dataset: Dataset) -> Iterator[Path]:
        folder = self.root / dataset.name
        if not folder.is_dir():
            raise ImportProblem("expired")
        fd = os.open(folder, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield folder / "current.json"
        finally:
            os.close(fd)

    @staticmethod
    def _current(meta: Path) -> PendingUpload | None:
        return PendingUpload.model_validate_json(meta.read_bytes()) if meta.exists() else None

    def _save(self, dataset: Dataset, upload: PendingUpload, *, replace: bool) -> None:
        with self._lock(dataset) as meta:
            old = self._current(meta)
            if not replace:
                # Another tab must not change the choices behind a displayed report.
                if not old or old.id != upload.id or old.selections:
                    raise ImportProblem("expired")
            temp = meta.with_suffix(".new")
            try:
                temp.write_text(upload.model_dump_json())
                temp.replace(meta)
            finally:
                temp.unlink(missing_ok=True)
            if replace and old:
                self.path(dataset, old).unlink(missing_ok=True)

    async def receive(
        self, dataset: Dataset, chunks: AsyncIterator[bytes], boundary: bytes
    ) -> PendingUpload:
        uid = uuid.uuid4().hex
        folder = self.root / dataset.name
        await asyncio.to_thread(folder.mkdir, mode=0o700, parents=True, exist_ok=True)
        path = folder / (uid + ".upload")
        file = await asyncio.to_thread(path.open, "xb")
        published = False
        try:
            parts = _Parts(file, boundary)
            async for chunk in chunks:
                for pos in range(0, len(chunk), 65536):
                    await asyncio.to_thread(parts.parser.write, chunk[pos : pos + 65536])
            upload = parts.finish(dataset, uid)
            await asyncio.to_thread(file.close)
            await asyncio.to_thread(self._save, dataset, upload, replace=True)
            published = True
            return upload
        except (MultipartParseError, UnicodeError) as exc:
            raise ImportProblem("format") from exc
        finally:
            await asyncio.to_thread(file.close)
            if not published:
                await asyncio.to_thread(path.unlink, missing_ok=True)

    def _get(self, dataset: Dataset, upload_id: str, discard: bool) -> PendingUpload:
        with self._lock(dataset) as meta:
            current = self._current(meta)
            if (
                not current
                or current.id != upload_id
                or datetime.now(UTC) - current.created >= timedelta(days=1)
            ):
                raise ImportProblem("expired")
            if discard:
                meta.unlink()
                self.path(dataset, current).unlink(missing_ok=True)
            return current

    async def load(self, dataset: Dataset, upload_id: str) -> PendingUpload:
        return await asyncio.to_thread(self._get, dataset, upload_id, False)

    async def save_choices(self, dataset: Dataset, upload: PendingUpload) -> None:
        await asyncio.to_thread(self._save, dataset, upload, replace=False)

    async def discard(self, dataset: Dataset, upload_id: str) -> None:
        await asyncio.to_thread(self._get, dataset, upload_id, True)

    def _expire(self, now: datetime) -> None:
        for dataset in Dataset:
            if not (self.root / dataset.name).is_dir():
                continue
            with self._lock(dataset) as meta:
                current = self._current(meta)
                if current and now - current.created >= timedelta(hours=24):
                    self.path(dataset, current).unlink(missing_ok=True)
                    meta.unlink()
                for path in meta.parent.glob("*.upload"):
                    try:
                        if now.timestamp() - path.stat().st_mtime >= 86400:
                            path.unlink(missing_ok=True)
                    except FileNotFoundError:
                        # An interrupted request removed its own partial upload.
                        continue

    async def expire(self, now: datetime) -> None:
        await asyncio.to_thread(self._expire, now)

    async def cleanup_loop(self) -> None:
        while True:
            await self.expire(datetime.now(UTC))
            await asyncio.sleep(60)
