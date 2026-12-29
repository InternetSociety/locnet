"""Pydantic schemas for the network model and lookup APIs."""

from math import pi
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, RootModel, model_validator


class LanguagesResponse(RootModel):
    root: dict[str, str]


class CountriesResponse(RootModel):
    root: dict[str, str]


class PowerItem(BaseModel):
    element: str
    description: str


class PowerResponse(RootModel):
    root: list[PowerItem]


class SiteTextResponse(RootModel):
    root: dict[str, str]


class BackhaulDetail(BaseModel):
    name: str
    type: str
    speed_mbps: int
    power_watts: int
    capital_cost_usd: float
    cost_base: float
    cost_mbps: float
    element: str


class DefaultsDetail(BaseModel):
    variable: str
    value: float
    min: float
    max: float
    step: float
    element: str
    unit: str
    alt: float
    category: str
    seq: int
    no_default: bool | None = Field(default=None, alias="noDefault")


class InputData(BaseModel):
    x: float
    y: float


class FrequencyDetail(BaseModel):
    frequency: int
    frequency_name: str


class FrequencyData(BaseModel):
    frequencies: list[int]
    technologies: list[str] | None = None  # Allows for multiple technologies


class CharacteristicsRequest(BaseModel):
    iso_3: str


class MidhaulDetail(BaseModel):
    name: str
    speed_mbps: int
    capital_cost_usd: float
    power_watts: float
    element: str


class FrequencyResponse(BaseModel):
    frequency: int
    network_types: list[str]  # A list of strings to hold all matches


class TechnologyDetail(BaseModel):
    technology: str
    technology_name: str


class BoundsResponse(BaseModel):
    iso_3: str
    centroid_lat: float
    centroid_long: float
    bbox_west: float
    bbox_south: float
    bbox_east: float
    bbox_north: float


# Define the input data model
class LocationData(BaseModel):
    model_config = ConfigDict(extra="ignore")

    location_name: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    radius: float = Field(default=2.0, ge=0.05, le=50.0)
    households: int | None = Field(default=None, ge=0)
    tower_cost: float | None = Field(default=None, ge=0)
    tower_opex: float | None = Field(default=None, ge=0)
    tower_height: float | None = Field(default=None, gt=0)
    network_type: list[str]
    sectors: list[int]
    network_links: list[str]
    backhaul_links: list[str]
    backhaul_cost_base: list[float]
    backhaul_cost_mbps: list[float]
    power_type: str


class BuilderInput(BaseModel):
    model_config = ConfigDict(extra="ignore", protected_namespaces=())

    model_version: int = Field(default=2, ge=1)
    area_sqkm: float | None = None
    battery_age_derating: float
    battery_cost_watt_hour: float
    battery_dod: float
    charger_inverter_base: float
    charger_inverter_variable: float
    iso_3: str
    labour_cost: float
    lang: str | None = Field(default="en")  # Optional language with default "en"
    locations: list[LocationData]
    mains_power_cost_kwh: float
    mains_power_installation_cost: float
    power_hybrid_hours: int
    power_intermittent_hours: int
    power_reliable_hours: int
    solar_cost_watt: float
    solar_derating: float
    solar_efficiency: int
    system_life: int
    total_potential_users: float | None = Field(default=None, ge=0)
    traffic_growth: float
    users_per_household: float = Field(gt=0)
    year_1_traffic: int

    # Expanded Economic Model Fields
    households_total: int | None = Field(default=None, ge=0)
    hh_size: float | None = Field(default=3, gt=0)
    pop_growth_rate: float | None = Field(default=0.3)
    hh_income_week: float
    businesses: int | None = Field(default=1)
    business_users: float | None = Field(default=2)
    service_providers: int | None = Field(default=1)
    service_provider_users: float | None = Field(default=2)
    staff_opex_fixed: float
    staff_opex_variable: float
    maintenance_opex: float | None = Field(default=2)
    capex_subsidy: float | None = Field(default=20)
    opex_subsidy: float | None = Field(default=20)
    ue_subsidy: float | None = Field(default=0)
    finance_cost: float | None = Field(default=5)
    debt_proportion: float | None = Field(default=50)
    wacc: float
    corp_tax: float | None = Field(default=0)
    spectrum_licence_fee: float
    other_opex: float | None = Field(default=7.5)
    oc_margin: float | None = Field(default=15)
    community_capex_discount: float
    paf_deterred_use: float | None = Field(default=0)
    paf_sub_use: float | None = Field(default=0)
    paf_non_sub_use: float | None = Field(default=0)
    paf_gb_hour: float | None = Field(default=0.5)
    paf_facilities_charge: float | None = Field(default=0.5)
    paf_usd_hour: float | None = Field(default=2.128)
    ue_cost: float | None = Field(default=100)
    inflation: float
    power_offgrid_hours: float | None = Field(default=96)
    provider_type: str | None = Field(default="provider_community")
    existing_ue_above_med: float | None = Field(default=0.30)
    existing_ue_below_med: float | None = Field(default=0.1)

    @model_validator(mode="after")
    def derive_location_aggregates(self):
        """Legacy submitted aggregate values never override location data."""
        self.area_sqkm = round(sum(pi * location.radius**2 for location in self.locations), 2)
        self.households_total = sum(location.households or 0 for location in self.locations)
        return self


class LocationCoverageMap(BaseModel):
    location_name: str
    latitude: float
    longitude: float
    geojson: dict[str, Any]


# Define the output data model
class BuilderOutput(BaseModel):
    access_cost: int | None = None
    area_covered: float
    area_sqkm: float | None = None
    backhaul_available: int
    backhaul_cost: int
    backhaul_capex: int
    backhaul_opex: int
    backhaul_annual_opex: list
    backhaul_required: int
    battery_age_derating: float | None = None
    battery_cost_watt_hour: float | None = None
    battery_dod: float | None = None
    charger_inverter_base: float | None = None
    charger_inverter_variable: float | None = None
    connectivity_cost: int | None = None
    labour_cost: float | None = None
    lang: str | None = Field(default="en")
    location: str
    lowest_power_system_type: str | None = None
    mains_power_cost_kwh: float | None = None
    mains_power_installation_cost: float | None = None
    midhaul_available: int | None = None
    midhaul_cost: int | None = None
    off_grid_system_cost: int | None = None
    population_covered: int | None = None
    power_capex: int
    power_intermittent_hours: int | None = None
    power_hybrid_hours: int | None = None
    power_reliable_hours: int | None = None
    power_opex: int
    power_required: int
    solar_cost_watt: float | None = None
    solar_derating: float | None = None
    solar_efficiency: int | None = None
    system_life: int
    total_potential_users: float | None = None
    total_system_cost: int
    tower_cost: float | None = None
    towers_cost: int | None = None
    traffic_growth: float | None = None
    users_per_household: float | None = None
    users_supported: int
    year_1_traffic: int | None = None
    detailed_results: list[dict[str, Any]]


# Define the output data model
class ModelerOutput(BaseModel):
    access_cost: int | None = None
    area_covered: float
    area_sqkm: float | None = None
    backhaul_available: int
    backhaul_cost: int
    backhaul_capex: int
    backhaul_opex: int
    backhaul_annual_opex: list
    backhaul_required: int
    battery_age_derating: float | None = None
    battery_cost_watt_hour: float | None = None
    battery_dod: float | None = None
    charger_inverter_base: float | None = None
    charger_inverter_variable: float | None = None
    connectivity_cost: int | None = None
    labour_cost: float | None = None
    lang: str | None = Field(default="en")
    country_name: str
    lowest_power_system_type: str | None = None
    mains_power_cost_kwh: float | None = None
    mains_power_installation_cost: float | None = None
    midhaul_available: int | None = None
    midhaul_cost: int | None = None
    off_grid_system_cost: int | None = None
    population_covered: int | None = None
    power_capex: int
    power_intermittent_hours: int | None = None
    power_hybrid_hours: int | None = None
    power_reliable_hours: int | None = None
    power_opex: float
    power_required: int
    solar_cost_watt: float | None = None
    solar_derating: float | None = None
    solar_efficiency: int | None = None
    system_capex: int
    system_life: int
    total_potential_users: float | None = None
    total_system_cost: int
    tower_cost: float | None = None
    towers_cost: int | None = None
    traffic_growth: float | None = None
    users_per_household: float | None = None
    users_supported: int
    year_1_traffic: int | None = None
    detailed_results: list[dict[str, Any]]
    demand_curve_points: list[dict[str, float]] = Field(default_factory=list)
    dcba_table_rows: list[dict[str, Any]] | None = None
    dcba_table_columns: list[dict[str, str]] | None = None
    pl_table_rows: list[dict[str, Any]] | None = None
    pl_table_columns: list[dict[str, str]] | None = None
    inv_table_rows: list[dict[str, Any]] | None = None
    inv_table_columns: list[dict[str, str]] | None = None
    outcomes_table_rows: list[dict[str, Any]] | None = None
    outcomes_table_columns: list[dict[str, str]] | None = None
    net_summary_table_rows: list[dict[str, Any]] | None = None
    net_summary_table_columns: list[dict[str, str]] | None = None
    pbom_table_rows: list[dict[str, Any]] | None = None
    pbom_table_columns: list[dict[str, str]] | None = None
    bom_table_rows: list[dict[str, Any]] | None = None
    bom_table_columns: list[dict[str, str]] | None = None
    coverage_maps: list[LocationCoverageMap] = Field(default_factory=list)


class ModelerAPIOutput(BaseModel):
    detailed_results: list[dict[str, Any]]
    demand_curve_points: list[dict[str, float]] = Field(default_factory=list)
    dcba_table_rows: list[dict[str, Any]] | None = None
    dcba_table_columns: list[dict[str, str]] | None = None
    pl_table_rows: list[dict[str, Any]] | None = None
    pl_table_columns: list[dict[str, str]] | None = None
    inv_table_rows: list[dict[str, Any]] | None = None
    inv_table_columns: list[dict[str, str]] | None = None
    outcomes_table_rows: list[dict[str, Any]] | None = None
    outcomes_table_columns: list[dict[str, str]] | None = None
    net_summary_table_rows: list[dict[str, Any]] | None = None
    net_summary_table_columns: list[dict[str, str]] | None = None
    pbom_table_rows: list[dict[str, Any]] | None = None
    pbom_table_columns: list[dict[str, str]] | None = None
    bom_table_rows: list[dict[str, Any]] | None = None
    bom_table_columns: list[dict[str, str]] | None = None
    coverage_maps: list[LocationCoverageMap] = Field(default_factory=list)


# Power Model Input
class PowerModelInput(BaseModel):
    location: LocationData
    latitude: float
    longitude: float
    power_required: float
    system_life: int
    solar_cost_watt: float
    solar_derating: float
    solar_efficiency: int
    battery_age_derating: float
    battery_cost_watt_hour: float
    battery_dod: float
    charger_inverter_base: float
    charger_inverter_variable: float
    mains_power_cost_kwh: float
    mains_power_installation_cost: float
    power_hybrid_hours: float
    power_intermittent_hours: float
    power_reliable_hours: float
    system_type: str


class PowerModelRow(BaseModel):
    location_name: str
    system_type: str
    latitude: float
    longitude: float
    power_required: float
    system_life: int
    solar_cost_watt: float
    solar_derating: float
    solar_efficiency: int
    battery_age_derating: float
    battery_cost_watt_hour: float
    battery_dod: float
    charger_inverter_base: float
    charger_inverter_variable: float
    mains_power_cost_kwh: float
    mains_power_installation_cost: float
    power_hybrid_hours: float
    power_intermittent_hours: float
    power_reliable_hours: float
    min_daily_sun_wm2: float
    max_no_sun_days: float
    annual_no_sun_days: float
    min_temp_c: float
    adjusted_hours: float
    battery_required: float
    battery_cost: float
    charger_cost: float
    power_opex: float
    watts_day_m2: float | None = None
    panels_need_m2: float | None = None
    solar_cost: float = 0
    power_capex: float


class PowerModelResult(BaseModel):
    power_capex: float
    power_opex: float
    power_row: PowerModelRow
