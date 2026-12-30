# Administrator database editor

The administrator database editor lets an administrator view and change the reference data of the application in a browser.

## Who can use the editor

- The editor is at `/admin/database/`.
- Only a signed-in administrator can use the editor.
- A visitor who is not signed in is redirected to `/login` with HTTP 303.
- A disabled account is treated as not signed in.
- A signed-in user who is not an administrator receives HTTP 403.
- A request that changes data must come from a page of the same site. This applies to the `POST`, `PUT`, `PATCH`, and `DELETE` methods. The application compares the `Origin` header with the address of the site. If the request has no `Origin` header, the application compares the `Referer` header. A request that fails this check receives HTTP 403.
- These rules apply to every address below `/admin/database/`, including the style sheets and scripts of the editor.

## What an administrator can do

In the reference-data tables, an administrator can:

- View, add, change, and delete rows.
- Export a table.
- Import rows into a table.

The reference-data tables are:

| | | | |
| --- | --- | --- | --- |
| `backhaul` | `countries` | `country_alias` | `country_bounds` |
| `damodaran_corp_tax` | `defaults` | `ilo_labour_share` | `imf_inf` |
| `iso_639_3` | `midhaul` | `power` | `solar_cache` |
| `solarstats` | `technology` | `terrain` | `text` |
| `tower` | `un_hh_size` | `unpop` | `vegetation` |
| `wb_gdp_cap` | `wb_pop_growth` | `wb_power_install` | `wb_power_price` |

A reference data import replaces all rows of some of these tables. `docs/features/reference-data-imports.md` defines the imports. A change that an administrator makes in the editor to such a table stays until the next import replaces the table.

The editor does not show any other table. An administrator cannot use the editor to:

- View or change user accounts, passwords, or API tokens.
- Run an SQL query.
- Create, change, or delete a table, a column, an index, or a trigger.

## How the editor is served

- The editor is the sqlite-web program. It runs in its own container, `sqlite-web`, and uses the runtime database.
- The editor container has no published port and no sign-in of its own. It is reachable only on the internal Compose network.
- The application receives every editor request. It applies the access rules, sends the request to the editor container, and returns the response of the editor.
- The application does not send its session cookie or its CSRF cookie to the editor container.
- The setting `DATABASE_EDITOR_URL` holds the address of the editor container. The default is `http://sqlite-web:8080`.
- The request size limit of the application applies to the editor. An upload larger than 1 MB receives HTTP 413.
- If the editor container does not answer, the application returns HTTP 502 for the editor request. The rest of the application is not affected.
