import json
import logging

from fastapi import APIRouter, HTTPException
from redis import Redis, RedisError
from sqlalchemy import and_, extract, func, or_, select

from .config import settings
from .models import Asset, Notification, Priority, RequestStatus, Role, ServiceRequest, Ticket, TicketStatus, User, now
from .queries import asset_scope, request_scope, ticket_query, ticket_scope
from .schemas import Dashboard
from .security import Current, DB
from .tickets import ticket_view

router = APIRouter(prefix="/dashboard", tags=["dashboards"])
cache = Redis.from_url(settings.redis_url, socket_connect_timeout=0.2, socket_timeout=0.2)
CACHE_KEY = "itdesk:dashboard:admin:v1"
log = logging.getLogger(__name__)
OPEN = (TicketStatus.OPEN, TicketStatus.ASSIGNED, TicketStatus.IN_PROGRESS)


def invalidate_dashboard():
    try:
        cache.delete(CACHE_KEY)
    except RedisError:
        log.debug("Admin dashboard cache unavailable")


def count(db, model, *conditions):
    return db.scalar(select(func.count()).select_from(model).where(*conditions))


def administrator_metrics(db):
    try:
        cached = cache.get(CACHE_KEY)
        if cached:
            return json.loads(cached)
    except (RedisError, ValueError):
        log.debug("Admin dashboard cache miss")

    status_counts = dict(db.execute(select(Ticket.status, func.count()).group_by(Ticket.status)).all())
    priority_counts = dict(db.execute(select(Ticket.priority, func.count()).group_by(Ticket.priority)).all())
    statuses = {status.value: status_counts.get(status, 0) for status in TicketStatus}
    priorities = {priority.value: priority_counts.get(priority, 0) for priority in Priority}
    resolved = select(Ticket).where(Ticket.resolved_at.is_not(None))
    completed, compliant, average = db.execute(
        resolved.with_only_columns(
            func.count(), func.count().filter(and_(Ticket.responded_at <= Ticket.response_due_at,
                                                   Ticket.resolved_at <= Ticket.resolution_due_at)),
            func.avg(extract("epoch", Ticket.resolved_at - Ticket.created_at) / 3600),
        )
    ).one()
    workload_rows = db.execute(
        select(User.id, User.name, func.count(Ticket.id))
        .outerjoin(Ticket, and_(Ticket.assigned_agent_id == User.id, Ticket.status.in_(OPEN)))
        .where(User.role == Role.AGENT, User.active.is_(True))
        .group_by(User.id, User.name).order_by(User.name, User.id)
    ).all()
    workload = {f"{name} (#{user_id})": total for user_id, name, total in workload_rows}
    data = {"metrics": {
        "total_tickets": sum(statuses.values()),
        "open_tickets": sum(statuses[status] for status in OPEN),
        "resolved_tickets": completed,
        "average_resolution_hours": round(float(average), 1) if average is not None else None,
        "sla_compliance": round(compliant / completed * 100, 1) if completed else None,
    }, "priorities": priorities, "statuses": statuses, "workload": workload}
    try:
        cache.setex(CACHE_KEY, 30, json.dumps(data))
    except RedisError:
        log.debug("Could not cache admin dashboard")
    return data


@router.get("/{role}", response_model=Dashboard)
def dashboard(role: Role, db: DB, user: Current):
    if role != user.role:
        raise HTTPException(403, "This dashboard is restricted to its assigned role.")
    scope = ticket_scope(user)
    if role == Role.ADMIN:
        data = administrator_metrics(db)
    elif role == Role.AGENT:
        at = now()
        data = {"metrics": {
            "assigned_tickets": count(db, Ticket, Ticket.assigned_agent_id == user.id, Ticket.status.in_(OPEN)),
            "open_tickets": count(db, Ticket, scope, Ticket.status == TicketStatus.OPEN),
            "in_progress": count(db, Ticket, scope, Ticket.status == TicketStatus.IN_PROGRESS),
            "overdue_tickets": count(db, Ticket, scope, Ticket.status.in_(OPEN), or_(
                and_(Ticket.responded_at.is_(None), Ticket.response_due_at < at), Ticket.resolution_due_at < at
            )),
        }}
    else:
        data = {"metrics": {
            "my_open_tickets": count(db, Ticket, scope, Ticket.status.in_(OPEN)),
            "my_resolved_tickets": count(db, Ticket, scope, Ticket.resolved_at.is_not(None)),
            "pending_requests": count(db, ServiceRequest, request_scope(user),
                                      ServiceRequest.status.not_in((RequestStatus.FULFILLED, RequestStatus.REJECTED))),
            "assigned_assets": count(db, Asset, asset_scope(user)),
        }}
    tickets = db.scalars(ticket_query(user).order_by(Ticket.created_at.desc(), Ticket.id.desc()).limit(6)).all()
    notifications = db.scalars(select(Notification).where(Notification.user_id == user.id)
                               .order_by(Notification.id.desc()).limit(5)).all()
    return {**data, "recent_tickets": [ticket_view(ticket) for ticket in tickets],
            "recent_notifications": notifications}
