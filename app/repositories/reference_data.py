import json

from sqlalchemy import text

from app.repositories.data import DataRepository
from app.schemas.reference_data import Country, Dataset, ImportEntry, Observation


class ReferenceRepository(DataRepository):
    async def countries(self) -> list[Country]:
        rows = await self.fetch_all("SELECT iso_3,name,iso_code FROM countries ORDER BY name")
        return [Country(**row) for row in rows]

    async def aliases(self, dataset: Dataset) -> dict[str, str | None]:
        rows = await self.fetch_all(
            "SELECT identifier,iso_3 FROM country_alias WHERE dataset=:name",
            {"name": dataset.title},
        )
        return {r["identifier"]: r["iso_3"] or None for r in rows}

    async def history(self) -> list[ImportEntry]:
        rows = await self.fetch_all("SELECT * FROM reference_data_import ORDER BY id DESC")
        for row in rows:
            row["stats"] = json.loads(row["stats"])
        return [ImportEntry.model_validate(row) for row in rows]

    async def replace(
        self,
        dataset: Dataset,
        rows: list[Observation],
        selections: dict[str, str | None],
        entry: ImportEntry,
    ) -> None:
        # Identifiers come exclusively from Dataset. Values are always bound.
        for table in dataset.tables:
            await self.session.execute(text(f"DELETE FROM {table}"))
            fields = {
                "unpop": "age_start, age_end, people",
                "un_hh_size": "data_source, ref_date, avg_size",
                "damodaran_corp_tax": "corp_tax_rate",
            }.get(table, "year, value")
            columns = ["iso_3", *fields.split(", ")]
            params = ", ".join(":" + col for col in columns)
            batch = []
            for row in rows:
                if row.table != table:
                    continue
                item = {"iso_3": row.identifier, columns[-1]: row.value}
                for key in columns[1:-1]:
                    item[key] = getattr(row, key)
                batch.append(item)
            if batch:
                await self.session.execute(
                    text(f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({params})"), batch
                )
        if selections:
            await self.session.execute(
                text("""INSERT INTO country_alias(dataset,identifier,iso_3)
                VALUES(:dataset,:identifier,:code)
                ON CONFLICT(dataset,identifier) DO UPDATE SET iso_3=excluded.iso_3"""),
                [dict(dataset=dataset.title, identifier=k, code=v) for k, v in selections.items()],
            )
        data = entry.model_dump(mode="json")
        data["stats"] = json.dumps(data["stats"])
        await self.session.execute(
            text("""INSERT INTO reference_data_import
            (dataset,label,imported_at,email,filename,checksum,stats)
            VALUES (:dataset,:label,:imported_at,:email,:filename,:checksum,:stats)"""),
            data,
        )
