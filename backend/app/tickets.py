from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import joinedload

from .models import Priority, Ticket, TicketComment, TicketHistory, TicketStatus
from .queries import date_range, get, paginate, search_term, support_scope, ticket_query
from .schemas import Assignment, CommentIn, CommentOut, Page, TicketDetail, TicketIn, TicketOut, TicketUpdate
from .security import Current, DB
from .services import add_comment, assign_ticket, create_ticket, sla_status, update_ticket

router = APIRouter(prefix="/tickets", tags=["tickets"])
PageNumber = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]
Search = Annotated[str, Query(max_length=100)]


def ticket_view(ticket):
    return TicketOut.model_validate(ticket).model_copy(update={"sla_status": sla_status(ticket)})


@router.get("", response_model=Page[TicketOut])
def list_tickets(
    db: DB, user: Current, page: PageNumber = 1, size: PageSize = 15, q: Search = "",
    status: TicketStatus | None = None, priority: Priority | None = None, category_id: int | None = None,
    agent_id: int | None = None, start: date | None = None, end: date | None = None,
):
    statement = ticket_query(user).order_by(Ticket.created_at.desc(), Ticket.id.desc())
    for column, value in ((Ticket.status, status), (Ticket.priority, priority),
                          (Ticket.category_id, category_id), (Ticket.assigned_agent_id, agent_id)):
        if value is not None:
            statement = statement.where(column == value)
    if q.strip():
        key = q.strip()
        term = search_term(key)
        filters = [Ticket.title.ilike(term), Ticket.description.ilike(term)]
        ticket_id = key.lower().removeprefix("inc-")
        if ticket_id.isascii() and ticket_id.isdecimal() and len(ticket_id) <= 10 and int(ticket_id) <= 2147483647:
            filters.append(Ticket.id == int(ticket_id))
        statement = statement.where(or_(*filters))
    result = paginate(db, date_range(statement, Ticket.created_at, start, end), page, size)
    result["items"] = [ticket_view(ticket) for ticket in result["items"]]
    return result


@router.post("", response_model=TicketOut, status_code=201)
def post_ticket(data: TicketIn, db: DB, user: Current):
    return ticket_view(create_ticket(db, user, data))


@router.get("/{ticket_id}", response_model=TicketDetail)
def read_ticket(ticket_id: int, db: DB, user: Current):
    get(db, Ticket, ticket_id)
    ticket = db.scalar(ticket_query(user).where(Ticket.id == ticket_id))
    if not ticket:
        raise HTTPException(403, "You do not have access to this ticket.")
    comments = select(TicketComment).where(TicketComment.ticket_id == ticket_id)
    if not db.scalar(select(Ticket.id).where(Ticket.id == ticket_id, support_scope(user))):
        comments = comments.where(TicketComment.internal.is_(False))
    history = select(TicketHistory).where(TicketHistory.ticket_id == ticket_id)
    return {
        **ticket_view(ticket).model_dump(),
        "comments": db.scalars(comments.options(joinedload(TicketComment.author)).order_by(TicketComment.id)).all(),
        "history": db.scalars(history.options(joinedload(TicketHistory.actor)).order_by(TicketHistory.id)).all(),
    }


@router.patch("/{ticket_id}", response_model=TicketOut)
def patch_ticket(ticket_id: int, data: TicketUpdate, db: DB, user: Current):
    return ticket_view(update_ticket(db, user, ticket_id, data))


@router.post("/{ticket_id}/assign", response_model=TicketOut)
def post_assignment(ticket_id: int, data: Assignment, db: DB, user: Current):
    return ticket_view(assign_ticket(db, user, ticket_id, data))


@router.post("/{ticket_id}/comments", response_model=CommentOut, status_code=201)
def post_comment(ticket_id: int, data: CommentIn, db: DB, user: Current):
    return add_comment(db, user, ticket_id, data)
