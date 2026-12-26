import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Double,
    ForeignKey,
    Index,
    MetaData,
    String,
    TypeDecorator,
    text,
)
from sqlalchemy.dialects.mysql import DATETIME, MEDIUMBLOB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

ROLES = ("citizen", "engineer", "admin")
STATES = ("open", "planned", "repaired")


class UtcDateTime(TypeDecorator):
    """MySQL does not store a time zone. We save UTC and add the zone again when reading."""

    impl = DATETIME(fsp=6)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.astimezone(UTC).replace(tzinfo=None) if value else None

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value else None


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    # FLOAT has only 7 digits in MySQL, so numbers are saved as DOUBLE.
    type_annotation_map = {datetime: UtcDateTime, float: Double}


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid4)


def created() -> Mapped[datetime]:
    return mapped_column(default=lambda: datetime.now(UTC))


def fk(target: str, *, ondelete: str = "CASCADE", **kwargs) -> Mapped:
    return mapped_column(ForeignKey(target, ondelete=ondelete), **kwargs)


def one_of(column: str, values: tuple[str, ...]) -> CheckConstraint:
    allowed = ", ".join(f"'{v}'" for v in values)
    return CheckConstraint(f"{column} IN ({allowed})", name=column)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        one_of("role", ROLES),
        one_of("theme", ("system", "light", "dark")),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    email: Mapped[str] = mapped_column(String(254), unique=True)
    full_name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default=ROLES[0])
    is_active: Mapped[bool] = mapped_column(default=True)
    theme: Mapped[str] = mapped_column(String(10), default="system")
    notifications_enabled: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = created()
    last_login_at: Mapped[datetime | None]


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created()

    user: Mapped[User] = relationship()


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_created", "user_id", text("created_at DESC")),)

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id")
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(String(500))
    link: Mapped[str | None] = mapped_column(String(300))
    read_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created()


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_created", text("created_at DESC")),)

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL")
    action: Mapped[str] = mapped_column(String(50))
    target: Mapped[str] = mapped_column(String(200))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = created()

    actor: Mapped[User | None] = relationship()


class Hazard(Base):
    """One damaged place on the road. Several photos of the same place belong together."""

    __tablename__ = "hazards"
    __table_args__ = (
        one_of("status", STATES),
        Index("ix_hazards_place", "latitude", "longitude"),
        Index("ix_hazards_status_priority", "status", "priority"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    latitude: Mapped[float]
    longitude: Mapped[float]
    status: Mapped[str] = mapped_column(String(10), default="open")
    score: Mapped[int]  # of the newest photo, 0 to 100
    potholes: Mapped[int]  # in the newest photo, 0 means only cracks
    growth: Mapped[float] = mapped_column(default=0)  # points per 30 days
    priority: Mapped[int]
    created_at: Mapped[datetime] = created()

    scans: Mapped[list["Scan"]] = relationship(
        back_populates="hazard", order_by="Scan.created_at.desc()"
    )
    events: Mapped[list["HazardEvent"]] = relationship(
        order_by="HazardEvent.created_at.desc()", cascade="all, delete-orphan"
    )


class Scan(Base):
    """A photo of the road with the answer of the network."""

    __tablename__ = "scans"
    __table_args__ = (Index("ix_scans_user_created", "user_id", text("created_at DESC")),)

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id")
    hazard_id: Mapped[uuid.UUID | None] = fk("hazards.id", ondelete="SET NULL", index=True)
    after_repair: Mapped[bool] = mapped_column(default=False)
    latitude: Mapped[float | None]
    longitude: Mapped[float | None]
    pothole_share: Mapped[float]  # of the road in the picture, 0 to 1
    crack_share: Mapped[float]
    potholes: Mapped[int]
    score: Mapped[int]
    photo: Mapped[bytes] = mapped_column(MEDIUMBLOB, deferred=True)
    overlay: Mapped[bytes] = mapped_column(MEDIUMBLOB, deferred=True)
    created_at: Mapped[datetime] = created()

    hazard: Mapped[Hazard | None] = relationship(back_populates="scans")


class HazardEvent(Base):
    __tablename__ = "hazard_events"

    id: Mapped[uuid.UUID] = uuid_pk()
    hazard_id: Mapped[uuid.UUID] = fk("hazards.id", index=True)
    actor_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL")
    text: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[datetime] = created()
