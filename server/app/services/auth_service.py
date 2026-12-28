"""Authentication and session services for the warden app.

Identity belongs to MITS Account / Zitadel. This module only:
- verifies the IdP response,
- projects the IdP roles onto a local user row,
- keeps a server-side session,
- keeps the user's own short-lived access token, encrypted, for MITS IAM.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models.session import Session
from app.models.user import User
from app.schemas.auth import MeOut
from app.schemas.iam import IamMe
from app.services import security
from app.services.iam import IamClient, IamError
from app.services.zitadel import ZitadelClient, ZitadelError

LAST_USED_THROTTLE = timedelta(minutes=5)
CAPABILITIES_CACHE = timedelta(seconds=60)


class AuthError(RuntimeError):
    pass


class AuthForbidden(AuthError):
    pass


class AuthConflict(AuthError):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _email_verified(claims: dict[str, Any]) -> bool | None:
    value = claims.get("email_verified")
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() == "true"
    return None


def _identity_from_claims(claims: dict[str, Any]) -> tuple[str, str, str, bool | None]:
    subject = str(claims.get("sub") or "").strip()
    if not subject:
        raise AuthError("Penyedia identiti tidak memulangkan subjek.")
    email = str(claims.get("email") or "").strip().lower()
    if not email or "@" not in email:
        raise AuthError("Penyedia identiti tidak memulangkan alamat e-mel.")
    if len(email) > 320:
        raise AuthError("Alamat e-mel terlalu panjang.")
    verified = _email_verified(claims)
    if verified is False:
        raise AuthError("Alamat e-mel belum disahkan.")
    name = str(
        claims.get("name")
        or claims.get("preferred_username")
        or email.split("@")[0]
    ).strip()
    return subject[:64], email, (name or "Pengguna")[:200], verified


def roles_from_claims(claims: dict[str, Any]) -> list[str]:
    return ZitadelClient.roles_from_claims(claims)


def role_projection(roles: list[str], settings: Settings) -> tuple[str, bool, bool]:
    """Return (local role, is_admin, is_warden) from live IAM roles."""
    role_set = set(roles)
    is_admin = bool(role_set & set(settings.admin_role_list))
    is_warden = settings.WARDEN_ROLE in role_set
    role = "admin" if is_admin and not is_warden else "warden"
    return role, is_admin, is_warden


async def upsert_user_from_claims(
    db: AsyncSession,
    claims: dict[str, Any],
    *,
    settings: Settings,
    roles: list[str] | None = None,
) -> User:
    subject, email, name, email_verified = _identity_from_claims(claims)
    effective_roles = roles if roles is not None else roles_from_claims(claims)
    roles = sorted(set(effective_roles))
    role, is_admin, is_warden = role_projection(roles, settings)
    if not (is_admin or is_warden):
        raise AuthForbidden("Akaun anda tiada akses ke Log Tugas.")

    user = await db.scalar(select(User).where(User.zitadel_sub == subject))
    if user is None:
        existing = await db.scalar(
            select(User).where(func.lower(User.email) == email)
        )
        if existing is not None and existing.archived_at is not None:
            raise AuthForbidden("Akaun sejarah tidak boleh digunakan untuk log masuk.")
        if existing is not None and existing.zitadel_sub is None:
            user = existing
            user.zitadel_sub = subject
        elif existing is not None:
            raise AuthConflict("E-mel itu sudah dikaitkan dengan akaun lain.")
        else:
            user = User(
                zitadel_sub=subject,
                email=email,
                name=name,
                roles=sorted(set(roles)),
                role=role,
                is_admin=is_admin,
                email_verified=email_verified,
                status="active",
                last_login_at=_now(),
            )
            db.add(user)

    if user.email.lower() != email:
        owner = await db.scalar(
            select(User).where(
                func.lower(User.email) == email,
                User.id != user.id,
            )
        )
        if owner is not None:
            raise AuthConflict("E-mel itu sudah dikaitkan dengan akaun lain.")
        user.email = email

    user.name = name or user.name
    user.roles = sorted(set(roles))
    user.role = role
    user.is_admin = is_admin
    user.email_verified = email_verified
    user.status = "active"
    user.last_login_at = _now()

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AuthConflict("E-mel itu sudah dikaitkan dengan akaun lain.") from exc
    await db.refresh(user)
    return user


def session_ttl(user: User, settings: Settings) -> timedelta:
    hours = settings.ADMIN_SESSION_TTL_HOURS if user.is_admin else settings.WARDEN_SESSION_TTL_HOURS
    return timedelta(hours=hours)


def apply_roles(user: User, roles: list[str], settings: Settings) -> None:
    """Update the local cached projection after an IAM role write."""
    role, is_admin, _ = role_projection(roles, settings)
    user.roles = sorted(set(roles))
    user.role = role
    user.is_admin = is_admin


def _store_idp_tokens(row: Session, tokens: dict[str, Any], settings: Settings) -> None:
    access = tokens.get("access_token")
    if access:
        row.idp_access_token_enc = security.encrypt_secret(
            str(access), settings.APP_SECRET
        )
    refresh = tokens.get("refresh_token")
    if refresh:
        row.idp_refresh_token_enc = security.encrypt_secret(
            str(refresh), settings.APP_SECRET
        )
    try:
        expires_in = int(tokens.get("expires_in") or 3600)
    except (TypeError, ValueError):
        expires_in = 3600
    row.idp_access_expires_at = _now() + timedelta(seconds=max(60, expires_in))
    scope = tokens.get("scope")
    if scope:
        row.idp_scope = str(scope)[:500]


async def create_session(
    db: AsyncSession,
    user: User,
    *,
    settings: Settings,
    user_agent: str | None = None,
    ip: str | None = None,
    tokens: dict[str, Any] | None = None,
) -> str:
    token = security.new_session_token()
    now = _now()
    row = Session(
        token_hash=security.hash_token(token),
        user_id=user.id,
        created_at=now,
        expires_at=now + session_ttl(user, settings),
        last_used_at=now,
        user_agent=(user_agent or "")[:400] or None,
        ip=(ip or "")[:64] or None,
    )
    if tokens:
        _store_idp_tokens(row, tokens, settings)
    db.add(row)
    await db.commit()
    return token


async def get_session(db: AsyncSession, token: str | None) -> Session | None:
    if not token:
        return None
    return await db.get(Session, security.hash_token(token))


async def session_user(
    db: AsyncSession,
    token: str | None,
    *,
    settings: Settings,
) -> User | None:
    row = await get_session(db, token)
    if row is None or row.revoked_at is not None or row.expires_at <= _now():
        return None
    user = await db.get(User, row.user_id)
    if user is None or user.status != "active" or user.archived_at is not None:
        return None

    if row.last_used_at is None or _now() - row.last_used_at > LAST_USED_THROTTLE:
        row.last_used_at = _now()
        await db.commit()
    return user


async def revoke_session(db: AsyncSession, token: str | None) -> None:
    row = await get_session(db, token)
    if row is None or row.revoked_at is not None:
        return
    row.revoked_at = _now()
    row.idp_access_token_enc = None
    row.idp_refresh_token_enc = None
    row.idp_access_expires_at = None
    row.iam_capabilities = None
    await db.commit()


async def revoke_all_sessions(db: AsyncSession, user_id) -> None:
    await db.execute(
        update(Session)
        .where(Session.user_id == user_id, Session.revoked_at.is_(None))
        .values(
            revoked_at=_now(),
            idp_access_token_enc=None,
            idp_refresh_token_enc=None,
            idp_access_expires_at=None,
            iam_capabilities=None,
            iam_checked_at=None,
        )
    )
    await db.commit()


async def purge_expired_sessions(db: AsyncSession) -> None:
    await db.execute(
        delete(Session).where(Session.expires_at < _now() - timedelta(days=1))
    )
    await db.commit()


async def get_valid_access_token(
    db: AsyncSession,
    row: Session,
    *,
    settings: Settings,
    zitadel: ZitadelClient,
) -> str | None:
    access = security.decrypt_secret(row.idp_access_token_enc, settings.APP_SECRET)
    expires = row.idp_access_expires_at
    if access and (expires is None or expires > _now() + timedelta(seconds=60)):
        return access

    refresh = security.decrypt_secret(row.idp_refresh_token_enc, settings.APP_SECRET)
    if not refresh:
        return None
    try:
        tokens = await zitadel.refresh_access_token(refresh)
    except ZitadelError:
        return None
    _store_idp_tokens(row, tokens, settings)
    await db.commit()
    return security.decrypt_secret(row.idp_access_token_enc, settings.APP_SECRET)


async def get_capabilities(
    db: AsyncSession,
    token: str | None,
    user: User,
    *,
    settings: Settings,
    iam: IamClient,
    zitadel: ZitadelClient,
    force: bool = False,
) -> IamMe | None:
    """Read /me from IAM, cached briefly, and refresh the local role projection."""
    row = await get_session(db, token)
    if row is None or row.revoked_at is not None or row.expires_at <= _now():
        return None

    now = _now()
    if (
        not force
        and row.iam_checked_at is not None
        and now - row.iam_checked_at < CAPABILITIES_CACHE
    ):
        if row.iam_capabilities:
            return IamMe.model_validate(row.iam_capabilities)
        return None

    access = await get_valid_access_token(db, row, settings=settings, zitadel=zitadel)
    if not access:
        return None
    try:
        payload = await iam.me(access)
    except IamError:
        return None

    try:
        me = IamMe.model_validate(payload)
    except ValueError:
        return None

    row.iam_capabilities = me.model_dump()
    row.iam_checked_at = now

    roles = list(me.roles or [])
    if roles:
        apply_roles(user, roles, settings)
        if not (user.is_admin or user.is_warden):
            user.status = "revoked"
    await db.commit()
    return me


def me_out(user: User, capabilities: IamMe | None) -> MeOut:
    return MeOut(
        id=str(user.id),
        email=user.email,
        name=user.name,
        role=user.role,
        is_admin=user.is_admin,
        is_warden=user.is_warden,
        roles=list(user.roles or []),
        hostel=user.hostel,
        status=user.status,
        can_assign=list(capabilities.canAssign) if capabilities else [],
        can_revoke=list(capabilities.canRevoke) if capabilities else [],
        iam_ready=capabilities is not None,
    )
