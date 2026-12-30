from typing import Annotated, Literal

from pydantic import BaseModel, Field, FiniteFloat, StringConstraints


class PlaceSearchQuery(BaseModel):
    q: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    iso_3: str = Field(pattern=r"^[A-Za-z]{3}$")
    lang: Literal["en", "es"]


class PlaceResult(BaseModel):
    name: str
    latitude: float
    longitude: float


class PlaceSearchResponse(BaseModel):
    results: list[PlaceResult]


class MapTilerFeature(BaseModel):
    place_name: str
    place_name_en: str | None = None
    place_name_es: str | None = None
    center: tuple[FiniteFloat, FiniteFloat]


class MapTilerResponse(BaseModel):
    features: list[MapTilerFeature]
