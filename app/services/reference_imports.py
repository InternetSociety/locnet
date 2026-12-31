import asyncio
from collections import defaultdict
from dataclasses import replace
from datetime import UTC, datetime

from app.repositories.reference_data import ReferenceRepository
from app.schemas.reference_data import (
    Dataset,
    ImportEntry,
    ImportProblem,
    ImportReport,
    MappingRequest,
    Observation,
    ParsedFile,
    TableStats,
    TableSummary,
)
from app.services.reference_data import default_value
from app.services.reference_parsers import parse
from app.services.reference_uploads import PendingUpload, UploadStore


def _retain(table: str, rows: list[Observation]) -> list[Observation]:
    limits = {
        "wb_gdp_cap": 4,
        "wb_pop_growth": 4,
        "imf_inf": 6,
        "wb_power_price": 6,
        "wb_power_install": 11,
        "ilo_labour_share": 1,
    }
    if table not in limits or not rows:
        return rows
    latest = max(r.year for r in rows if r.year is not None)
    return [r for r in rows if r.year is not None and r.year > latest - limits[table]]


def _proposed(table: str, rows: list[Observation]) -> dict[str, float]:
    grouped = defaultdict(list)
    for row in rows:
        grouped[row.identifier].append(row)
    values = {}
    for code, items in grouped.items():
        if table == "unpop":
            total = sum(r.value for r in items)
            if total:
                non_users = sum(
                    r.value
                    for r in items
                    if r.age_start is not None and (r.age_start < 10 or r.age_start >= 80)
                )
                values[code] = non_users * 100 / total
        else:
            # max keeps the first survey when several share the latest date.
            values[code] = max(
                items, key=lambda r: r.ref_date if r.ref_date is not None else r.year or 0
            ).value
    return values


def _years(rows: list[Observation]) -> list[int]:
    years = [r.year for r in rows if r.year is not None]
    years.extend(
        datetime.fromtimestamp(r.ref_date, UTC).year for r in rows if r.ref_date is not None
    )
    return [min(years), max(years)] if years else []


class ReferenceImportService:
    def __init__(self, repository: ReferenceRepository, uploads: UploadStore):
        self.repository = repository
        self.uploads = uploads

    async def review(
        self, dataset: Dataset, upload: PendingUpload
    ) -> MappingRequest | ImportReport:
        try:
            parsed = await asyncio.to_thread(
                parse, self.uploads.path(dataset, upload), dataset, upload.year
            )
        except FileNotFoundError as exc:
            raise ImportProblem("expired") from exc
        return await self.preview(parsed, upload.selections)

    async def preview(
        self, parsed: ParsedFile, selections: dict[str, str | None]
    ) -> MappingRequest | ImportReport:
        countries = await self.repository.countries()
        codes = {c.iso_3 for c in countries}
        dataset = parsed.dataset
        if dataset is Dataset.household:
            direct = {
                str(int(c.iso_code)): c.iso_3
                for c in countries
                if c.iso_code and c.iso_code.strip().isdecimal()
            }
        elif dataset is Dataset.corp_tax:
            direct = {c.name: c.iso_3 for c in countries}
        else:
            direct = {c: c for c in codes}
        lookup: dict[str, str | None] = {**direct, **await self.repository.aliases(dataset)}
        unknown = sorted(
            k
            for k in parsed.identifiers
            if k not in lookup or (lookup[k] is not None and lookup[k] not in codes)
        )
        if any(
            k not in selections or (selections[k] is not None and selections[k] not in codes)
            for k in unknown
        ):
            return MappingRequest(unknown, countries)
        pending = {k: selections[k] for k in unknown}
        lookup.update(pending)
        matched = sum(lookup[k] is not None for k in parsed.identifiers)
        result = ImportReport(
            parsed.rows_read, matched, len(parsed.identifiers) - matched, {}, [], pending
        )
        for table in dataset.tables:
            rows = _retain(
                table,
                [
                    replace(r, identifier=code)
                    for r in parsed.rows
                    if r.table == table and (code := lookup[r.identifier])
                ],
            )
            if table != "un_hh_size" and len(
                {(r.identifier, r.year, r.age_start) for r in rows}
            ) != len(rows):
                raise ImportProblem("format")
            before = await self.repository.reference_values(table)
            after = _proposed(table, rows)
            gdp = (
                await self.repository.reference_values("wb_gdp_cap")
                if table == "wb_power_install"
                else {}
            )
            changed = sum(
                (code in before) != (code in after)
                or default_value(table, before.get(code), gdp.get(code))
                != default_value(table, after.get(code), gdp.get(code))
                for code in codes
            )
            result.tables[table] = TableSummary(
                _years(rows), len(rows), len(after), len(codes) - len(after), changed
            )
            result.rows.extend(rows)
        if not result.rows:
            raise ImportProblem("no_values")
        return result

    async def map_places(
        self, dataset: Dataset, upload_id: str, selections: dict[str, str | None]
    ) -> MappingRequest | ImportReport:
        upload = await self.uploads.load(dataset, upload_id)
        upload.selections = selections
        result = await self.review(dataset, upload)
        if isinstance(result, ImportReport):
            upload.selections = result.selections
            await self.uploads.save_choices(dataset, upload)
        return result

    async def confirm(self, dataset: Dataset, upload_id: str, email: str) -> None:
        upload = await self.uploads.load(dataset, upload_id)
        result = await self.review(dataset, upload)
        if isinstance(result, MappingRequest):
            raise ImportProblem("missing")
        entry = ImportEntry(
            dataset=dataset.title,
            label=upload.label,
            imported_at=datetime.now(UTC),
            email=email,
            filename=upload.filename,
            checksum=upload.checksum,
            stats={k: TableStats(rows=s.rows, years=s.years) for k, s in result.tables.items()},
        )
        # Claim this exact upload once before writing. The request owns commit/rollback.
        await self.uploads.discard(dataset, upload_id)
        await self.repository.replace(dataset, result.rows, result.selections, entry)

    async def cancel(self, dataset: Dataset, upload_id: str) -> None:
        await self.uploads.discard(dataset, upload_id)

    async def releases(self) -> dict[Dataset, list[ImportEntry]]:
        history = await self.repository.history()
        return {d: [e for e in history if e.dataset == d.title] for d in Dataset}
