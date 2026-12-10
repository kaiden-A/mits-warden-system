from pydantic import BaseModel


class MeOut(BaseModel):
    id: str
    email: str
    name: str
    role: str
    is_admin: bool
    is_warden: bool
    roles: list[str]
    hostel: str | None = None
    status: str
    can_assign: list[str] = []
    can_revoke: list[str] = []
    iam_ready: bool = False


class LogoutResponse(BaseModel):
    logoutUrl: str | None = None
