"""Domain exceptions and FastAPI error handlers."""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse


class MWIError(Exception):
    """Base application error."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code: str = "internal_error"

    def __init__(self, message: str, detail: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.detail = detail


class DatasetNotFoundError(MWIError):
    """Raised when the dataset directory or enterprise SQLite file is missing."""

    status_code = status.HTTP_404_NOT_FOUND
    error_code = "dataset_not_found"


class IngestionError(MWIError):
    """Raised when an ingestion operation fails unrecoverably."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    error_code = "ingestion_error"


class SQLSecurityError(MWIError):
    """Raised when a SQL query violates read-only or allowlist rules."""

    status_code = status.HTTP_400_BAD_REQUEST
    error_code = "sql_security_violation"


class RetrievalError(MWIError):
    """Raised when search/retrieval fails."""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code = "retrieval_error"


def register_exception_handlers(app: FastAPI) -> None:
    """Attach structured JSON exception handlers to the FastAPI app."""

    @app.exception_handler(MWIError)
    async def handle_mwi_error(_: Request, exc: MWIError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": exc.error_code,
                "message": exc.message,
                "detail": exc.detail,
            },
        )
