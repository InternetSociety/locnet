from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from pydantic import BaseModel


class ImportProblem(Exception):
    def __init__(self, reason: str):
        self.element = "refdata_error_" + reason
        super().__init__(self.element)


class Dataset(Enum):
    gdp = ("GDP per capita", ("wb_gdp_cap",), "World Bank", "NY.GDP.PCAP.CD", ("sources_def_gdp",))
    pop_growth = (
        "Population growth",
        ("wb_pop_growth",),
        "World Bank",
        "SP.POP.GROW",
        ("pop_growth_rate",),
    )
    inflation = ("Inflation", ("imf_inf",), "World Bank", "FP.CPI.TOTL.ZG", ("inflation",))
    doing_business = (
        "Doing Business",
        ("wb_power_price", "wb_power_install"),
        "World Bank",
        "Historical-data---COMPLETE-dataset-with-scores.xlsx",
        ("mains_power_cost_kwh", "mains_power_installation_cost"),
    )
    population = (
        "Population by age",
        ("unpop",),
        "United Nations",
        "PopulationByAge5GroupSex_Medium.csv.gz",
        ("non_users_pct",),
    )
    household = (
        "Household size",
        ("un_hh_size",),
        "United Nations",
        "undesa_pd_2022_hh-size-composition.xlsx",
        ("hh_size",),
    )
    labour = (
        "Labour share",
        ("ilo_labour_share",),
        "ILOSTAT",
        "LAP_2GDP_NOC_RT",
        ("sources_def_labour",),
    )
    corp_tax = (
        "Corporate tax",
        ("damodaran_corp_tax",),
        "Aswath Damodaran",
        "ctryprem.xlsx",
        ("corp_tax",),
    )

    def __init__(
        self,
        title: str,
        tables: tuple[str, ...],
        publisher: str,
        indicator: str,
        labels: tuple[str, ...],
    ):
        self.title = title
        self.tables = tables
        self.publisher = publisher
        self.indicator = indicator
        self.labels = labels

    @property
    def filename(self) -> str:
        if self.publisher == "World Bank" and len(self.tables) == 1:
            return f"API_{self.indicator}.zip"
        if self is Dataset.labour:
            return self.indicator + "_A.csv"
        return self.indicator


@dataclass(frozen=True, slots=True)
class Observation:
    table: str
    identifier: str
    value: float
    year: int | None = None
    age_start: int | None = None
    age_end: int | None = None
    ref_date: int | None = None
    data_source: str | None = None


@dataclass
class ParsedFile:
    dataset: Dataset
    rows_read: int = 0
    identifiers: set[str] = field(default_factory=set)
    rows: list[Observation] = field(default_factory=list)

    def record(self, identifier: str) -> None:
        if not identifier:
            raise ImportProblem("format")
        self.rows_read += 1
        self.identifiers.add(identifier)


@dataclass(frozen=True)
class Country:
    iso_3: str
    name: str
    iso_code: str


@dataclass
class MappingRequest:
    identifiers: list[str]
    countries: list[Country]


@dataclass
class TableSummary:
    years: list[int]
    rows: int
    with_value: int
    without_value: int
    changed: int


@dataclass
class ImportReport:
    rows_read: int
    matched: int
    excluded: int
    tables: dict[str, TableSummary]
    rows: list[Observation]
    selections: dict[str, str | None]


class TableStats(BaseModel):
    years: list[int]
    rows: int


class ImportEntry(BaseModel):
    dataset: str
    label: str
    imported_at: datetime | None
    email: str | None
    filename: str | None
    checksum: str | None
    stats: dict[str, TableStats]
