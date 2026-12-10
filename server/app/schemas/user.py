import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field


class WardenCreate(BaseModel):
    """A real MITS IAM user selected from the delegated directory search."""

    user_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    state: str | None = None
    hostel: Literal["Asrama Putera", "Asrama Puteri"]


class WardenUpdate(BaseModel):
    """Only the app-owned hostel may be edited; identity belongs to IAM."""

    hostel: Literal["Asrama Putera", "Asrama Puteri"] | None = None


class WardenStatusUpdate(BaseModel):
    status: Literal["active", "revoked"]


class WardenListItem(BaseModel):
    id: uuid.UUID
    email: str
    name: str
    roles: list[str] = []
    is_admin: bool = False
    is_warden: bool = False
    hostel: str | None = None
    status: str
    report_count: int = 0
    last_submission: datetime | None = None


class WardenListResponse(BaseModel):
    wardens: list[WardenListItem]
