from collections.abc import AsyncGenerator
from dataclasses import dataclass

import httpx
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.user import User
from app.schemas.iam import IamMe
from app.services import auth_service
from app.services.iam import IamClient
from app.services.zitadel import ZitadelClient


@dataclass
class DelegatorContext:
    user: User
    capabilities: IamMe
    access_token: str


async def get_zitadel() -> AsyncGenerator[ZitadelClient, None]:
    async with httpx.AsyncClient(timeout=15.0) as http:
        yield ZitadelClient(
            issuer=settings.ZITADEL_ISSUER,
            client_id=settings.ZITADEL_CLIENT_ID,
            http=http,
            project_id=settings.ZITADEL_PROJECT_ID,
            org_id=settings.ZITADEL_ORG_ID,
            ui_locale=settings.ZITADEL_UI_LOCALE,
        )


async def get_iam() -> AsyncGenerator[IamClient, None]:
    async with httpx.AsyncClient(timeout=settings.IAM_TIMEOUT_SECONDS) as http:
        yield IamClient(settings.delegated_api_base, http)


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> User:
    token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    user = await auth_service.session_user(db, token, settings=settings)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesi telah tamat. Sila log masuk semula.",
        )
    request.state.session_token = token
    return user


async def require_admin(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    iam: IamClient = Depends(get_iam),
    zitadel: ZitadelClient = Depends(get_zitadel),
) -> User:
    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses ini hanya untuk pentadbir.",
        )

    # Best-effort live check. If IAM is unreachable, keep the local projection
    # so the app stays usable; every delegated write is still live-checked by
    # IAM itself.
    token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    await auth_service.get_capabilities(
        db,
        token,
        user,
        settings=settings,
        iam=iam,
        zitadel=zitadel,
    )
    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses pentadbir anda telah ditarik.",
        )
    return user


async def require_warden(user: User = Depends(get_current_user)) -> User:
    if not user.is_warden:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses ini hanya untuk warden.",
        )
    return user


async def require_delegator(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_admin),
    iam: IamClient = Depends(get_iam),
    zitadel: ZitadelClient = Depends(get_zitadel),
) -> DelegatorContext:
    token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    capabilities = await auth_service.get_capabilities(
        db,
        token,
        user,
        settings=settings,
        iam=iam,
        zitadel=zitadel,
    )
    if capabilities is None or not (capabilities.canAssign or capabilities.canRevoke):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses anda tidak membenarkan pengurusan warden.",
        )
    row = await auth_service.get_session(db, token)
    access_token = (
        await auth_service.get_valid_access_token(
            db,
            row,
            settings=settings,
            zitadel=zitadel,
        )
        if row is not None
        else None
    )
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesi MITS IAM telah tamat. Sila log masuk semula.",
        )
    return DelegatorContext(
        user=user,
        capabilities=capabilities,
        access_token=access_token,
    )
