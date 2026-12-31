import logging
import math
from collections import defaultdict

from app.repositories import DataRepository
from app.schemas.modeling import FrequencyData, FrequencyResponse


def demand_curve(y, dc_parameter_a, dc_parameter_b):
    return min(math.exp((y - dc_parameter_a) / -dc_parameter_b), 0.95)


async def get_countries(repository: DataRepository):
    # Country data from ISO 3166-1
    query_name = "countries"
    sql_query = "SELECT name, iso_3 FROM countries"

    # Fetch Data
    try:
        data = await repository.fetch_all(sql_query)
        # Reformat the data
        iso_dict = {item["name"]: item["iso_3"] for item in data}
        return iso_dict
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


async def get_languages(repository: DataRepository):
    # Adding languages to the app requires both an additional column in the text table, and setting
    # the comment to active in the iso_639_3 for the cooresponding language code.
    query_name = "languages"
    sql_query = (
        "select part1 as lang, ref_name as lang_name from iso_639_3 where comment == 'active'"
    )

    # Fetch Data
    try:
        data = await repository.fetch_all(sql_query)
        return {item["lang"]: item["lang_name"] for item in data}
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


async def get_country_ids(repository: DataRepository, iso_3):
    # Country data from ISO 3166-1
    query_name = "country_ids"
    sql_query = "SELECT iso_3, iso_2, iso_code, name FROM countries WHERE iso_3 = :iso_3"
    try:
        data = await repository.fetch_all(sql_query, {"iso_3": iso_3})
        if data and isinstance(data, list):
            first_result = data[0]  # Extract first matching row
            iso_3 = first_result["iso_3"]
            iso_2 = first_result["iso_2"]
            iso_code = first_result["iso_code"]
            name = first_result["name"]
            return iso_3, iso_2, iso_code, name
        # If no result found, return None
        return None, None
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


async def get_centroid(repository: DataRepository, iso_2):
    # Country centroid data pre-populated from python described
    # https://docs.google.com/document/d/1s-CT71YEr-IjxI5kVPR_17aRddWWf0M540q9fxrxK5U/edit?usp=sharing
    query_name = "centroid"
    sql_query = "SELECT latitude, longitude FROM solarstats WHERE iso_2 = :iso_2"
    # Fetch Data
    # Fetch Data
    try:
        data = await repository.fetch_all(sql_query, {"iso_2": iso_2})

        # Ensure we have results
        if data and isinstance(data, list):
            first_result = data[0]  # Extract first matching row
            latitude = float(first_result["latitude"])
            longitude = float(first_result["longitude"])
            return latitude, longitude  # Return as tuple

        # If no result found, return None
        return None, None
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


async def get_bounds(repository: DataRepository, iso_3):
    # Country centroid and bounding-box data from the country_bounds table.
    # Used by the location picker to centre the map and constrain the marker
    # and latitude/longitude inputs to the selected country.
    query_name = "bounds"
    sql_query = (
        "SELECT iso_3, centroid_lat, centroid_long, "
        "bbox_west, bbox_south, bbox_east, bbox_north "
        "FROM country_bounds WHERE iso_3 = :iso_3"
    )
    try:
        data = await repository.fetch_all(sql_query, {"iso_3": iso_3.upper()})
        if data and isinstance(data, list):
            first_result = data[0]  # Extract first matching row
            return {
                "iso_3": first_result["iso_3"],
                "centroid_lat": float(first_result["centroid_lat"]),
                "centroid_long": float(first_result["centroid_long"]),
                "bbox_west": float(first_result["bbox_west"]),
                "bbox_south": float(first_result["bbox_south"]),
                "bbox_east": float(first_result["bbox_east"]),
                "bbox_north": float(first_result["bbox_north"]),
            }
        # If no result found, return None
        return None
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


async def get_frequencies(repository: DataRepository):
    # Finds all frequencies in use in the manually populated technologies table
    query_name = "frequencies"
    sql_query = """
                 SELECT DISTINCT frequency, min(frequency_name) as frequency_name
                 FROM technology
                 WHERE frequency > 0
                 GROUP BY frequency
                 """

    # Fetch Data
    try:
        data = await repository.fetch_all(sql_query)
        return data
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


async def get_terrain(repository: DataRepository):
    query_name = "terrain"
    sql_query = "SELECT name, element, value FROM terrain"

    # Fetch Data
    try:
        data = await repository.fetch_all(sql_query)
        return data
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


async def get_power(repository: DataRepository):
    query_name = "power"
    sql_query = "SELECT element, description FROM power"

    # Fetch Data
    try:
        data = await repository.fetch_all(sql_query)
        return data
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


async def get_vegetation(repository: DataRepository):
    query_name = "vegetation"
    sql_query = "SELECT name, element, value FROM vegetation"

    # Fetch Data
    try:
        data = await repository.fetch_all(sql_query)
        return data
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


async def get_backhaul(repository: DataRepository):
    query_name = "backhaul"
    sql_query = """
    SELECT name, type, speed_mbps, power_watts,
           capital_cost_usd, cost_base, cost_mbps, element
    FROM backhaul
    """

    # Fetch Data
    try:
        data = await repository.fetch_all(sql_query)
        return data
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


async def get_midhaul(repository: DataRepository):
    query_name = "midhaul"
    sql_query = "SELECT name, speed_mbps, power_watts, capital_cost_usd, element FROM midhaul"

    # Fetch Data
    try:
        data = await repository.fetch_all(sql_query)
        return data
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


async def get_defaults(repository: DataRepository):
    query_name = "defaults"
    sql_query = (
        "SELECT variable, value, min, max, step, unit, seq, variable as element, category, alt\n"
        "                 FROM defaults where category != 'na' order by seq"
    )

    # Fetch Data
    try:
        data = await repository.fetch_all(sql_query)
        return data
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


async def get_paf_facilities_charge(repository: DataRepository):
    query_name = "paf_facilities_charge"
    sql_query = """SELECT value from defaults where variable == 'paf_facilities_charge'"""
    # Fetch Data
    try:
        data = await repository.fetch_all(sql_query)
        logging.info(data)
        # Extract just the value from the data structure
        if data and len(data) > 0 and "value" in data[0]:
            thevalue = float(data[0]["value"])
            logging.info(thevalue)
            return thevalue
        else:
            # Return a default value or handle the case when data is not found
            return 0  # or raise an exception if this is a critical value
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


async def get_towers(repository: DataRepository):
    query_name = "towers"
    sql_query = "SELECT variable, element, value, min, max, step FROM tower"

    # Fetch Data
    try:
        data = await repository.fetch_all(sql_query)
        return data
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


async def get_tower_details(repository: DataRepository):
    """Return defaults and validation metadata for per-location tower fields."""
    query_name = "tower_details"
    sql_query = """
        SELECT variable, value, min, max, step, unit, seq,
               variable as element, category, alt
        FROM defaults
        WHERE category == 'na'
          AND (variable == 'tower_opex' OR variable == 'tower_height')
        ORDER BY seq, variable
    """

    try:
        return await repository.fetch_all(sql_query)
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


async def get_tech_data(repository: DataRepository):
    query_name = "tech_data"
    sql_query = "SELECT * from technology"

    # Fetch Data
    try:
        data = await repository.fetch_all(sql_query)
        return data
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


async def get_text(repository: DataRepository):
    query_name = "text"
    sql_query = "SELECT element, en, es FROM text"

    # Fetch Data
    try:
        data = await repository.fetch_all(sql_query)
        return data
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


async def get_site_text_by_language(repository: DataRepository, lang: str):
    """
    Return a dictionary mapping element -> text for the requested two-letter language code.
    Falls back to English ("en") if the requested language text is missing for an element.
    """
    if not isinstance(lang, str):
        raise ValueError("Language code must be a string")
    lang = lang.strip().lower()
    if len(lang) != 2 or not lang.isalpha():
        raise ValueError("Language code must be a two-letter ISO code")

    rows = await get_text(repository)  # [{"element": "banner", "en": "...", "es": "..."}, ...]
    result = {}
    for row in rows:
        element = row.get("element")
        if not element:
            continue
        value = row.get(lang)
        if value is None or value == "":
            value = row.get("en", "")
        if value is None:
            value = ""
        result[element] = value
    return result


def default_value(table: str, value: float | None, gdp: float | None = None) -> tuple[float, bool]:
    """Convert publisher units to the value and missing flag used by the form."""
    if table == "wb_power_install":
        multiplier = 285.3 if value is None else round(value, 1)
        income, missing = default_value("wb_gdp_cap", gdp)
        return int(income * (multiplier / 300)), value is None or missing
    if value is None:
        return {
            "unpop": 10,
            "un_hh_size": 1,
            "wb_gdp_cap": 10000,
            "imf_inf": 10,
            "ilo_labour_share": 50,
            "damodaran_corp_tax": 0,
            "wb_pop_growth": 0.1,
            "wb_power_price": 2,
        }[table], True
    if table == "damodaran_corp_tax":
        return round(value * 100, 2), False
    if table == "wb_power_price":
        value /= 100
    return round(value, 2 if table == "imf_inf" else 1), False


async def _country_default(
    repository: DataRepository, table: str, iso_3: str
) -> tuple[float, bool]:
    values = await repository.reference_values(table, iso_3)
    gdp = None
    if table == "wb_power_install":
        gdp = (await repository.reference_values("wb_gdp_cap", iso_3)).get(iso_3)
    return default_value(table, values.get(iso_3), gdp)


async def get_non_users(repository: DataRepository, iso_3: str) -> tuple[float, bool]:
    return await _country_default(repository, "unpop", iso_3)


async def get_hh_size(repository: DataRepository, iso_3: str) -> tuple[float, bool]:
    return await _country_default(repository, "un_hh_size", iso_3)


async def get_gdp_cap(repository: DataRepository, iso_3: str) -> tuple[float, bool]:
    return await _country_default(repository, "wb_gdp_cap", iso_3)


async def get_inflation(repository: DataRepository, iso_3: str) -> tuple[float, bool]:
    return await _country_default(repository, "imf_inf", iso_3)


async def get_labour_share(repository: DataRepository, iso_3: str) -> tuple[float, bool]:
    return await _country_default(repository, "ilo_labour_share", iso_3)


async def get_corp_tax(repository: DataRepository, iso_3: str) -> tuple[float, bool]:
    return await _country_default(repository, "damodaran_corp_tax", iso_3)


async def get_pop_growth_rate(repository: DataRepository, iso_3: str) -> tuple[float, bool]:
    return await _country_default(repository, "wb_pop_growth", iso_3)


async def get_power_price(repository: DataRepository, iso_3: str) -> tuple[float, bool]:
    return await _country_default(repository, "wb_power_price", iso_3)


async def get_power_install(repository: DataRepository, iso_3: str) -> tuple[float, bool]:
    return await _country_default(repository, "wb_power_install", iso_3)


async def get_technologies(repository: DataRepository):
    query_name = "get_technology_names"
    sql_query = (
        "SELECT distinct(technology), element as technology_name "
        "FROM technology WHERE technology != 'None'"
    )
    # Fetch Data
    try:
        data = await repository.fetch_all(sql_query)
        return data
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


async def get_network_types(repository: DataRepository):
    query_name = "get_network_types"
    sql_query = (
        "SELECT distinct(network_type), frequency, technology "
        "FROM technology where frequency > 0 order by network_type"
    )
    # Fetch Data
    try:
        data = await repository.fetch_all(sql_query)
        return data
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


async def get_networks(repository: DataRepository):
    query_name = "networks"
    sql_query = (
        "SELECT DISTINCT(network_type) from technology where frequency > 0 order by network_type"
    )
    # Fetch Data
    try:
        data = await repository.fetch_all(sql_query)
        # Extract just the network_type values from the response
        return [record["network_type"] for record in data if "network_type" in record]
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


async def filter_technologies(
    repository: DataRepository, data: FrequencyData
) -> list[FrequencyResponse]:
    query_name = "filter_technologies"
    if not data.frequencies or not data.technologies:
        return []
    frequency_parameters = {
        f"frequency_{index}": frequency for index, frequency in enumerate(data.frequencies)
    }
    technology_parameters = {
        f"technology_{index}": technology for index, technology in enumerate(data.technologies)
    }
    frequency_placeholders = ", ".join(f":{name}" for name in frequency_parameters)
    technology_placeholders = ", ".join(f":{name}" for name in technology_parameters)
    sql_query = (
        "SELECT frequency, network_type FROM technology "
        f"WHERE frequency IN ({frequency_placeholders}) "
        f"AND technology IN ({technology_placeholders})"
    )
    try:
        grouped_data = defaultdict(list)
        records = await repository.fetch_all(
            sql_query,
            {**frequency_parameters, **technology_parameters},
        )
        for record in records:
            grouped_data[record["frequency"]].append(record["network_type"])
        return [
            FrequencyResponse(frequency=freq, network_types=types)
            for freq, types in grouped_data.items()
        ]
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


async def get_solarstats(repository: DataRepository):
    query_name = "solarstats"
    sql_query = (
        "\n    SELECT\n"
        "    location, iso_2, latitude, longitude, min_sun, max_no_sun_days, "
        "annual_no_sun_days, avg_temp, min_temp, max_temp\n"
        "    FROM solarstats\n    "
    )

    # Fetch Data
    try:
        data = await repository.fetch_all(sql_query)
        return data
    except Exception as e:
        raise Exception(f"Failed to load {query_name} data: {str(e)}") from e


def safe_value(val):
    if val is None or (isinstance(val, float) and math.isnan(val)):
        return 0.0
    return float(val)


def build_keyed_row(label: str, base_key: str, data_dict: dict) -> dict:
    return {
        "label": label,
        **{f"y{year}": safe_value(data_dict.get(f"{base_key}_y{year}")) for year in range(1, 11)},
    }


async def calculate_characteristics(repository: DataRepository, iso_3: str):
    """
    Calculates and returns country-specific characteristics.
    """
    iso_3 = iso_3.upper()
    country_ids = await get_country_ids(repository, iso_3)
    if not country_ids or country_ids[0] is None:
        return None

    iso_3, iso_2, iso_code, country_name = country_ids

    # Fetch the defaults data
    defaults_data = await get_defaults(repository)

    # Calculate the new updated values with country specific data
    hh_size, hh_size_no_default = await get_hh_size(repository, iso_3)
    non_users_pct, non_users_pct_no_default = await get_non_users(repository, iso_3)
    non_users_pct = round(non_users_pct, 2)
    non_users = round((non_users_pct / 100 * hh_size), 1)
    non_users_no_default = hh_size_no_default or non_users_pct_no_default
    users_per_household = round(hh_size - non_users, 1)
    users_per_household_no_default = hh_size_no_default or non_users_no_default
    gdp_cap, gdp_cap_no_default = await get_gdp_cap(repository, iso_3)
    pop_growth_rate, pop_growth_rate_no_default = await get_pop_growth_rate(repository, iso_3)
    power_price, power_price_no_default = await get_power_price(repository, iso_3)
    power_install, power_install_no_default = await get_power_install(repository, iso_3)
    labour_share, labour_share_no_default = await get_labour_share(repository, iso_3)
    labour_share_pct = labour_share / 100
    hh_income_week = round((gdp_cap * labour_share_pct * hh_size) / 52, 1)
    hh_income_week_no_default = (
        gdp_cap_no_default and hh_size_no_default and labour_share_no_default
    )
    paf_facilities_charge = await get_paf_facilities_charge(repository)
    labour_cost = round(((hh_income_week / 80) * 1.5), 1)
    labour_cost_no_default = hh_income_week_no_default
    paf_usd_hour = round(hh_income_week * (paf_facilities_charge / 100), 1)
    paf_usd_hour_no_default = hh_income_week_no_default
    inflation, inflation_no_default = await get_inflation(repository, iso_3)
    corp_tax, corp_tax_no_default = await get_corp_tax(repository, iso_3)
    logging.info("Default characteristics calculations complete")

    # Map of variables to their new values and noDefault status
    updates = {
        "hh_size": (hh_size, hh_size_no_default),
        "non_users_pct": (non_users_pct, non_users_pct_no_default),
        "non_users": (non_users, non_users_no_default),
        "users_per_household": (users_per_household, users_per_household_no_default),
        "gdp_cap": (gdp_cap, gdp_cap_no_default),
        "pop_growth_rate": (pop_growth_rate, pop_growth_rate_no_default),
        "power_price": (power_price, power_price_no_default),
        "mains_power_installation_cost": (power_install, power_install_no_default),
        "hh_income_week": (hh_income_week, hh_income_week_no_default),
        "labour_cost": (labour_cost, labour_cost_no_default),
        "paf_usd_hour": (paf_usd_hour, paf_usd_hour_no_default),
        "inflation": (inflation, inflation_no_default),
    }
    logging.info(f"{updates}")

    # Update the values in defaults_data
    for item in defaults_data:
        variable = item.get("variable")
        if variable in updates:
            value, no_default = updates[variable]
            item["value"] = value
            if no_default:
                item["noDefault"] = True
        # Special handling for corp_tax: update "alt" instead of "value"
        elif variable == "corp_tax":
            item["alt"] = corp_tax
            if corp_tax_no_default:
                item["noDefault"] = True

    return defaults_data
