import logging

from fastapi import Request, status
from fastapi.responses import HTMLResponse, JSONResponse

from app.routers.reference_data import render
from app.schemas.reference_data import ImportProblem
from app.services.users import (
    ApiAccessAlreadyEnabled,
    ApiAccessNotEnabled,
    ApiAccessProhibited,
    EmailAlreadyExists,
    InvalidCredentials,
    InvalidResetCode,
    LifecycleOperationProhibited,
    UserNotFound,
)


async def facility_only_network_error_handler(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status.HTTP_400_BAD_REQUEST)


async def user_service_error_handler(
    request: Request,
    error: Exception,
) -> JSONResponse:
    if isinstance(error, UserNotFound):
        return JSONResponse({"detail": "User not found"}, status.HTTP_404_NOT_FOUND)
    if isinstance(error, EmailAlreadyExists):
        return JSONResponse({"detail": "Email already exists"}, status.HTTP_409_CONFLICT)
    if isinstance(error, InvalidCredentials):
        return JSONResponse(
            {"detail": "Invalid credentials"},
            status.HTTP_401_UNAUTHORIZED,
            headers={"WWW-Authenticate": "Bearer"},
        )
    if isinstance(error, InvalidResetCode):
        return JSONResponse(
            {"detail": "The reset code is invalid or expired"},
            status.HTTP_400_BAD_REQUEST,
        )
    if isinstance(
        error,
        (
            ApiAccessAlreadyEnabled,
            ApiAccessNotEnabled,
            ApiAccessProhibited,
            LifecycleOperationProhibited,
        ),
    ):
        return JSONResponse(
            {"detail": "The requested lifecycle operation is prohibited"},
            status.HTTP_400_BAD_REQUEST,
        )
    logging.error("Unmapped user service error: %s", type(error).__name__)
    return JSONResponse(
        {"detail": "Internal server error"},
        status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


async def unknown_country_handler(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": "Country not found."}, status.HTTP_404_NOT_FOUND)


async def place_search_unavailable_handler(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": "Place search is not available."}, status.HTTP_502_BAD_GATEWAY)


async def import_problem_handler(request: Request, error: Exception) -> HTMLResponse:
    assert isinstance(error, ImportProblem)
    values = {}
    if request.method == "GET" and error.element != "refdata_error_expired":
        values["upload_id"] = request.path_params["upload_id"]
    return render(request, "reference_review", 400, error=error.element, **values)
