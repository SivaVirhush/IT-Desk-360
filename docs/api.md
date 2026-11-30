# API guide

The API uses JSON and the `/api/v1` prefix. With FastAPI running on port 8000, browse [Swagger UI](http://127.0.0.1:8000/docs) or read its [OpenAPI document](http://127.0.0.1:8000/openapi.json). The schema contains request fields, response shapes, and allowed values.

| Method and path relative to `/api/v1` | Purpose and access |
| --- | --- |
| `GET /health` | Checks database connectivity. |
| `POST /auth/login` | Exchanges an email and password for a bearer token. |
| `GET /auth/me`, `POST /auth/logout` | Reads the authenticated profile or revokes the current session. |
| `GET /tickets`, `POST /tickets`, `GET /tickets/{id}` | Lists, creates, or reads incidents within the caller's scope. |
| `PATCH /tickets/{id}`, `POST /tickets/{id}/assign`, `POST /tickets/{id}/comments` | Updates fields, applies permitted assignments, or writes comments. Ticket edits and assignments include the current version. |
| `GET /service-requests`, `POST /service-requests`, `GET /service-requests/{id}`, `PATCH /service-requests/{id}` | Tracks requests and applies role-specific approval and fulfillment actions. |
| `GET /assets`, `GET /assets/{id}`, `POST /assets`, `PUT /assets/{id}` | Reads assets in scope. Asset registration and edits require administrator access. |
| `GET /dashboard/{role}` | Returns the caller's dashboard. The role path must match the account. |
| `GET /notifications`, `GET /notifications/unread-count` | Reads the caller's inbox and unread count. |
| `PATCH /notifications/{id}/read`, `PATCH /notifications/read-all` | Marks the caller's notifications as read. |
| `GET /categories`, `/admin/users`, `/admin/teams`, `/admin/categories`, `/admin/policies`, `/admin/audit`, `/admin/delivery` | Authenticated category lookup and administrator-only configuration, audit, and delivery routes. Consult OpenAPI for the supported methods. |

Send the `Authorization: Bearer <access-token>` header on protected requests. For example, an authenticated incident list request can use `GET /api/v1/tickets?page=1&size=15`. Paginated responses contain `items`, `total`, `page`, and `size`. When editing a ticket, use its current `version`. On a version conflict, reload and apply the intended change to the updated record.

Pydantic schemas validate input and reject extra fields on request models. The service layer enforces workflow rules. Errors use a JSON `detail` field, and validation responses can include structured field errors.

| Code | Meaning |
| --- | --- |
| 401 | Credentials are invalid or the login session is missing, expired, or revoked. |
| 403 | The caller is signed in and lacks permission for the action or record. |
| 404 | The requested record or route does not exist. |
| 409 | A state, uniqueness, or version conflict prevents the change. |
| 422 | Input validation or a workflow requirement prevents the change. |
| 503 | The API cannot complete a database operation. |
