from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from python_multipart.multipart import parse_options_header

from app.config import settings
from app.dependencies import (
    ConfirmationService,
    CurrentSessionUser,
    DataRepositoryDependency,
    Lang,
    ReferenceService,
    get_current_admin_user,
)
from app.models import User
from app.schemas.reference_data import Dataset, ImportProblem
from app.security import new_csrf_token, require_same_origin, set_csrf_cookie
from app.services.reference_data import get_site_text_by_language
from app.services.reference_uploads import MAX_UPLOAD_BYTES

templates = Jinja2Templates(directory=Path(__file__).resolve().parents[1] / "templates")


async def prepare_page(
    request: Request, repo: DataRepositoryDependency, lang: Lang, current: CurrentSessionUser
) -> None:
    labels = await get_site_text_by_language(repo, lang)
    request.state.nav_title = labels["refdata_title"]
    request.state.nav_lang = lang
    request.state.page = {
        "text": labels,
        "lang": lang,
        "current_user": current,
        "csrf_token": request.cookies.get(settings.csrf_cookie_name) or new_csrf_token(),
    }


def render(request: Request, name: str, status_code: int = 200, **values) -> HTMLResponse:
    context = {**request.state.page, **values}
    response = templates.TemplateResponse(
        request=request,
        name=name + ".html",
        context=context,
        status_code=status_code,
        headers={"Cache-Control": "no-store"},
    )
    if context["current_user"]:
        set_csrf_cookie(response, context["csrf_token"])
    return response


router = APIRouter(include_in_schema=False, dependencies=[Depends(prepare_page)])
BASE = "/admin/reference-data"


async def administrator(request: Request, current: CurrentSessionUser) -> User:
    if current is None:
        raise HTTPException(303, headers={"Location": "/login"})
    user = await get_current_admin_user(current)
    if request.method == "POST":
        require_same_origin(request)
    return user


Admin = Annotated[User, Depends(administrator)]


def read_dataset(dataset: str) -> Dataset:
    try:
        return Dataset[dataset]
    except KeyError as exc:
        raise HTTPException(404) from exc


Source = Annotated[Dataset, Depends(read_dataset)]


async def upload_chunks(request: Request) -> AsyncIterator[bytes]:
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_UPLOAD_BYTES:
            raise HTTPException(413)
        yield chunk


@router.post(BASE + "/{dataset}/upload", response_class=RedirectResponse)
async def upload(
    request: Request, admin: Admin, source: Source, service: ReferenceService, lang: Lang
) -> RedirectResponse:
    if int(request.headers.get("content-length", "0")) > MAX_UPLOAD_BYTES:
        raise HTTPException(413)
    media, params = parse_options_header(request.headers.get("content-type"))
    boundary = params.get(b"boundary")
    chunks = upload_chunks(request)
    try:
        if media != b"multipart/form-data" or not boundary or len(boundary) > 200:
            raise ImportProblem("format")
        pending = await service.uploads.receive(source, chunks, boundary)
    except ImportProblem:
        # Enforce the byte limit even if the multipart decoder rejected an early chunk.
        async for _ in chunks:
            pass
        raise
    return RedirectResponse(f"{BASE}/{source.name}/{pending.id}?lang={lang}", 303)


@router.get(BASE, response_class=HTMLResponse)
async def reference_page(
    request: Request, admin: Admin, service: ReferenceService, done: bool = False
) -> HTMLResponse:
    return render(
        request,
        "reference_data",
        history=await service.releases(),
        done=done,
        year=date.today().year,
    )


@router.get("/data-sources", response_class=HTMLResponse)
async def data_sources(request: Request, service: ReferenceService) -> HTMLResponse:
    return render(request, "data_sources", history=await service.releases())


REVIEW = BASE + "/{dataset}/{upload_id}"


@router.get(REVIEW, response_class=HTMLResponse)
async def review(
    request: Request, admin: Admin, source: Source, upload_id: str, service: ReferenceService
) -> HTMLResponse:
    pending = await service.uploads.load(source, upload_id)
    result = await service.review(source, pending)
    return render(request, "reference_review", source=source, pending=pending, result=result)


@router.post(REVIEW + "/map", response_class=RedirectResponse)
async def map_places(
    request: Request,
    admin: Admin,
    source: Source,
    upload_id: str,
    service: ReferenceService,
    lang: Lang,
) -> RedirectResponse:
    async with request.form() as form:
        choices = {
            key.removeprefix("place:"): None if val == "-" else str(val)
            for key, val in form.items()
            if key.startswith("place:") and val
        }
    await service.map_places(source, upload_id, choices)
    return RedirectResponse(f"{BASE}/{source.name}/{upload_id}?lang={lang}", 303)


@router.post(REVIEW + "/confirm", response_class=RedirectResponse)
async def confirm(
    admin: Admin, source: Source, upload_id: str, service: ConfirmationService, lang: Lang
) -> RedirectResponse:
    await service.confirm(source, upload_id, admin.email)
    return RedirectResponse(f"{BASE}?lang={lang}&done=1", 303)


@router.post(REVIEW + "/cancel", response_class=RedirectResponse)
async def cancel(
    admin: Admin, source: Source, upload_id: str, service: ReferenceService, lang: Lang
) -> RedirectResponse:
    await service.cancel(source, upload_id)
    return RedirectResponse(f"{BASE}?lang={lang}", 303)
