from datetime import timedelta
from typing import Annotated
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import LoginSession, Role, User, now

hasher = PasswordHasher()
dummy_hash = hasher.hash("local timing protection")
bearer = HTTPBearer(auto_error=False)
DB = Annotated[Session, Depends(get_db)]


def unauthorized(message="Sign in to continue."):
    return HTTPException(401, message, headers={"WWW-Authenticate": "Bearer"})


def authenticate(db: Session, email: str, password: str):
    user = db.scalar(select(User).where(User.email == email.lower()))
    try:
        hasher.verify(user.password_hash if user else dummy_hash, password)
    except VerificationError:
        raise unauthorized("Email or password is incorrect.") from None
    if not user or not user.active:
        raise unauthorized("Email or password is incorrect.")
    if hasher.check_needs_rehash(user.password_hash):
        user.password_hash = hasher.hash(password)
    expires = now() + timedelta(hours=8)
    token_id = str(uuid4())
    db.add(LoginSession(token_id=token_id, user_id=user.id, expires_at=expires))
    db.commit()
    return jwt.encode({"sub": str(user.id), "jti": token_id, "exp": expires}, settings.jwt_secret, algorithm="HS256")


def login_session(db: DB, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    if not credentials:
        raise unauthorized()
    try:
        claims = jwt.decode(credentials.credentials, settings.jwt_secret, algorithms=["HS256"],
                            options={"require": ["sub", "jti", "exp"]})
    except jwt.ExpiredSignatureError:
        raise unauthorized("Your session expired. Sign in again.") from None
    except jwt.InvalidTokenError:
        raise unauthorized("Your session is invalid. Sign in again.") from None

    record = db.scalar(select(LoginSession).where(LoginSession.token_id == claims["jti"]))
    if not record or str(record.user_id) != claims["sub"] or record.expires_at <= now():
        raise unauthorized("Your session ended. Sign in again.")
    user = db.get(User, record.user_id)
    if not user or not user.active:
        raise unauthorized("Your account is unavailable.")
    return user, record


def current_user(session: Annotated[tuple, Depends(login_session)]):
    return session[0]


Current = Annotated[User, Depends(current_user)]


def administrator(user: Current):
    if user.role != Role.ADMIN:
        raise HTTPException(403, "Administrator access is required.")
    return user


Admin = Annotated[User, Depends(administrator)]
