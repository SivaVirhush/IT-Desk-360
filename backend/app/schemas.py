from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from .models import AssetStatus, Priority, RequestCategory, RequestStatus, Role, TicketStatus


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=160)]
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]
Password = Annotated[str, Field(min_length=10, max_length=128)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Login(Input):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class Named(Output):
    id: int
    name: str


class UserOut(Named):
    email: EmailStr
    role: Role
    active: bool
    department: str
    teams: list[Named]


class UserIn(Input):
    name: Name
    email: EmailStr
    role: Role
    department: str = Field(default="", max_length=100)
    active: bool = True
    password: Password | None = None


class UserCreate(UserIn):
    password: Password


class TeamOut(Named):
    description: str
    members: list[Named]


class TeamIn(Input):
    name: Name
    description: str = Field(default="", max_length=300)
    member_ids: list[int] = Field(default_factory=list, max_length=200)


class CategoryOut(Named):
    team_id: int | None


class CategoryIn(Input):
    name: Name
    team_id: int | None = None


class PolicyIn(Input):
    response_minutes: int = Field(gt=0, le=525600)
    resolution_minutes: int = Field(gt=0, le=525600)


class PolicyOut(PolicyIn, Output):
    id: int
    priority: Priority


class TicketIn(Input):
    title: Title
    description: Body
    category_id: int
    priority: Priority = Priority.MEDIUM
    asset_id: int | None = None


class TicketUpdate(Input):
    version: int = Field(gt=0)
    status: TicketStatus | None = None
    priority: Priority | None = None


class Assignment(Input):
    version: int = Field(gt=0)
    team_id: int
    agent_id: int | None = None


class CommentIn(Input):
    body: Body
    internal: bool = False


class CommentOut(Output):
    id: int
    author: Named
    body: str
    internal: bool
    created_at: datetime


class HistoryOut(Output):
    id: int
    actor: Named
    action: str
    summary: str
    created_at: datetime


class TicketOut(Output):
    id: int
    number: str
    title: str
    description: str
    category: Named
    creator: Named
    agent: Named | None
    team: Named | None
    priority: Priority
    status: TicketStatus
    asset_id: int | None
    version: int
    response_due_at: datetime
    resolution_due_at: datetime
    responded_at: datetime | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime
    sla_status: str = "on_track"


class TicketDetail(TicketOut):
    comments: list[CommentOut]
    history: list[HistoryOut]


class RequestIn(Input):
    title: Title
    description: Body
    category: RequestCategory


class RequestUpdate(Input):
    status: RequestStatus
    team_id: int | None = None
    rejection_reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)] | None = None


class RequestOut(Output):
    id: int
    number: str
    title: str
    description: str
    category: RequestCategory
    status: RequestStatus
    requester: Named
    team: Named | None
    approval_status: str
    rejection_reason: str | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class AssetIn(Input):
    name: Name
    asset_type: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    serial_number: Name
    manufacturer: Name
    purchase_date: date | None = None
    warranty_expiry: date | None = None
    employee_id: int | None = None
    status: AssetStatus


class AssetOut(AssetIn, Output):
    id: int
    created_at: datetime
    updated_at: datetime


class AssetHistoryOut(Output):
    id: int
    old_employee_id: int | None
    new_employee_id: int | None
    summary: str
    created_at: datetime


class AssetDetail(AssetOut):
    history: list[AssetHistoryOut]


class NotificationOut(Output):
    id: int
    title: str
    message: str
    link: str | None
    created_at: datetime
    read_at: datetime | None


class DeliveryOut(NotificationOut):
    user: Named
    delivery_status: str
    delivery_attempts: int
    last_attempt_at: datetime | None
    delivery_error: str | None


class AuditOut(HistoryOut):
    entity: str
    entity_id: int


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    size: int


class Dashboard(BaseModel):
    metrics: dict[str, int | float | None]
    priorities: dict[str, int] = Field(default_factory=dict)
    statuses: dict[str, int] = Field(default_factory=dict)
    workload: dict[str, int] = Field(default_factory=dict)
    recent_tickets: list[TicketOut]
    recent_notifications: list[NotificationOut]
