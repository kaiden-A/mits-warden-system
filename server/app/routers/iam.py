from fastapi import APIRouter, Depends, HTTPException, Query

from app.dependencies import DelegatorContext, get_iam, require_delegator
from app.schemas.iam import DelegatedUserList
from app.services.iam import IamClient, IamError

router = APIRouter(prefix="/iam", tags=["iam"])


@router.get("/users", response_model=DelegatedUserList)
async def search_users(
    q: str = Query(default="", max_length=200),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=25, ge=1, le=50),
    context: DelegatorContext = Depends(require_delegator),
    iam: IamClient = Depends(get_iam),
) -> DelegatedUserList:
    try:
        payload = await iam.search_users(
            context.access_token,
            query=q,
            offset=offset,
            limit=limit,
        )
    except IamError as exc:
        allowed = {401, 403, 404, 422, 502}
        code = exc.status if exc.status in allowed else 502
        raise HTTPException(status_code=code, detail=exc.message) from exc
    return DelegatedUserList.model_validate(payload)
