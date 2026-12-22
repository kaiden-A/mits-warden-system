from pydantic import BaseModel


class DelegatedUser(BaseModel):
    id: str
    displayName: str
    email: str = ""
    state: str = ""
    roles: list[str] = []


class DelegatedUserList(BaseModel):
    users: list[DelegatedUser] = []
    total: int = 0
    offset: int = 0
    limit: int = 25


class IamMe(BaseModel):
    userId: str
    displayName: str = ""
    email: str = ""
    roles: list[str] = []
    appId: str | None = None
    appName: str | None = None
    canAssign: list[str] = []
    canRevoke: list[str] = []
