import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, field_validator


class UserRead(BaseModel):
    id: uuid.UUID
    email: str
    name: str
    role: str
    is_admin: bool = False
    hostel: str | None = None
    status: str

    model_config = {"from_attributes": True}


class UserCreate(BaseModel):
    email: EmailStr
    name: str
    hostel: str | None = None
    password: str | None = None


class UserUpdate(BaseModel):
    name: str | None = None
    email: EmailStr | None = None
    hostel: str | None = None
    password: str | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            raise ValueError("Nama tidak boleh kosong")
        return v.strip() if v is not None else v

    @field_validator("hostel")
    @classmethod
    def validate_hostel(cls, v: str | None) -> str | None:
        if v is not None and v not in ("Asrama Putera", "Asrama Puteri", ""):
            raise ValueError("Asrama tidak sah")
        return v or None

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str | None) -> str | None:
        if v is not None and len(v) < 8:
            raise ValueError("Kata laluan mesti sekurang-kurangnya 8 aksara")
        return v


class UserStatusUpdate(BaseModel):
    status: str


class UserAdminUpdate(BaseModel):
    is_admin: bool


class WardenListItem(BaseModel):
    id: uuid.UUID
    email: str
    name: str
    is_admin: bool = False
    hostel: str | None = None
    status: str
    report_count: int = 0
    last_submission: datetime | None = None

    model_config = {"from_attributes": True}


class WardenListResponse(BaseModel):
    wardens: list[WardenListItem]
