from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select

from .models import (
    Asset, AssetHistory, AssetStatus, Audit, Category, LoginSession, Notification, Priority,
    RequestCategory, RequestStatus, Role, ServiceRequest, SLAPolicy, Team, Ticket, TicketComment,
    TicketHistory, TicketStatus, User, now,
)
from .queries import check_access, get, request_scope, support_scope, team_ids, ticket_scope
from .security import hasher


def label(value):
    return str(value).replace("_", " ").title()


def audit(db, actor, action, entity, record, summary):
    db.add(Audit(actor_id=actor.id, action=action, entity=entity, entity_id=record.id, summary=summary))


def notify(db, user_id, title, message, link):
    if user_id is not None:
        db.add(Notification(user_id=user_id, title=title, message=message, link=link))


def ticket_event(db, actor, ticket, action, summary):
    db.add(TicketHistory(ticket_id=ticket.id, actor_id=actor.id, action=action, summary=summary))
    audit(db, actor, action, "ticket", ticket, summary)


def apply_sla(db, ticket):
    policy = db.scalar(select(SLAPolicy).where(SLAPolicy.priority == ticket.priority))
    if policy is None:
        raise HTTPException(409, "An SLA policy has not been configured for this priority.")
    ticket.policy_id = policy.id
    ticket.response_due_at = ticket.created_at + timedelta(minutes=policy.response_minutes)
    ticket.resolution_due_at = ticket.created_at + timedelta(minutes=policy.resolution_minutes)
    ticket.sla_alerts = ""


def sla_checks(ticket, at=None):
    at = at or now()
    checks = {}
    for kind in ("response", "resolution"):
        due = getattr(ticket, f"{kind}_due_at")
        completed = ticket.responded_at if kind == "response" else ticket.resolved_at
        window = min(timedelta(hours=1), (due - ticket.created_at) / 5)
        if (completed or at) > due:
            checks[kind] = "breached"
        elif completed:
            checks[kind] = "met"
        elif due - at <= window:
            checks[kind] = "approaching"
        else:
            checks[kind] = "on_track"
    return checks


def sla_status(ticket, at=None):
    values = list(sla_checks(ticket, at).values())
    for status in ("breached", "approaching", "on_track"):
        if status in values:
            return status
    return "met"


def create_ticket(db, actor, data):
    category = get(db, Category, data.category_id)
    if data.asset_id is not None:
        asset = get(db, Asset, data.asset_id)
        if actor.role != Role.ADMIN and asset.employee_id != actor.id:
            raise HTTPException(403, "You can only link an asset assigned to you.")
    ticket = Ticket(**data.model_dump(), creator_id=actor.id, team_id=category.team_id, created_at=now())
    apply_sla(db, ticket)
    db.add(ticket)
    db.flush()
    ticket_event(db, actor, ticket, "created", "Incident reported.")
    notify(db, actor.id, "Ticket created", ticket.title, f"/tickets/{ticket.id}")
    db.commit()
    return ticket


def editable_ticket(db, actor, ticket_id, version):
    ticket = get(db, Ticket, ticket_id)
    check_access(db, Ticket, ticket, ticket_scope(actor))
    if version != ticket.version:
        raise HTTPException(409, "This ticket changed. Refresh it and try again.")
    return ticket


def assign_ticket(db, actor, ticket_id, data):
    ticket = editable_ticket(db, actor, ticket_id, data.version)
    if actor.role == Role.EMPLOYEE or (
        actor.role == Role.AGENT and (
            data.agent_id != actor.id or data.team_id != ticket.team_id
            or ticket.assigned_agent_id not in (None, actor.id)
            or not db.scalar(select(Ticket.id).where(Ticket.id == ticket.id, support_scope(actor)))
        )
    ):
        raise HTTPException(403, "You cannot make this assignment.")
    if ticket.status not in (TicketStatus.OPEN, TicketStatus.ASSIGNED, TicketStatus.IN_PROGRESS):
        raise HTTPException(409, "Reopen this ticket before assigning it.")
    team = get(db, Team, data.team_id)
    agent = None
    if data.agent_id is not None:
        agent = get(db, User, data.agent_id)
        if agent.role != Role.AGENT or not agent.active or agent not in team.members:
            raise HTTPException(422, "Choose an active agent on the selected team.")
    if ticket.team_id == team.id and ticket.assigned_agent_id == data.agent_id:
        return ticket
    ticket.team = team
    ticket.agent = agent
    if ticket.status != TicketStatus.IN_PROGRESS or agent is None:
        ticket.status = TicketStatus.ASSIGNED if agent else TicketStatus.OPEN
    summary = f"Assigned to {agent.name} in {team.name}." if agent else f"Routed to {team.name}."
    ticket_event(db, actor, ticket, "assignment", summary)
    for recipient in {ticket.creator_id, agent.id if agent else None}:
        notify(db, recipient, "Ticket assignment updated", ticket.title, f"/tickets/{ticket.id}")
    db.commit()
    return ticket


TICKET_TRANSITIONS = {
    TicketStatus.OPEN: (),
    TicketStatus.ASSIGNED: (TicketStatus.IN_PROGRESS,),
    TicketStatus.IN_PROGRESS: (TicketStatus.RESOLVED,),
    TicketStatus.RESOLVED: (TicketStatus.CLOSED, TicketStatus.IN_PROGRESS, TicketStatus.OPEN),
    TicketStatus.CLOSED: (),
}


def update_ticket(db, actor, ticket_id, data):
    ticket = editable_ticket(db, actor, ticket_id, data.version)
    status = data.status
    if actor.role == Role.EMPLOYEE:
        if data.priority is not None or status not in (
            TicketStatus.CLOSED, TicketStatus.IN_PROGRESS, TicketStatus.OPEN
        ) or ticket.status != TicketStatus.RESOLVED:
            raise HTTPException(403, "You may close or reopen a resolved ticket you created.")
    if actor.role == Role.AGENT and ticket.assigned_agent_id != actor.id:
        raise HTTPException(403, "Accept the ticket before updating it.")
    if status and status != ticket.status:
        reopening = ticket.status == TicketStatus.RESOLVED and status in (TicketStatus.IN_PROGRESS, TicketStatus.OPEN)
        if status not in TICKET_TRANSITIONS[ticket.status] or (
            status == TicketStatus.OPEN and ticket.assigned_agent_id is not None
        ) or (status == TicketStatus.IN_PROGRESS and ticket.assigned_agent_id is None):
            raise HTTPException(409, "This status transition is not allowed.")
        previous = ticket.status
        ticket.status = status
        if status == TicketStatus.IN_PROGRESS and ticket.responded_at is None:
            ticket.responded_at = now()
        if status == TicketStatus.RESOLVED:
            ticket.resolved_at = now()
        if reopening:
            ticket.resolved_at = None
            ticket.sla_alerts = ",".join(item for item in ticket.sla_alerts.split(",") if item.startswith("response:"))
        ticket_event(db, actor, ticket, "status_changed", f"{label(previous)} changed to {label(status)}.")
        for recipient in {ticket.creator_id, ticket.assigned_agent_id if reopening else None}:
            notify(db, recipient, f"Ticket {label(status).lower()}", ticket.title, f"/tickets/{ticket.id}")
    if data.priority is not None and data.priority != ticket.priority:
        if ticket.status in (TicketStatus.RESOLVED, TicketStatus.CLOSED):
            raise HTTPException(409, "Priority can only change on an active ticket.")
        previous = ticket.priority
        ticket.priority = data.priority
        apply_sla(db, ticket)
        ticket_event(db, actor, ticket, "priority_changed",
                     f"Priority changed from {label(previous)} to {label(ticket.priority)}.")
    db.commit()
    return ticket


def add_comment(db, actor, ticket_id, data):
    ticket = get(db, Ticket, ticket_id, lock=True)
    check_access(db, Ticket, ticket, ticket_scope(actor))
    if data.internal and not db.scalar(select(Ticket.id).where(Ticket.id == ticket.id, support_scope(actor))):
        raise HTTPException(403, "Only support staff with access to this ticket can add internal notes.")
    comment = TicketComment(ticket_id=ticket.id, author_id=actor.id, **data.model_dump())
    db.add(comment)
    if not data.internal and actor.role != Role.EMPLOYEE and actor.id != ticket.creator_id:
        if ticket.responded_at is None:
            ticket.responded_at = now()
        notify(db, ticket.creator_id, "New ticket reply", ticket.title, f"/tickets/{ticket.id}")
    if not data.internal and actor.id == ticket.creator_id:
        notify(db, ticket.assigned_agent_id, "New ticket reply", ticket.title, f"/tickets/{ticket.id}")
    db.commit()
    return comment


REQUEST_TRANSITIONS = {
    RequestStatus.SUBMITTED: (RequestStatus.PENDING, RequestStatus.IN_PROGRESS),
    RequestStatus.PENDING: (RequestStatus.APPROVED, RequestStatus.REJECTED),
    RequestStatus.APPROVED: (RequestStatus.IN_PROGRESS,),
    RequestStatus.IN_PROGRESS: (RequestStatus.FULFILLED,),
    RequestStatus.FULFILLED: (),
    RequestStatus.REJECTED: (),
}


def create_request(db, actor, data):
    record = ServiceRequest(**data.model_dump(), requester_id=actor.id, status=RequestStatus.SUBMITTED,
                            requires_approval=data.category in (RequestCategory.HARDWARE, RequestCategory.ACCESS))
    db.add(record)
    db.flush()
    audit(db, actor, "submitted", "request", record, "Service request submitted.")
    db.commit()
    return record


def update_request(db, actor, request_id, data):
    record = get(db, ServiceRequest, request_id, lock=True)
    check_access(db, ServiceRequest, record, request_scope(actor))
    terminal = (RequestStatus.FULFILLED, RequestStatus.REJECTED)
    if actor.role == Role.EMPLOYEE or (
        actor.role == Role.AGENT and (
            data.team_id is not None or data.status not in (RequestStatus.IN_PROGRESS, RequestStatus.FULFILLED)
            or not db.scalar(select(ServiceRequest.id).where(ServiceRequest.id == record.id,
                                                             ServiceRequest.team_id.in_(team_ids(actor))))
        )
    ):
        raise HTTPException(403, "You cannot perform this request action.")
    if record.status in terminal:
        raise HTTPException(409, "This request is complete.")
    if data.team_id is not None:
        record.team = get(db, Team, data.team_id)
        audit(db, actor, "routed", "request", record, f"Routed to {record.team.name}.")
    if data.status != record.status:
        if data.status not in REQUEST_TRANSITIONS[record.status] or (
            record.status == RequestStatus.SUBMITTED
            and (data.status == RequestStatus.PENDING) != record.requires_approval
        ):
            raise HTTPException(409, "This request transition is not allowed.")
        if data.status == RequestStatus.IN_PROGRESS and not (record.team or record.team_id):
            raise HTTPException(422, "Assign a support team before work begins.")
        if data.status == RequestStatus.REJECTED:
            if not data.rejection_reason:
                raise HTTPException(422, "Provide a reason for rejecting this request.")
            record.rejection_reason = data.rejection_reason
        if data.status == RequestStatus.APPROVED:
            record.approved_at = now()
        if data.status in terminal:
            record.completed_at = now()
        record.status = data.status
        audit(db, actor, "status_changed", "request", record, f"Request moved to {label(data.status)}.")
        notify(db, record.requester_id, f"Request {label(data.status).lower()}", record.title, f"/requests/{record.id}")
    db.commit()
    return record


def save_asset(db, actor, data, asset_id=None):
    data.serial_number = data.serial_number.upper()
    if data.employee_id is not None:
        employee = get(db, User, data.employee_id)
        if employee.role != Role.EMPLOYEE or not employee.active:
            raise HTTPException(422, "Choose an active employee.")
    if (data.status == AssetStatus.ASSIGNED and data.employee_id is None) or (
        data.status in (AssetStatus.AVAILABLE, AssetStatus.RETIRED) and data.employee_id is not None
    ):
        raise HTTPException(422, "Set an employee for assigned assets and clear it for available or retired assets.")
    if data.purchase_date and data.warranty_expiry and data.purchase_date > data.warranty_expiry:
        raise HTTPException(422, "Warranty expiry must follow the purchase date.")
    duplicate = select(Asset.id).where(Asset.serial_number == data.serial_number)
    if asset_id is not None:
        duplicate = duplicate.where(Asset.id != asset_id)
    if db.scalar(duplicate):
        raise HTTPException(409, "That serial number is already registered.")
    asset = get(db, Asset, asset_id, lock=True) if asset_id is not None else Asset()
    previous = asset.employee_id
    previous_status = asset.status
    changed = asset_id is None or any(getattr(asset, key) != value for key, value in data.model_dump().items())
    if changed:
        for key, value in data.model_dump().items():
            setattr(asset, key, value)
        db.add(asset)
        db.flush()
        summary = "Asset registered." if asset_id is None else "Asset details updated."
        if asset_id is not None and previous != asset.employee_id:
            summary = "Asset assignment changed."
        if asset_id is not None and previous_status != asset.status:
            summary += f" Status changed to {label(asset.status)}."
        db.add(AssetHistory(asset_id=asset.id, actor_id=actor.id, old_employee_id=previous,
                            new_employee_id=asset.employee_id, summary=summary))
        audit(db, actor, "saved", "asset", asset, summary)
        db.commit()
    return asset


def save_user(db, actor, data, user_id=None):
    user = get(db, User, user_id, lock=True) if user_id is not None else User()
    if user_id == actor.id and (not data.active or data.role != Role.ADMIN):
        raise HTTPException(422, "You cannot deactivate or demote your own administrator account.")
    if user_id and user.role != data.role:
        if user.teams:
            raise HTTPException(409, "Remove the user from their support teams before changing roles.")
        if db.scalar(select(Asset.id).where(Asset.employee_id == user_id).limit(1)):
            raise HTTPException(409, "Reassign this user's assets before changing roles.")
    revoke_sessions = user_id is not None and (data.password or user.role != data.role or not data.active)
    for key, value in data.model_dump(exclude={"password"}).items():
        setattr(user, key, value.lower() if key == "email" else value)
    if data.password:
        user.password_hash = hasher.hash(data.password)
    if revoke_sessions:
        for session in db.scalars(select(LoginSession).where(LoginSession.user_id == user_id)).all():
            db.delete(session)
    db.add(user)
    db.flush()
    audit(db, actor, "saved", "user", user, f"Saved account for {user.name}.")
    db.commit()
    return user


def save_team(db, actor, data, team_id=None):
    team = get(db, Team, team_id, lock=True) if team_id is not None else Team()
    ids = set(data.member_ids)
    members = db.scalars(select(User).where(User.id.in_(ids), User.role == Role.AGENT, User.active)).all()
    if len(members) != len(ids):
        raise HTTPException(422, "Support teams may only include active support agents.")
    team.name = data.name
    team.description = data.description
    team.members = members
    db.add(team)
    db.flush()
    audit(db, actor, "saved", "team", team, f"Saved support team {team.name}.")
    db.commit()
    return team


def save_category(db, actor, data, category_id=None):
    category = get(db, Category, category_id) if category_id is not None else Category()
    if data.team_id is not None:
        get(db, Team, data.team_id)
    category.name = data.name
    category.team_id = data.team_id
    db.add(category)
    db.flush()
    audit(db, actor, "saved", "category", category, f"Saved category {category.name}.")
    db.commit()
    return category


DEFAULT_POLICIES = {
    Priority.CRITICAL: (15, 240), Priority.HIGH: (60, 480),
    Priority.MEDIUM: (240, 1440), Priority.LOW: (480, 2880),
}
