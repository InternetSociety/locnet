"""Fixtures for the financial model, indexed by example filename."""

from pathlib import Path

SCENARIOS = Path(__file__).parent
EXAMPLES = SCENARIOS.parents[1] / "docs" / "examples"
