import hmac
import logging
import time

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user, get_iam, get_zitadel
from app.models.user import User
from app.schemas.auth import LogoutResponse, MeOut
from app.services import auth_service, security
from app.services.iam import IamClient
from app.services.zitadel import ZitadelClient, ZitadelError

router = APIRouter(prefix="/auth", tags=["auth"])

log = logging.getLogger(__name__)

ALLOWED_PROMPTS = {"login", "select_account"}
ORG_CLAIM = "urn:zitadel:iam:user:resourceowner:id"


def _failure(code: str) -> RedirectResponse:
    response = RedirectResponse(f"/login?error={code}", status_code=302)
    security.clear_cookie(response, security.OAUTH_COOKIE, settings=settings)
    return response


@router.get("/login")
async def login(
    request: Request,
    db: AsyncSession = Depends(get_db),
    zitadel: ZitadelClient = Depends(get_zitadel),
) -> RedirectResponse:
    prompt = (request.query_params.get("prompt") or "").strip().lower()
    next_path = security.local_path(request.query_params.get("next"), default="")

    if prompt not in ALLOWED_PROMPTS:
        token = request.cookies.get(settings.SESSION_COOKIE_NAME)
        if await auth_service.session_user(db, token, settings=settings) is not None:
            return RedirectResponse(next_path or "/", status_code=302)

    verifier, challenge = security.create_pkce_pair()
    state, nonce = security.new_state_nonce()
    payload = {
        "state": state,
        "nonce": nonce,
        "code_verifier": verifier,
        "next": next_path,
        "iat": int(time.time()),
    }
    try:
        authorize_url = await zitadel.authorize_url(
            state=state,
            nonce=nonce,
            code_challenge=challenge,
            redirect_uri=settings.ZITADEL_REDIRECT_URI,
            prompt=prompt if prompt in ALLOWED_PROMPTS else None,
        )
    except ZitadelError:
        return _failure("idp_unavailable")

    response = RedirectResponse(authorize_url, status_code=302)
    security.set_cookie(
        response,
        security.OAUTH_COOKIE,
        security.sign_payload(payload, settings.APP_SECRET),
        settings=settings,
        max_age=security.OAUTH_COOKIE_MAX_AGE,
    )
    # Remove the pre-IAM credentials if an old browser still has them.
    security.clear_cookie(response, "token", settings=settings)
    security.clear_cookie(response, "refreshToken", settings=settings)
    return response


@router.get("/callback")
async def callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: AsyncSession = Depends(get_db),
    zitadel: ZitadelClient = Depends(get_zitadel),
) -> RedirectResponse:
    payload = security.unsign_payload(
        request.cookies.get(security.OAUTH_COOKIE),
        settings.APP_SECRET,
        max_age=security.OAUTH_COOKIE_MAX_AGE,
    )

    if error:
        return _failure("access_denied")
    if (
        payload is None
        or not code
        or not state
        or not hmac.compare_digest(str(payload.get("state", "")), state)
    ):
        return _failure("invalid_state")

    verifier = str(payload.get("code_verifier") or "")
    nonce = str(payload.get("nonce") or "")
    if not verifier or not nonce:
        return _failure("invalid_state")

    try:
        tokens = await zitadel.exchange_code(
            code=code,
            code_verifier=verifier,
            redirect_uri=settings.ZITADEL_REDIRECT_URI,
        )
    except ZitadelError:
        return _failure("token_exchange_failed")

    id_token = tokens.get("id_token")
    if not isinstance(id_token, str) or not id_token:
        return _failure("invalid_token")
    try:
        claims = await zitadel.verify_id_token(id_token, nonce=nonce)
    except ZitadelError:
        return _failure("invalid_token")

    # The project is owned by another org and granted to MITS. The org scope
    # selects MITS; this claim is the enforcement check when present.
    resource_owner = str(claims.get(ORG_CLAIM) or "")
    if settings.ZITADEL_ORG_ID and resource_owner and resource_owner != settings.ZITADEL_ORG_ID:
        log.warning(
            "login org mismatch: expected=%s got=%s subject=%s",
            settings.ZITADEL_ORG_ID,
            resource_owner,
            claims.get("sub"),
        )
        return _failure("forbidden_org")
    if not resource_owner:
        log.warning("login org claim missing; org scope enforced by Zitadel")

    roles = auth_service.roles_from_claims(claims)
    if not roles:
        access_token = tokens.get("access_token")
        if isinstance(access_token, str) and access_token:
            try:
                roles = auth_service.roles_from_claims(
                    await zitadel.verify_access_token(access_token)
                )
            except ZitadelError:
                roles = []

    if not (set(roles) & set(settings.required_role_list)):
        log.info(
            "login refused: required=%s roles=%s subject=%s",
            sorted(settings.required_role_list),
            sorted(roles),
            claims.get("sub"),
        )
        return _failure("forbidden")

    try:
        user = await auth_service.upsert_user_from_claims(
            db,
            claims,
            settings=settings,
            roles=roles,
        )
    except auth_service.AuthForbidden:
        return _failure("forbidden")
    except auth_service.AuthConflict:
        return _failure("invalid_token")
    except auth_service.AuthError:
        return _failure("invalid_token")
    except DBAPIError:
        log.exception("login database error while projecting the user")
        return _failure("db_unavailable")

    try:
        # Session fixation: never reuse a session token that existed before login.
        old_token = request.cookies.get(settings.SESSION_COOKIE_NAME)
        if old_token:
            await auth_service.revoke_session(db, old_token)

        await auth_service.purge_expired_sessions(db)
        token = await auth_service.create_session(
            db,
            user,
            settings=settings,
            user_agent=request.headers.get("user-agent"),
            ip=request.client.host if request.client else None,
            tokens=tokens,
        )
    except DBAPIError:
        log.exception("login database error while creating the session")
        return _failure("db_unavailable")

    target = security.local_path(str(payload.get("next") or ""), default="")
    if not target:
        target = "/overview" if user.is_admin else "/dashboard"

    response = RedirectResponse(target, status_code=302)
    security.set_cookie(
        response,
        settings.SESSION_COOKIE_NAME,
        token,
        settings=settings,
        max_age=int(auth_service.session_ttl(user, settings).total_seconds()),
    )
    security.clear_cookie(response, security.OAUTH_COOKIE, settings=settings)
    security.clear_cookie(response, "token", settings=settings)
    security.clear_cookie(response, "refreshToken", settings=settings)
    return response


@router.get("/me", response_model=MeOut)
async def me(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    iam: IamClient = Depends(get_iam),
    zitadel: ZitadelClient = Depends(get_zitadel),
) -> MeOut:
    token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    capabilities = await auth_service.get_capabilities(
        db,
        token,
        user,
        settings=settings,
        iam=iam,
        zitadel=zitadel,
    )
    return auth_service.me_out(user, capabilities)


@router.post("/logout")
async def logout(
    request: Request,
    db: AsyncSession = Depends(get_db),
    zitadel: ZitadelClient = Depends(get_zitadel),
) -> JSONResponse:
    token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    await auth_service.revoke_session(db, token)
    try:
        logout_url = await zitadel.end_session_url(
            post_logout_redirect_uri=settings.ZITADEL_POST_LOGOUT_URI
        )
    except ZitadelError:
        logout_url = None
    response = JSONResponse(LogoutResponse(logoutUrl=logout_url).model_dump())
    security.clear_cookie(response, settings.SESSION_COOKIE_NAME, settings=settings)
    security.clear_cookie(response, "token", settings=settings)
    security.clear_cookie(response, "refreshToken", settings=settings)
    return response
