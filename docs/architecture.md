# Application Architecture Standard

This document defines the architecture for this Application.

`Must` states a requirement. `Should` states the normal design unless a documented constraint prevents it.

## Execution environment

Docker Compose is the only supported application environment.

* The `Dockerfile` must use `FROM python:3.14-slim` as its base image.
* Development, test, and production images must use CPython 3.14.
* Develop, run, test, lint, format, type-check, and migrate the application through Docker Compose.
* Do not run Python, Uvicorn, pytest, Alembic, Ruff, mypy, or a package manager on the host.
* Do not create a host-side virtual environment.
* Declare every dependency in the repository and install it in the application image.
* Use `docker compose run --rm web-locnet ...` for a one-time application command.
* Use `docker compose exec web-locnet ...` only when the `web-locnet` service is already running.
* Use host tools only for file editing, Git, Docker, and Docker Compose.
* Bind-mount directories that must keep container-generated files.
* Do not fix a missing container dependency with a host installation.
* The project must run on a clean host with Git, Docker Engine, and Docker Compose.

The primary application service name is `web-locnet`. Supporting services may provide the Node.js and Playwright toolchains.

### Standard commands

```bash
docker compose up --build
docker compose down
docker compose run --rm test pytest
docker compose run --rm test pytest --cov=app
docker compose run --rm test ruff check .
docker compose run --rm test ruff format --check .
docker compose run --rm test mypy app/
docker compose run --rm spa npm ci
docker compose run --rm spa npm test
docker compose run --rm spa npm run build
docker compose run --rm playwright npm ci
docker compose run --rm playwright npm test
```

The example Compose configuration must publish the application port on `127.0.0.1` only. Uvicorn must listen on `0.0.0.0` inside the container.
Do not commit `docker-compose.yml` or `.env`. Commit `docker-compose.yml.example`, `.env.example`, `Dockerfile`, and `.dockerignore`.

## Core architecture

* Framework: FastAPI with `async` and `await` throughout.
* Python: CPython 3.14 from the `python:3.14-slim` image.
* Validation: Pydantic v2 request and response schemas.
* Authentication: browser-session JWTs through `python-jose`, optional persistent API tokens, and a configured password-hashing adapter.
* Testing: pytest with `httpx.AsyncClient` and ASGI transport.
* Browser testing: Playwright against the production-built application.

* Runtime: Docker Compose only.

### Project structure

```text
app/
├── main.py              # App factory, lifespan, middleware, exception handlers
├── config.py            # Environment-backed Pydantic settings
├── database.py          # Async engine, session factory, request transaction
├── dependencies.py      # Database, authentication, and service dependencies
├── models/              # SQLAlchemy models
├── schemas/             # Pydantic request and response schemas
├── routers/             # API and UI routes, split by domain
├── services/            # Business rules and lifecycle operations
├── repositories/        # Database queries and persistence operations
└── templates/           # Jinja base and authentication page templates
spa/                      # React and TypeScript single-page application
├── src/                  # Components, features, API client, and unit tests
├── package.json          # Exact frontend dependency versions and commands
└── package-lock.json     # Reproducible npm dependency graph
tests/
├── conftest.py          # Client, database, authentication, and factory fixtures
├── test_routers/        # API and UI integration tests
└── test_services/       # Business-rule unit tests
migrations/              # Alembic environment and revisions
playwright/
├── tests/                # Browser end-to-end tests
├── playwright.config.ts  # Browser and artifact configuration
├── package.json          # Exact Playwright and TypeScript versions
└── package-lock.json     # Reproducible npm dependency graph
```

### Frontend environment

* Node.js 24 LTS is the supported runtime. Node.js must satisfy `>=24 <25`.
* React and React DOM must be version 19.2 or newer within major version 19 and must use identical versions.
* TypeScript must be version 5.9 or newer within major version 5.
* Vite must be version 8.1 or newer within major version 8.
* TypeScript application and Playwright code must pass strict type checking.
* Package manifests must pin exact dependency versions and commit npm lockfiles.
* Automated and container builds must install packages with `npm ci`.
* The SPA and Playwright packages must declare the supported Node.js engine and reject an incompatible engine.
* A major-version upgrade requires an update to this standard and a passing backend, frontend, and Playwright test suite.

The current approved patch versions are React and React DOM 19.2.8, TypeScript 5.9.3, Vite 8.4.6, and Playwright 1.61.1.

### Layer rules

* Routers parse HTTP input and apply dependencies.
* Routers call services. They must not contain business rules or database queries.
* Services own normalization, authorization-independent business rules, and state transitions.
* Use dependency injection for sessions and services.
* Do not use global mutable state.
* Do not use synchronous database drivers or blocking I/O in an async route.
* Move necessary blocking file work to a thread with `asyncio.to_thread`.
* The SPA is the public application UI and is served from `/`.
* The SPA calls same-origin `/web/api` browser-service routes. These routes are excluded from OpenAPI and do not grant access to the external API.
* The SPA must not read or store the session JWT or a persistent API token.
* Client-side visibility rules improve usability but never replace server-side authorization.

API routes must return typed Pydantic response models. UI routes must declare `HTMLResponse` or `RedirectResponse`.
Create separate Pydantic models for create, update, public response, and credential response data.
Never return a raw ORM model or an untyped dictionary from an API route.

### Configuration and secrets

* Read configuration with `pydantic-settings`.
* Supply deployment values through environment variables, Compose environment files, or Docker secrets.
* Do not bake a secret into an image.
* Do not hardcode a production credential or database path.
* Containers must use Compose service names for network connections. They must not use `localhost` for another container.
* An outside service can require its credential in the address of a request. MapTiler takes its API key only as a query parameter.
* The application can put such a credential in the address of a request that it sends to that service. It must not put the credential in an address that it sends to a browser, stores, or logs.

### Reverse proxy and public address

* The application container serves HTTP. A reverse proxy or a tunnel in front of the application supplies HTTPS.
* The application needs no web server of its own in front of it. The Compose configuration has no proxy service.
* The reverse proxy must send the public host name in the `Host` header and the public scheme in the `X-Forwarded-Proto` header.
* The application must read the public host name only from the `Host` header. It must ignore the `X-Forwarded-Host` header.
* The application must read the public scheme from the `X-Forwarded-Proto` header. When the header is absent, it uses the scheme of the request.
* The setting `MAP_PUBLIC_BASE_URL` can hold the public address of the map-tile routes. When it is set, it takes precedence over the headers for that address. It must be the address of the pages of the application.
* The application must reject a request body larger than 1 MB with HTTP 413. This limit applies to every route except the upload route of the reference data imports.
* The upload route of the reference data imports must reject a request body larger than 100 MB with HTTP 413. A reverse proxy in front of the application must allow a request body of 100 MB for that route.

### Local SQLite data

* SQLite is the application database. The application must not depend on Grist or another remote data API for its reference data.
* Use SQLAlchemy's async engine and `aiosqlite` for all request-time database access.
* The request-scoped session must commit one successful transaction and roll back a failed transaction.
* Repositories own SQL queries and persistence operations. Services and routers must not construct SQL.
* Every value supplied by a user or external system must be passed to SQLAlchemy as a bound parameter.
* Create and change application-owned tables only through Alembic migrations.
* Store the runtime database in a bind-mounted data directory and do not commit it.
* If the application distributes reference data in SQLite form, commit it as a separate immutable seed database. Initialise a new runtime database from that seed and then apply migrations.
* Authentication records, API token digests, password-reset state, and mutable caches belong only in the runtime database.

### Error handling

* Let Pydantic return its standard HTTP 422 validation response.
* Raise domain exceptions from services.
* Keep domain exceptions independent of FastAPI.
* Register domain-to-HTTP mappings in `main.py`.
* Use `HTTPException` for HTTP-specific client errors.
* Catch only an exception that the code can recover from or translate.
* Let unexpected exceptions reach the central error handler.
* Log enough context to diagnose an unexpected error.
* Never log a password, password hash, session JWT, persistent token, or secret.
* Do not log the address of an outgoing request. An address can hold a credential. The map-tile address holds the API key.
* Do not log the text of an exception that an HTTP library raises. The text can hold the address.
* When an outgoing request fails, log the name of the outside service and the type of the exception.
* When an outside service answers with an error status, also log the status code. For a coverage service, also log the error detail that the service returns, unless the detail holds the address of the service or a credential.

### Route contract

| Method | Path | Access | Result |
| --- | --- | --- | --- |
| `GET` | `/` | Public | React single-page application, with account controls only when a session is present. |
| `GET` | `/health` | Public | Container health status. |
| `GET` | `/static/*`, `/assets/*`, `/documentation-assets/*` | Public | Static application assets. |
| `GET` | `/app` | Public | Redirect to the canonical application route at `/`. |
| `GET` | `/login` | Public | Unlinked sign-in page. |
| `POST` | `/login` | Public | Browser-session creation and redirect to `/`. |
| `POST` | `/logout` | Session user | Session deletion and redirect to `/`. |
| `GET` | `/robots.txt` | Public | Crawler exclusions for authentication and administration routes. |
| `GET` | `/forgot-password` | Public | Password-reset request page. |
| `POST` | `/forgot-password` | Public | Create and email a password-reset code when the account is eligible. |
| `GET` | `/reset-password` | Public | Form for a reset code and new password. |
| `POST` | `/reset-password` | Public reset code | Consume the code and replace the password. |
| `GET` | `/documentation` | Public | Application documentation. |
| `GET` | `/qsg` | Public | Quick-start guide. |
| `GET` | `/faq` | Public | Frequently asked questions. |
| `GET` | `/docs` | Active session user | Authenticated Swagger UI for normal users and administrators. |
| `GET` | `/openapi.json` | Active session user | Protected OpenAPI document. |
| `GET` | `/manage-users` | Active user | Own account or administrator account list. |
| `POST` | `/users/create` | Administrator | User creation. |
| `POST` | `/users/{user_id}/enable-api` | Administrator | Enable API access and issue the first persistent token. |
| `POST` | `/users/{user_id}/disable-api` | Administrator | Disable API access and revoke the persistent token. |
| `POST` | `/users/{user_id}/regen-token` | Administrator | Replace the persistent token of an API-enabled user. |
| `POST` | `/users/{user_id}/toggle-active` | Administrator | Account activation or deactivation. |
| `POST` | `/users/{user_id}/toggle-admin` | Administrator | Role change. |
| `POST` | `/users/{user_id}/delete` | Administrator | User deletion. |
| Any | `/admin/database/*` | Administrator session | sqlite-web editor for allowlisted application-data tables, served through the application. |
| `GET`, `POST` | `/admin/reference-data`, `/admin/reference-data/*` | Administrator session | Reference data page and the steps of a reference data import. |
| `GET` | `/data-sources` | Public | Releases of the reference data that the server uses. |
| Any | `/api/*` | Active API-enabled normal user's persistent token | External application API response. |
| Any | `/web/api/*` | Public | Browser application service response, excluded from OpenAPI. |

Application API routes must use an `/api` prefix. Use `/api/v1` when external clients need a stable version.

Every `/api/*` request uses `Authorization: Bearer TOKEN`. Session cookies are not API credentials. Persistent API access is available only to an active, non-administrator user whose API access is enabled. The public SPA uses separate `/web/api/*` routes because a server cannot prove that a cookie-less request was initiated by React. Those routes expose only the functionality already available through the public application and are not part of the external API contract.

### Page behavior

* The public home page must show the complete network-modeling application and no sign-in link or other indication that authentication is available.
* Show the localized introductory text below the main menu with at least 1rem of vertical separation.
* The unlinked `/login` page must show the email and password form.
* The sign-in form must link to `/forgot-password`.
* A successful sign-in must redirect to `/` with HTTP 303.
* `/app` must redirect to `/` with HTTP 303.
* When a session is present, the SPA must identify the current user and provide a Sign out control.
* Show an `API` link to `/docs` to each signed-in normal user.
* Show an `Admin Panel` link to `/manage-users` only to a signed-in administrator.
* Show a safe error for invalid credentials or an inactive account.
* Do not expose whether an unknown email exists.
* A password-reset request must always show the same acknowledgement, including for an
  unknown, inactive, or undeliverable email address.
* Use `POST` for every state change.
* Return HTTP 303 after a successful form submission.
* A destructive control must name the action and require confirmation.
* Do not render a control that the current user cannot use.
* Enforce the same authorization on the server.
* Use Bootstrap alerts for expected UI errors.
* Do not put credentials or internal exception details in an alert.

### Administrator database editor

`docs/features/database-editor.md` defines the editor.

`/admin/database/` is a same-origin, administrator-only sqlite-web interface.
The application applies its administrator check to every editor request,
including assets, and then forwards the request to the `sqlite-web` service.
Anonymous requests redirect to `/login`; authenticated non-administrators
receive HTTP 403. Unsafe editor requests require a same-origin `Origin` or `Referer`.

The application must not forward its session cookie or its CSRF cookie to the
`sqlite-web` service. The `sqlite-web` service must not publish a port.

The editor receives the runtime SQLite bind mount but may browse and edit only its
explicit allowlist of application-data tables. Authentication tables and credentials
are never exposed. The sqlite-web wrapper blocks query, schema, index, trigger,
attach, detach, and other DDL operations at both route and SQLite-authorizer levels.
Schema changes remain Alembic-only.

### Reference data imports

`docs/features/reference-data-imports.md` defines the imports, the reference data page, and the data sources page.

An administrator uploads a file of a publisher. The application reads it with the parser for that file and replaces the tables of the dataset.

* Only an administrator session reaches the reference data page and the routes below it. An anonymous request redirects to `/login`. An authenticated non-administrator receives HTTP 403.
* The application must check the administrator session before it reads the body of an upload.
* The application must write an upload to a file in the bind-mounted runtime data directory. It must not hold an upload in memory.
* The application must store an upload only as it was sent. It must unpack a compressed file only while it reads the file, and must never store unpacked data.
* The application must stop reading a file that unpacks to more than 300 MB.
* The application must delete an upload when its import is confirmed, cancelled, or discarded.
* An import must make no request to an outside service.
* An import must replace the tables of a dataset, save the selections of its country mapping as alias entries, and add its entry to the import log in one transaction.
* An import changes rows only. It must not create or change a table. Schema changes remain Alembic-only.
* Each file format of a publisher has its own parser. A parser must not depend on another parser.
* Parsing is blocking file work. It must run in a thread.

### Maps

`docs/features/maps.md` defines the maps, the place search, and the map routes.

The map routes send requests to MapTiler with the API key of the application.

* The API key must stay on the server. A response to the browser must not hold it.
* A map route must answer only a request that comes from a page of the application.
* The map-tile route must forward only the paths that the maps need.
* A map route must send nothing to MapTiler for a request that it rejects.

### Authenticated API documentation

* Disable FastAPI's default public Swagger, ReDoc, and OpenAPI routes.
* Supply protected `/docs` and `/openapi.json` routes for every active session user, including administrators.
* Redirect an anonymous `/docs` request to `/login` with HTTP 303.
* Return HTTP 401 for an anonymous `/openapi.json` request.
* Add the common application navigation to Swagger.

### Browser security

* Store the session JWT in an HTTP-only cookie.
* Set `SameSite=Lax`, `Path=/`, and an explicit maximum age.
* Configure the cookie `Secure` flag from the environment.
* Production HTTPS deployments must enable the `Secure` flag.
* Delete the cookie with the same path and attributes used to create it.
* Protect cookie-authenticated state changes from cross-site request forgery (CSRF).
* Use a CSRF token or strict Origin and Referer validation.
* Do not put a session JWT, persistent token, reset code, password, or password hash in a URL.
* Submit a reset code only in the body of the password-reset form.

## API user-management standard

### User data model

| Field | Requirement |
| --- | --- |
| `id` | Integer primary key. |
| `email` | Lowercase email, maximum 320 characters, unique index. |
| `password_hash` | Password hash only. |
| `api_access_enabled` | Non-null feature flag. New users start with API access disabled. |
| `bearer_token_hash` | Nullable, unique, indexed SHA-256 digest of the current persistent API token. |
| `is_active` | Non-null status flag. New users start active. |
| `is_admin` | Non-null role flag. |
| `created_at` | Non-null UTC creation time. |
| `last_login_at` | Nullable UTC time of the last successful sign-in. |
| `reset_token_hash` | Nullable, indexed SHA-256 digest of the current password-reset code. |
| `reset_token_expires_at` | Nullable UTC expiry time for the current password-reset code. |

Create and change the user table only through Alembic migrations.

### Roles and visibility

* An administrator manages users with an email, password, and browser-session JWT.
* Every visitor accesses the public SPA and its same-origin browser-service calls without authentication.
* An API-enabled normal user can also access protected API routes with one persistent bearer token.
* API access is disabled by default and an administrator turns it on or off through user management.
* An administrator must not have API access enabled or a persistent bearer token.
* An administrator can see all accounts on `/manage-users`.
* A non-administrator can see only their account.
* Show a new persistent token once, immediately after enablement or regeneration. Do not store or redisplay the plain token.
* The enable and regeneration routes may return a no-store credential page instead of an HTTP 303 redirect.
* Show API enablement status, but never a token digest, in user management.
* Never show a password hash in HTML, JSON, logs, errors, or API documentation.
* Exclude credentials from general response schemas.
* Use a dedicated credential response when a route must return a token.

### Identity and password rules

* Validate each email with Pydantic `EmailStr`.
* Convert the email to lowercase before each lookup or write.
* Enforce email uniqueness in both the service and database.
* Validate passwords on the server with a length from 8 through 128 characters.
* Hash a new password with the configured modern password hasher.
* Prefer Argon2 for new hashes and support bcrypt verification for legacy hashes.
* Never store or log a password.

### Password recovery

The password-recovery flow follows the `kiwibrew/mcc_id` design. A user submits an email address.
The service creates a random code and emails it to the user. The user pastes the code and a new
password into the password-reset form.

* Generate a reset code with `secrets.token_urlsafe(48)`. Never store the plain code.
* Store the SHA-256 digest of the code in an indexed database column.
* Expire the code 30 minutes after the service issues it.
* Issue a code only for an active account, but return the same public acknowledgement for every
  syntactically valid email address.
* A new reset request must replace any prior reset code for that account.
* Email the code as plain text. Tell the user to open `/reset-password` and paste the code.
* Do not put the code or the email address in the reset-page URL.
* Send the email through the configured SMTP service without blocking the async event loop.
* If delivery fails, clear the unsent code state, log the failure without credentials, and return
  the same public acknowledgement.
* Hash a submitted code with SHA-256 and find the account by the stored digest.
* Validate the account status and UTC expiry before changing a password.
* Apply the normal 8-through-128-character password validation to the new password.
* After a successful reset, replace the password hash and clear both reset-code fields in the same
  transaction. Thus, the user cannot use the code again.
* Return HTTP 400 with a generic invalid-code error for every failed code validation.
* Redirect a successful reset to `/login` with HTTP 303 and show a confirmation on the sign-in page.
* Read SMTP enablement, host, port, and sender address from settings.

### Credential rules

The service uses two credential types:

1. A signed JWT in an HTTP-only cookie authenticates a browser session.
2. A random persistent token authenticates an API-enabled normal user through the bearer header.

The JWT must contain `sub`, `exp`, and a credential-type claim with the value `session`. The `sub` value identifies the normalized email. The application does not issue or accept short-lived bearer JWTs.

Generate each persistent token with at least 256 bits of secure random input. `secrets.token_urlsafe(32)` is the reference generator. Store only the SHA-256 digest of the token.

* UI routes authenticate only with the session cookie.
* API routes require `Authorization: Bearer TOKEN` and must never use the session cookie.
* Resolve a bearer token by hashing it and finding an active, API-enabled, non-administrator user through the unique digest.
* When an API request has no bearer header, return HTTP 401 with `WWW-Authenticate: Bearer`.
* Never decode a bearer-header value as a JWT.
* Accept only the configured JWT algorithm for the session cookie.
* Reject an invalid, expired, or incorrectly typed session JWT.
* Check `is_active` on every authenticated request.
* Update `last_login_at` only after successful password authentication.
* Never log a full JWT or persistent token.

### Authorization dependencies

Define these reusable dependencies in `app/dependencies.py`:

* `get_current_session_user` resolves the session cookie and can return no user.
* `get_current_active_session_user` requires an authenticated and active browser-session user.
* `get_current_api_principal` requires and resolves a persistent bearer token.
* `get_current_active_session_user` protects Swagger and OpenAPI for both normal users and administrators.
* `get_current_admin_user` requires an active administrator session.
* `get_user_service` creates a service with the request repository and session.

An anonymous API request must return HTTP 401 and `WWW-Authenticate: Bearer`.
An anonymous protected UI request must redirect to `/login`. A disabled account is treated as not signed in. A signed-in account without the required role must receive HTTP 403.

### Lifecycle rules

* Create every user with API access disabled and without a persistent token.
* Enabling API access for a normal user must generate a token, store only its digest, and return the plain token once.
* Disabling API access must clear the token digest and invalidate the token immediately.
* Token regeneration is permitted only for an API-enabled normal user and must invalidate the old token immediately.
* Do not enable API access or generate a persistent token for an administrator.
* Promotion to administrator must disable API access and remove the persistent-token digest.
* Demotion to normal user must leave API access disabled. An administrator may enable it in a separate action.
* Deactivation must stop session and persistent-token access on the next request.
* Do not let an administrator deactivate their own account.
* Do not let an administrator change their own role.
* Do not let an administrator delete their own account.
* Do not remove or deactivate the last active administrator.
* Return HTTP 404 when the target user does not exist.
* Return HTTP 409 when the email already exists.
* Return HTTP 400 for a prohibited lifecycle operation.

### User-management layers

* The router parses forms, applies dependencies, and returns a redirect.
* The user service owns email normalization, hashing, token generation, and lifecycle safeguards.
* The user repository owns user queries and persistence operations.
* A router must not access `service.repository`.
* The request transaction must commit all successful changes and roll back each failure.

### Bootstrap and operations

Supply `python -m app.admin create-admin EMAIL` to create the first administrator.
Supply `python -m app.admin remove-user EMAIL` to remove a user.

* Run the command only through `docker compose run --rm web-locnet ...`.
* Use the same service and repository layers as the web application.
* Do not print a password, password hash, JWT, or persistent token.
* Store the runtime SQLite database in a bind-mounted data directory.
* Set a long random JWT secret before a production start.

## Code quality standard

Ruff checks and formats the Python code. mypy checks its types. `pyproject.toml` holds the configuration of both tools.

* Ruff must enforce the rule groups `E`, `F`, `I`, `UP`, `B`, and `ASYNC`.
* The line length is 100 characters. The target version is Python 3.14.
* Ruff must accept the FastAPI parameter functions, such as `Depends`, `Form`, and `Query`, as argument defaults.
* mypy must use the Pydantic plugin. It must check the body of an untyped function, reject an implicit optional type, and report an unused `type: ignore` comment.
* The requirements files must pin Ruff, mypy, and each type package in the test image to an exact version. This includes a type package that another type package installs.
* Each third-party library that the checked code imports must have type information. When a library does not include it, install its type package in the test image. Do not turn off the import check for a library that has a type package.
* When a library has no type information and no type package, name it in the mypy configuration as a library without types. `numpy_financial` is the only such library.
* Run Ruff and mypy in the `test` service. Its database is temporary, so a check cannot change the runtime database.
* Ruff checks every Python file in the repository. mypy checks every Python file in `app/`. No file is excluded from either check.

## Testing standard

Tests must use a separate database. Each pytest repository and API integration test must use an isolated transaction that rolls back. Playwright must use a disposable end-to-end database that is reset to deterministic seed data.
Mock external services, but use the real test database engine for repository and API integration tests.

The test suite must cover these cases:

* A valid sign-in sets the configured session cookie.
* Invalid credentials do not create a session.
* A password-reset request has the same response for unknown, inactive, and active accounts.
* A reset email contains a code with a 30-minute expiry while the database stores only its digest.
* A valid reset code changes the password, is single-use, and redirects with HTTP 303.
* Invalid, expired, reused, and inactive-account reset codes do not change a password.
* A second reset request invalidates the first code.
* Password-reset delivery does not block the async event loop, and delivery failure does not reveal
  whether the account exists.
* An inactive user cannot sign in or use the API.
* A browser session cannot authenticate an `/api/*` request.
* The public SPA can complete its normal workflow through `/web/api/*` without authentication.
* An enabled persistent token can authenticate an API request, while a disabled or replaced token cannot.
* The application does not issue or accept a short-lived bearer JWT.
* Anonymous users can access the SPA but cannot access Swagger, OpenAPI, user management, or `/api/*`.
* Active normal users and administrators can access Swagger and OpenAPI.
* A non-administrator sees only their account and cannot call an administrator route.
* An administrator can make each permitted lifecycle change.
* Self-protection rules reject each prohibited lifecycle change.
* The service protects the last active administrator.
* Enabling API access returns a persistent token once, and disabling access invalidates it.
* A replacement token works and the old token fails.
* Promotion disables API access, while demotion leaves API access disabled.
* User pages and API responses never contain a password hash.
* Public and authenticated UI pages use the same light application styling without a black navigation bar.
* The navigation provides the controls allowed for the current user and a CSRF-protected Sign out form.
* Swagger uses the equivalent light navigation and control layout.
* UI mutations reject requests without valid CSRF protection.
* Successful form routes return HTTP 303 and show the changed state.
* Only an administrator session reaches the database editor. An anonymous editor request redirects to `/login`, and a non-administrator receives HTTP 403.
* A cross-site editor request that changes data is rejected.
* The application does not forward its session cookie or its CSRF cookie to the editor.
* An editor request receives HTTP 502 when the editor service does not answer.
* A request body larger than 1 MB receives HTTP 413 on every route except the upload route of the reference data imports.
* The application ignores the `X-Forwarded-Host` header.
* A map route rejects a request that does not come from a page of the application, and sends nothing to MapTiler for it.
* The map-tile route answers HTTP 404 for a path that the maps do not need, and sends nothing to MapTiler for it.
* The place search sends the API key to MapTiler. The key is not in the response to the browser or in the logs.
* The place search answers HTTP 502 when MapTiler does not answer or answers with an error status.
* Only an administrator session reaches the reference data page and the routes below it. An anonymous request redirects to `/login`, and a non-administrator receives HTTP 403.
* A request to a reference data route that changes data is rejected without valid CSRF protection.
* The upload route of the reference data imports accepts a body larger than 1 MB, and answers HTTP 413 for a body larger than 100 MB.
* An upload from a user who is not an administrator is rejected before the application reads its body.
* Each parser reads a file in the format of its publisher and gives the expected rows.
* Each parser rejects a file that lacks a sheet or a column that it needs, and a file for a different indicator.
* An import of a file that unpacks to more than 300 MB stops, and no unpacked data is on disk during or after an import.
* An import changes no table before the administrator confirms it.
* A confirmed import replaces all rows of each table of its dataset and adds one entry to the import log. A failed import changes no table.
* An unmatched identifier stops an import until the administrator maps it. A confirmed import saves the selection as an alias entry, which applies to the next import. A cancelled import saves no alias entry.
* An upload that is cancelled, confirmed, or older than 24 hours is deleted.
* The data sources page shows the release of the latest import of each dataset.
* The reference data page and the data sources page show their text in English and in Spanish.

Run all tests and checks through Docker Compose. The suite must run from a clean checkout without host dependencies.

### Model scenario tests

The financial model has no reference results. The model scenario tests show that a change leaves the results of the model as they were. They do not show that the results are correct.

* Each file in `docs/examples/` is a model scenario. The name of a scenario is its file name without `.json`.
* Each scenario has a folder, `tests/model_scenarios/<name>/`, with two files: `outside_data.json` and `expected_output.json`.
* `outside_data.json` holds the outside data that the model used for the scenario when it was recorded: each answer of the terrain, land-cover, and population services, and each solar record.
* A recording starts from a new copy of the seed database. The model takes a solar record from the solar cache of the seed database when the cache has one, as the application does. It requests the solar service only when the cache has none.
* `expected_output.json` holds the complete output of the model for the scenario.
* A scenario test runs the model with the scenario as its input. It answers each request for outside data from `outside_data.json`. It uses a new copy of the seed database. It makes no network request.
* A request for outside data that `outside_data.json` does not hold fails the test.
* The test compares the output of the model with `expected_output.json`. The comparison is exact. Numbers have no tolerance.
* When the outputs differ, the test lists each value that differs: its place in the output, the expected value, and the new value.
* Do not change an expected output to make a test pass. Change it only when the change in the results is intended. A pull request that changes an expected output must list the values that changed and give the reason.
* Record outside data from the real services, and only on purpose. A test never records.
* Re-record outside data only as a change of its own. Do not change application code in the same change.
* The model scenario tests are part of the backend tests.
* A test must cover each rejection that the model gives for an invalid network.

### Playwright browser tests

* Playwright is the required browser end-to-end test framework.
* Run Playwright through Docker Compose against the production-built SPA and FastAPI application.
* The Playwright package and container image must use matching Playwright versions.
* Use `http://web-locnet:8000` as the default Compose-network base URL and allow an environment override.
* Wait for an application health check before the browser suite starts.
* Tests must use an isolated disposable database, deterministic seed data, and separate administrator, API-disabled user, and API-enabled user identities.
* Tests must not depend on execution order or fixed-duration sleeps.
* Prefer accessible role and label locators. Use stable test IDs when no accessible locator identifies the control.
* Use Playwright web-first assertions and observable response or UI conditions.
* Run Chromium on every change and Firefox in CI. WebKit may run as a scheduled compatibility check.
* Retain traces, screenshots, and the HTML report for failed CI tests.
* Browser tests must cover the anonymous SPA workflow, the unlinked sign-in route, sign-in, sign-out, failed and inactive sign-in, password recovery, Swagger and OpenAPI authorization, bearer-token enforcement, CSRF rejection, API enablement and revocation, role-based controls, administrator lifecycle operations, the administrator database editor, the zoom buttons of the maps, the place search, a reference data import, and the data sources page.

## Prohibited patterns

* Host-side application commands or dependencies.
* Host-side Node.js, npm, Vite, or Playwright commands or dependencies.
* Synchronous database access in an async request.
* Raw ORM objects or untyped dictionaries from API routes.
* Public Swagger or OpenAPI documents.
* UI controls without matching server authorization.
* Password hashes in a user interface or response.
* Plain persistent API tokens in the database or redisplayed after initial issue.
* Short-lived bearer JWT issue or acceptance.
* Session JWTs, persistent tokens, reset codes, reset-code digests, passwords, or secrets in logs
  and URLs. The only exception is a credential in the address of a request to an outside service
  that requires it there.
* A committed runtime SQLite database.
* Hardcoded deployment configuration.
* Global mutable application state.
* State changes through `GET` routes.
* Manual container changes that are absent from the repository.
* A published port on the `sqlite-web` service.
* A route to the database editor that does not pass through the application.
* Unpacked data of an uploaded file on disk.
* A reference data import that makes a request to an outside service.
