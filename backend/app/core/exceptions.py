# ==========================================
# DOCFLOW AI - EXCEPTION HANDLING
# ==========================================

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from starlette.exceptions import HTTPException as StarletteHTTPException


# ==========================================
# LOGGER
# ==========================================

logger = logging.getLogger(__name__)


# ==========================================
# STANDARD ERROR CODES
# ==========================================

HTTP_ERROR_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "FILE_TOO_LARGE",
    415: "UNSUPPORTED_FILE_TYPE",
    422: "VALIDATION_ERROR",
    429: "TOO_MANY_REQUESTS",
    500: "INTERNAL_SERVER_ERROR",
    503: "SERVICE_UNAVAILABLE",
}


# ==========================================
# BASE APPLICATION EXCEPTION
# ==========================================

class AppException(Exception):
    """
    Custom exception for DocFlow AI.

    All application errors should use
    a consistent error code and message.
    """

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: dict[str, object] | None = None,
    ):

        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details

        super().__init__(message)


# ==========================================
# AUTHENTICATION EXCEPTIONS
# ==========================================

class AuthenticationError(AppException):

    def __init__(
        self,
        message: str = "Authentication failed."
    ):

        super().__init__(
            code="AUTHENTICATION_FAILED",
            message=message,
            status_code=401
        )


class PermissionDeniedError(AppException):

    def __init__(
        self,
        message: str = "You do not have permission to perform this action."
    ):

        super().__init__(
            code="PERMISSION_DENIED",
            message=message,
            status_code=403
        )


# ==========================================
# RESOURCE EXCEPTIONS
# ==========================================

class ResourceNotFoundError(AppException):

    def __init__(
        self,
        resource: str = "Resource"
    ):

        super().__init__(
            code="RESOURCE_NOT_FOUND",
            message=f"{resource} was not found.",
            status_code=404
        )


class ResourceConflictError(AppException):

    def __init__(
        self,
        message: str = "The requested action conflicts with existing data."
    ):

        super().__init__(
            code="RESOURCE_CONFLICT",
            message=message,
            status_code=409
        )


# ==========================================
# DOCUMENT EXCEPTIONS
# ==========================================

class InvalidDocumentTypeError(AppException):

    def __init__(self):

        super().__init__(
            code="INVALID_DOCUMENT_TYPE",
            message="Document type must be INVOICE or PO.",
            status_code=422
        )


class InvalidFileTypeError(AppException):

    def __init__(self):

        super().__init__(
            code="INVALID_FILE_TYPE",
            message="Only PDF, JPG, JPEG and PNG files are supported.",
            status_code=415
        )


class FileTooLargeError(AppException):

    def __init__(self):

        super().__init__(
            code="FILE_TOO_LARGE",
            message="The uploaded file exceeds the maximum allowed size.",
            status_code=413
        )


class TooManyPagesError(AppException):

    def __init__(self):

        super().__init__(
            code="TOO_MANY_PAGES",
            message="The PDF exceeds the maximum allowed number of pages.",
            status_code=422
        )


class DocumentProcessingError(AppException):

    def __init__(
        self,
        message: str = "Document processing failed."
    ):

        super().__init__(
            code="DOCUMENT_PROCESSING_FAILED",
            message=message,
            status_code=500
        )


# ==========================================
# AI INTEGRATION EXCEPTIONS
# ==========================================

class AIServiceError(AppException):

    def __init__(self):

        super().__init__(
            code="AI_SERVICE_ERROR",
            message="The AI processing service is currently unavailable.",
            status_code=503
        )


# ==========================================
# STANDARD ERROR RESPONSE
# ==========================================

def create_error_response(
    status_code: int,
    code: str,
    message: str,
    headers: dict[str, str] | None = None,
    details: dict[str, object] | None = None,
) -> JSONResponse:
    """Return the standard API error envelope (with optional details)."""

    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details,
            }
        },
        headers=headers,
    )


# ==========================================
# CUSTOM APPLICATION ERROR HANDLER
# ==========================================

async def app_exception_handler(
    request: Request,
    exc: AppException
) -> JSONResponse:

    headers = None

    if exc.status_code == 401:
        headers = {
            "WWW-Authenticate": "Bearer"
        }

    return create_error_response(
        status_code=exc.status_code,
        code=exc.code,
        message=exc.message,
        headers=headers,
        details=exc.details,
    )


# ==========================================
# HTTP EXCEPTION HANDLER
# ==========================================

async def http_exception_handler(
    request: Request,
    exc: StarletteHTTPException
) -> JSONResponse:

    code = HTTP_ERROR_CODES.get(
        exc.status_code,
        "HTTP_ERROR"
    )

    if isinstance(exc.detail, str):
        message = exc.detail
    else:
        message = "The request could not be completed."

    return create_error_response(
        status_code=exc.status_code,
        code=code,
        message=message,
        headers=exc.headers
    )


# ==========================================
# REQUEST VALIDATION HANDLER
# ==========================================

async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    # Expose field paths and error types, but never raw input values or
    # Pydantic error context (which may include sensitive user input).
    issues = []

    for error in exc.errors():
        location = error.get("loc", ())
        error_type = error.get("type", "invalid")

        field = ".".join(str(part) for part in location)

        issues.append({
            "field": field,
            "type": str(error_type),
        })

    return create_error_response(
        status_code=422,
        code="VALIDATION_ERROR",
        message="The request contains invalid or missing data.",
        details={"issues": issues},
    )


# ==========================================
# UNHANDLED EXCEPTION HANDLER
# ==========================================

async def general_exception_handler(
    request: Request,
    exc: Exception
) -> JSONResponse:

    logger.error(
        "Unhandled error during %s %s",
        request.method,
        request.url.path,
        exc_info=(
            type(exc),
            exc,
            exc.__traceback__
        )
    )

    return create_error_response(
        status_code=500,
        code="INTERNAL_SERVER_ERROR",
        message="An unexpected server error occurred."
    )


# ==========================================
# REGISTER EXCEPTION HANDLERS
# ==========================================

def register_exception_handlers(
    app: FastAPI
) -> None:

    """
    Register all global exception handlers.

    This function will be called
    from the main FastAPI application.
    """

    app.add_exception_handler(
        AppException,
        app_exception_handler
    )

    app.add_exception_handler(
        StarletteHTTPException,
        http_exception_handler
    )

    app.add_exception_handler(
        RequestValidationError,
        validation_exception_handler
    )

    app.add_exception_handler(
        Exception,
        general_exception_handler
    )