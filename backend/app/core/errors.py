"""Consistent JSON error responses.

Every error body has the same shape, which stays compatible with FastAPI's default
``detail`` key::

    {"detail": ..., "code": "not_found", "request_id": "3f2a..."}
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

from app.core.logging import request_id_var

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


async def http_exception_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    response = error_response(exc.status_code, exc.detail)
    if exc.headers:
        response.headers.update(exc.headers)
    return response


async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    return error_response(422, exc.errors(), code="validation_error")


async def integrity_error_handler(request: Request, exc: IntegrityError) -> JSONResponse:
    # Unique / foreign-key violations are client conflicts, not server faults.
    logger.info("Integrity conflict on %s %s: %s", request.method, request.url.path, exc.orig)
    return error_response(
        409,
        "The request conflicts with existing data (duplicate or invalid reference)",
        code="conflict",
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register handlers for expected errors.

    Unexpected exceptions are turned into 500 responses by
    :class:`app.core.middleware.RequestContextMiddleware`, so they keep the request ID.
    """
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(IntegrityError, integrity_error_handler)  # type: ignore[arg-type]
