import asyncio
import logging
from contextlib import asynccontextmanager
from html import escape
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markdown import markdown
from markdown.extensions import Extension
from markdown.treeprocessors import Treeprocessor
from pydantic import BaseModel

from app.config import settings
from app.database import engine
from app.dependencies import (
    CurrentSessionUser,
    DataRepositoryDependency,
    get_current_api_principal,
    get_upload_store,
    reference_navigation,
)
from app.error_handlers import (
    facility_only_network_error_handler,
    import_problem_handler,
    place_search_unavailable_handler,
    unknown_country_handler,
    user_service_error_handler,
)
from app.middleware import RequestSizeLimit
from app.routers import auth, database_admin, lookups, reference_data, users
from app.routers.builder import router as builder_router
from app.schemas.reference_data import ImportProblem
from app.security import new_csrf_token, require_api_csrf, set_csrf_cookie
from app.services.maps import PlaceSearchUnavailable, UnknownCountryError
from app.services.network_validation import FacilityOnlyNetworkError
from app.services.reference_data import (
    get_backhaul,
    get_countries,
    get_frequencies,
    get_midhaul,
    get_network_types,
    get_paf_facilities_charge,
    get_power,
    get_tech_data,
    get_technologies,
    get_text,
    get_tower_details,
    get_towers,
)
from app.services.users import UserServiceError

# HTTP client traces include the full request URL. Keep application INFO records.
logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)
# urllib3 also includes URLs and exception text in connection retry warnings.
logging.getLogger("urllib3.connectionpool").setLevel(logging.ERROR)

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS_DIRECTORY = REPOSITORY_ROOT / "docs"
EXAMPLES_DIRECTORY = DOCUMENTS_DIRECTORY / "examples"


def list_example_filenames(directory: Path) -> list[str]:
    """Return JSON example filenames in display order."""
    return sorted(
        (path.name for path in directory.glob("*.json") if path.is_file()),
        key=str.casefold,
    )


def render_markdown_document(filename: str) -> str:
    """Read a local Markdown document and convert it to HTML for a template."""
    markdown_source = (DOCUMENTS_DIRECTORY / filename).read_text(encoding="utf-8")
    return markdown(markdown_source, extensions=["extra", "toc"])


class FaqAccordionTreeprocessor(Treeprocessor):
    """Group level-two headings and their content into FAQ disclosures."""

    def run(self, root: Element) -> None:
        children = list(root)
        for child in children:
            root.remove(child)

        answer = None
        for child in children:
            if child.tag == "h2":
                details = SubElement(root, "details", {"class": "faq-item", "name": "faq"})
                summary = SubElement(details, "summary")
                summary.append(child)
                answer = SubElement(details, "div", {"class": "faq-answer"})
            elif answer is None:
                root.append(child)
            else:
                answer.append(child)


class FaqAccordionExtension(Extension):
    def extendMarkdown(self, md) -> None:
        md.treeprocessors.register(FaqAccordionTreeprocessor(md), "faq_accordion", 1)


def render_faq_document(filename: str) -> str:
    """Render a Markdown FAQ with level-two headings as accordion items."""
    markdown_source = (DOCUMENTS_DIRECTORY / filename).read_text(encoding="utf-8")
    return markdown(
        markdown_source,
        extensions=["extra", "toc", FaqAccordionExtension()],
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    if not settings.jwt_secret.get_secret_value():
        raise RuntimeError("JWT_SECRET must be configured")
    cleanup = asyncio.create_task(get_upload_store().cleanup_loop())
    try:
        yield
    finally:
        cleanup.cancel()
        await asyncio.gather(cleanup, return_exceptions=True)
        await engine.dispose()


ui_router = APIRouter()

# Set up Jinja2 templates
templates = Jinja2Templates(directory=Path(__file__).resolve().parent / "templates")
spaTemplates = Jinja2Templates(directory=REPOSITORY_ROOT / "spa/dist")


@ui_router.get("/", response_class=HTMLResponse, include_in_schema=False)
async def get_spa(
    request: Request,
    repository: DataRepositoryDependency,
    current_user: CurrentSessionUser,
    lang: str = "en",
    ajax: bool = Query(False),
):
    try:
        # Get the countries data
        country_data = await get_countries(repository)
        # Get the UI text for the selected language
        text_data = await get_text(repository)
        selected_text = {item["element"]: item[lang] for item in text_data}
        frequencies = await get_frequencies(repository)
        technologies = await get_technologies(repository)
        midhaul_data = await get_midhaul(repository)
        backhaul_data = await get_backhaul(repository)
        tower_data = await get_towers(repository)
        tower_details = await get_tower_details(repository)
        all_net_types = await get_network_types(repository)
        tech_data = await get_tech_data(repository)
        paf_facilities_charge = await get_paf_facilities_charge(repository)
        power_types = await get_power(repository)

        if ajax:
            # Return only the text data as JSON for AJAX requests
            return JSONResponse({"text": selected_text, "selected_language": lang})

        example_filenames = list_example_filenames(EXAMPLES_DIRECTORY)

        csrf_token = request.cookies.get(settings.csrf_cookie_name) or new_csrf_token()
        response = spaTemplates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "countries": country_data,
                "text": text_data,
                "selected_language": lang,
                "example_filenames": example_filenames,
                "frequencies": frequencies,
                "technologies": technologies,
                "network_types": all_net_types,
                "power_types": power_types,
                "midhaul_data": midhaul_data,
                "backhaul_data": backhaul_data,
                "tower_data": tower_data,
                "tower_details": tower_details,
                "tech_data": tech_data,
                "paf_facilities_charge": paf_facilities_charge,
                "current_user": (
                    {
                        "email": current_user.email,
                        "is_admin": current_user.is_admin,
                        "api_access_enabled": current_user.api_access_enabled,
                    }
                    if current_user is not None
                    else None
                ),
                "csrf_token": csrf_token,
            },
        )
        if settings.csrf_cookie_name not in request.cookies:
            set_csrf_cookie(response, csrf_token)
        return response
    except Exception as exc:
        logging.exception("Failed to load application data")
        raise HTTPException(status_code=500, detail="Failed to load application data") from exc


@ui_router.get("/app", include_in_schema=False)
async def legacy_application_route():
    return RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)


class ModelQuery(BaseModel):
    iso_3: str
    lang: str


@ui_router.post(
    "/spa-query",
    include_in_schema=False,
    dependencies=[Depends(require_api_csrf)],
)
async def spa_post_handler(
    model_query: ModelQuery,
):
    return JSONResponse({"done": True})


@ui_router.get("/documentation", response_class=HTMLResponse, include_in_schema=False)
async def documentation_page(
    request: Request,
    repository: DataRepositoryDependency,
    current_user: CurrentSessionUser,
    lang: str = "en",
    embedded: bool = Query(False),
):
    try:
        # Get the UI text for the selected language
        text_data = await get_text(repository)
        selected_text = {item["element"]: item[lang] for item in text_data}

        documentation_content = await asyncio.to_thread(
            render_markdown_document,
            "documentation.md",
        )

        return templates.TemplateResponse(
            request=request,
            name="documentation.html",
            context={
                "text": selected_text,
                "selected_language": lang,
                "embedded": embedded,
                "back_href": "/",
                "documentation_content": documentation_content,
            },
        )
    except Exception as exc:
        logging.exception("Failed to load documentation")
        raise HTTPException(status_code=500, detail="Failed to load documentation") from exc


@ui_router.get("/qsg", response_class=HTMLResponse, include_in_schema=False)
async def qsg_page(
    request: Request,
    repository: DataRepositoryDependency,
    current_user: CurrentSessionUser,
    lang: str = "en",
    embedded: bool = Query(False),
):
    try:
        # Get the UI text for the selected language
        text_data = await get_text(repository)
        selected_text = {item["element"]: item[lang] for item in text_data}

        qsg_content = await asyncio.to_thread(render_markdown_document, "qsg.md")

        return templates.TemplateResponse(
            request=request,
            name="qsg.html",
            context={
                "text": selected_text,
                "selected_language": lang,
                "embedded": embedded,
                "back_href": "/",
                "qsg_content": qsg_content,
            },
        )
    except Exception as exc:
        logging.exception("Failed to load Quick Start Guide")
        raise HTTPException(status_code=500, detail="Failed to load Quick Start Guide") from exc


@ui_router.get("/faq", response_class=HTMLResponse, include_in_schema=False)
async def faq_page(
    request: Request,
    repository: DataRepositoryDependency,
    current_user: CurrentSessionUser,
    lang: str = "en",
    embedded: bool = Query(False),
):
    try:
        # Get the UI text for the selected language
        text_data = await get_text(repository)
        selected_text = {item["element"]: item[lang] for item in text_data}

        faq_content = await asyncio.to_thread(render_faq_document, "faq.md")

        return templates.TemplateResponse(
            request=request,
            name="faq.html",
            context={
                "text": selected_text,
                "selected_language": lang,
                "embedded": embedded,
                "back_href": "/",
                "faq_content": faq_content,
            },
        )
    except Exception as exc:
        logging.exception("Failed to load FAQ")
        raise HTTPException(status_code=500, detail="Failed to load FAQ") from exc


@ui_router.get("/health", include_in_schema=False)
async def health_check():
    return {"status": "ok"}


@ui_router.get("/docs", include_in_schema=False, dependencies=[Depends(reference_navigation)])
async def api_documentation(request: Request, current_user: CurrentSessionUser):
    if current_user is None:
        return RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)
    swagger = get_swagger_ui_html(
        openapi_url="/openapi.json",
        title="Community Network Builder API",
    )
    csrf_token = escape(request.cookies.get(settings.csrf_cookie_name, ""))
    email = escape(current_user.email)
    admin_link = ""
    if current_user.is_admin:
        admin_link = (
            '<a href="/manage-users" style="color:#000;background:#fff;'
            "border:1px solid #ccc;border-radius:4px;padding:.5em .75em;"
            'text-decoration:none">Admin Panel</a>'
            f'<a href="/admin/reference-data?lang={request.state.nav_lang}" '
            'style="color:#000;background:#fff;border:1px solid #ccc;'
            'border-radius:4px;padding:.5em .75em;text-decoration:none">'
            f"{escape(request.state.nav_title)}</a>"
        )
    navigation = (
        '<nav style="display:flex;align-items:center;gap:1rem;padding:.75rem 1rem;'
        'background:#eee;color:#222;font-family:sans-serif">'
        '<a href="/" style="color:#222;text-decoration:none;font-size:1.25rem">'
        "Community Network Builder</a>"
        f"{admin_link}"
        f'<span style="margin-left:auto">{email}</span>'
        '<form method="post" action="/logout" style="margin:0">'
        f'<input type="hidden" name="csrf_token" value="{csrf_token}">'
        '<button type="submit" style="background:#fff;border:1px solid #ccc;border-radius:4px;'
        'padding:.5em .75em;cursor:pointer">Sign out</button></form></nav>'
    )
    body = bytes(swagger.body).decode("utf-8").replace("<body>", f"<body>{navigation}", 1)
    return HTMLResponse(body, headers={"Cache-Control": "no-store"})


@ui_router.get("/openapi.json", include_in_schema=False)
async def protected_openapi(request: Request, current_user: CurrentSessionUser):
    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            headers={"WWW-Authenticate": "Bearer"},
        )
    return JSONResponse(request.app.openapi())


@ui_router.get("/robots.txt", include_in_schema=False)
async def robots_txt() -> FileResponse:
    return FileResponse(REPOSITORY_ROOT / "static" / "robots.txt", media_type="text/plain")


def create_app() -> FastAPI:
    application = FastAPI(
        title="Community Network Modeler",
        description="An application to model simple community networks",
        version="2.1",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    application.add_middleware(RequestSizeLimit)
    application.mount(
        "/static",
        StaticFiles(directory=REPOSITORY_ROOT / "static"),
        name="static",
    )
    application.mount(
        "/assets",
        StaticFiles(directory=REPOSITORY_ROOT / "spa/dist/assets"),
        name="assets",
    )
    application.mount(
        "/documentation-assets",
        StaticFiles(directory=DOCUMENTS_DIRECTORY),
        name="documentation-assets",
    )
    api_dependencies = [Depends(get_current_api_principal)]
    web_dependencies = [Depends(require_api_csrf)]
    application.include_router(lookups.router, dependencies=api_dependencies)
    application.include_router(builder_router, dependencies=api_dependencies)
    application.include_router(
        lookups.router,
        prefix="/web",
        include_in_schema=False,
        dependencies=web_dependencies,
    )
    application.include_router(
        builder_router,
        prefix="/web",
        include_in_schema=False,
        dependencies=web_dependencies,
    )
    application.include_router(auth.router)
    application.include_router(users.router, dependencies=[Depends(reference_navigation)])
    application.add_exception_handler(ImportProblem, import_problem_handler)
    application.include_router(database_admin.router)
    application.include_router(reference_data.router)
    application.include_router(ui_router)
    application.add_exception_handler(FacilityOnlyNetworkError, facility_only_network_error_handler)
    application.add_exception_handler(UserServiceError, user_service_error_handler)
    application.add_exception_handler(UnknownCountryError, unknown_country_handler)
    application.add_exception_handler(PlaceSearchUnavailable, place_search_unavailable_handler)
    return application


app = create_app()
