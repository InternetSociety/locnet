import sqlite3

from app.config import settings
from app.repositories import DataRepository
from app.services import reference_data as ref


async def test_all_country_defaults(database_session):
    repo = DataRepository(database_session)
    corrections = {
        "BRN": 0.1468,
        "DZA": 0.26,
        "GIN": 0.2759,
        "GMB": 0.27,
        "GNB": 0.2759,
        "GUY": 0.2713,
        "HTI": 0.1771,
        "IRN": 0.1468,
        "LBR": 0.2759,
        "LBY": 0.24,
        "MDG": 0.2,
        "MMR": 0.22,
        "MWI": 0.3,
        "PRK": 0.2405,
        "RUS": 0.2,
        "SDN": 0.35,
        "SLE": 0.25,
        "SOM": 0.2759,
        "SYR": 0.28,
        "YEM": 0.2759,
        "ZWE": 0.2472,
    }
    with sqlite3.connect(f"file:{settings.seed_database_path}?mode=ro", uri=True) as old:
        countries = list(old.execute("select iso_3,iso_code from countries"))
        assert len(countries) == 247
        for code, num in countries:

            def value(query, key=code):
                row = old.execute(query, (key,)).fetchone()
                return row[0] if row else None

            def latest(table, start, end):
                columns = ",".join(f"cy{year}" for year in range(end, start - 1, -1))
                return value(f"select coalesce({columns}) from {table} where iso_3=?")

            def expected(raw, fallback, digits=1):
                return (fallback, True) if raw is None else (round(raw, digits), False)

            gdp = expected(latest("wb_gdp_cap", 2020, 2023), 10000)
            assert await ref.get_gdp_cap(repo, code) == gdp
            assert await ref.get_inflation(repo, code) == expected(
                latest("imf_inf_2024", 2019, 2024), 10, 2
            )
            assert await ref.get_pop_growth_rate(repo, code) == expected(
                latest("wb_pop_growth", 2020, 2023), 0.1
            )
            price = latest("wb_power_price", 2014, 2019)
            assert await ref.get_power_price(repo, code) == expected(
                None if price is None else price / 100, 2
            )
            install = expected(latest("wb_power_install", 2009, 2019), 285.3)
            assert await ref.get_power_install(repo, code) == (
                int(gdp[0] * (install[0] / 300)),
                install[1] or gdp[1],
            )
            assert await ref.get_labour_share(repo, code) == expected(
                value("select cy2024 from undesa_labour_share_gdp where GeoAreaCode=?", num), 50
            )
            assert await ref.get_hh_size(repo, code) == expected(
                value(
                    "select avg_size from un_hh_size where iso_code=? order by ref_date desc,id",
                    int(num),
                ),
                1,
            )
            assert await ref.get_non_users(repo, code) == expected(
                value(
                    "select sum(case when AgeId in (7,71,61,65,74,70,59) then Value else 0 end)"
                    "*100.0/sum(Value) from unpop_2024 where iso_3=?"
                ),
                10,
            )
            tax = corrections.get(
                code, value("select corp_tax_rate from damodaran_risk where iso_3=?")
            )
            assert await ref.get_corp_tax(repo, code) == expected(
                None if tax is None else 100 * tax, 0, 2
            )
    for code, rate in [("BRN", 14.68), ("CAN", 26.14)]:
        rows = await ref.calculate_characteristics(repo, code)
        taxrow = next(r for r in rows if r["variable"] == "corp_tax")
        assert (taxrow["alt"], taxrow["step"]) == (rate, 0.01)
