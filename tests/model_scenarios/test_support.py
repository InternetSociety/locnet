import asyncio
import socket

import httpx
import pytest
import requests

from app.main import EXAMPLES_DIRECTORY
from app.repositories import DataRepository
from app.schemas.modeling import BuilderInput

from . import outside


async def test_replay_matches_requests():
    shape = {"type": "Feature", "properties": {"radius_m": 100}}
    calls = [
        {"method": "population", "arguments": {"iso_3": "BEN", "geojson": shape}, "answer": n}
        for n in (100, 101)
    ]
    service = outside.ReplayCoverage(calls)
    with pytest.raises(AssertionError, match="population"):
        await service.population("PER", shape)
    with pytest.raises(AssertionError, match="population"):
        await service.population("BEN", {"type": "Feature"})
    assert await service.population("BEN", shape) == 100
    assert await service.population("BEN", shape) == 101
    with pytest.raises(AssertionError, match="population"):
        await service.population("BEN", shape)


async def test_network_guard():
    with outside.offline():
        with pytest.raises(AssertionError, match="Network"):
            await asyncio.to_thread(requests.get, "https://example.invalid")
        async with httpx.AsyncClient() as client:
            with pytest.raises(AssertionError, match="Network"):
                await client.get("https://example.invalid")
        with pytest.raises(AssertionError, match="Network"):
            socket.getaddrinfo("example.invalid", 443)
        with socket.socket() as connection, pytest.raises(AssertionError, match="Network"):
            connection.connect(("127.0.0.1", 443))


@pytest.mark.parametrize("power_type", ["power_mains_int", "power_hybrid"])
async def test_missing_solar_record(database_session, power_type):
    path = EXAMPLES_DIRECTORY / "philippines_example.json"
    data = BuilderInput.model_validate_json(path.read_bytes())
    location = data.locations[0]
    location.households = 50
    location.power_type = power_type
    repository = DataRepository(database_session)
    latitude, longitude = round(location.latitude, 2), round(location.longitude, 2)
    stats = {"min_temp": 15, "avg_temp": 20, "max_temp": 25, "min_sun": 2}
    await repository.upsert_solar_cache(latitude, longitude, stats)
    solar = []
    if power_type == "power_hybrid":
        solar.append({"latitude": latitude, "longitude": longitude, "stats": stats})
    reason = "Network" if power_type == "power_hybrid" else "No recorded solar data"
    with pytest.raises(AssertionError, match=reason):
        await outside.replay(data, database_session, {"coverage": [], "solar": solar})


def test_command_rejects_unknown_examples_and_unsafe_databases(capsys):
    from . import __main__ as command

    with pytest.raises(SystemExit):
        command.parse_args(["record", "../missing"], "sqlite+aiosqlite:///scenario.db")
    assert "invalid choice" in capsys.readouterr().err
    for action in ("record", "expected"):
        with pytest.raises(SystemExit):
            command.parse_args([action, "benin_example"], "sqlite+aiosqlite:///runtime.db")
        assert "disposable database" in capsys.readouterr().err


def test_all_differences():
    from .test_scenarios import differences

    expected = {"a": [1, 2], "b": None, "c": 1.0}
    actual = {"a": [2, 1], "c": 1.0000000000000002, "d": None}
    assert differences(expected, expected) == []
    assert differences(expected, actual) == [
        "$.a[0] expected 1, got 2",
        "$.a[1] expected 2, got 1",
        "$.b expected null, got <missing>",
        "$.c expected 1.0, got 1.0000000000000002",
        "$.d expected <missing>, got null",
    ]
    assert differences([True], [1]) == ["$[0] expected true, got 1"]
    assert differences([{"x": 2}], []) == ["$[0].x expected 2, got <missing>"]
    assert differences([], [None]) == ["$[0] expected <missing>, got null"]
    assert differences({}, []) == ["$ expected {}, got []"]


@pytest.mark.parametrize("present", [None, "outside_data.json", "expected_output.json"])
def test_missing_scenario_files(tmp_path, present):
    from .test_scenarios import load_scenario

    example = tmp_path / "example.json"
    example.write_text("{}")
    folder = tmp_path / example.stem
    if present:
        folder.mkdir()
        (folder / present).write_text("{}")
    missing = "expected_output.json" if present == "outside_data.json" else "outside_data.json"
    with pytest.raises(FileNotFoundError) as exc:
        load_scenario(folder)
    assert exc.value.filename == str(folder / missing)


async def test_solar_refresh_preserves_earlier_lookup_at_same_coordinates(database_session):
    latitude, longitude = 9.3, 2.18
    source = outside.RecordingRepository(database_session)
    (seed,) = await source.get_solar_cache_records(latitude, longitude)
    assert seed["max_no_sun_days"] == 2.4
    # A later hybrid location needs monthly irradiance missing from the original seed.
    await source.get_solar_cache_records(latitude, longitude)
    refreshed = seed | {"max_no_sun_days": 2.35, "sun_jan": 4.0}
    await source.upsert_solar_cache(latitude, longitude, refreshed)
    replay = outside.ReplayRepository(database_session, source.solar)
    assert await replay.get_solar_cache_records(latitude, longitude) == [seed]
    assert await replay.get_solar_cache_records(latitude, longitude) == [refreshed]
    with pytest.raises(AssertionError, match="solar"):
        await replay.get_solar_cache_records(latitude, longitude)
