# Financial model scenarios

Each JSON file in `docs/examples/` has a folder here with the same name minus `.json`.
These tests detect changes to the results. They do not establish financial correctness.

* `outside_data.json` holds coverage requests and answers from GLO-30, ESA WorldCover
  and WorldPop, plus the NASA POWER solar records used at each rounded coordinate.
* `expected_output.json` holds the complete model result from offline replay on a fresh
  copy of the seed database.

Run the tests from the repository root with
`docker compose run --rm --build test pytest tests/model_scenarios`.
A missing answer or a network attempt fails the test.

## Record one example

Re-record outside data only as a change of its own. Do not change application code in the same change.

Recording uses the real coverage services and a fresh copy of the seed database.
The model uses the seed's solar records where available and calls NASA POWER
when a usable record is missing. Replay clears the copy's solar cache and loads
only the recorded rows.
The database override keeps bootstrap and migrations inside the disposable container.
Keep it on the command. Run each block from the repository root in the same shell.

```sh
name=benin_example
folder=tests/model_scenarios/$name
mkdir -p "$folder"
docker compose build web-locnet &&
docker compose run --rm -T -e DATABASE_URL=sqlite+aiosqlite:///scenario.db \
  web-locnet python -m tests.model_scenarios record "$name" > "$folder/outside_data.tmp" &&
mv "$folder/outside_data.tmp" "$folder/outside_data.json"
```

Stop if a service fails. Check the recording for credentials and service addresses.

## Generate the expected output offline

Only create a baseline for a new example or replace one after the owner approves
the differences. Rebuild so that the image includes the recording.

```sh
docker compose build test &&
docker compose run --rm -T test python -m tests.model_scenarios expected "$name" \
  > "$folder/expected_output.tmp" &&
mv "$folder/expected_output.tmp" "$folder/expected_output.json"
```

Review every changed value and give the reason for each change in the pull request.
