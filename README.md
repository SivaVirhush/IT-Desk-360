# IT Desk 360

IT Desk 360 is an internal IT service desk and ticket management platform. It gives employees a place to report incidents and request help, gives support teams a shared queue with service-level deadlines, and gives administrators visibility into work, assets, and operational history.

| Role | Responsibilities |
| --- | --- |
| Employee | Report incidents, add public replies, request services, and view personal tickets, assets, and notifications. |
| Support agent | Work on assigned and team tickets, accept eligible assignments, add internal notes, and start or fulfill routed requests. |
| Administrator | Manage accounts, teams, categories, assets, SLA policies, approvals, routing, audit records, and reporting. |

Tickets retain comments and change history. Requests for hardware or access require approval before work begins. Assets retain assignment history. Response and resolution SLAs use calendar time in UTC and surface approaching deadlines and breaches. Role-specific dashboards show workload and service performance from the records each role can access.

## Architecture

```mermaid
flowchart LR
    Browser["React SPA / Axios"] -->|"JSON and Bearer token via Vite proxy"| API["FastAPI / Uvicorn"]
    API -->|"SQLAlchemy and psycopg"| DB[("PostgreSQL")]
    API <-->|"Admin dashboard cache"| Redis[("Redis")]
    Worker["Python notification worker"] <-->|"Poll and update notifications"| DB
    Worker <-->|"RQ enqueue and consume"| Redis
    Worker -->|"Optional email delivery"| SMTP["SMTP server"]
    Worker -->|"Local mode"| Log["Worker log"]
```

React owns the browser experience. FastAPI validates requests and resolves the current user. Route modules delegate mutations to the service layer and share role-aware query scopes. PostgreSQL persists tickets, requests, accounts, sessions, notifications, and audit records. Redis accelerates the administrator dashboard and carries RQ jobs. The worker handles email and SLA scans outside the API request path.

This split lets API requests complete independently of SMTP. A shared database keeps workflow rules and state transitions in one place, while the worker can run separately. Growth beyond the local setup calls for testing throughput, monitoring the queue, and evaluating database and worker capacity.

## Authentication and authorization

The app uses **email and password login with a signed JWT and a PostgreSQL session record**. The JWT expires after eight hours. Protected routes verify both the JWT and the backing session. Argon2id hashes account passwords. Server-side role and record checks apply even when callers bypass the UI. Logout removes the session record so an otherwise unexpired token stops working.

The [authentication design](docs/authentication.md) includes the login flow diagram, permission boundaries, and security trade-offs.

## Queue and messaging

Workflow changes that generate a notification write its row in the same PostgreSQL transaction. The worker polls for due notifications, queues IDs in Redis through RQ, and records delivery attempts in PostgreSQL. Redis also caches administrator dashboard aggregates for 30 seconds. PostgreSQL stores login sessions.

The [notification design](docs/notifications.md) includes the message flow diagram, retry timing, and delivery guarantees.

## Technology and engineering decisions

| Component | Role and rationale in IT Desk 360 | Trade-off |
| --- | --- | --- |
| React, React Router, and Axios | React renders shared dashboards and workflow forms. React Router maps authenticated views. A shared Axios client attaches the bearer token and handles expired sessions. | A browser SPA requires an explicit API boundary and browser token handling. Server-rendered pages could use a different session model. |
| Vite, Tailwind CSS, Lucide, and Inter | Vite builds the SPA and proxies same-origin API calls during development. Tailwind and project styles support reusable responsive layouts. Lucide and the bundled Inter font give the UI consistent icons and typography. | The frontend has a separate build. A plain CSS or server-rendered UI could reduce tooling at the cost of changing the development model. |
| Python, FastAPI, Uvicorn, and Pydantic | Uvicorn serves FastAPI through ASGI. Pydantic validates JSON requests and environment configuration. FastAPI dependencies apply user and role checks and generate OpenAPI documentation from the route schemas. | Validation and documentation are explicit at the API boundary. A framework with a bundled admin UI could reduce initial screen development but would change the custom workflow design. |
| PostgreSQL, SQLAlchemy, psycopg, and Alembic | PostgreSQL enforces relational constraints and supplies transactions and row locks. SQLAlchemy maps models and handles ticket version checks. psycopg connects to PostgreSQL and Alembic versions schema changes. | PostgreSQL requires a running service. An embedded database would simplify installation and change the tested concurrency behavior. |
| Redis and RQ | The Redis client caches expensive aggregate reads. RQ uses the same service to enqueue Python delivery jobs, and the worker reloads each notification from PostgreSQL. | An extra runtime dependency serves two uses. Database-only polling could remove Redis. An event broker could support independent consumers and replay with more infrastructure. |
| PyJWT and Argon2 | PyJWT signs and verifies bearer tokens. Argon2id hashes passwords. The database session lookup allows revocation and reads current roles from PostgreSQL. | Every authenticated request checks PostgreSQL. Stateless JWTs would reduce that lookup and require a different revocation strategy. |
| Docker Compose | Starts PostgreSQL and Redis with defined versions, loopback ports, health checks, and named volumes. React, the API, and the worker start separately in the standard local setup. | Developers need Docker for this setup. Existing PostgreSQL and Redis instances also work when their URLs are configured. |
| pytest and FastAPI TestClient | Integration tests exercise actual route handling with test PostgreSQL and a separate Redis database. | Real service dependencies provide useful coverage with more setup than a mocked unit suite. |

## Database design

PostgreSQL is the source of truth. Foreign keys connect users, teams, tickets, requests, and assets. Notifications retain durable delivery state so work can be redispatched after a Redis interruption. Transaction boundaries keep the main record, history, and user-facing notifications consistent.

See the [relational design and ER diagram](docs/database.md) for entities, constraints, concurrency decisions, and migrations.

## API

JSON routes use the `/api/v1` prefix. For an introduction to authentication, workflow calls, validation, and errors, see the [API guide](docs/api.md). With the local API running, open [Swagger UI](http://127.0.0.1:8000/docs) or [OpenAPI JSON](http://127.0.0.1:8000/openapi.json).

## Run locally

Install Python 3.13, a compatible Node.js LTS release, npm, and Docker with Compose. Clone the repository using its **Code** menu. In PowerShell at the checkout root:

```powershell
.\setup-local.ps1
docker compose up -d --wait
```

Follow [Local development](LOCAL-SETUP.md) to install dependencies, apply migrations, seed the demo with a password of your choice, and start the API, worker, and frontend. Open [IT Desk 360](http://127.0.0.1:5173) after the services start.

## Project structure

| Path | Purpose |
| --- | --- |
| `frontend/src/` | Routing, API client, shared UI, dashboards, and workflow screens |
| `backend/app/` | FastAPI routes, schemas, permissions, SQLAlchemy models, business rules, seed data, and worker |
| `backend/migrations/` | Alembic migration environment and versioned schema changes |
| `backend/tests/` | Integration tests and isolated service fixtures |
| `compose.yaml` | Local PostgreSQL and Redis services |
| `setup-local.ps1` and `.env.example` | Local configuration generation and safe variable template |
| `docs/` | Authentication, notifications, relational design, and API notes |

## Testing and quality

Use the [test commands in the local guide](LOCAL-SETUP.md#5-run-checks) to run pytest, check Alembic schema drift, and build the frontend. Tests cover login and revocation, role and record permissions, internal notes, ticket transitions and concurrent updates, request approvals, asset assignments, SLA policy changes, pagination, Redis cache behavior, and notification retries. Browser smoke testing is manual. The repository does not configure a lint or formatting check.

The test database must be separate from the development database because fixtures reset its records. SMTP can run in log-only mode, and automated delivery tests simulate failures. SLAs use elapsed calendar time and do not account for business hours or holidays.

## Security and deployment

The supplied Compose configuration binds PostgreSQL and Redis to loopback. Keep runtime secrets in the ignored `.env` file or inject them from a deployment secret store. Demo data and credentials are for local use. See [SECURITY.md](SECURITY.md) for private reporting.

The repository defines a local development workflow and includes an API Dockerfile. It does not provide a production deployment stack. A hosted setup needs HTTPS, restricted backend service access, database backups, and a separately supervised worker. Serve the built SPA with same-origin API routing and route fallback, and review token storage, login rate limiting, and access to API documentation before exposing the service.

## Future improvements

- Run tests and frontend builds in CI using isolated PostgreSQL and Redis services.
- Add browser regression tests for employee, agent, and administrator workflows.
- Add worker metrics, alerts for failed delivery, and an administrator-controlled retry action.
- Support business-hours SLA calendars after defining time zone and holiday rules.
- Evaluate institutional single sign-on if required for a hosted deployment.

See [CONTRIBUTING.md](CONTRIBUTING.md) for development and review guidance.
