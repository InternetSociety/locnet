"""Administrator-only access to the database editor."""

import logging

import httpx
from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse

from app.dependencies import CurrentSessionUser, DatabaseEditorClient, get_current_admin_user
from app.security import require_same_origin
from app.services.database_editor import forward_editor_request

router = APIRouter()
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@router.api_route(
    "/admin/database/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"],
    response_class=HTMLResponse,
    include_in_schema=False,
)
async def database_editor(
    request: Request,
    current_user: CurrentSessionUser,
    client: DatabaseEditorClient,
) -> Response:
    if current_user is None:
        return RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)
    await get_current_admin_user(current_user)
    if request.method in UNSAFE_METHODS:
        require_same_origin(request)
    try:
        return await forward_editor_request(request, client)
    except (httpx.HTTPError, httpx.InvalidURL, httpx.StreamError) as exc:
        logging.error("sqlite-web request failed: %s", type(exc).__name__)
        if not isinstance(exc, httpx.RequestError):
            return PlainTextResponse("Internal Server Error", status_code=500)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY) from exc
