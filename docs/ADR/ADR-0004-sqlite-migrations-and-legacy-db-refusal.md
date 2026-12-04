# ADR-0004 | Versioned migrations and legacy database refusal

**Date:** 2026-12-04
**Status:** Accepted

## Context

The Phase 0A starter created its schema with `CREATE TABLE IF NOT EXISTS` on every open.
That cannot express a schema change, cannot be audited, and silently accepts any existing
file. The blueprint asks for SQLite with migrations and transactions.

## Decision

- A `schema_migrations` table records `(version, name, applied_at)`.
- Each migration is a list of individual statements applied inside one
  `BEGIN IMMEDIATE` transaction. `executescript` is avoided because it issues an implicit
  `COMMIT` and would break atomicity.
- `PRAGMA user_version` is set alongside the migration row.
- **A pre-existing Phase 0A database is refused, never migrated or overwritten.** If the
  `tasks`, `control` or `audit` tables exist without `schema_migrations`, startup raises
  `Refused` with instructions to archive the file manually.

## Rationale for refusing

There is no production data on this PC (`%LOCALAPPDATA%\JarvisMCore2` did not exist), so
nothing is lost by refusing. A silent auto-migration of an unknown schema is a worse
failure mode than a clear refusal.

## Consequences

- Reopening a database applies nothing; verified by test.
- An operator with an old Phase 0A database must archive it by hand. The error message says
  exactly that.
- The transaction layer uses SAVEPOINTs so repository calls compose atomically, while the
  broker still commits the `running` claim in its own transaction **before** any effect.
