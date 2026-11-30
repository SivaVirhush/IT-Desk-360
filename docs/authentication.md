# Authentication and authorization

```mermaid
sequenceDiagram
    actor User
    participant UI as React UI
    participant API as FastAPI
    participant DB as PostgreSQL
    User->>UI: Enter email and password
    UI->>API: POST /api/v1/auth/login
    API->>DB: Load account by normalized email
    API->>API: Verify Argon2id password and active account
    API->>DB: Create login session
    API-->>UI: HS256 JWT with an eight-hour expiry
    UI->>API: GET /api/v1/auth/me with Bearer JWT
    API->>API: Validate signature, expiry and required claims
    API->>DB: Check session and current user
    API-->>UI: Profile and role, or 401
    UI->>API: POST /api/v1/auth/logout with Bearer JWT
    API->>DB: Delete session record
    API-->>UI: 204 No Content
    UI->>UI: Clear browser session storage
```

[security.py](../backend/app/security.py) verifies passwords using Argon2id through `argon2-cffi` and can upgrade a stored hash after successful verification. Missing users go through a dummy hash check. Invalid credentials and inactive users receive a generic login error.

The signed JWT carries the user ID (`sub`), unique session ID (`jti`), and expiration (`exp`). The browser stores it in `sessionStorage` and Axios sends it in the `Authorization` header. The server checks the HS256 signature and claims, confirms that the session matches the user and remains active, and loads the user's current role. There is no refresh-token flow. Password changes, role changes, and deactivation through administration delete affected sessions. The background worker deletes expired sessions.

## Permission boundaries

| Layer | Enforcement |
| --- | --- |
| Frontend | Session provider checks the current account. Protected routes redirect to login, and administrator routes are gated by role. |
| API | FastAPI's `Current` dependency authenticates callers. `Admin` returns `403` for users without administrator access. |
| Record access | SQLAlchemy scopes restrict ticket, request, asset, and notification access. Ticket support access checks assignment or team membership. Employees see their submitted records and assigned assets. |
| Workflow actions | Services check transitions and privileges before changing records. Internal notes require support access. Request approval and routing require administrators. Agents can process requests for their teams. |

A PostgreSQL lookup per authenticated request makes immediate revocation possible without putting roles in tokens. Browser-side route checks improve navigation. API checks protect data. Because browser JavaScript can read the bearer token from session storage, deploying the SPA requires attention to script injection, trustworthy dependencies, and HTTPS. The app uses its own login endpoints and does not implement OAuth or external single sign-on.
