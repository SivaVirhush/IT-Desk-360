# Contributing

1. Follow the [local setup](LOCAL-SETUP.md) and use synthetic data.
2. Create a focused branch. Keep schema, API, and UI changes aligned and document any behavior changes.
3. Apply Alembic migrations and run pytest, `alembic check`, and the frontend build. Exercise the affected roles in the browser for UI and authorization changes.
4. Open a pull request for review. Describe what changes, how you verified it, and any migration or rollout implications.

Use the existing FastAPI dependencies and query scopes for access checks. Keep rules in the service layer and permissions on the server. Add regression coverage for changes to transitions, permissions, or delivery behavior. Provide an Alembic migration when changing the relational schema. Use [.env.example](.env.example) for configuration changes and keep real values in local secret storage.

Report possible vulnerabilities through the private process in [SECURITY.md](SECURITY.md).
