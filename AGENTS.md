# AGENTS.md — Questly

Instructions for every AI agent working in this repository. Read this file first,
then the documents it names.

---

## Canonical Documentation (Mandatory Reading Before Coding)

**Before designing or implementing anything, read these five documents.** They are
in `docs/`, and they are the contract this codebase is held to:

| Order | Document | What it settles |
|---|---|---|
| 1 | [`docs/IMPLEMENTATION-STATUS.md`](docs/IMPLEMENTATION-STATUS.md) | **What exists.** Every endpoint `E-01`…`E-72` mapped to its real route, status, and intentional evolution; deferred features; client surface gaps. |
| 2 | [`docs/API-CONTRACT.md`](docs/API-CONTRACT.md) **v1.22** | The HTTP surface: paths, payloads, status codes, error codes, state transitions. |
| 3 | [`docs/SPECIFICATION.md`](docs/SPECIFICATION.md) **v2.15** | Product decisions: lifecycle, escrow, retention, gamification, NFRs. |
| 4 | [`docs/IMPLEMENTATION.md`](docs/IMPLEMENTATION.md) | Testing seams, module layout, and the deltas between plan and build. |
| 5 | [`docs/ERD.md`](docs/ERD.md) | The logical entity model, with live and unbuilt tables marked. |

The hub for all of it is [`docs/README.md`](docs/README.md) — it lists every
document, including the operational ones, and separates the living documents from
the historical records.

Then the layer-specific instructions: [`backend/AGENTS.md`](backend/AGENTS.md),
[`mobile/AGENTS.md`](mobile/AGENTS.md). The admin console has no AGENTS file yet;
its conventions live in [`admin/README.md`](admin/README.md).

### Precedence — the code is the source of truth

When documents disagree with each other or with the code, resolve in this order:

1. **The running codebase.** `backend/apps/*/urls.py`, models, serializers, and
   `config/settings.py` are the authority. If a document says one thing and the
   code does another, the code is right and the document is a bug.
2. **`docs/IMPLEMENTATION-STATUS.md`.** It is maintained as the accurate map of
   that code, so it outranks the older design documents.
3. **`docs/API-CONTRACT.md` v1.22** and **`docs/SPECIFICATION.md` v2.15**, then
   **`docs/IMPLEMENTATION.md`** and **`docs/ERD.md`.**
4. **Everything else.** `docs/plans/`, `docs/reviews/`, and `docs/archive/` are
   **historical**. They record what was believed at the time, including things
   that were later reversed (PostGIS, Midtrans, pytest, a single-call evidence
   upload, indefinite KTP retention). **Never implement from a plan or review
   file when it conflicts with the code or with `IMPLEMENTATION-STATUS.md`.**

If you cannot tell whether a plan is still live: check `IMPLEMENTATION-STATUS.md`
first, then the code. Do not guess, and do not follow an old plan because it is
detailed.

### Keeping the docs true — update in the same task

Any change to an **endpoint, model, status transition, retention rule, or
configuration limit** must update all of these **in the same task as the code**,
not in a follow-up:

- `docs/IMPLEMENTATION-STATUS.md` — the endpoint matrix and the delta sections
- `docs/API-CONTRACT.md` — the affected endpoint section, and a revision-history
  row if the contract changed shape
- `docs/SPECIFICATION.md` — the affected requirement or NFR, and a revision-history
  row if a product decision changed
- `docs/ERD.md` — the table markers, if a model was added, changed or removed
- `questly-api/README.md` — the request table, the run order, and the
  "Where this differs" table
- `questly-api/` — a Bruno request that exercises the change

A code change that leaves these stale is **incomplete**, not "documented later".
The documents drifting from the code is the exact failure this file exists to
prevent — it has happened once already, and `v1.12`/`v2.12` are the reconciliation.

### Post-completion tips

E-72 (`POST /api/v1/quests/{id}/tip/`) requires the giver's `Idempotency-Key`.
Allow one tip across `completed` and `paid`. Use the accepted Adventurer and
the available accounts in `ledger.post`. Keep the full transfer, `Tip` receipt,
`tip_sent` audit event and `tip_received` inbox event in one transaction.
A replay must never pay or notify twice. Escrow and XP stay unchanged.

### Assignment chat

| Live endpoint | Method and path | Access |
|---|---|---|
| E-39 | `GET /api/v1/quests/{id}/chat/` | Current participants. Only the giver may select a closed `conversation_id`. |
| E-40 | `POST /api/v1/quests/{id}/chat/` | Giver and assigned Adventurer while `accepted` or `in_progress` |
| E-46 | `DELETE /api/v1/admin/chat/{messageId}/` | Admin moderation with a reason and optional matching report |
| E-67 | `GET /api/v1/quests/{id}/chat/history/` | Giver only, closed assignments |

Open a fresh conversation for each accepted application. Close it in the same
transaction as release or reassignment. Keep `completed` and `paid` read-only.
Lock the quest before the conversation when both are needed. Preserve `seq` and
advance `updated_seq` for receipts, review decisions and deletion. Poll with
`after_seq` and consume all change pages before advancing to `latest_seq`.
Send `new_message` only to the other participant on approval. E-46 sends
`message_removed` to both. Pin notification links to `assignment_id`. Keep
message content and signed URLs out of events.

### Marking deferred work

Anything in the design documents that is not built is tagged
**`[Post-MVP / Not Yet Implemented]`** in place. If you build one, remove the tag
and update `IMPLEMENTATION-STATUS.md` §2.1 in the same commit. Do not delete the
section: the reasoning for why it was deferred is worth keeping.

Current deferred set — **do not assume any of these exist**:

| Area | Endpoints | What is missing |
|---|---|---|
| Push delivery | `E-47`…`E-51` (delivery half) | Inbox and device registration are built; `PUSH_DISPATCHER` ships as a local no-op, so no push reaches a phone |
| Location updates | `E-32`, `E-33` | No `LOCATION_UPDATE` table |
| Escrow read | `E-21` | No endpoint |
| Profile avatar | — | No photo column |
| Badges | — | No catalogue; `badges: []` |
| Terminal coordinate purge | — | Coordinates hidden, not deleted |

---

## Repository Layout

| Path | What it is |
|---|---|
| `backend/` | Django + DRF API. The only thing that talks to the database. |
| `admin/` | React + Vite console for Admins. Separate build, talks to `/api/v1/` on the same origin. |
| `mobile/` | React Native + Expo app for Quest Givers and Adventurers. |
| `questly-api/` | Bruno collection. Every request in the README table, each with assertions. |
| `deploy/` | systemd units, cron file, and the production runbook. |
| `docs/` | Canonical documents (see above), plus `plans/`, `reviews/`, `archive/` which are historical. |

---

## Commands

Run from the directory named. Every one of these is a CI gate, so a green local
run means a green build.

**Backend checks in `backend/`**

```bash
uv run ruff check apps config
uv run ruff format --check apps config
uvx pyright apps config
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
```

**Deployment checks in `backend/` with the production environment from `deploy/README.md`**

```bash
DJANGO_DEBUG=false DJANGO_SECRET_KEY=... DJANGO_ALLOWED_HOSTS=... \
DJANGO_BEHIND_TLS_PROXY=true DJANGO_SECURE_SSL_REDIRECT=true \
DJANGO_SECURE_COOKIES=true DJANGO_SECURE_HSTS_SECONDS=31536000 \
DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS=true DJANGO_SECURE_HSTS_PRELOAD=true \
DJANGO_CONN_MAX_AGE=60 \
EMAIL_HOST=smtp.gmail.com EMAIL_HOST_USER=ci@example.com \
EMAIL_HOST_PASSWORD=ci-placeholder DEFAULT_FROM_EMAIL="Questly <ci@example.com>" \
uv run python manage.py check --deploy
```

**PostgreSQL tests in `backend/`**

```bash
uv run python manage.py test apps
```

**Mobile checks in `mobile/`**

```bash
bun run test && bunx tsc --noEmit && bunx expo lint
```

**Admin checks in `admin/`**

```bash
bun run lint && bun run build
```

**Never run two `manage.py test` processes concurrently** — they collide on the
`test_questly` database. Clean up temporary databases (`questly_collection`),
uploaded test objects, and dev servers when you are done.

---

## Rules

1. **Read before writing.** Read the actual file you are about to change, and the
   service or model behind it. Never invent a field name, a route, a limit, or an
   error code — they are all in `IMPLEMENTATION-STATUS.md` or in the code.
2. **No speculative scaffolding.** Do not create an app, a table, or a route for a
   deferred feature. Deferred is a decision, not a to-do someone forgot.
3. **Do not commit, push, reset, or clean.** Leave the working tree for the owner.
4. **Never write a real credential** into a file. `.env` is local and git-ignored.
5. **Keep local development working.** Anything that hardens production must be
   environment-driven and off by default, so `DEBUG=true` over plain HTTP still
   works.
6. **A test that pins a mutable contract is a liability.** Test behaviour a
   consumer can observe, not an internal call count.
