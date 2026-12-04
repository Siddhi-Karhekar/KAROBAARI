import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import request_id_var
from app.core.responses import UTF8JSONResponse

logger = logging.getLogger(__name__)


class AppError(Exception):
    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    code: str = "internal_error"
    public_message: str = "Something went wrong. Please try again."


class ServiceUnavailableError(AppError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "assistant_unavailable"
    public_message = "The assistant is temporarily unavailable. Please try again shortly."


def _error_body(code: str, message: str) -> dict[str, object]:
    return {"error": {"code": code, "message": message, "request_id": request_id_var.get()}}


def internal_error_response() -> UTF8JSONResponse:
    return UTF8JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=_error_body(AppError.code, AppError.public_message),
    )


async def _handle_app_error(_: Request, exc: Exception) -> UTF8JSONResponse:
    if not isinstance(exc, AppError):
        return internal_error_response()
    logger.warning("Handled application error", extra={"error_code": exc.code})
    return UTF8JSONResponse(
        status_code=exc.status_code, content=_error_body(exc.code, exc.public_message)
    )


async def _handle_http_error(_: Request, exc: Exception) -> UTF8JSONResponse:
    if not isinstance(exc, StarletteHTTPException):
        return internal_error_response()
    message = exc.detail if isinstance(exc.detail, str) else "Request failed."
    return UTF8JSONResponse(
        status_code=exc.status_code,
        content=_error_body("http_error", message),
        headers=exc.headers,
    )


async def _handle_validation_error(_: Request, exc: Exception) -> UTF8JSONResponse:
    if not isinstance(exc, RequestValidationError):
        return internal_error_response()
    fields = [".".join(str(part) for part in error["loc"][1:]) for error in exc.errors()]
    return UTF8JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={**_error_body("invalid_request", "The request is invalid."), "fields": fields},
    )


async def _handle_unexpected_error(_: Request, exc: Exception) -> UTF8JSONResponse:
    logger.error("Unhandled error", exc_info=exc)
    return internal_error_response()


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _handle_app_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(Exception, _handle_unexpected_error)
