from datetime import UTC, datetime, time, timedelta

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import joinedload

from .models import Asset, Membership, Role, ServiceRequest, Ticket


def get(db, model, record_id, *, lock=False):
    record = db.get(model, record_id, with_for_update=lock) if record_id is not None else None
    if record is None:
        raise HTTPException(404, "Record not found.")
    return record


def team_ids(user):
    return select(Membership.team_id).where(Membership.user_id == user.id)


def support_scope(user):
    if user.role == Role.ADMIN:
        return True
    if user.role == Role.AGENT:
        return or_(Ticket.assigned_agent_id == user.id, Ticket.team_id.in_(team_ids(user)))
    return False


def ticket_scope(user):
    return or_(Ticket.creator_id == user.id, support_scope(user))


def request_scope(user):
    if user.role == Role.EMPLOYEE:
        return ServiceRequest.requester_id == user.id
    if user.role == Role.AGENT:
        return or_(ServiceRequest.requester_id == user.id, ServiceRequest.team_id.in_(team_ids(user)))
    return True


def asset_scope(user):
    return True if user.role == Role.ADMIN else Asset.employee_id == user.id


def ticket_query(user):
    return select(Ticket).where(ticket_scope(user)).options(
        joinedload(Ticket.category), joinedload(Ticket.creator),
        joinedload(Ticket.agent), joinedload(Ticket.team),
    )


def check_access(db, model, record, scope):
    if not db.scalar(select(model.id).where(model.id == record.id, scope)):
        raise HTTPException(403, "You do not have access to this record.")


def paginate(db, statement, page, size):
    total = db.scalar(select(func.count()).select_from(statement.order_by(None).subquery()))
    items = db.scalars(statement.offset((page - 1) * size).limit(size)).all()
    return {"items": items, "total": total, "page": page, "size": size}


def search_term(query):
    return "%" + query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def date_range(statement, column, start, end):
    if start and end and start > end:
        raise HTTPException(422, "The start date must be before or equal to the end date.")
    if start:
        statement = statement.where(column >= datetime.combine(start, time.min, tzinfo=UTC))
    if end:
        statement = statement.where(column <= datetime.combine(end, time.max, tzinfo=UTC))
    return statement
