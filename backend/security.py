import os
import secrets
from typing import Annotated

from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader

admin_api_key_header = APIKeyHeader(
    name="X-API-Key",
    scheme_name="AdminAPIKey",
    auto_error=False,
)


def require_admin_api_key(
    api_key: Annotated[str | None, Security(admin_api_key_header)],
) -> None:
    expected_api_key = (os.getenv("ADMIN_API_KEY") or "").strip()
    api_key = (api_key or "").strip()
    if not expected_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin API key is not configured",
        )
    if api_key is None or not secrets.compare_digest(api_key, expected_api_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing admin API key",
        )
