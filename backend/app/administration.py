from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import joinedload, selectinload

from .models import Audit, Category, Notification, Priority, SLAPolicy, Team, User
from .queries import paginate
from .schemas import (
    AuditOut, CategoryIn, CategoryOut, DeliveryOut, Page, PolicyIn, PolicyOut, TeamIn, TeamOut,
    UserCreate, UserIn, UserOut,
)
from .security import Admin, Current, DB
from .services import audit, save_category, save_team, save_user
from .tickets import PageNumber, PageSize

router = APIRouter(tags=["administration"])


@router.get("/categories", response_model=list[CategoryOut])
def categories(db: DB, user: Current):
    return db.scalars(select(Category).order_by(Category.name)).all()


@router.get("/admin/users", response_model=list[UserOut])
def users(db: DB, user: Admin):
    return db.scalars(select(User).options(selectinload(User.teams)).order_by(User.name)).all()


@router.post("/admin/users", response_model=UserOut, status_code=201)
def create_user(data: UserCreate, db: DB, user: Admin):
    return save_user(db, user, data)


@router.put("/admin/users/{record_id}", response_model=UserOut)
def edit_user(record_id: int, data: UserIn, db: DB, user: Admin):
    return save_user(db, user, data, record_id)


@router.get("/admin/teams", response_model=list[TeamOut])
def teams(db: DB, user: Admin):
    return db.scalars(select(Team).options(selectinload(Team.members)).order_by(Team.name)).all()


@router.post("/admin/teams", response_model=TeamOut, status_code=201)
def create_team(data: TeamIn, db: DB, user: Admin):
    return save_team(db, user, data)


@router.put("/admin/teams/{record_id}", response_model=TeamOut)
def edit_team(record_id: int, data: TeamIn, db: DB, user: Admin):
    return save_team(db, user, data, record_id)


@router.post("/admin/categories", response_model=CategoryOut, status_code=201)
def create_category(data: CategoryIn, db: DB, user: Admin):
    return save_category(db, user, data)


@router.put("/admin/categories/{record_id}", response_model=CategoryOut)
def edit_category(record_id: int, data: CategoryIn, db: DB, user: Admin):
    return save_category(db, user, data, record_id)


@router.get("/admin/policies", response_model=list[PolicyOut])
def policies(db: DB, user: Admin):
    return db.scalars(select(SLAPolicy).order_by(SLAPolicy.response_minutes)).all()


@router.put("/admin/policies/{priority}", response_model=PolicyOut)
def edit_policy(priority: Priority, data: PolicyIn, db: DB, user: Admin):
    if data.response_minutes > data.resolution_minutes:
        raise HTTPException(422, "The resolution target must be at least the response target.")
    policy = db.scalar(select(SLAPolicy).where(SLAPolicy.priority == priority).with_for_update())
    if policy is None:
        policy = SLAPolicy(priority=priority)
        db.add(policy)
    policy.response_minutes = data.response_minutes
    policy.resolution_minutes = data.resolution_minutes
    db.flush()
    audit(db, user, "saved", "sla_policy", policy, f"Updated {priority} targets.")
    db.commit()
    return policy


@router.get("/admin/audit", response_model=Page[AuditOut])
def audit_log(db: DB, user: Admin, page: PageNumber = 1, size: PageSize = 20):
    return paginate(db, select(Audit).options(joinedload(Audit.actor)).order_by(Audit.id.desc()), page, size)


@router.get("/admin/delivery", response_model=Page[DeliveryOut])
def delivery_log(db: DB, user: Admin, page: PageNumber = 1, size: PageSize = 20):
    statement = select(Notification).options(joinedload(Notification.user)).order_by(Notification.id.desc())
    return paginate(db, statement, page, size)
