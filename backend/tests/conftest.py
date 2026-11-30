from pathlib import Path
from secrets import token_urlsafe

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.orm import sessionmaker

from app import dashboard, worker
from app.config import settings
from app.db import Base, get_db
from app.main import app
from app.models import Category, Role, SLAPolicy, Team, User
from app.security import hasher
from app.services import DEFAULT_POLICIES


@pytest.fixture(scope="session")
def test_engine():
    url = make_url(settings.test_database_url)
    primary = make_url(settings.database_url)
    if (url.get_backend_name() != "postgresql" or not (url.database or "").endswith("_test")
            or url.database == primary.database):
        pytest.exit("TEST_DATABASE_URL must point to a separate PostgreSQL database ending in _test.")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("ALEMBIC_DATABASE_URL", settings.test_database_url)
        command.upgrade(Config(Path(__file__).parents[1] / "alembic.ini"), "head")
    engine = create_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def password():
    return token_urlsafe(24)


@pytest.fixture(scope="session")
def password_hash(password):
    return hasher.hash(password)


@pytest.fixture
def db_factory(test_engine, monkeypatch):
    names = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
    with test_engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY"))
    factory = sessionmaker(test_engine, expire_on_commit=False)
    monkeypatch.setattr(worker, "Session", factory)
    return factory


@pytest.fixture
def redis_conn():
    primary = Redis.from_url(settings.redis_url).connection_pool.connection_kwargs
    test = Redis.from_url(settings.test_redis_url, socket_connect_timeout=0.5, socket_timeout=1)
    if test.connection_pool.connection_kwargs.get("db") == primary.get("db"):
        pytest.exit("Configure a separate Redis logical database for tests.")
    yield test
    test.close()


@pytest.fixture
def client(db_factory, monkeypatch, redis_conn):
    def override():
        with db_factory() as db:
            yield db

    monkeypatch.setattr(dashboard, "cache", redis_conn)
    dashboard.invalidate_dashboard()
    app.dependency_overrides[get_db] = override
    try:
        with TestClient(app, base_url="http://testserver/api/v1/") as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def records(db_factory, password_hash):
    with db_factory() as db:
        people = {}
        for alias, role in (("admin", Role.ADMIN), ("agent", Role.AGENT), ("otheragent", Role.AGENT),
                            ("employee", Role.EMPLOYEE), ("otheremployee", Role.EMPLOYEE)):
            people[alias] = User(name=alias.title(), email=f"{alias}@example.com", password_hash=password_hash,
                                 role=role, department="Test department")
        team = Team(name="Support", members=[people["agent"]])
        other_team = Team(name="Infrastructure", members=[people["otheragent"]])
        db.add_all([*people.values(), team, other_team])
        db.flush()
        category = Category(name="Hardware", team_id=team.id)
        db.add(category)
        for priority, (response, resolution) in DEFAULT_POLICIES.items():
            db.add(SLAPolicy(priority=priority, response_minutes=response, resolution_minutes=resolution))
        db.commit()
        return {"category": category.id, "team": team.id, "other_team": other_team.id,
                **{alias: user.id for alias, user in people.items()}}


@pytest.fixture
def login(client, records, password):
    def auth(alias):
        response = client.post("auth/login", json={"email": f"{alias}@example.com", "password": password})
        assert response.status_code == 200, response.text
        return {"Authorization": "Bearer " + response.json()["access_token"]}
    return auth


@pytest.fixture
def incident(client, records, login):
    def create(alias="employee", **overrides):
        response = client.post("tickets", headers=login(alias), json={
            "title": "External display is dark", "description": "Neither display cable worked.",
            "category_id": records["category"], "priority": "medium", **overrides,
        })
        assert response.status_code == 201, response.text
        return response.json()
    return create
