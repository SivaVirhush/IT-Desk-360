from datetime import UTC, date, datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now():
    return datetime.now(UTC)


class Role(StrEnum):
    EMPLOYEE = "employee"
    AGENT = "agent"
    ADMIN = "admin"


class Priority(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class TicketStatus(StrEnum):
    OPEN = "open"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    CLOSED = "closed"


class RequestStatus(StrEnum):
    SUBMITTED = "submitted"
    PENDING = "pending_approval"
    APPROVED = "approved"
    IN_PROGRESS = "in_progress"
    FULFILLED = "fulfilled"
    REJECTED = "rejected"


class RequestCategory(StrEnum):
    SOFTWARE = "software"
    HARDWARE = "hardware"
    ACCESS = "access"
    NETWORK = "network"
    OTHER = "other"


class AssetStatus(StrEnum):
    AVAILABLE = "available"
    ASSIGNED = "assigned"
    MAINTENANCE = "under_maintenance"
    RETIRED = "retired"


def choice(enum):
    return Enum(enum, native_enum=False, create_constraint=True, validate_strings=True,
                values_callable=lambda members: [member.value for member in members])


class Record:
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, server_default=func.now())


class Updated(Record):
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now,
                                                server_default=func.now())


class Team(Updated, Base):
    __tablename__ = "support_teams"
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str] = mapped_column(String(300), default="")
    members: Mapped[list["User"]] = relationship(secondary="support_team_members", back_populates="teams",
                                                  order_by="User.name")


class Membership(Base):
    __tablename__ = "support_team_members"
    team_id: Mapped[int] = mapped_column(ForeignKey("support_teams.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True, index=True)


class User(Updated, Base):
    __tablename__ = "users"
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    role: Mapped[Role] = mapped_column(choice(Role), index=True)
    department: Mapped[str] = mapped_column(String(100), default="")
    password_hash: Mapped[str] = mapped_column(String(255))
    active: Mapped[bool] = mapped_column(default=True)
    teams: Mapped[list[Team]] = relationship(secondary="support_team_members", back_populates="members",
                                             order_by="Team.name")


class LoginSession(Record, Base):
    __tablename__ = "login_sessions"
    token_id: Mapped[str] = mapped_column(String(36), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Category(Updated, Base):
    __tablename__ = "ticket_categories"
    name: Mapped[str] = mapped_column(String(100), unique=True)
    team_id: Mapped[int | None] = mapped_column(ForeignKey("support_teams.id"))


class SLAPolicy(Updated, Base):
    __tablename__ = "sla_policies"
    __table_args__ = (CheckConstraint("response_minutes > 0 AND resolution_minutes >= response_minutes",
                                      name="valid_sla_targets"),)
    priority: Mapped[Priority] = mapped_column(choice(Priority), unique=True)
    response_minutes: Mapped[int]
    resolution_minutes: Mapped[int]


class Asset(Updated, Base):
    __tablename__ = "assets"
    __table_args__ = (
        CheckConstraint("(status != 'assigned' OR employee_id IS NOT NULL) AND "
                        "(status NOT IN ('available', 'retired') OR employee_id IS NULL)", name="asset_custody"),
        CheckConstraint("purchase_date <= warranty_expiry", name="asset_warranty_dates"),
    )
    name: Mapped[str] = mapped_column(String(100))
    asset_type: Mapped[str] = mapped_column(String(80))
    serial_number: Mapped[str] = mapped_column(String(100), unique=True)
    manufacturer: Mapped[str] = mapped_column(String(100))
    purchase_date: Mapped[date | None]
    warranty_expiry: Mapped[date | None]
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[AssetStatus] = mapped_column(choice(AssetStatus), index=True)


class AssetHistory(Record, Base):
    __tablename__ = "asset_history"
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), index=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    old_employee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    new_employee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    summary: Mapped[str] = mapped_column(String(400))


class Ticket(Updated, Base):
    __tablename__ = "tickets"
    __table_args__ = (
        Index("ix_tickets_creator_created", "creator_id", "created_at"),
        Index("ix_tickets_team_status", "team_id", "status"),
        CheckConstraint("version > 0", name="ticket_positive_version"),
    )
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    creator_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    assigned_agent_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    team_id: Mapped[int | None] = mapped_column(ForeignKey("support_teams.id"))
    category_id: Mapped[int] = mapped_column(ForeignKey("ticket_categories.id"), index=True)
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("assets.id"))
    policy_id: Mapped[int] = mapped_column(ForeignKey("sla_policies.id"))
    priority: Mapped[Priority] = mapped_column(choice(Priority), index=True)
    status: Mapped[TicketStatus] = mapped_column(choice(TicketStatus), default=TicketStatus.OPEN, index=True)
    response_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    resolution_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(default=1)
    sla_alerts: Mapped[str] = mapped_column(String(200), default="")
    __mapper_args__ = {"version_id_col": version}
    category: Mapped[Category] = relationship()
    creator: Mapped[User] = relationship(foreign_keys=[creator_id])
    agent: Mapped[User | None] = relationship(foreign_keys=[assigned_agent_id])
    team: Mapped[Team | None] = relationship()

    @property
    def number(self):
        return f"INC-{self.id:05d}"


class TicketComment(Record, Base):
    __tablename__ = "ticket_comments"
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    internal: Mapped[bool] = mapped_column(default=False)
    author: Mapped[User] = relationship()


class TicketHistory(Record, Base):
    __tablename__ = "ticket_history"
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(80))
    summary: Mapped[str] = mapped_column(String(400))
    actor: Mapped[User] = relationship()


class ServiceRequest(Updated, Base):
    __tablename__ = "service_requests"
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[RequestCategory] = mapped_column(choice(RequestCategory))
    status: Mapped[RequestStatus] = mapped_column(choice(RequestStatus), index=True)
    requester_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    team_id: Mapped[int | None] = mapped_column(ForeignKey("support_teams.id"), index=True)
    requires_approval: Mapped[bool]
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(String(500))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    requester: Mapped[User] = relationship()
    team: Mapped[Team | None] = relationship()

    @property
    def number(self):
        return f"REQ-{self.id:05d}"

    @property
    def approval_status(self):
        if not self.requires_approval:
            return "not_required"
        if self.status == RequestStatus.REJECTED:
            return "rejected"
        return "approved" if self.approved_at else "pending"


class Notification(Record, Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_read", "user_id", "read_at"),)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(180))
    message: Mapped[str] = mapped_column(String(400))
    link: Mapped[str | None] = mapped_column(String(160))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivery_status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    delivery_attempts: Mapped[int] = mapped_column(default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivery_error: Mapped[str | None] = mapped_column(String(200))
    user: Mapped[User] = relationship()


class Audit(Record, Base):
    __tablename__ = "audit_logs"
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(100))
    entity: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[int]
    summary: Mapped[str] = mapped_column(String(400))
    actor: Mapped[User] = relationship()
