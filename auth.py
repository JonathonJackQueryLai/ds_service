"""
API Key authentication dependency for FastAPI.

Supports two authentication methods:
1. Authorization: Bearer <api_key>  (standard, preferred)
2. X-API-Key: <api_key>            (convenience for simple requests)
"""
import secrets
from typing import Optional

from fastapi import Depends, HTTPException, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from starlette.status import HTTP_401_UNAUTHORIZED, HTTP_403_FORBIDDEN

from config import settings

security = HTTPBearer(auto_error=False)


async def verify_api_key(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
) -> None:
    """FastAPI dependency that validates the client's API key.

    Raises HTTPException(401) if no key is provided.
    Raises HTTPException(403) if the key is invalid.
    """
    token: Optional[str] = None

    if credentials:
        token = credentials.credentials
    elif x_api_key:
        token = x_api_key

    if not token:
        raise HTTPException(
            status_code=HTTP_401_UNAUTHORIZED,
            detail="Missing API key. Provide it via Authorization: Bearer <key> or X-API-Key: <key> header.",
        )

    # Constant-time comparison to prevent timing attacks
    if not secrets.compare_digest(token, settings.proxy_api_key):
        raise HTTPException(
            status_code=HTTP_403_FORBIDDEN,
            detail="Invalid API key.",
        )
