"""Invalid networks submitted directly to the financial model."""

import json

import pytest
from fastapi import HTTPException

from app.schemas.modeling import BuilderInput
from app.services.modeling import calculate_access_users_supported

from . import EXAMPLES, SCENARIOS
from .outside import replay


def test_unsupported_access_family():
    # Coverage rejects unknown families before modeler can pass one to this helper.
    with pytest.raises(ValueError) as error:
        calculate_access_users_supported(
            technology_family="Unknown",
            population_covered=100,
            ue_per_sector=30,
            sectors=1,
            household_size=4,
            sector_mbps=100,
            user_final_year_peak_mbps=1,
        )
    assert str(error.value) == "Unsupported access technology family: Unknown"


@pytest.fixture
def submit(database_session):
    async def run(location, model):
        payload = json.loads((EXAMPLES / "indonesia_example.json").read_bytes())
        payload["locations"][0].update(location)
        data = BuilderInput.model_validate(payload | model)
        outside = json.loads((SCENARIOS / "indonesia_example" / "outside_data.json").read_bytes())
        await replay(data, database_session, outside)

    return run


@pytest.mark.parametrize(
    "location, model, message",
    [
        ({}, {"year_1_traffic": 0}, "Final-year peak traffic per user must be greater than zero"),
        (
            {},
            {"mains_power_installation_cost": -1_000_000_000},
            "System CapEx must be greater than zero",
        ),
        ({"sectors": [0]}, {}, "The supplied network configuration does not cover any users"),
    ],
)
async def test_invalid_model_values(submit, location, model, message):
    with pytest.raises(ValueError) as error:
        await submit(location, model)
    assert str(error.value) == message


TOWER_ERROR = "Tower height and tower operating expense are required at Location 1."


@pytest.mark.parametrize(
    "location, model, status, detail",
    [
        ({"tower_height": None}, {}, 422, TOWER_ERROR),
        ({"tower_opex": None}, {}, 422, TOWER_ERROR),
        ({"network_type": ["Unknown"]}, {}, 400, "Invalid network type at Location 1"),
        ({"network_links": ["Unknown"]}, {}, 400, "Invalid network link type"),
        ({"backhaul_links": ["Unknown"]}, {}, 400, "Invalid backhaul link type"),
        (
            {},
            {"total_potential_users": 1},
            422,
            "The modeled community cannot support the number of service "
            "providers and/or businesses entered.",
        ),
        (
            {"backhaul_links": [], "backhaul_cost_base": [], "backhaul_cost_mbps": []},
            {},
            400,
            "No valid results",
        ),
    ],
)
async def test_invalid_network(submit, location, model, status, detail):
    with pytest.raises(HTTPException) as error:
        await submit(location, model)
    assert error.value.status_code == status
    assert error.value.detail == detail
