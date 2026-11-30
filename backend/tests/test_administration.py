from secrets import token_urlsafe

from app.models import Ticket


def test_user_management_and_audit(client, login):
    admin = login("admin")
    account = {"name": "New Employee", "email": "newemployee@example.com", "role": "employee", "department": "Design"}
    password = token_urlsafe(24)
    created = client.post("admin/users", headers=admin, json={**account, "password": password})
    assert created.status_code == 201, created.text
    assert "password_hash" not in created.json()
    user_id = created.json()["id"]
    session = client.post("auth/login", json={"email": account["email"], "password": password}).json()
    headers = {"Authorization": "Bearer " + session["access_token"]}
    assert client.get("auth/me", headers=headers).status_code == 200
    assert client.put(f"admin/users/{user_id}", headers=admin, json={**account, "active": False}).status_code == 200
    assert client.get("auth/me", headers=headers).status_code == 401
    assert client.put(f"admin/users/{user_id}", headers=admin, json={**account, "active": True}).status_code == 200
    assert client.get("auth/me", headers=headers).status_code == 401
    history = client.get("admin/audit", headers=admin).json()["items"]
    assert len([row for row in history if row["entity"] == "user" and row["entity_id"] == user_id]) == 3


def test_team_category_and_sla_policy_configuration(client, login, records, incident, db_factory):
    admin = login("admin")
    team = client.post("admin/teams", headers=admin, json={
        "name": "Device Services", "member_ids": [records["agent"]],
    })
    assert team.status_code == 201, team.text
    assert team.json()["members"][0]["id"] == records["agent"]
    category = client.post("admin/categories", headers=admin, json={"name": "Devices", "team_id": team.json()["id"]})
    assert category.status_code == 201, category.text
    old = incident(category_id=category.json()["id"])
    assert old["team"]["id"] == team.json()["id"]
    settings = {"response_minutes": 90, "resolution_minutes": 300}
    response = client.put("admin/policies/medium", headers=admin, json=settings)
    assert response.status_code == 200, response.text
    new = incident(category_id=category.json()["id"])
    assert client.get(f"tickets/{old['id']}", headers=admin).json()["response_due_at"] == old["response_due_at"]
    with db_factory() as db:
        ticket = db.get(Ticket, new["id"])
        assert (ticket.response_due_at - ticket.created_at).total_seconds() == 90 * 60
