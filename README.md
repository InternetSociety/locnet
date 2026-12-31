# Community Network Builder

## Overview
- The Community Network Builder helps you estimate and understand the cost of building and operating a community network anywhere in the world.
- Users can select the frequencies available in their context or proceed with the default ISM bands of 2.4GHz and 5.8GHz, which are widely available globally.
- You can model mobile or Wi‑Fi networks, fixed wireless, fibre‑to‑the‑home, public access facilities, or any combination of these. Radio coverage accounts for terrain visibility and land cover around each configured location.
- Users design the network by adding locations, radii, and technologies. Area is derived from location radii, while population can be modelled from coverage geometry or overridden with a household count for an individual location.

## Background and credits
- The Association for Progressive Communications (APC) commissioned Systems Knowledge Concepts (SKC) and Telco2 to develop a quantitative economic and financial model to enable the evaluation of the financial sustainability of different community‑based communications solutions in under‑serviced communities.
- Systems Knowledge Concepts is an Australian economics consultancy specialising in telecommunications and economic development. Telco2 designs and builds innovative networks for broadband, public safety, utilities, and the Internet of Things.
- Simon Molloy and Barry Burgan of SKC worked with Jonathan Brewer of Telco2 to develop and integrate the model into an Excel sheet. This team collaborated with Carlos Rey‑Moreno and Mike Jensen of APC on the work in 2024.
- Telco2 ported the Excel model to Python and developed a prototype web user interface for it in 2025.
- Matthew Holloway developed a single‑page architecture user interface for the application in 2026.
- An advisory committee accompanied this process: Jane Coffin, Revi Sterling, Laina Green, Steve Song, Ben Matranga and representatives of Connect Humanity (initially Jochai Ben‑Avie, and later Erica Mesker, Brian Vo and Nathalia Foditsch).
- The development of this application is part of the Local Networks initiative, a collective effort led by APC and Rhizomatica in partnership with grassroots communities and support organisations in Africa, Asia and Latin America and the Caribbean. Its production was supported by the "Meaningful community‑centred connectivity" project implemented with financial support from the Swedish International Development Cooperation Agency (Sida) and UK International Development from the UK Government through its Digital Access Programme. The views expressed here do not necessarily reflect the supporters' views.

## Technologies in use
### Backend
- FastAPI (Python) for the web API and server-rendered endpoints
- Pydantic v2 for request/response models and validation
- Pandas for data handling and tabular computations
- numpy‑financial for financial calculations
- Requests for upstream HTTP calls
- python‑dotenv for environment configuration
- Jinja2 templates (via FastAPI) for server‑rendered pages

### Frontend (SPA)
- React + TypeScript (see `spa/src/...` with `.tsx` files)
- Vite build pipeline producing static assets in `spa/dist` served by FastAPI at `/assets`

## Data and integrations
- Menu and lookup data come from the immutable SQLite seed at `app/data/app.db`.
- Container startup copies the seed into the ignored `runtime/` directory when no runtime database exists, then applies Alembic migrations to that copy.
- Coverage and population modelling uses the GLO-30 viewshed, ESA WorldCover, and WorldPop services.
- Documentation/QSG content is now in git and is rendered into `/documentation` and `/qsg` respectively.

### Required external APIs

The application requires all three APIs below and valid bearer tokens for them. The network model does not function if an API is unavailable or incorrectly configured.

#### GLO-30

[GLO-30](https://github.com/InternetSociety/glo30) supplies viewsheds from the Copernicus GLO-30 digital elevation model. The application uses each viewshed to calculate the visible radio-coverage area from a tower.

#### ESA WorldCover

[ESA WorldCover](https://github.com/InternetSociety/esawc) supplies land-cover fractions for a coverage area. The application uses its tree-cover and mangrove fractions to estimate vegetation loss and reduce the calculated radio range.

#### WorldPop

[WorldPop](https://github.com/InternetSociety/wpopapi) estimates the population inside a coverage area for a selected country. The application uses this estimate when a user does not supply a household-count override for a location.

## Architecture at a glance
- Single repo with a Python FastAPI backend and a static SPA frontend.
- Backend mounts static directories and serves:
  - `/` — public sign-in page
  - `/app` — SPA entry
  - `/docs` — authenticated API documentation for API-enabled users
  - `/qsg` — Quick Start Guide
  - `/documentation` — user documentation
  - `/login` — authentication page for administrators and API-enabled users
  - `/api/*` — lookup and modelling routes

## Getting started
Prerequisites
- Git
- Docker Engine
- Docker Compose

## Environment and configuration
- Copy `.env.example` to `.env` and provide the deployment values.
- Set `JWT_SECRET` to a long random value before you start the application.
- Set `SESSION_COOKIE_SECURE=true` for a production HTTPS deployment.
- Coverage calculations require `GLO30_API_URL`, `GLO30_API_TOKEN`, `ESAWC_API_URL`, `ESAWC_API_TOKEN`, `WPOP_API_URL`, and `WPOP_API_TOKEN`.
- Generated viewsheds are cached in `cache/geojson` by default; set `GEOJSON_CACHE_DIRECTORY` to a persistent volume path to override it. Entries expire after 30 days. When the cache exceeds 1 GB, least-recently-used entries are removed first.

Build and run through Docker Compose:

```bash
docker compose up --build
```

Run the backend suite in its dedicated Python 3.14 test image:

```bash
docker compose build test
docker compose run --rm test pytest
```

Open in your browser:

- App: http://localhost:8000/
- Sign in (unlinked): http://localhost:8000/login
- OpenAPI (Swagger UI): http://localhost:8000/docs
- Quick Start Guide: http://localhost:8000/qsg
- Documentation: http://localhost:8000/documentation
- Database Admin (administrator session only): http://localhost:8000/admin/database/

Create the first administrator after the application database starts:

```bash
docker compose run --rm web-locnet python -m app.admin create-admin admin@example.com
```

The command reads the password from the terminal. It does not print or store the plain password.

Remove a user with the administration command:

```bash
docker compose run --rm web-locnet python -m app.admin remove-user user@example.com
```

## Production database operations

The production database is `runtime/app.db`. Docker Compose bind-mounts the host `runtime/` directory into the application container.
The same directory is mounted read/write by the internal sqlite-web service. It is
available only through the administrator editor at `/admin/database/`, which the application protects;
sqlite-web has no published port or separate credentials.

A normal image rebuild does not replace this file. At container startup, the entry point completes these actions:

1. It checks for the runtime database.
2. If the runtime database is absent, it copies `app/data/app.db` to `runtime/app.db`.
3. If the runtime database exists, it does not copy the seed database.
4. It applies pending Alembic migrations to the runtime database.
5. It starts the application with the existing data.

Thus, `docker compose up --build` keeps the production users, API tokens, caches, and other runtime data.

### First deployment of the separate runtime database

The production `docker-compose.yml` file is not in Git. A Git pull does not update this file.

Complete these steps before the first deployment of this database layout:

1. Stop the application.
2. Back up the existing `app/data/app.db` file outside the repository.
3. Pull the application changes.
4. Copy the database backup to `runtime/app.db`.
5. Update `docker-compose.yml` from `docker-compose.yml.example`.
6. Make sure that `DATABASE_URL` points to `/app/runtime/app.db`.
7. Make sure that Compose mounts `./runtime` at `/app/runtime`.
8. Build and start the application.
9. Examine the application and the Alembic revision before you remove the backup.

Do not rely on the image build to transfer the old production database. Copy the stopped database explicitly.

### Routine production update

Use this procedure for each production update:

1. Stop `web-locnet` before you copy the SQLite file.
2. Copy `runtime/app.db` to a backup location outside `runtime/`.
3. Pull the application changes.
4. Review changes in `docker-compose.yml.example`.
5. Apply necessary changes to the production `docker-compose.yml` file.
6. Run `docker compose up --build -d`.
7. Examine the application logs for Alembic errors.
8. Test the application before you remove the backup.

The entry point applies each pending migration once. A migration can change existing data, so keep a backup for each deployment.

### Moving a server off the nginx proxy

Earlier versions ran an nginx `proxy` service in front of the application. The application serves the database editor itself, and the repository no longer holds `nginx/locnet.conf`. A server that was set up with the proxy must drop it during its update.

A server still has the proxy when its `docker-compose.yml` has a `proxy` service, or when `docker ps` lists a container of the `nginx` image for this project.

If the proxy stays, three things fail after the update:

- The proxy cannot restart, because a pull removes its configuration file.
- The database editor answers with an error. The old proxy asks the application for permission at an address that the application no longer has.
- An upload larger than 1 MB is refused, because nginx applies its default limit. This blocks the larger reference data imports, such as the Doing Business workbook and the population file.

Complete these steps together with the routine production update, before you build and start the application:

1. Find what sends outside traffic to the proxy. For a Cloudflare tunnel, this command shows the address that the tunnel uses, as `originService`:

   ```bash
   docker logs <tunnel container> 2>&1 | grep -i ingress | tail -2
   ```

2. Change that address to the application: `http://web-locnet:8000`. For a Cloudflare tunnel, change the service of each public hostname of the tunnel. A hostname that still points at the proxy stops working.
3. If something on the host, not a container, sent traffic to port 8000 of the proxy, publish the port of the application in its place. `docker-compose.yml.example` shows the `ports` entry of `web-locnet`.
4. Remove the whole `proxy` service from `docker-compose.yml`.
5. Build and start with `--remove-orphans`, which stops and removes the old proxy container:

   ```bash
   docker compose up -d --build --remove-orphans
   ```

6. Test the result: the health check at `/health`, the sign-in, the database editor at `/admin/database/`, and an upload larger than 1 MB on the Reference Data page.

Whatever stands in front of the application must send the public host name in the `Host` header and the public scheme in the `X-Forwarded-Proto` header. A Cloudflare tunnel sends both. When the sign-in or the database editor answers with HTTP 403 after the change, check these two headers first.

A server needs only the `web-locnet` and `sqlite-web` services, and its own tunnel if it has one. The other services in `docker-compose.yml.example` run the tests and the frontend tools.

### Reference-data updates

The file `app/data/app.db` is an immutable seed database. A rebuild does not copy a changed seed over an existing runtime database.

Sign in as an administrator and select **Reference Data**. Download the publisher file listed for the dataset.
Upload the original file with its release label. For population by age, enter the data year.
Match any unknown places, check the years and changes in the report, then confirm the named tables or cancel.
Confirmation replaces the whole dataset, including edits in Database Admin. Doing Business replaces both power tables.
Only confirmation saves mappings. A second upload for the same dataset discards the first. Uploads expire after 24 hours.
Anyone can check the releases at [Data sources](/data-sources).

Allow a 100 MB request body at the reverse proxy for `POST /admin/reference-data/{dataset}/upload`.
The limit includes form fields and multipart overhead. Other requests retain the 1 MB limit.
LocNet stops reading files that expand beyond 300 MB.

Before changing any tables, the reference data migration uses SQLite's online backup to take a consistent
snapshot, even if the database editor is writing to the database. Allow space in the runtime directory for
a full copy alongside any earlier backup. The completed snapshot replaces
`runtime/app.db.before-reference-data-imports`. If the backup fails, the migration stops without changing
the database. Alembic cannot downgrade this change.

To restore, stop the application and the database editor. Preserve the current database and any SQLite sidecar
files together in a separate backup directory. Copy `runtime/app.db.before-reference-data-imports` back to
`runtime/app.db` and start the application and editor from the earlier compatible version.
Restoring loses changes made after the backup, including account changes. Starting the current version runs
the migration again.

### Data-loss risks

Production data can be lost in these conditions:

- An operator deletes or replaces `runtime/app.db`.
- The Compose mount points to a different host directory.
- A new server starts without a copy of the existing `runtime/` directory.
- A migration deletes or incorrectly changes data.
- The SQLite file becomes corrupt and no usable backup exists.

To move the application to a new server, stop the old application and transfer `runtime/app.db` before startup.

Production docs and quick start
- Quick Start Guide: https://locnet.io/qsg
- Documentation: https://locnet.io/documentation

## API usage
- The public SPA uses the separate `/web/api/*` browser-service routes.
- An administrator can enable persistent API access for a normal user.
- Every `/api/*` request requires that token as `Authorization: Bearer TOKEN`.
- The application stores only the token digest and shows the plain token once.
- Signed-in normal users and administrators can open Swagger at `/docs`.

## Playwright tests
Playwright is a browser automation and end-to-end testing framework for web applications. It is useful for checking that the app behaves correctly in real browsers, with real user actions such as clicking, typing, selecting options, and waiting for UI updates. The official documentation is here: [Playwright docs](https://playwright.dev/).

This repository keeps its Playwright tests in the separate `playwright/` package. The tests are in `playwright/tests/` and run in Chromium and Firefox.

| File | What the tests check |
| --- | --- |
| `locnet.spec.ts` | The application loads. The example data can be listed and loaded. A network built from example data gives a report, coverage maps, and export files. |
| `technologies.spec.ts` | Technologies can be selected. A network location needs a technology. |
| `documentation-modal.spec.ts` | The Quick Start Guide opens in a dialog, shows its images, and closes. |
| `auth.spec.ts` | The application is public. Sign-in rejects invalid credentials. A user can sign in, open the API documentation, and sign out. An administrator can create a user and enable API access. |
| `database-editor.spec.ts` | An administrator can browse the reference data in the database editor. An anonymous visitor and a user who is not an administrator cannot open it. |

Install the Playwright packages once:

```bash
docker compose run --rm --no-deps playwright npm ci
```

Run the tests through Docker Compose:

```bash
docker compose rm -sf e2e-sqlite-web test-web e2e-external
docker compose build test-web e2e-external e2e-sqlite-web
docker compose run --rm playwright npm test
docker compose rm -sf e2e-sqlite-web test-web e2e-external
```

1. The first command removes test containers that an earlier run left. The tests then start with a new database.
2. The second command builds the test images from the current code.
3. The third command starts an isolated application on port 8011 and runs the tests against it. The application has its own database editor, and stand-ins for the geospatial and map services. It uses disposable users and data.
4. The last command removes the test containers. The test database is kept in memory, and Docker discards it when the containers stop.


## Contributing
- Issues and pull requests are welcome. Please discuss major changes via an issue before submitting a PR.

## License
- © 2024–2026 APC, SKC, Telco2, ISOC and contributors. See repository's LICENSE file for details.

## Maintainer and support
- For general support, please join the [Community Network Builder Mailing list](https://lists.apc.org/mailman/listinfo/cn-network-builder)
