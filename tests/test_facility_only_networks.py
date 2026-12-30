import json
from unittest.mock import patch
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.config import settings
from app.main import EXAMPLES_DIRECTORY
from app.repositories import UserRepository
from app.schemas.modeling import ModelerAPIOutput
from app.services.users import UserService

FACILITY = "Public Access Facility"
WIFI = "ISM Wi-Fi 2.4 GHz"
MESSAGE = "A network needs at least one access technology other than a Public Access Facility."


@pytest.fixture(params=["/api/modeler", "/web/api/modeler"])
async def submit(request, client, database_session):
    if request.param == "/api/modeler":
        service = UserService(UserRepository(database_session))
        user = await service.create_user("builder@example.com", uuid4().hex)
        issued = await service.enable_api_access(user.id)
        headers = {"Authorization": f"Bearer {issued.token}"}
    else:
        page = await client.get("/")
        headers = {"X-CSRF-Token": page.cookies[settings.csrf_cookie_name]}

    async def post(locations, **overrides):
        payload = json.loads((EXAMPLES_DIRECTORY / "indonesia_example.json").read_text())
        template = payload["locations"][0]
        payload["locations"] = [
            {
                **template,
                "location_name": f"Location {index}",
                "network_type": names,
                "sectors": counts,
            }
            for index, (names, counts) in enumerate(locations, start=1)
        ]
        return await client.post(request.param, headers=headers, json=payload | overrides)

    return post


@pytest.fixture
def model():
    with (
        patch("app.routers.builder.modeler") as modeler,
        patch("httpx.AsyncHTTPTransport.handle_async_request") as geospatial,
        patch("requests.Session.send") as solar,
    ):
        modeler.return_value = ModelerAPIOutput(detailed_results=[{"result": "model ran"}])
        yield modeler
        geospatial.assert_not_called()
        solar.assert_not_called()


@pytest.mark.parametrize(
    "locations",
    [
        [([FACILITY], [1])],
        [([FACILITY], [2]), ([FACILITY], [3])],
        [([FACILITY], [1]), ([], [])],
        [([FACILITY, WIFI], [1])],
        [([FACILITY], [0])],
    ],
)
async def test_rejects_only_counted_facilities_before_modelling(submit, model, locations):
    response = await submit(locations)
    assert response.status_code == 400
    assert response.json() == {"detail": MESSAGE}
    model.assert_not_called()


async def test_facility_error_precedes_insufficient_population(submit, model):
    response = await submit([([FACILITY], [1])], total_potential_users=1, businesses=100)
    assert response.status_code == 400
    assert response.json() == {"detail": MESSAGE}
    model.assert_not_called()


async def test_facility_is_identified_by_reference_family(submit, model, database_session):
    await database_session.execute(
        text("UPDATE technology SET network_type = :name WHERE technology = :family"),
        {"name": "Renamed facility", "family": "PAF"},
    )
    response = await submit([(["Renamed facility"], [1])])
    assert response.status_code == 400
    assert response.json() == {"detail": MESSAGE}
    model.assert_not_called()


@pytest.mark.parametrize(
    "locations",
    [
        [([FACILITY, WIFI], [1, 1])],
        [([FACILITY], [1]), ([WIFI], [1])],
        [([WIFI], [1]), ([FACILITY], [1])],
        [([FACILITY, "Unknown technology"], [1, 1])],
        [([WIFI, FACILITY], [1])],
        [([FACILITY], [])],
        [([], [])],
        [],
    ],
)
async def test_other_networks_reach_model_unchanged(submit, model, locations):
    response = await submit(locations)
    assert response.status_code == 200
    assert response.json()["detailed_results"] == [{"result": "model ran"}]
    model.assert_awaited_once()
    submitted = model.await_args.args[0]
    assert [(loc.network_type, loc.sectors) for loc in submitted.locations] == locations
