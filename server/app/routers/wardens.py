import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.dependencies import (
    DelegatorContext,
    get_iam,
    require_admin,
    require_delegator,
)
from app.models.report import Report
from app.models.user import User
from app.schemas.user import (
    WardenCreate,
    WardenListItem,
    WardenListResponse,
    WardenStatusUpdate,
    WardenUpdate,
)
from app.services import auth_service
from app.services.email_service import notify_warden_created
from app.services.iam import IamClient, IamError

router = APIRouter(prefix="/wardens", tags=["wardens"])


def _item(
    user: User,
    *,
    report_count: int = 0,
    last_submission: datetime | None = None,
) -> WardenListItem:
    return WardenListItem(
        id=user.id,
        email=user.email,
        name=user.name,
        roles=list(user.roles or []),
        is_admin=user.is_admin,
        is_warden=user.is_warden,
        hostel=user.hostel,
        status=user.status,
        report_count=report_count,
        last_submission=last_submission,
    )


def _iam_http(exc: IamError) -> HTTPException:
    allowed = {401, 403, 404, 422, 502}
    code = exc.status if exc.status in allowed else 502
    return HTTPException(status_code=code, detail=exc.message)


def _user_uuid(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except (ValueError, AttributeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Warden tidak dijumpai.",
        ) from exc


async def _resolve_sub(
    user: User,
    *,
    iam: IamClient,
    access_token: str,
) -> str:
    if user.zitadel_sub:
        return user.zitadel_sub
    if not user.email:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pengguna itu tidak dijumpai dalam direktori MITS.",
        )
    try:
        result = await iam.search_users(access_token, query=user.email, limit=25)
    except IamError as exc:
        raise _iam_http(exc) from exc
    email = user.email.strip().lower()
    for item in result.get("users") or []:
        if str(item.get("email") or "").strip().lower() == email:
            subject = str(item.get("id") or "").strip()
            if subject:
                return subject
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Pengguna itu tidak dijumpai dalam direktori MITS.",
    )


def _local_roles_after(
    current: list[str],
    *,
    role: str,
    assign: bool,
) -> list[str]:
    roles = set(current or [])
    if assign:
        roles.add(role)
    else:
        roles.discard(role)
    return sorted(roles)


@router.get("", response_model=WardenListResponse)
async def list_wardens(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    result = await db.execute(
        select(User)
        .where(User.role == "warden", User.archived_at.is_(None))
        .order_by(User.name)
    )
    wardens = result.scalars().all()

    items: list[WardenListItem] = []
    for warden in wardens:
        report_count_result = await db.execute(
            select(func.count(Report.id)).where(
                Report.submitted_by == warden.id
            )
        )
        report_count = report_count_result.scalar() or 0

        last_submission_result = await db.execute(
            select(Report.submitted_at)
            .where(Report.submitted_by == warden.id)
            .order_by(Report.submitted_at.desc())
            .limit(1)
        )
        last_submission = last_submission_result.scalar_one_or_none()

        items.append(
            _item(
                warden,
                report_count=report_count,
                last_submission=last_submission,
            )
        )

    return WardenListResponse(wardens=items)


@router.post("", response_model=WardenListItem, status_code=201)
async def create_warden(
    body: WardenCreate,
    db: AsyncSession = Depends(get_db),
    context: DelegatorContext = Depends(require_delegator),
    iam: IamClient = Depends(get_iam),
):
    state = (body.state or "").upper()
    if "ACTIVE" not in state:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Akaun MITS itu tidak aktif.",
        )

    role = next(iter(context.capabilities.canAssign), "")
    if not role:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses anda tidak membenarkan pengurusan warden.",
        )

    email = str(body.email).strip().lower()
    user = await db.scalar(select(User).where(User.zitadel_sub == body.user_id))
    created = user is None
    if user is None:
        user = await db.scalar(
            select(User).where(func.lower(User.email) == email)
        )
        if user is not None and user.archived_at is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="E-mel itu milik rekod warden sejarah dan tidak boleh didaftarkan semula.",
            )
        if user is not None and user.zitadel_sub and user.zitadel_sub != body.user_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="E-mel itu sudah dikaitkan dengan akaun lain.",
            )
    was_active = user is not None and user.status == "active"

    if user is not None and user.email.lower() != email:
        owner = await db.scalar(
            select(User).where(
                func.lower(User.email) == email,
                User.id != user.id,
            )
        )
        if owner is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="E-mel itu sudah dikaitkan dengan akaun lain.",
            )

    try:
        grant = await iam.assign(context.access_token, body.user_id, role)
    except IamError as exc:
        raise _iam_http(exc) from exc

    roles = list(grant.get("roles") or [])
    if role not in roles:
        roles = _local_roles_after(roles, role=role, assign=True)

    if user is None:
        user = User(
            zitadel_sub=body.user_id,
            email=email,
            name=body.name,
            roles=roles,
            role="warden",
            is_admin=False,
            status="active",
            hostel=body.hostel,
        )
        db.add(user)
    else:
        user.zitadel_sub = body.user_id

    user.name = body.name or user.name
    user.email = email
    user.hostel = body.hostel
    auth_service.apply_roles(user, roles, settings)
    user.status = "active"

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="E-mel itu sudah dikaitkan dengan akaun lain.",
        ) from exc
    await db.refresh(user)

    if created or not was_active or bool(grant.get("changed")):
        await notify_warden_created(
            to_email=user.email,
            name=user.name,
            hostel=user.hostel or "",
        )

    return _item(user)


@router.patch("/{user_id}", response_model=WardenListItem)
async def update_warden(
    user_id: str,
    body: WardenUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    user = await db.get(User, _user_uuid(user_id))
    if user is None or user.archived_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Warden tidak dijumpai.",
        )
    if user.role != "warden":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maklumat warden hanya boleh dikemas kini untuk akaun warden.",
        )

    if body.hostel is not None:
        user.hostel = body.hostel

    await db.commit()
    await db.refresh(user)
    return _item(user)


@router.patch("/{user_id}/status", response_model=WardenListItem)
async def update_warden_status(
    user_id: str,
    body: WardenStatusUpdate,
    db: AsyncSession = Depends(get_db),
    context: DelegatorContext = Depends(require_delegator),
    iam: IamClient = Depends(get_iam),
):
    user = await db.get(User, _user_uuid(user_id))
    if user is None or user.archived_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Warden tidak dijumpai.",
        )

    if body.status == "revoked":
        if user.id == context.user.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Anda tidak boleh menarik jawatan warden sendiri.",
            )
        role = next(
            iter(context.capabilities.canRevoke or context.capabilities.canAssign),
            "",
        )
        if not role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Akses anda tidak membenarkan pengurusan warden.",
            )
        subject = await _resolve_sub(
            user,
            iam=iam,
            access_token=context.access_token,
        )
        try:
            grant = await iam.revoke(context.access_token, subject, role)
        except IamError as exc:
            raise _iam_http(exc) from exc

        roles = list(grant.get("roles") or [])
        if not roles:
            roles = _local_roles_after(user.roles or [], role=role, assign=False)
        user.zitadel_sub = subject
        auth_service.apply_roles(user, roles, settings)

        # A ketua warden who is also a warden keeps the admin role. Only lose
        # app access when no accepted role remains.
        if user.is_admin or user.is_warden:
            user.status = "active"
        else:
            user.status = "revoked"
            await auth_service.revoke_all_sessions(db, user.id)

        await db.commit()
        await db.refresh(user)
        return _item(user)

    role = next(iter(context.capabilities.canAssign), "")
    if not role:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses anda tidak membenarkan pengurusan warden.",
        )
    subject = await _resolve_sub(
        user,
        iam=iam,
        access_token=context.access_token,
    )
    try:
        grant = await iam.assign(context.access_token, subject, role)
    except IamError as exc:
        raise _iam_http(exc) from exc

    roles = list(grant.get("roles") or [])
    if role not in roles:
        roles = _local_roles_after(roles or user.roles or [], role=role, assign=True)
    user.zitadel_sub = subject
    auth_service.apply_roles(user, roles, settings)
    user.status = "active"

    await db.commit()
    await db.refresh(user)

    if bool(grant.get("changed")):
        await notify_warden_created(
            to_email=user.email,
            name=user.name,
            hostel=user.hostel or "",
        )

    return _item(user)
