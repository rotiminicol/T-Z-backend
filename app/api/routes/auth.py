from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.api.deps import AdminSession, require_cms_admin
from app.core.config import Settings, get_settings
from app.core.security import create_access_token, extract_client_ip, verify_admin_credentials
from app.core.passwords import verify_password
from app.models.schemas import AuthMeResponse, LoginRequest, LoginResponse
from app.services.store import get_store

router = APIRouter(prefix="/auth", tags=["CMS Authentication"])


@router.post("/login", response_model=LoginResponse)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> LoginResponse:
    """
    Authenticate the single CMS admin credential and create a tracked session.
    Sets an HttpOnly cookie AND returns a Bearer token for SPA/API clients.
    """
    store = get_store(settings)
    if settings.supabase_configured:
        credential = await store.get_admin_credential()
        valid = bool(
            credential
            and body.username.strip() == credential.get("username", "")
            and verify_password(body.password, credential.get("password_hash", ""))
        )
        username = credential.get("username", "") if credential else ""
    else:
        valid = verify_admin_credentials(body.username, body.password, settings)
        username = settings.CMS_ADMIN_USERNAME
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid CMS username or password",
        )

    token_data = create_access_token(
        subject=username,
        secret_key=settings.JWT_SECRET_KEY,
        expire_hours=settings.JWT_EXPIRE_HOURS,
    )

    await store.create_session(
        {
            "jti": token_data["jti"],
            "username": username,
            "issued_at": token_data["issued_at"],
            "expires_at": token_data["expires_at"],
            "revoked_at": None,
            "ip_address": extract_client_ip(request),
            "user_agent": request.headers.get("user-agent", "")[:500],
        }
    )

    response.set_cookie(
        key=settings.AUTH_COOKIE_NAME,
        value=token_data["access_token"],
        httponly=True,
        secure=settings.AUTH_COOKIE_SECURE,
        samesite="lax",
        max_age=token_data["expires_in"],
        path="/",
    )

    return LoginResponse(
        access_token=token_data["access_token"],
        expires_in=token_data["expires_in"],
        expires_at=token_data["expires_at"],
        username=username,
    )


@router.post("/logout")
async def logout(
    response: Response,
    session: AdminSession = Depends(require_cms_admin),
    settings: Settings = Depends(get_settings),
):
    """Revoke the active CMS session immediately and clear the session cookie."""
    store = get_store(settings)
    await store.revoke_session(session.jti)
    response.delete_cookie(key=settings.AUTH_COOKIE_NAME, path="/")
    return {"success": True, "message": "Logged out successfully"}


@router.get("/me", response_model=AuthMeResponse)
async def get_current_admin(session: AdminSession = Depends(require_cms_admin)) -> AuthMeResponse:
    """Verify the current CMS login session."""
    return AuthMeResponse(authenticated=True, username=session.username)
