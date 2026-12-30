import re
from urllib.parse import quote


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
