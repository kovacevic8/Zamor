# ADR 0002 — Test database strategy
Status: accepted

`make check` must be fast and require no running services. Unit and API tests use SQLite
in-memory via SQLAlchemy with portable column types (UUID stored via SQLAlchemy `Uuid`, JSON via
`JSON`). Postgres-specific behavior (migrations, JSONB queries, constraints) is covered by
`make test-db`, which runs the marked `postgres` tests against docker compose Postgres. Both must
pass before a phase that touches persistence is marked complete.
