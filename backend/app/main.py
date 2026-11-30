import logging
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm.exc import StaleDataError
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import administration, dashboard, records, tickets
from .models import Notification, now
from .queries import get, paginate
from .schemas import Login, NotificationOut, Page, Token, UserOut
from .security import Current, DB, authenticate, login_session
from .tickets import PageNumber, PageSize

log = logging.getLogger(__name__)
app = FastAPI(title="IT Desk 360", version="1.0.0")
api = APIRouter(prefix="/api/v1")


def error(status, message, headers=None, **extra):
    return JSONResponse(status_code=status, content={"detail": message, **extra}, headers=headers)


@app.exception_handler(StarletteHTTPException)
async def http_error(request, exc):
    return error(exc.status_code, exc.detail, exc.headers)


@app.exception_handler(RequestValidationError)
async def invalid_input(request, exc):
    fields = [{"field": ".".join(str(item) for item in entry["loc"][1:]), "message": entry["msg"]}
              for entry in exc.errors()]
    first = fields[0]
    return error(422, f"{first['field'] or 'Request'}: {first['message']}", errors=fields)


@app.exception_handler(StaleDataError)
async def stale_data(request, exc):
    return error(409, "This ticket changed. Refresh it and try again.")


@app.exception_handler(IntegrityError)
async def integrity_error(request, exc):
    key = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
    details = {
        "assets_serial_number_key": "That serial number is already registered.",
        "users_email_key": "That email is already registered.",
        "support_teams_name_key": "That team name is already in use.",
        "ticket_categories_name_key": "That category name is already in use.",
    }
    return error(409, details.get(key, "This change conflicts with existing data."))


@app.exception_handler(SQLAlchemyError)
async def database_error(request, exc):
    log.exception("Database request failed", exc_info=exc)
    return error(503, "The database is temporarily unavailable. Try again shortly.")


@app.middleware("http")
async def cache_invalidation(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if response.status_code < 300 and request.method in ("POST", "PATCH", "PUT") and (
        path.startswith("/api/v1/tickets") or path.startswith("/api/v1/admin/users")
    ):
        await run_in_threadpool(dashboard.invalidate_dashboard)
    return response


@api.get("/health", tags=["system"])
def health(db: DB):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@api.post("/auth/login", response_model=Token, tags=["authentication"])
def login(data: Login, db: DB):
    return Token(access_token=authenticate(db, str(data.email), data.password))


@api.get("/auth/me", response_model=UserOut, tags=["authentication"])
def profile(user: Current):
    return user


@api.post("/auth/logout", status_code=204, tags=["authentication"])
def logout(db: DB, session: Annotated[tuple, Depends(login_session)]):
    db.delete(session[1])
    db.commit()
    return Response(status_code=204)


@api.get("/notifications", response_model=Page[NotificationOut], tags=["notifications"])
def notifications(db: DB, user: Current, page: PageNumber = 1, size: PageSize = 20, unread: bool = False):
    statement = select(Notification).where(Notification.user_id == user.id).order_by(Notification.id.desc())
    if unread:
        statement = statement.where(Notification.read_at.is_(None))
    return paginate(db, statement, page, size)


@api.get("/notifications/unread-count", tags=["notifications"])
def unread_count(db: DB, user: Current):
    return {"count": db.scalar(select(func.count()).select_from(Notification)
                               .where(Notification.user_id == user.id, Notification.read_at.is_(None)))}


@api.patch("/notifications/read-all", status_code=204, tags=["notifications"])
def read_all(db: DB, user: Current):
    db.execute(update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
               .values(read_at=now()))
    db.commit()
    return Response(status_code=204)


@api.patch("/notifications/{record_id}/read", response_model=NotificationOut, tags=["notifications"])
def read_notification(record_id: int, db: DB, user: Current):
    notification = get(db, Notification, record_id)
    if notification.user_id != user.id:
        raise HTTPException(403, "You do not have access to this notification.")
    if notification.read_at is None:
        notification.read_at = now()
        db.commit()
    return notification


for module in (tickets, records, dashboard, administration):
    api.include_router(module.router)
app.include_router(api)
