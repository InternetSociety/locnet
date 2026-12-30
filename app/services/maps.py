import logging
import re
from urllib.parse import quote

import httpx

from app.config import settings
from app.repositories import DataRepository
from app.schemas.maps import MapTilerResponse, PlaceResult, PlaceSearchQuery, PlaceSearchResponse
from app.services.reference_data import get_country_ids

PLACE_TYPES = (
    "region,subregion,county,joint_municipality,joint_submunicipality,"
    "municipality,municipal_district,locality,neighbourhood,place,major_landform"
)
PLACE_LIMIT = 5


def is_allowed_tile_path(path: str, style_path: str) -> bool:
    if any(segment in {"", ".", ".."} for segment in path.split("/")):
        return False
    return (
        f"/{path}" == style_path
        or path == "resources/logo.svg"
        or path.startswith(("tiles/", "fonts/", "sprites/"))
    )


# Content types whose bodies contain URLs that must be rewritten to route back
# through this proxy (style documents, TileJSON, etc.).
_REWRITABLE_TILE_CONTENT_TYPES = ("application/json", "application/x-protobuf-tilejson")


def tile_content(
    body: bytes, content_type: str, provider_base: str, proxy_base: str, key: str | None
) -> bytes:
    if content_type.startswith(_REWRITABLE_TILE_CONTENT_TYPES):
        body = _rewrite_tile_urls(body, provider_base, proxy_base)
    if key and (key.encode() in body or quote(key, safe="").encode() in body):
        return b""
    return body


def _rewrite_tile_urls(body: bytes, provider_base: str, proxy_base: str) -> bytes:
    """Rewrite upstream tile-provider URLs so nested resources (tiles, sprites,
    glyphs, sources) are also fetched through the /api/tiles proxy, and strip any
    API key so it is never exposed to the browser.

    The rewritten URLs must be *absolute* (scheme + host). MapLibre GL JS loads
    vector tiles, glyphs and the sprite inside a Web Worker, where root-relative
    URLs like "/api/tiles/..." cannot be resolved against the page location and
    fail with "Failed to construct 'Request'". Raster tiles happen to load on the
    main thread, which is why previously only the satellite basemap appeared while
    all vector overlays (roads, labels, borders) silently dropped."""
    text = body.decode("utf-8", errors="replace")
    # Point every upstream URL back at our proxy, using an absolute URL so the
    # MapLibre worker can resolve it.
    text = text.replace(provider_base, proxy_base)
    # Remove the API key query parameter wherever it appears.
    text = re.sub(r"([?&])key=[^\"'&\\\s]*", r"\1", text)
    # Tidy up dangling separators left behind after key removal.
    text = text.replace("?&", "?")
    text = re.sub(r"[?&]([\"'])", r"\1", text)
    return text.encode("utf-8")


class UnknownCountryError(Exception):
    pass


class PlaceSearchUnavailable(Exception):
    pass


async def search_places(repository: DataRepository, query: PlaceSearchQuery) -> PlaceSearchResponse:
    country = await get_country_ids(repository, query.iso_3.upper())
    if not country[1]:
        raise UnknownCountryError

    base = settings.map_tile_base_url.rstrip("/")
    key = settings.maptiler_api_key
    params = {
        "country": country[1].lower(),
        "language": query.lang,
        "limit": str(PLACE_LIMIT),
        "types": PLACE_TYPES,
    }
    if key:
        params["key"] = key
    headers = {"Origin": settings.map_tile_referer, "Referer": settings.map_tile_referer}
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                f"{base}/geocoding/{quote(query.q, safe='')}.json", params=params, headers=headers
            )
        if not response.is_success:
            logging.error("MapTiler returned HTTP %d", response.status_code)
            raise PlaceSearchUnavailable

        data = MapTilerResponse.model_validate_json(response.content)
        results = []
        for feature in data.features[:PLACE_LIMIT]:
            local = feature.place_name_es if query.lang == "es" else feature.place_name_en
            name = local or feature.place_name
            if (key and key in name) or base in name:
                raise ValueError("Provider details in place name")
            longitude, latitude = feature.center
            results.append(PlaceResult(name=name, latitude=latitude, longitude=longitude))
        return PlaceSearchResponse(results=results)
    except (httpx.HTTPError, httpx.InvalidURL, httpx.StreamError, ValueError) as exc:
        logging.error("MapTiler request failed: %s", type(exc).__name__)
        raise PlaceSearchUnavailable from exc
