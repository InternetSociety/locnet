"""Outside data at the model's coverage and solar-cache boundaries."""

from contextlib import contextmanager
from unittest.mock import patch

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import DataRepository
from app.schemas.modeling import BuilderInput, ModelerOutput
from app.services.geospatial import GeospatialClient
from app.services.modeling import modeler


@contextmanager
def offline():
    def blocked(*args, **kwargs):
        raise AssertionError("Network request during offline model replay")

    with (
        patch("requests.Session.send", blocked),
        patch("httpx.AsyncClient.send", blocked),
        patch("httpx.Client.send", blocked),
        patch("socket.getaddrinfo", blocked),
        patch("socket.socket.connect", blocked),
        patch("socket.socket.connect_ex", blocked),
    ):
        yield


class ReplayCoverage:
    def __init__(self, calls):
        self.remaining = list(calls)

    def answer(self, method, **arguments):
        for index, call in enumerate(self.remaining):
            if call["method"] == method and call["arguments"] == arguments:
                return self.remaining.pop(index)["answer"]
        raise AssertionError(f"No recorded {method} answer for {arguments}")

    async def viewshed(self, **arguments):
        return self.answer("viewshed", **arguments)

    async def land_cover_fractions(self, geojson):
        return self.answer("land_cover_fractions", geojson=geojson)

    async def population(self, iso_3, geojson):
        return self.answer("population", iso_3=iso_3, geojson=geojson)


class ReplayRepository(DataRepository):
    def __init__(self, session, solar):
        super().__init__(session)
        self.remaining = list(solar)

    async def get_solar_cache_records(self, latitude, longitude):
        for index, row in enumerate(self.remaining):
            if (row["latitude"], row["longitude"]) == (latitude, longitude):
                self.remaining.pop(index)
                # Upsert retains existing monthly values when a recorded month is null.
                await self.session.execute(text("DELETE FROM Solar_cache"))
                await self.upsert_solar_cache(latitude, longitude, row["stats"])
                return await super().get_solar_cache_records(latitude, longitude)
        raise AssertionError(f"No recorded solar data for {latitude}, {longitude}")


async def replay(data: BuilderInput, session: AsyncSession, outside: dict) -> ModelerOutput:
    with offline():
        repository = ReplayRepository(session, outside["solar"])
        return await modeler(data, repository, ReplayCoverage(outside["coverage"]))


class RecordingCoverage:
    def __init__(self, client: GeospatialClient):
        self.client = client
        self.calls = []

    async def capture(self, method, **arguments):
        answer = await method(**arguments)
        self.calls.append({"method": method.__name__, "arguments": arguments, "answer": answer})
        return answer

    async def viewshed(self, **arguments):
        return await self.capture(self.client.viewshed, **arguments)

    async def land_cover_fractions(self, geojson):
        return await self.capture(self.client.land_cover_fractions, geojson=geojson)

    async def population(self, iso_3, geojson):
        return await self.capture(self.client.population, iso_3=iso_3, geojson=geojson)


class RecordingRepository(DataRepository):
    """Keep each lookup before another location can refresh the same cache row."""

    def __init__(self, session):
        super().__init__(session)
        self.solar = []

    async def get_solar_cache_records(self, latitude, longitude):
        rows = await super().get_solar_cache_records(latitude, longitude)
        stats = rows[0] if rows else None
        self.solar.append({"latitude": latitude, "longitude": longitude, "stats": stats})
        return rows

    async def upsert_solar_cache(self, latitude, longitude, solar_stats):
        # A NASA response replaces the missing or incomplete record for this lookup.
        await super().upsert_solar_cache(latitude, longitude, solar_stats)
        (self.solar[-1]["stats"],) = await super().get_solar_cache_records(latitude, longitude)


async def record(data: BuilderInput, session: AsyncSession) -> dict:
    repository = RecordingRepository(session)
    async with GeospatialClient.from_config() as client:
        client.viewshed_cache = None
        coverage = RecordingCoverage(client)
        await modeler(data, repository, coverage)

    if any(row["stats"] is None for row in repository.solar):
        raise ValueError("Missing solar record")
    return {"coverage": coverage.calls, "solar": repository.solar}
