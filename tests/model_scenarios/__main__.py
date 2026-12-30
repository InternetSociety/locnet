"""Print a single recording or offline model result as JSON."""

import argparse
import asyncio
import json
import logging
import sys

from app.config import settings
from app.database import async_session_factory
from app.schemas.modeling import BuilderInput

from . import EXAMPLES, SCENARIOS
from .outside import record, replay


def parse_args(argv, database_url):
    databases = {
        "record": "sqlite+aiosqlite:///scenario.db",
        "expected": "sqlite+aiosqlite:////app/test-runtime/app.db",
    }
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=databases)
    parser.add_argument("name", choices=sorted(path.stem for path in EXAMPLES.glob("*.json")))
    args = parser.parse_args(argv)
    if database_url != databases[args.action]:
        parser.error("Use the disposable database specified in tests/model_scenarios/README.md")
    return args


async def generate(args):
    data = BuilderInput.model_validate_json((EXAMPLES / f"{args.name}.json").read_bytes())
    async with async_session_factory() as session:
        if args.action == "record":
            return await record(data, session)
        outside = json.loads((SCENARIOS / args.name / "outside_data.json").read_bytes())
        result = await replay(data, session, outside)
        return result.model_dump(mode="json")


if __name__ == "__main__":
    args = parse_args(sys.argv[1:], settings.database_url)
    if args.action == "record":
        # A chained exception or client log could expose an address or credential.
        logging.disable(logging.CRITICAL)
        try:
            result = asyncio.run(generate(args))
        except Exception as exc:
            raise SystemExit(f"Recording {args.name} failed ({type(exc).__name__})") from None
    else:
        result = asyncio.run(generate(args))
    output = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2)
    sensitive = (
        settings.glo30_api_token,
        settings.esawc_api_token,
        settings.wpop_api_token,
        settings.glo30_api_url,
        settings.esawc_api_url,
        settings.wpop_api_url,
    )
    if "://" in output or any(value and value in output for value in sensitive):
        raise SystemExit("Refusing to print sensitive data")
    print(output)
