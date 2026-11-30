# Relational design

The diagram shows the main foreign-key relationships. Fields are selected to explain ownership, access, and workflow state.

```mermaid
erDiagram
    USERS ||--o{ LOGIN_SESSIONS : owns
    USERS ||--o{ SUPPORT_TEAM_MEMBERS : joins
    SUPPORT_TEAMS ||--o{ SUPPORT_TEAM_MEMBERS : contains
    SUPPORT_TEAMS o|--o{ TICKET_CATEGORIES : defaults
    SUPPORT_TEAMS o|--o{ TICKETS : handles
    USERS ||--o{ TICKETS : submits
    USERS o|--o{ TICKETS : assigned_agent
    TICKET_CATEGORIES ||--o{ TICKETS : classifies
    SLA_POLICIES ||--o{ TICKETS : governs
    ASSETS o|--o{ TICKETS : linked_asset
    TICKETS ||--o{ TICKET_COMMENTS : contains
    TICKETS ||--o{ TICKET_HISTORY : records
    USERS ||--o{ TICKET_COMMENTS : authors
    USERS ||--o{ TICKET_HISTORY : acts
    USERS ||--o{ SERVICE_REQUESTS : requests
    SUPPORT_TEAMS o|--o{ SERVICE_REQUESTS : fulfills
    USERS o|--o{ ASSETS : holds
    ASSETS ||--o{ ASSET_HISTORY : tracks
    USERS ||--o{ ASSET_HISTORY : acts
    USERS o|--o{ ASSET_HISTORY : prior_holder
    USERS o|--o{ ASSET_HISTORY : new_holder
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ AUDIT_LOGS : acts

    USERS {
        int id PK
        string email UK
        string role
        string password_hash
        boolean active
    }
    LOGIN_SESSIONS {
        int id PK
        int user_id FK
        string token_id UK
        datetime expires_at
    }
    SUPPORT_TEAMS {
        int id PK
        string name UK
    }
    SUPPORT_TEAM_MEMBERS {
        int team_id PK, FK
        int user_id PK, FK
    }
    TICKETS {
        int id PK
        int version
        int creator_id FK
        int assigned_agent_id FK
        int category_id FK
        int policy_id FK
        string status
        datetime response_due_at
        datetime resolution_due_at
    }
    SERVICE_REQUESTS {
        int id PK
        int requester_id FK
        int team_id FK
        string status
        boolean requires_approval
    }
    ASSETS {
        int id PK
        int employee_id FK
        string serial_number UK
        string status
    }
    SLA_POLICIES {
        int id PK
        string priority UK
        int response_minutes
        int resolution_minutes
    }
    NOTIFICATIONS {
        int id PK
        int user_id FK
        string delivery_status
        datetime next_attempt_at
    }
```

| Area | Design decision |
| --- | --- |
| Identity and teams | Users have unique emails. Team membership uses a composite key, which prevents duplicate memberships. Department is a profile field. |
| Tickets and history | A ticket references its category and SLA policy, and can link to a support team, agent, or asset. Comments mark internal visibility. History tracks workflow changes with an actor. |
| SLAs | A policy defines target minutes by priority. Tickets store actual due times calculated from creation. Priority changes apply the current policy, and policy edits leave previously stored deadlines in place until recalculated. |
| Service requests | Each request has a requester, a category, approval state, and an optional team. Service methods restrict transitions and enforce required approvals. |
| Assets | Serial numbers are unique. Database checks enforce custody and warranty date consistency. Asset history records custody changes. |
| Notifications and audit | Notifications carry read state and email delivery state. Audit records store an actor, a stable entity type and ID, and a summary. The audit target ID supports multiple entity types. |

SQLAlchemy sessions bracket transactions. Workflow changes commit with the corresponding history or notification records when applicable. Ticket writes use version checks to detect stale updates. Selected request, asset, and delivery operations use PostgreSQL row locks where concurrent updates must be coordinated.

[SQLAlchemy models](../backend/app/models.py) describe the schema. [Alembic revisions](../backend/migrations/versions) apply database changes in order. Run `python -m alembic upgrade head` from `backend/` and use `python -m alembic check` to detect differences between the models and the database.
