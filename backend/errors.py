"""Domain error types mapped to structured V2 JSON error responses."""

from __future__ import annotations


class AppError(Exception):
    """Application exception serialized as {error: {code, message}}."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        """Initialize structured error with HTTP status, machine code, and message."""
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
