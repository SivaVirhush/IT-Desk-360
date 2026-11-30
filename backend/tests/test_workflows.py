from datetime import timedelta
from secrets import token_urlsafe

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError
from rq import Queue
from rq.serializers import JSONSerializer
from sqlalchemy import func, select
from sqlalchemy.orm.exc import StaleDataError

from app import dashboard, worker
from app.config import settings
from app.models import Notification, Ticket, now
from app.services import sla_status


def ticket_path(ticket):
    return f"tickets/{ticket['id']}"


def assign(client, login, records, ticket, alias="admin"):
    response = client.post(ticket_path(ticket) + "/assign", headers=login(alias), json={
        "version": ticket["version"], "team_id": records["team"], "agent_id": records["agent"],
    })
    assert response.status_code == 200, response.text
    return response.json()


def test_login_and_logout(client, login):
    headers = login("employee")
    assert client.get("auth/me", headers=headers).json()["role"] == "employee"
    assert client.post("auth/logout", headers=headers).status_code == 204
    assert client.get("auth/me", headers=headers).status_code == 401


def test_invalid_login(client, records):
    response = client.post("auth/login", json={"email": "employee@example.com", "password": token_urlsafe(24)})
    assert response.status_code == 401


def test_employee_cannot_read_other_ticket(client, login, incident):
    ticket = incident()
    headers = login("otheremployee")
    assert client.get(ticket_path(ticket), headers=headers).status_code == 403
    assert client.get("tickets", headers=headers).json()["total"] == 0


def test_employee_cannot_administer(client, login):
    headers = login("employee")
    assert client.get("admin/users", headers=headers).status_code == 403
    assert client.get("dashboard/admin", headers=headers).status_code == 403


def test_agent_cannot_access_other_team_or_take_over(client, login, records, incident):
    ticket = incident()
    assert client.get(ticket_path(ticket), headers=login("otheragent")).status_code == 403
    response = client.post(ticket_path(ticket) + "/assign", headers=login("agent"), json={
        "version": ticket["version"], "team_id": records["other_team"], "agent_id": records["otheragent"],
    })
    assert response.status_code == 403


def test_ticket_creation_has_consistent_history_and_notification(client, login, incident):
    ticket = incident()
    headers = login("employee")
    detail = client.get(ticket_path(ticket), headers=headers).json()
    assert detail["number"].startswith("INC-")
    assert detail["history"][0]["action"] == "created"
    assert detail["status"] == "open"
    assert client.get("notifications", headers=headers).json()["items"][0]["title"] == "Ticket created"


def test_invalid_priority(client, login, records):
    response = client.post("tickets", headers=login("employee"), json={
        "title": "Laptop is unusable", "description": "Error on power on.", "priority": "urgent",
        "category_id": records["category"],
    })
    assert response.status_code == 422


def test_invalid_transition(client, login, incident):
    ticket = incident()
    response = client.patch(ticket_path(ticket), headers=login("admin"),
                            json={"version": ticket["version"], "status": "resolved"})
    assert response.status_code == 409


def test_duplicate_asset_serial_and_private_assignment(client, login, records):
    headers = login("admin")
    data = {"name": "ThinkPad", "asset_type": "Laptop", "serial_number": "SN-001", "manufacturer": "Lenovo",
            "status": "assigned", "employee_id": records["employee"]}
    new = client.post("assets", headers=headers, json=data)
    assert new.status_code == 201, new.text
    duplicate = client.post("assets", headers=headers, json={**data, "serial_number": "sn-001"})
    assert duplicate.status_code == 409
    record_id = new.json()["id"]
    assert client.get(f"assets/{record_id}", headers=login("employee")).status_code == 200
    assert client.get(f"assets/{record_id}", headers=login("otheremployee")).status_code == 403
    update = client.put(f"assets/{record_id}", headers=headers, json={**data, "employee_id": records["otheremployee"]})
    assert update.status_code == 200
    history = client.get(f"assets/{record_id}", headers=headers).json()["history"]
    assert history[0]["old_employee_id"] == records["employee"]
    assert history[0]["new_employee_id"] == records["otheremployee"]


def test_assignment_records_history(client, login, records, incident):
    ticket = assign(client, login, records, incident(), alias="agent")
    assert ticket["status"] == "assigned"
    assert ticket["agent"]["id"] == records["agent"]
    detail = client.get(ticket_path(ticket), headers=login("employee")).json()
    assert detail["history"][-1]["action"] == "assignment"


def test_ticket_resolution_then_reopening(client, login, records, incident):
    ticket = assign(client, login, records, incident())
    agent = login("agent")
    path = ticket_path(ticket)
    progress = client.patch(path, headers=agent, json={"version": ticket["version"], "status": "in_progress"})
    assert progress.status_code == 200 and progress.json()["responded_at"]
    completed = client.patch(path, headers=agent, json={"version": progress.json()["version"], "status": "resolved"})
    assert completed.status_code == 200 and completed.json()["resolved_at"]
    reopened = client.patch(path, headers=login("employee"),
                            json={"version": completed.json()["version"], "status": "in_progress"})
    assert reopened.status_code == 200 and reopened.json()["resolved_at"] is None


def test_sla_is_approaching_then_overdue(incident, db_factory):
    ticket = incident(priority="critical")
    with db_factory() as db:
        row = db.get(Ticket, ticket["id"])
        assert sla_status(row, row.created_at) == "on_track"
        assert sla_status(row, row.response_due_at - timedelta(minutes=1)) == "approaching"
        assert sla_status(row, row.response_due_at + timedelta(minutes=1)) == "breached"


def test_notification_failure_retries_without_undoing_ticket(incident, db_factory, monkeypatch):
    ticket = incident()
    with db_factory() as db:
        note_id = db.scalar(select(Notification.id))

    def fail(item):
        raise OSError("Simulated SMTP outage")

    monkeypatch.setattr(worker, "send_email", fail)
    worker.deliver(note_id)
    with db_factory() as db:
        item = db.get(Notification, note_id)
        assert item.delivery_status == "retry" and item.delivery_attempts == 1
        assert item.next_attempt_at > now()
        assert db.get(Ticket, ticket["id"]) is not None
        item.next_attempt_at = now() - timedelta(seconds=1)
        db.commit()
    monkeypatch.setattr(worker, "send_email", lambda item: "logged")
    worker.deliver(note_id)
    with db_factory() as db:
        note = db.get(Notification, note_id)
        assert (note.delivery_status, note.delivery_attempts, note.delivery_error) == ("logged", 2, None)


def test_concurrent_ticket_update_conflicts(client, login, incident, db_factory):
    ticket = incident()
    with db_factory() as first, db_factory() as second:
        left = first.get(Ticket, ticket["id"])
        right = second.get(Ticket, ticket["id"])
        left.title = "First change"
        first.commit()
        right.title = "Second change"
        with pytest.raises(StaleDataError):
            second.commit()
    response = client.patch(ticket_path(ticket), headers=login("admin"),
                            json={"version": ticket["version"], "priority": "high"})
    assert response.status_code == 409


def test_pagination_filters_and_number_search(client, login, incident):
    first = incident(priority="high", title="VPN disconnects")
    incident(priority="high", title="VPN login fails")
    incident(priority="low", title="Keyboard is slow")
    headers = login("employee")
    result = client.get("tickets?q=VPN&priority=high&size=1&page=2", headers=headers).json()
    assert (result["total"], result["page"], result["size"]) == (2, 2, 1)
    assert result["items"][0]["id"] == first["id"]
    assert client.get("tickets", headers=headers, params={"q": first["number"]}).json()["total"] == 1


def test_internal_notes_are_staff_only(client, login, records, incident):
    ticket = assign(client, login, records, incident())
    path = ticket_path(ticket)
    assert client.post(path + "/comments", headers=login("agent"),
                       json={"body": "Private triage notes", "internal": True}).status_code == 201
    employee = login("employee")
    assert client.get(path, headers=employee).json()["comments"] == []
    assert client.post(path + "/comments", headers=employee,
                       json={"body": "Hidden", "internal": True}).status_code == 403


@pytest.mark.parametrize("decision", ["approved", "rejected"])
def test_service_request_approval(client, login, records, decision):
    employee = login("employee")
    created = client.post("service-requests", headers=employee, json={
        "title": "Laptop for onboarding", "description": "For new starter.", "category": "hardware",
    })
    assert created.status_code == 201
    path = f"service-requests/{created.json()['id']}"
    admin = login("admin")
    assert client.get(path, headers=login("otheremployee")).status_code == 403
    assert client.patch(path, headers=employee, json={"status": "pending_approval"}).status_code == 403
    pending = client.patch(path, headers=admin, json={"status": "pending_approval", "team_id": records["team"]})
    assert pending.status_code == 200, pending.text
    if decision == "rejected":
        assert client.patch(path, headers=admin, json={"status": decision}).status_code == 422
    response = client.patch(path, headers=admin, json={"status": decision,
                            **({"rejection_reason": "Use existing inventory."} if decision == "rejected" else {})})
    assert response.status_code == 200 and response.json()["approval_status"] == decision
    if decision == "approved":
        agent = login("agent")
        assert client.patch(path, headers=agent, json={"status": "in_progress"}).status_code == 200
        completed = client.patch(path, headers=agent, json={"status": "fulfilled"})
        assert completed.status_code == 200 and completed.json()["completed_at"]
    else:
        assert response.json()["rejection_reason"] == "Use existing inventory."


def test_redis_cache_hit_invalidation_and_outage(client, login, incident, redis_conn, monkeypatch):
    headers = login("admin")
    assert client.get("dashboard/admin", headers=headers).json()["metrics"]["total_tickets"] == 0
    assert redis_conn.ttl(dashboard.CACHE_KEY) > 0
    incident()
    assert not redis_conn.exists(dashboard.CACHE_KEY)
    assert client.get("dashboard/admin", headers=headers).json()["metrics"]["total_tickets"] == 1

    class Offline:
        def get(self, *args):
            raise RedisConnectionError("simulated offline")
        setex = delete = get

    monkeypatch.setattr(dashboard, "cache", Offline())
    incident()
    assert client.get("dashboard/admin", headers=headers).json()["metrics"]["total_tickets"] == 2


def test_rq_processes_persistent_outbox_and_deduplicates_sla_alerts(incident, db_factory, redis_conn, monkeypatch):
    ticket = incident(priority="critical")
    queue = Queue("test-notifications-" + token_urlsafe(8), connection=redis_conn, serializer=JSONSerializer)
    monkeypatch.setattr(settings, "smtp_host", "")
    with db_factory() as db:
        row = db.get(Ticket, ticket["id"])
        row.created_at = now() - timedelta(hours=5)
        row.response_due_at = row.created_at + timedelta(minutes=15)
        row.resolution_due_at = row.created_at + timedelta(hours=4)
        db.commit()
    worker.dispatch(queue)
    worker.dispatch(queue)
    assert len(queue) == 3
    worker.LocalWorker([queue], connection=redis_conn, serializer=JSONSerializer).work(burst=True)
    assert len(queue) == 0
    with db_factory() as db:
        assert db.scalar(select(func.count()).select_from(Notification).where(Notification.delivery_status == "logged")) == 3
    worker.dispatch(queue)
    assert len(queue) == 0
