# AGENTS.md

Questly is a paid, hyperlocal quest board for a campus MVP. A Quest Giver publishes a task with the money already held in escrow, an Adventurer performs it, the Quest Giver confirms, and the platform releases the funds minus a 10 percent commission.

## Layout and stack

| Path | Stack | Package manager / runner | Current state |
|---|---|---|---|
| `backend/` | Python 3.12+ (3.14), Django 6.0, DRF, GeoDjango + PostGIS | `uv` (`uv.lock`), containerized checks via `podman` (`Makefile`) | Tasks 1–9, 9b, 10, 11, and 12 implemented, plus the withdrawal path end to end (`accounts`, `audit`, `wallet`, `escrow`, `quests`; tests passing via `make container-test`) |
| `admin/` | React 19, Vite, TypeScript | `npm` (`package-lock.json`) | Buildable shell (Task 1–2); feature work is Task 19 |
| `mobile/` | React Native, Expo, TypeScript | `bun` (`bun.lock`) | Authentication foundation implemented; feature work in progress (Task 20) |
| `bruno/` | OpenCollection YAML (`@usebruno/cli`) | `bru run --env local` | Covers live endpoints (`/api/health`, `E-01..E-04`, `E-06`, `E-11`, `E-13..E-34`, `E-36`, `E-62`); the Admin review endpoints are live but need a seeded submission, so `bruno/README.md` documents them instead; the withdrawal reconciliation endpoints (`E-65`, `E-66`) are not in the collection yet |
| `docs/` | Markdown + Mermaid | — | Authoritative design (`docs/README.md` maps each concern to its file) |
| `docker-compose.yml` | PostgreSQL 17 + PostGIS 3.5, MinIO | `docker compose` / `podman` | Local database (`127.0.0.1:5432`, or `55432` for container tests) and private S3 bucket |

## Implementation boundary

- **Implemented (`docs/plan.md` Tasks 1–9):** repository layout, quality gates, 10 bounded Django apps, JWT authentication + session revocation + account/verification gates (`E-01..E-04`, `E-11`, `E-13`, `/api/health`), `seed_admin` management command, error catalogue (`§20` verified against `docs/api-contract.md`), cursor/page pagination, `IdempotencyRecord`, `UserVerification` and append-only `AuditLog` models, double-entry ledger (`Wallet`, `LedgerAccount`, `LedgerTransaction`, `LedgerEntry`), `EscrowHold` and `Withdrawal` state machine/reconciliation services, and `XenditProvider` webhook adapters (`E-20`, `E-62`), wallet read/top-up/withdrawal endpoints (`E-14..E-19`). Every route is mounted under one `/api/` prefix in `config/urls.py`; apps declare paths relative to it, without a trailing slash.
- **Implemented (`docs/plan.md` Task 9b):** identity verification review over HTTP — the owner's status read (`E-06`), the Admin review queue (`E-07`), the review claim (`E-63`), and approve/reject (`E-09`, `E-10`), with `ReviewClaim` as the reviewer authorization. Each endpoint declares one `principal` (`USER`, `ADMIN`, or `ANY`) and the gate enforces both directions from it, so an Admin route cannot be left open to user tokens by forgetting a second flag; `tests/api/test_principal_gate.py` reads the URL map to prove it. Query-parameter parsing (including time windows) lives in `config/query_params.py`, monotonic watermark allocation in `config/sequences.py`, and the UTC timestamp formatter in `config/canonical.py`, all shared rather than per-app. **Contract debt carried by this slice:** `E-05` and `E-08` wait on private object storage (Task 13), a decision writes no `MODERATION_ACTION` row (Task 16), and sends no notification (Task 17).
- **Implemented (`docs/plan.md` Task 10):** the quest schema — `Quest` with its closed status and category vocabularies, `QuestLocation` holding the precise point and the derived fuzzy area as one row, `LocationUpdate` with a polling watermark allocated from the shared sequence helper, and `QuestApplication` whose accepted row *is* the assignment. Money bounds, deadline ordering, the publication window, terminal timestamps, and one-live-application/one-accepted-application are schema constraints, not service checks, and the field rules live in `apps/quests/validators.py`. `EscrowHold.quest` became a real one-to-one foreign key, so a hold cannot reference an unpublished quest.
- **Implemented (`docs/plan.md` Task 11):** the centralized quest state machine and service layer (`apps.quests.state_machine`, `apps.quests.services`) — publishing holds escrow, applications transition between `open` and `applied`, approval atomicity accepts one applicant and rejects all others, starting work guards assignments, completion opens the confirmation window, confirmation and scheduled auto-release share the exact same 90/10 escrow release path, adventurer cancellation reopens or expires based on deadline with retained/refunded escrow, Quest Giver cancellation refunds full escrow and closes pending applications, expiry covers unassigned and assigned quests, single-quest and sweep worker services for expiry/timeout/auto-release, and admin soft deletion. All transitions run under row-level `select_for_update()` in a single atomic transaction and delegate all monetary movements to `apps.escrow.services`. **Contract debt carried by this slice:** HTTP views/serializers/urls (Task 12), Trust Score recomputation (gamification app is a placeholder), notifications (notifications app is a placeholder), and cron/scheduler harnesses (Task 18).
- **Implemented (withdrawal path, beyond the numbered task list):** a withdrawal is submitted to the gateway (`submit_payout` in `apps/wallet/providers/xendit.py`, wired through `services.submit_withdrawal`), so a payout reaches Xendit rather than stopping at a reserve. A payout callback anchors on the gateway's own identifier (`id`, or `data.payout_id` in the nested event form) because that is what the row stores, and carries the echoed platform reference beside it for audit; the rule is stated once, in the provider boundary module. A refusal is reported as one of the declared reasons with the gateway's sentence kept in a detail field, never as the gateway's own code. The operator path for a payout whose outcome cannot be established is `GET /api/admin/withdrawals` (`E-65`) and `POST /api/admin/withdrawals/{id}/reconcile` (`E-66`): the queue shows age, attempts and window; a terminal decision requires provider evidence; a repeated inconclusive attempt is refused after 72 hours or five attempts. Attempts are counted from the audit trail, since the data model defines no column for them, and `next_attempt_at` stays empty until a retry cadence is decided. **Debt carried by this slice:** the sandbox's optional synchronous answer (`WITHDRAWAL_SANDBOX_SYNC`) is not adopted, no notification is sent on a terminal decision, and escalating a `submitted` payout that never receives a callback is still a scheduled job that does not exist.
- **Implemented (`docs/plan.md` Task 12):** HTTP quest endpoints and spatial filtering (`E-21..E-33`, `E-36`) mounted under `/api/quests` without trailing slash — Guild browsing with PostGIS 2 km spatial boundaries, `scope=mine` and `scope=assigned` queries, role-based location privacy (`precise` for active quest participants, `fuzzy` 500 m centroid buffer for third parties, coordinate purging upon terminal status), application endpoints (apply, applicants list, approval atomicity, rejection, assignment cancellation), work execution (start work, location updates streaming), quest confirmation releasing 90/10 escrow, and quest cancellation with full escrow refund.
- **Pending (`docs/plan.md` Tasks 13–24):** S3 presigned URLs and private storage, evidence upload and moderation, chat polling, ratings/XP/Trust Score, reports and Admin moderation endpoints, notifications, scheduled jobs, Admin SPA features, mobile features, full acceptance suites, and deployment config.

## Quality gates

Run from `backend/` (uses `podman` and `Containerfile.test` because Fedora host lacks system GDAL/GEOS libraries; expects PostGIS on `127.0.0.1:55432`):

```bash
make container-test       # pytest -q (mounts repo at /repo so contract-consistency tests run)
make container-lint       # ruff check .
make container-typecheck  # mypy apps config tests
make format-check         # uv run ruff format --check .
```

Frontend checks:
- `admin/`: `npm run lint && npm run typecheck && npm run build`
- `mobile/`: `bun run lint && bun run typecheck && bun run build && bunx expo-doctor`

## Where the truth lives

One fact, one file. Start at [`docs/README.md`](docs/README.md). If a document needs a rule that belongs somewhere else, link to that file rather than copying it.

## Rules that hold for every task

1. **Money is conserved.** Every ledger transaction has equal debits and credits. No operation may create or destroy value.
2. **Balances are derived, never stored.** `WALLET` has no balance column; sum `LEDGER_ENTRY` via `apps.wallet.ledger.SIGNED_AMOUNT`.
3. **`account_status` outranks `verification_status`.** A suspended or banned account cannot transact even when verified.
4. **No code sets a quest status directly.** Every status change is a named transition in `docs/lifecycle.md`, and the transition owns its escrow effect.
5. **Identity documents are KTP only, and they are retained.** Never add KTM, and never add a purge that runs when a verification decision is recorded.
6. **A locked value changes only in `docs/decisions.md` first**, with a revision entry. Changing it in code or in another document first is a defect.
7. **Mutating endpoints carry an idempotency key.** A retried publish, top-up, or withdrawal must not double-post.
8. **No secrets in the repository.** `backend/.env.example` carries placeholders only; `XENDIT_SECRET_KEY` must be non-empty at runtime or `XenditProvider` refuses to construct, and `XENDIT_MODE` must name a mode explicitly rather than being inferred from the key.
9. **Documents in `docs/` are written in English, without emoji.** Repository-facing prose is English.
10. **Every function, method, and class carries a self-contained docstring explaining its purpose — never section numbers or task IDs.** Document what the function does, what domain invariants it enforces, and why it exists in plain language. Never cite build-plan tasks (`Task 7`), document filenames or section numbers (`§3.12`, `api-contract.md §3.5`, `lifecycle.md §5.2.1`, `ERD View 2`, `AGENTS.md rule 8`), endpoint codes (`E-01`, `E-16`), or review IDs (`R-03`, `D-8`) in code comments or docstrings — code documentation must explain the behavior directly without forcing the reader to look up external numbering.
11. **Every implementation and review task runs `thermo-nuclear-code-quality-review`.** The skill has `disable-model-invocation: true`, so the operator triggers it at review time. A task is not complete until it passes that review; a green test suite alone is not approval.
12. **Follow the skill execution protocols defined below.** Agents must invoke the project skills in `.agents/skills/` during development, debugging, and code review rather than ad-hoc shortcuts.

## Skills protocol

The project embeds specialized skills in `.agents/skills/` to govern code creation, defect resolution, architectural hygiene, and review gates:

| Skill | Trigger / When to use | Mandatory protocol |
|---|---|---|
| **`tdd`** | Developing features, endpoints, or bug fixes | Write tests first at pre-agreed public seams (never against internals). Advance by vertical slices (red → green → refactor). Mocks are restricted to external payment gateways/S3 boundaries. |
| **`systematic-debugging`** | Any test failure, linter/typecheck error, or runtime bug | Follow the Iron Law: **No fixes without root cause investigation first**. Complete Phase 1 (isolate and reproduce), Phase 2 (pattern analysis), Phase 3 (hypothesis test), and Phase 4 (fix + regression test). Never apply speculative or symptom-only patches. |
| **`thermo-nuclear-code-quality-review`** | Mandatory review gate after completing every task (operator-triggered) | Perform deep code quality review: enforce 1,000-line file ceiling, eliminate ad-hoc branching and special-case conditionals, and seek structural simplification ("code judo") that deletes unnecessary complexity. |
| **`improve-codebase-architecture`** | Milestone reviews, phase boundaries, or subsystem friction (operator-triggered) | Scan git hotspots for shallow modules, apply the deletion test, and output visual before/after HTML architecture reports with Mermaid diagrams to `$TMPDIR`. |

## Completion report

When finishing a task, summarize:

1. **What changed and why.**
2. **Important implementation decisions and trade-offs.**
3. **Tests and verification commands actually executed.**
4. **Any remaining limitations, risks, or follow-up work.**

## Decided — do not re-litigate

| Decision | Value | Why it settled |
|---|---|---|
| Backend stack | Django plus Django REST Framework, API only | PostGIS queries and the escrow transaction protocol are most mature here. Elysia on Bun and FastAPI were evaluated and rejected |
| Admin interface | React with Vite and TypeScript; `django.contrib.admin` is not enabled | All Admin features are served by the same API. The first Admin is promoted via `python manage.py seed_admin <email>`, never over HTTP |
| Payment gateway | Xendit (`XenditProvider` in `apps/wallet/providers/xendit.py`, mode `sandbox` or `live` from `XENDIT_MODE`) | Chosen over Midtrans because Adventurer withdrawal (`E-18`) requires third-party disbursement and Xendit sandbox ships a pre-funded test balance |
| Review gate | `thermo-nuclear-code-quality-review` on every implementation and review task | Enforces structural simplicity, 1k-line file ceiling, and zero ad-hoc spaghetti branching |
| Search radius | 2 km | MVP justification, not the long-term vision |
| Commission | 10 percent | Locked |
| Auto-release | Enabled, 24 hours after Completed | Confirmed by the academic supervisor |
| Assignment start grace | 2 hours after `start_by`, not overridable by the Quest Giver | Covers one class block plus travel while bounding how long a Quest Giver waits |
| Real-time transport | Short-interval polling | WebSocket is out of MVP scope |
| Push | Expo Push, not raw FCM | Diagrams and contract aligned |
| Testing seams | Two: the HTTP API, and the escrow service layer | An HTTP `200` cannot prove the ledger balanced |

## Known-stale

- `..` (the parent `IPPL/` folder) still holds the pre-split monolith documents under `IPPL/docs/` and `IPPL/tugas/`. Do not edit them; `questly/docs/` is the active documentation root.
- Diagram sources live in `IPPL/diagram/`. Exported PNGs are regenerated from `.puml` whenever a source changes.
