# Maps and place search

LocNet shows a map in two places. The location picker shows a map when the user adds or edits a network location. The results show a coverage map for each location. Both maps have zoom buttons. The location picker also has a place search.

## Zoom buttons

- Each map has a zoom-in button with a plus sign and a zoom-out button with a minus sign. The buttons are in the top right corner of the map.
- One click on a button changes the zoom of the map by one level.
- The mouse wheel and the pinch gesture continue to change the zoom.
- The maps have no compass button.
- The label of each button is in the language of the application.
- The exported PDF shows each coverage map without the zoom buttons.

## Place search

The place search moves the marker of a location to a named place.

- The location picker has a search box above the map, with a Search button.
- The user types the name of a place, or the start of a name, and then presses Enter or selects the Search button.
- Pressing Enter in the search box starts the search. It does not run the model.
- The application removes the spaces at both ends of the text. The text must then have from 2 through 100 characters. The Search button is disabled while the text is shorter.
- The search is available when the location picker has the bounds of the country.
- The search looks only in the country of the model.
- The search finds settlements, parts of settlements, administrative areas, and major landforms. It does not find streets, addresses, postal codes, or points of interest.
- The application shows up to five results below the search box. Each result shows the name of the place.
- A result name is in the language of the application when the place-name service has the name in that language.
- When the user selects a result:
  - The marker moves to the place.
  - The latitude and longitude fields show the coordinates of the place.
  - The radius circle moves with the marker. The radius does not change.
  - The map shows the whole radius circle.
  - The list of results closes.
- The application keeps the marker inside the bounding box of the country, as it does for a click on the map.
- When the search finds no place, the application shows a message below the search box.
- When the search fails, the application shows a different message below the search box. The rest of the location picker continues to work.
- One search sends one request to the place-name service. Typing in the search box sends no request.

## Text

The `text` reference table holds the text of the zoom buttons and of the place search.

| Element | English | Spanish |
| --- | --- | --- |
| `map_zoom_in` | Zoom in | Acercar |
| `map_zoom_out` | Zoom out | Alejar |
| `place_search_label` | Search for a place | Buscar un lugar |
| `place_search_button` | Search | Buscar |
| `place_search_no_results` | No places found. | No se encontraron lugares. |
| `place_search_unavailable` | Place search is not available. | La búsqueda de lugares no está disponible. |

## The MapTiler logo

- Each map shows the MapTiler logo in the bottom left corner. The logo is a link to `https://www.maptiler.com/`.
- The exported PDF shows each coverage map without the logo.

## How the maps are served

MapTiler supplies the map data and the place names. LocNet uses one MapTiler API key for both.

- The API key stays on the server. The browser does not receive it.
- The browser sends each map request and each place search to a map route of LocNet. LocNet adds the API key and sends the request to MapTiler.
- The map routes are the map-tile route, `/web/api/tiles/`, and the place search route, `/web/api/place_search`.
- The setting `MAPTILER_API_KEY` holds the API key. The setting `MAP_TILE_BASE_URL` holds the address of MapTiler. The setting `MAP_STYLE_PATH` holds the path of the map style. The place search uses the same key and the same address.
- LocNet sends the address in the setting `MAP_TILE_REFERER` to MapTiler in the `Origin` and `Referer` headers. A MapTiler key that is restricted to that origin then accepts the request.
- The map routes are not in the OpenAPI document. Each map route also exists below `/api/`, where it needs a bearer token like every `/api/` route. The rules of this section apply there too.

### Requests must come from a page of LocNet

The map-tile route and the place search route answer only a request that comes from a page of LocNet. This stops another website from using the maps of LocNet. A program that sends the same headers as a browser passes this check.

- LocNet reads the `Sec-Fetch-Site` header of the request. It accepts the request when the value is `same-origin`. It rejects the request when the header has another value.
- If the request has no `Sec-Fetch-Site` header, LocNet compares the `Referer` header with the address of the site. It accepts the request when the scheme, the host, and the port are the same. It rejects a request that has neither header.
- The address of the site is the value of the setting `MAP_PUBLIC_BASE_URL` when it is set. Otherwise it is the public address that `docs/architecture.md` defines.
- A request that fails this check receives HTTP 403. LocNet sends nothing to MapTiler for it.
- The pages of LocNet and the map routes have the same address. A map on a page with a different address does not load.

### Paths of the map-tile route

The map-tile route forwards a request to MapTiler only when the path is one of these:

- The map style that `MAP_STYLE_PATH` names.
- A path below `tiles/`, `fonts/`, or `sprites/`.
- `resources/logo.svg`.

A request for any other path receives HTTP 404. A path with an empty segment, a `.` segment, or a `..` segment receives HTTP 404. LocNet sends nothing to MapTiler for such a request.

### The place search route

- The route is `GET /web/api/place_search`.
- The request has three query parameters:
  - `q`: the search text. After the spaces at both ends are removed, it has from 2 through 100 characters.
  - `iso_3`: the three-letter code of the country.
  - `lang`: the language of the application, `en` or `es`.
- A request with an invalid parameter receives HTTP 422.
- A request with an `iso_3` that the `countries` reference table does not hold receives HTTP 404.
- LocNet asks the geocoding service of MapTiler for the search text, with these limits:
  - The country: the two-letter code of the country from the `countries` reference table.
  - The language: the value of `lang`.
  - The number of results: 5.
  - The place types: `region`, `subregion`, `county`, `joint_municipality`, `joint_submunicipality`, `municipality`, `municipal_district`, `locality`, `neighbourhood`, `place`, and `major_landform`.
- The response has a list, `results`. Each result has a `name`, a `latitude`, and a `longitude`.
- The `name` is the full name that MapTiler gives for the place in the language of the request. When MapTiler has no name in that language, the `name` is the default full name.
- The `latitude` and `longitude` are the centre that MapTiler gives for the place.
- When MapTiler finds no place, the list is empty and the response is HTTP 200.
- When MapTiler does not answer, or answers with an error status, the response is HTTP 502 with the detail "Place search is not available."
