# Questly — Documentation

The documentation hub for the Questly project. Start here.

Questly is a location-based quest board for campus: a Quest Giver publishes a
small paid task, the payment is held in escrow from publication, an Adventurer
performs the work and uploads proof, and the Quest Giver confirms to release the
funds.

---

## Canonical documents

These are the living documents. They describe the system as it is and as it is
meant to be, and they are kept in sync with the code. **Read them before
designing or implementing anything.**

| Document | Version | Purpose |
|---|---|---|
| [`IMPLEMENTATION-STATUS.md`](IMPLEMENTATION-STATUS.md) | 1.21 | **What exists.** Every API endpoint (`E-01`…`E-72`) mapped to its real route, method and status; the intentional contract evolutions; deferred features; and the current client surface. This is the map between the design documents and the running code. |
| [`API-CONTRACT.md`](API-CONTRACT.md) | 1.22 | The HTTP surface: paths, payloads, status codes, error catalogue, idempotency, and the state transitions each call produces. |
| [`SPECIFICATION.md`](SPECIFICATION.md) | 2.15 | The product: scope, user stories, functional and non-functional requirements, the quest lifecycle, escrow and retention policy, and gamification. |
| [`IMPLEMENTATION.md`](IMPLEMENTATION.md) | 1.0 | Implementation notes: testing seams, backend module layout, technical decisions, and the recorded deltas between plan and build. |
| [`ERD.md`](ERD.md) | 1.0 | The logical entity-relationship model in Mermaid, with a per-table alignment section marking live tables, unbuilt tables, and schema deviations. |

### Precedence

When documents disagree with each other or with the code:

1. **The running codebase** is authoritative.
2. [`IMPLEMENTATION-STATUS.md`](IMPLEMENTATION-STATUS.md) is the accurate map of it.
3. [`API-CONTRACT.md`](API-CONTRACT.md) and [`SPECIFICATION.md`](SPECIFICATION.md).
4. Everything else — including the historical records below.

If a design document and the code disagree, the code is right and the document is
a bug. See [`../AGENTS.md`](../AGENTS.md) for the full working agreement.

---

## Operational and API documents

| Document | Purpose |
|---|---|
| [`../backend/docs/API-STANDARD.md`](../backend/docs/API-STANDARD.md) | API design rules: response envelope, error contract, status codes, validation, financial requirements, versioning. |
| [`../questly-api/README.md`](../questly-api/README.md) | The Bruno collection: every request, its assertions, the run order, and the prerequisites. |
| [`../deploy/README.md`](../deploy/README.md) | Deployment: production environment variables, the WSGI server, health and readiness probes, scheduled units, object storage, and the maintenance runbooks. Includes the Railway project definition in [`../.railway/railway.ts`](../.railway/railway.ts). |
| [`../TODO.md`](../TODO.md) | Open decisions, the pre-launch operational checklist, and the post-launch roadmap. |
| [`../backend/AGENTS.md`](../backend/AGENTS.md) | Backend conventions for AI agents and contributors. |
| [`../mobile/AGENTS.md`](../mobile/AGENTS.md) | Mobile conventions for AI agents and contributors. |
| [`../admin/README.md`](../admin/README.md) | The admin console: screens, the routes behind them, and the auth model. |

---

## Historical records

Everything below is kept for context and is **not** a description of the current
system. Do not implement from these files when they conflict with the canonical
documents or the code — they record what was believed at the time, including
decisions that were later reversed.

| Directory | What it holds |
|---|---|
| [`archive/`](archive/) | Superseded versions of the specification, the concept and scope document, and the obsolete v2.0 summary. |
| [`plans/`](plans/) | The original MVP implementation plan, written before the system existed. Its tech-stack choices (PostGIS, Midtrans, pytest) were not followed. |
| [`reviews/`](reviews/) | Independent document reviews of the API contract (R-01…R-23, N-01…N-13, V3-xx, V4-xx) and the script that produced the last one. |

These files still refer to the documents by their pre-rename filenames
(`QUESTLY-SPEC-2026-001.md` and the like). That is deliberate: they are records of
what was reviewed at the time, and rewriting them would falsify the history. Read
them as historical evidence, not as navigation.

---

## Keeping the documentation true

Any change to an endpoint, model, status transition, retention rule, or
configuration limit must update the affected canonical documents **in the same
task as the code**:

- `IMPLEMENTATION-STATUS.md` — the endpoint matrix and the delta sections
- `API-CONTRACT.md` — the endpoint section, plus a revision-history row
- `SPECIFICATION.md` — the requirement or NFR, plus a revision-history row
- `../questly-api/README.md` — the request table and the "Where this differs" table
- `../questly-api/` — a Bruno request that exercises the change

Features in the design documents that are not built are tagged
**`[Post-MVP / Not Yet Implemented]`** in place. When one is built, remove the tag
and update `IMPLEMENTATION-STATUS.md` §2.1 in the same change.
