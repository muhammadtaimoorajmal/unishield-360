"""Consistent JSON error responses.

Every error body has the same shape, which stays compatible with FastAPI's default
``detail`` key::

    {"detail": ..., "code": "not_found", "request_id": "3f2a..."}

String details and validation messages are translated into the language the request
asks for (``Accept-Language``; see :mod:`app.core.i18n`).
"""

from __future__ import annotations

import logging
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.i18n import negotiate, translate, translate_detail, translate_validation
from app.core.logging import request_id_var
from app.models.enums import Locale

logger = logging.getLogger("unishield.errors")


def _code_for(status_code: int) -> str:
    try:
        return HTTPStatus(status_code).phrase.lower().replace(" ", "_").replace("-", "_")
    except ValueError:
        return "error"


def error_response(status_code: int, detail: object, code: str | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=jsonable_encoder(
            {
                "detail": detail,
                "code": code or _code_for(status_code),
                "request_id": request_id_var.get(),
            }
        ),
    )


def request_locale(request: Request) -> Locale:
    """The language a request asked for in ``Accept-Language``."""
    return negotiate(request.headers.get("accept-language"))


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    detail = translate_detail(exc.detail, request_locale(request))
    response = error_response(exc.status_code, detail)
    if exc.headers:
        response.headers.update(exc.headers)
    return response


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    errors = translate_validation(list(exc.errors()), request_locale(request))
    return error_response(422, errors, code="validation_error")


async def integrity_error_handler(request: Request, exc: IntegrityError) -> JSONResponse:
    # Unique / foreign-key violations are client conflicts, not server faults.
    logger.info("Integrity conflict on %s %s: %s", request.method, request.url.path, exc.orig)
    message = "The request conflicts with existing data (duplicate or invalid reference)"
    return error_response(409, translate(message, request_locale(request)), code="conflict")


def register_exception_handlers(app: FastAPI) -> None:
    """Register handlers for expected errors.

    Unexpected exceptions are turned into 500 responses by
    :class:`app.core.middleware.RequestContextMiddleware`, so they keep the request ID.
    """
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(IntegrityError, integrity_error_handler)  # type: ignore[arg-type]
