import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, DateTime, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config import settings
from app.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    # Zitadel subject. Nullable so an older local row can be adopted by email on
    # first login; every user created by the new flow has one.
    zitadel_sub: Mapped[str | None] = mapped_column(
        String(64), unique=True, nullable=True
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)

    # Cached projection of the IAM/Zitadel roles. IAM is the source of truth;
    # these columns exist so report/roster queries keep working.
    roles: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    role: Mapped[str] = mapped_column(
        String(20), nullable=False, default="warden"
    )
    is_admin: Mapped[bool] = mapped_column(
        default=False, nullable=False
    )
    email_verified: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    hostel: Mapped[str | None] = mapped_column(String(20), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active"
    )
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Read-only historical identity restored from an archive. Its row is kept
    # only so old reports and approval trails resolve to the original name.
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    sessions = relationship("Session", back_populates="user")

    @property
    def is_warden(self) -> bool:
        return settings.WARDEN_ROLE in (self.roles or [])

    __table_args__ = (
        CheckConstraint(
            "role IN ('admin', 'warden')", name="ck_users_role"
        ),
        CheckConstraint(
            "hostel IN ('Asrama Putera', 'Asrama Puteri') OR hostel IS NULL",
            name="ck_users_hostel",
        ),
        CheckConstraint(
            "status IN ('active', 'revoked')", name="ck_users_status"
        ),
        Index("idx_users_email", "email"),
        Index("idx_users_role", "role"),
    )
