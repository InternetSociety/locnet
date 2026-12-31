from collections.abc import Mapping
from typing import Any, cast

from sqlalchemy import text
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

SOLAR_CACHE_COLUMNS = (
    "min_sun",
    "max_no_sun_days",
    "annual_no_sun_days",
    "avg_temp",
    "min_temp",
    "max_temp",
    "sun_jan",
    "sun_feb",
    "sun_mar",
    "sun_apr",
    "sun_may",
    "sun_jun",
    "sun_jul",
    "sun_aug",
    "sun_sep",
    "sun_oct",
    "sun_nov",
    "sun_dec",
)


class DataRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def fetch_all(
        self,
        sql_query: str,
        parameters: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        result = await self.session.execute(text(sql_query), parameters or {})
        return [dict(row) for row in result.mappings().all()]

    async def reference_values(self, table: str, iso_3: str | None = None) -> dict[str, float]:
        where = "WHERE iso_3=:code" if iso_3 else ""
        if table == "unpop":
            sql = f"""SELECT iso_3, SUM(CASE WHEN age_start < 10 OR age_start >= 80
                THEN people ELSE 0 END)*100.0/SUM(people) AS value FROM unpop {where}
                GROUP BY iso_3"""
        elif table == "damodaran_corp_tax":
            sql = f"SELECT iso_3,corp_tax_rate AS value FROM damodaran_corp_tax {where}"
        else:
            if table == "un_hh_size":
                column, order = "avg_size", "ref_date DESC,id"
            elif table in (
                "wb_gdp_cap",
                "wb_pop_growth",
                "imf_inf",
                "wb_power_price",
                "wb_power_install",
                "ilo_labour_share",
            ):
                column, order = "value", "year DESC"
            else:
                raise ValueError("Unknown reference table")
            sql = f"""SELECT iso_3,value FROM (
                SELECT iso_3,{column} AS value,
                row_number() OVER (PARTITION BY iso_3 ORDER BY {order}) AS position
                FROM {table} {where}) WHERE position=1"""
        rows = await self.fetch_all(sql, {"code": iso_3})
        return {r["iso_3"]: r["value"] for r in rows if r["value"] is not None}

    async def network_types_for_family(self, family: str) -> set[str]:
        result = await self.session.scalars(
            text("SELECT network_type FROM technology WHERE technology = :family"),
            {"family": family},
        )
        return set(result)

    async def get_solar_cache_records(
        self,
        latitude: float,
        longitude: float,
    ) -> list[dict[str, Any]]:
        result = await self.session.execute(
            text(
                """
                SELECT min_sun, max_no_sun_days, annual_no_sun_days, avg_temp,
                       min_temp, max_temp, sun_jan, sun_feb, sun_mar, sun_apr,
                       sun_may, sun_jun, sun_jul, sun_aug, sun_sep, sun_oct,
                       sun_nov, sun_dec
                FROM Solar_cache
                WHERE latitude = :latitude AND longitude = :longitude
                """
            ),
            {"latitude": latitude, "longitude": longitude},
        )
        return [dict(row) for row in result.mappings().all()]

    async def upsert_solar_cache(
        self,
        latitude: float,
        longitude: float,
        solar_stats: Mapping[str, float | None],
    ) -> None:
        values = {
            "latitude": latitude,
            "longitude": longitude,
            **{column: solar_stats.get(column) for column in SOLAR_CACHE_COLUMNS},
        }
        async with self.session.begin_nested():
            updated = cast(
                CursorResult[Any],
                await self.session.execute(
                    text(
                        """
                        UPDATE Solar_cache
                        SET min_sun = :min_sun,
                            max_no_sun_days = :max_no_sun_days,
                            annual_no_sun_days = :annual_no_sun_days,
                            avg_temp = :avg_temp,
                            min_temp = :min_temp,
                            max_temp = :max_temp,
                            sun_jan = COALESCE(:sun_jan, sun_jan),
                            sun_feb = COALESCE(:sun_feb, sun_feb),
                            sun_mar = COALESCE(:sun_mar, sun_mar),
                            sun_apr = COALESCE(:sun_apr, sun_apr),
                            sun_may = COALESCE(:sun_may, sun_may),
                            sun_jun = COALESCE(:sun_jun, sun_jun),
                            sun_jul = COALESCE(:sun_jul, sun_jul),
                            sun_aug = COALESCE(:sun_aug, sun_aug),
                            sun_sep = COALESCE(:sun_sep, sun_sep),
                            sun_oct = COALESCE(:sun_oct, sun_oct),
                            sun_nov = COALESCE(:sun_nov, sun_nov),
                            sun_dec = COALESCE(:sun_dec, sun_dec)
                        WHERE latitude = :latitude AND longitude = :longitude
                        """
                    ),
                    values,
                ),
            )
            if updated.rowcount:
                return

            columns = ", ".join(("latitude", "longitude", *SOLAR_CACHE_COLUMNS))
            parameters = ", ".join(
                (
                    ":latitude",
                    ":longitude",
                    *(f":{column}" for column in SOLAR_CACHE_COLUMNS),
                )
            )
            await self.session.execute(
                text(f"INSERT INTO Solar_cache ({columns}) VALUES ({parameters})"),
                values,
            )
