"""Compare the complete financial model result for every example."""

import json
from itertools import zip_longest

import pytest

from app.schemas.modeling import BuilderInput

from . import EXAMPLES, SCENARIOS
from .outside import replay

MISSING = object()


def display(value):
    return "<missing>" if value is MISSING else json.dumps(value, ensure_ascii=False)


def differences(expected, actual, path="$") -> list[str]:
    changes = []
    if isinstance(expected, dict) and isinstance(actual, dict):
        for key in expected | actual:
            child = f".{key}" if key.isidentifier() else f"[{display(key)}]"
            changes.extend(
                differences(expected.get(key, MISSING), actual.get(key, MISSING), path + child)
            )
    elif isinstance(expected, list) and isinstance(actual, list):
        for index, (old, new) in enumerate(zip_longest(expected, actual, fillvalue=MISSING)):
            changes.extend(differences(old, new, f"{path}[{index}]"))
    elif expected is MISSING and isinstance(actual, (dict, list)) and actual:
        return differences(type(actual)(), actual, path)
    elif actual is MISSING and isinstance(expected, (dict, list)) and expected:
        return differences(expected, type(expected)(), path)
    elif type(expected) is not type(actual) or expected != actual:
        changes.append(f"{path} expected {display(expected)}, got {display(actual)}")
    return changes


def load_scenario(folder):
    outside = json.loads((folder / "outside_data.json").read_bytes())
    expected = json.loads((folder / "expected_output.json").read_bytes())
    return outside, expected


@pytest.mark.parametrize("example", sorted(EXAMPLES.glob("*.json")), ids=lambda path: path.stem)
async def test_scenario(example, database_session):
    outside, expected = load_scenario(SCENARIOS / example.stem)
    data = BuilderInput.model_validate_json(example.read_bytes())
    result = await replay(data, database_session, outside)
    changes = differences(expected, result.model_dump(mode="json"))
    if changes:
        pytest.fail("\n".join(changes), pytrace=False)
