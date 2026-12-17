from dataclasses import dataclass
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials

from app.core.config import Settings, get_settings
from app.core.security import bearer_scheme, decode_access_token, extract_token_from_request
from app.services.store import get_store


@dataclass
class AdminSession:
    username: str
    jti: str
    token: str


async def require_cms_admin(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> AdminSession:
    token = extract_token_from_request(request, credentials, settings)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(token, settings.JWT_SECRET_KEY)
    jti = payload.get("jti")
    subject = payload.get("sub")
    if not jti or not subject:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed session token",
        )

    store = get_store(settings)
    session_row = await store.get_session(jti)
    if not session_row or session_row.get("revoked_at") is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been logged out or revoked",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return AdminSession(username=subject, jti=jti, token=token)
