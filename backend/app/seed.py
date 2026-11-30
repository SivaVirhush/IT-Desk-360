import argparse
from datetime import date, timedelta
from getpass import getpass

from sqlalchemy import select

from .dashboard import invalidate_dashboard
from .db import Session
from .models import (
    Asset, AssetHistory, AssetStatus, Category, Priority, RequestCategory, RequestStatus, Role,
    ServiceRequest, SLAPolicy, Team, Ticket, TicketComment, TicketStatus, User, now,
)
from .security import hasher
from .services import DEFAULT_POLICIES, apply_sla, audit, notify, ticket_event

ACCOUNTS = (
    ("Jordan Morgan", "admin", Role.ADMIN, "IT Operations"),
    ("Maya Chen", "maya", Role.AGENT, "IT Operations"),
    ("Noah Patel", "noah", Role.AGENT, "IT Operations"),
    ("Sofia Reyes", "sofia", Role.AGENT, "IT Operations"),
    ("Alex Rivera", "employee", Role.EMPLOYEE, "Design"),
    ("Sam Taylor", "sam", Role.EMPLOYEE, "Finance"),
    ("Jamie Evans", "jamie", Role.EMPLOYEE, "People"),
)


def seed(domain, password):
    with Session() as db:
        if db.scalar(select(User.id).limit(1)):
            raise SystemExit("Demo data requires an empty users table.")
        users = {}
        for name, account, role, department in ACCOUNTS:
            user = User(name=name, email=f"{account}@{domain}", role=role, department=department,
                        active=True, password_hash=hasher.hash(password))
            users[account] = user
            db.add(user)
        desk = Team(name="Service Desk", description="Workplace hardware, accounts and software.",
                    members=[users["maya"], users["noah"]])
        infra = Team(name="Infrastructure", description="Network services and remote access.",
                     members=[users["sofia"]])
        db.add_all([desk, infra])
        db.flush()
        categories = [
            Category(name=name, team_id=(infra if index == 0 else desk).id)
            for index, name in enumerate(("Network & connectivity", "Hardware", "Software", "Accounts & access"))
        ]
        db.add_all(categories)
        for priority, (response, resolution) in DEFAULT_POLICIES.items():
            if not db.scalar(select(SLAPolicy.id).where(SLAPolicy.priority == priority)):
                db.add(SLAPolicy(priority=priority, response_minutes=response, resolution_minutes=resolution))
        assets = [
            Asset(name="ThinkPad T14 Gen 4", asset_type="Laptop", serial_number="LNV-T14-2048",
                  manufacturer="Lenovo", purchase_date=date(2025, 2, 12), warranty_expiry=date(2028, 2, 12),
                  employee_id=users["employee"].id, status=AssetStatus.ASSIGNED),
            Asset(name="UltraSharp U2723QE", asset_type="Monitor", serial_number="DLL-U27-1092",
                  manufacturer="Dell", employee_id=users["sam"].id, status=AssetStatus.ASSIGNED),
            Asset(name="Logitech MX Keys", asset_type="Keyboard", serial_number="LOG-MXK-8801",
                  manufacturer="Logitech", status=AssetStatus.AVAILABLE),
        ]
        db.add_all(assets)
        db.flush()
        for asset in assets:
            db.add(AssetHistory(asset_id=asset.id, actor_id=users["admin"].id,
                                new_employee_id=asset.employee_id, summary="Asset registered."))
            audit(db, users["admin"], "saved", "asset", asset, "Asset registered.")

        samples = [
            ("Laptop battery drains quickly", 1, Priority.LOW, TicketStatus.CLOSED, "employee", "noah", 68),
            ("Shared drive access is blocked", 3, Priority.HIGH, TicketStatus.RESOLVED, "sam", "maya", 35),
            ("Monitor flickers on USB-C dock", 1, Priority.MEDIUM, TicketStatus.RESOLVED, "employee", "noah", 12),
            ("Calendar add-in will not load", 2, Priority.LOW, TicketStatus.OPEN, "jamie", None, 6),
            ("Design suite crashes when exporting", 2, Priority.MEDIUM, TicketStatus.IN_PROGRESS, "employee", "maya", 4),
            ("VPN disconnects during calls", 0, Priority.HIGH, TicketStatus.ASSIGNED, "sam", "sofia", 2),
            ("Unable to sign in to the team workspace", 3, Priority.CRITICAL, TicketStatus.IN_PROGRESS, "jamie", "maya", 1),
            ("Second display not detected", 1, Priority.MEDIUM, TicketStatus.OPEN, "employee", None, 0.5),
        ]
        at = now()
        for title, index, priority, status, owner, assignee, age in samples:
            category = categories[index]
            created = at - timedelta(hours=age)
            ticket = Ticket(title=title, description=f"{title}. The issue persists after restarting the device.",
                            priority=priority, status=status, category_id=category.id, team_id=category.team_id,
                            creator_id=users[owner].id, assigned_agent_id=users[assignee].id if assignee else None,
                            asset_id=assets[0].id if owner == "employee" and index == 1 else None,
                            created_at=created, updated_at=created)
            if status in (TicketStatus.IN_PROGRESS, TicketStatus.RESOLVED, TicketStatus.CLOSED):
                ticket.responded_at = created + timedelta(minutes=25)
            if status in (TicketStatus.RESOLVED, TicketStatus.CLOSED):
                ticket.resolved_at = created + timedelta(hours=3)
            apply_sla(db, ticket)
            db.add(ticket)
            db.flush()
            ticket_event(db, users[owner], ticket, "created", "Incident reported.")
            if assignee:
                ticket_event(db, users["admin"], ticket, "assignment", f"Assigned to {users[assignee].name}.")
            if status == TicketStatus.IN_PROGRESS:
                db.add(TicketComment(ticket_id=ticket.id, author_id=users[assignee].id,
                                     body="I’m reviewing the issue and will post an update here."))
            if owner == "employee" or status == TicketStatus.IN_PROGRESS:
                notify(db, users[owner].id, "Ticket update", ticket.title, f"/tickets/{ticket.id}")
        for title, category, status, owner, required in [
            ("Request a USB-C travel adapter", RequestCategory.HARDWARE, RequestStatus.PENDING, "employee", True),
            ("Install the approved PDF editor", RequestCategory.SOFTWARE, RequestStatus.SUBMITTED, "sam", False),
            ("Set up VPN for remote onboarding", RequestCategory.NETWORK, RequestStatus.IN_PROGRESS, "jamie", False),
            ("Add read access to the design archive", RequestCategory.ACCESS, RequestStatus.APPROVED, "employee", True),
        ]:
            request = ServiceRequest(title=title, description="Needed for the next team project.",
                                     category=category, status=status, requester_id=users[owner].id,
                                     team_id=(infra if category == RequestCategory.NETWORK else desk).id,
                                     requires_approval=required, approved_at=at if status == RequestStatus.APPROVED else None)
            db.add(request)
            db.flush()
            audit(db, users[owner], "submitted", "request", request, "Service request submitted.")
            if status == RequestStatus.APPROVED:
                notify(db, users[owner].id, "Request approved", request.title, f"/requests/{request.id}")
        notify(db, users["admin"].id, "Service request awaiting approval", "Request a USB-C travel adapter", "/requests")
        db.commit()
    invalidate_dashboard()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load synthetic IT Desk 360 demo records.")
    parser.add_argument("--domain", required=True, help="Email domain for synthetic accounts")
    args = parser.parse_args()
    password = getpass("Demo account password (10–128 characters): ")
    if not 10 <= len(password) <= 128:
        raise SystemExit("Choose a password between 10 and 128 characters.")
    seed(args.domain, password)
    print("Demo data loaded.")
