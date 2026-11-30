# TODO

Open decisions and the state of the work around them. Sections marked done
record what exists in the codebase today; anything under "still missing" is not
implemented.

## Admin — sanctions and audit now exist

`account_status` was enforced by authentication and the apply gate from the first
commit, and nothing could set it: the product checked for a ban it could not
impose. Now:

| Endpoint | Effect |
|---|---|
| `POST /api/v1/admin/users/{id}/suspend/` | `active` → `suspended`; quests and escrow untouched |
| `POST /api/v1/admin/users/{id}/ban/` | `→ banned`; owned quests cancelled and refunded, held assignments released, pending applications closed |
| `POST /api/v1/admin/users/{id}/sanction/lift/` | `→ active`; `verification_status` untouched |
| `GET /api/v1/admin/audit-logs/` | append-only, filterable by actor, action, object |
| `manage.py expire_sanctions` | restores a suspension whose period ran out |

What that leaves below: the older paragraphs are kept because the reasoning still
holds for the parts that are missing — the Admin client's operational screens,
message deletion (needs chat), and withdrawal reconciliation (`E-66`).

## Identity verification — the document is stored; the bank inquiry is not

An Admin reviews a legal name, a 16-digit number and the uploaded KTP, and the
account becomes `verified` only when that Admin says the name matches the
document. What the platform still cannot answer is whether the *bank* agrees that
the account number belongs to that person: no account-inquiry call exists, so
`name_checked_by` reports `identity` and never `provider`.

Done:

| Piece | What |
|---|---|
| `POST /api/v1/admin/verifications/{id}/claim/` | exclusive, expiring lease — the authorization to read a document |
| `GET /api/v1/admin/verifications/{id}/` | full NIK **only** with the claim; the queue carries none |
| `name_matches_document` | required to approve, must be `true`; may stay null on a rejection |
| `retention_until` + policy object | 5 years from the decision, stated in E-06 and E-08 |
| `PENDING_MAX_AGE_HOURS` expiry | an undecided submission expires; the account returns to `unverified` |
| throttle | 3/day, the contract's value (was 10/hour) |

Stage B — the document — is **done**: `multipart/form-data` upload with
decode-and-validate from the decoded image, EXIF stripped by re-encoding, a
server-generated key, a private S3 bucket, a presigned URL for the claiming Admin
only, `ktp_document_viewed` on every issuance, `manage.py purge_orphan_objects`
for the residue, and `manage.py purge_expired_documents` so the retention deadline
it reports is one it keeps.

Stage C — **the saved bank account** — is done: a user adds destinations, each
checked against the approved `legal_name` at save time, and a withdrawal names one
by id instead of carrying a destination in its body. `name_checked_by` reports
`identity`, which is the true claim; `provider` is declared and unwritten, because
no account-inquiry call exists.

Still missing:

- **Account-owner inquiry.** `name_checked_by: provider` needs a bank or payout
  API that answers "who owns this account number". Until then the platform's claim
  is a string comparison against a KTP, and the field says so.

One caveat, not a gap: MinIO's images are refused by this environment's
registries, so the storage access model was proved against `versitygw` instead —
bare URL `403`, tampered signature `403`, expired URL `403`, signed URL
`200 image/jpeg`. The code path is identical and `docker-compose.yml` is
unchanged, but no run here used the exact container it names.

## Reports and moderation — done

| Endpoint | What |
|---|---|
| `POST /api/v1/reports/` | file a report; the target must already be visible to the reporter |
| `GET /api/v1/admin/reports/` | the queue, with per-status counts |
| `GET /api/v1/admin/reports/{id}/` | one report, reporter history, decisions |
| `POST /api/v1/admin/reports/{id}/forward/` | route it to the flow that can decide |
| `POST /api/v1/admin/reports/{id}/reject/` | judge it unfounded |
| `GET /api/v1/admin/quests/reported/` | quests with live reports, grouped |
| `GET /api/v1/admin/quests/{id}/` | one quest, fuzzy location, `deletable` |
| `DELETE /api/v1/admin/quests/{id}/` | soft-delete, refund only if it still holds |
| `GET /api/v1/admin/users/reported/` | accounts with live reports, grouped |
| `GET /api/v1/admin/users/{id}/moderation/` | one account, for judging a report |

Still missing from the Admin surface: message deletion (`E-46`, needs chat) and
the withdrawal reconcile action (`E-66`). The review claim (`E-63`) and the
withdrawal queue (`E-65`) exist.

## Admin — the rest

**Verification review exists.** `POST /api/v1/users/me/verification/` opens a
request, `GET /api/v1/admin/verifications/` is the queue, and
`POST /api/v1/admin/verifications/{id}/approve|reject/` decides it. The `admin` role
is a field on `User`, read from the row on every request, so a demotion takes
effect immediately rather than when the token expires.

The first admin comes from `manage.py seed_admin`; every later one from
`manage.py set_role <email>`. There is no HTTP path to becoming an admin, and
there should not be.

Still missing below. The API can suspend, ban, lift a sanction, approve or reject
a verification, moderate a report and delete a quest; what does not exist is an
Admin client that uses those routes, and a Django admin wired to this project's
`User` — `/admin/` logs in against Django's own `auth.User`, so the accounts the
API creates cannot reach it.

### What blocks admin work

| Fact | Where |
|---|---|
| ~~`User` has no `role` field~~ — `role` exists and gates `IsAdmin` | `apps/users/models.py` |
| `AUTH_USER_MODEL` is unset, so `auth.User` is the only Django admin principal | `config/settings.py` |
| `admin.site.register(User)` exposes the table, but `/admin/` login uses `auth.User` — still true, and less consequential now that moderation is an API surface | `apps/users/admin.py` |
| ~~`GET /api/v1/users/` returns email and phone to any authenticated account~~ — **fixed**: the list now serialises the public shape only | `apps/users/views.py` |
| ~~`verification_status` exists with no submission, document, reviewer, or queue behind it~~ — done: submissions, a queue and approve/reject exist | `apps/users/enums.py` |
| ~~`account_status` exists with no endpoint that sets it~~ — done | `apps/users/views.py` |
| **The Admin client is a scaffold** — `admin/` has the router, the layout, a health-check dashboard and an axios client; no login route and no operational screen | `admin/src/` |

### Decisions to settle first

0. ~~**Verification has no way in.**~~ **Done.** The paragraph below is kept
   because it names the edge that made this the first thing worth building.
   `POST /api/v1/quests/` and
   `POST /api/v1/quests/{id}/apply/` both require `verification_status = verified`,
   and no HTTP path sets it — so every account registered through the API is
   permanently unable to publish or apply. The workaround is
   `manage.py seed_verified_users`, which seeds five verified accounts; the
   Bruno collection depends on it. This is the sharpest edge in the product: a
   freshly registered user can browse the Guild and nothing else, and only an
   Admin verification decision could change that. It is the first thing admin
   work should unblock.

1. ~~**Who is an admin?**~~ Settled: **(a) a `role` field on `User`** — one table,
   one login, no second principal to get authorization wrong in. The role is
   read from the row per request, not from the token, so a demotion cannot
   outlive its token.

2. ~~**How does an admin authenticate?**~~ Settled by the implementation: the same
   `POST /api/v1/auth/login/`, with `role` read from the `User` row on every
   request rather than carried in the token. A demotion therefore takes effect
   immediately.

3. ~~**What is in scope for the first cut?**~~ Done: list accounts, suspend/ban
   and lift, review a verification submission, and delete a quest with refund.

4. **Should `GET /api/v1/users/` become admin-only?** The PII leak is fixed — the
   list returns only the public shape — and the admin principal exists. What
   remains is that the `verification_status` and `account_status` filters let any
   authenticated caller infer moderation state from which accounts appear. That
   is now a one-line permission change plus a client update, not a missing
   capability.

5. ~~**Django admin or a separate SPA?**~~ A separate SPA: `admin/` is a React +
   Vite console (the design contract's choice) and is scaffolded but not built
   out. Django admin stays enabled but is disconnected from this project's
   `User` while `AUTH_USER_MODEL` is unset.

### Not decided, recorded so they are not forgotten

- Whether a suspended account may still read its own profile and wallet (the
  contract says yes, read-only; this build currently refuses authentication).
- Whether admin actions need an audit trail from day one, or can be added later.
- Whether `verification_status` should be derived from a submission row instead
  of being written directly, which is what makes approve/reject auditable.

## Gamification — the gate is open

`level`, `experience` and `trust_score` were written by nothing: every account
sat at level 1, 0 XP and a 0.00 score, while `POST /api/v1/quests/` accepted
`minimum_level` up to 50. A quest published with `minimum_level >= 2` therefore
held escrow and could never be applied to by anyone — verified, not inferred.

Now derived from stored events:

| Value | Source |
|---|---|
| `xp` | sum of `XP_TRANSACTION` amounts, awarded 10 per paid quest |
| `level` | highest `LEVEL_XP_THRESHOLDS` entry the total reaches |
| `trust_score` | `round_half_up(rating_percentage * 0.6 + completion_rate * 0.4, 2)` |

Done: E-52 (`GET /api/v1/gamification/me/`), E-53 (`/leaderboard/`), E-37
(`POST /api/v1/quests/{id}/rating/`), E-38 (`GET /api/v1/quests/{id}/ratings/`), and
`E-36` now returns the payout split and the Adventurer's XP.

Still missing:

- **Badges.** `badges` is an empty array; there is no `BADGE` catalogue, and an
  invented award would be worse than none.
- **XP history cursor.** The response returns the 20 most recent awards with
  `has_more`; `xp_cursor`/`xp_limit` are not built.
- **The nightly reconciliation pass.** `recalculate` is the function it would
  call, but nothing schedules it.
- **Backfill is a command, not a migration.** Quests paid before XP existed have
  no award, so an account with seven completed quests sat at level 1 while a new
  one reached level 2 from three — and the level gates applying. `manage.py
  backfill_xp` closes the gap and is idempotent; it is a command because it
  writes rows whose correct set is a data question, not a schema one.
- ~~**Ratings that close the loop.**~~ Done: E-30
  (`POST /api/v1/quests/{id}/application/cancel/`) and the T13 assignment timeout
  (`manage.py expire_assignments`) both write `withdrawn` / `timed_out`, so
  `cancelled_after_approval` is reachable and the completion half of the Trust
  Score moves. Both share `_close_assignment`, and `expire_quests` yields an
  `accepted` quest whose start window has closed to T13 so the two sweeps cannot
  record different application statuses for the same event.

## Money — next, now that the triggers exist

Escrow needed three triggers and all three now exist:

| Trigger | Where |
|---|---|
| Release on confirmation | `POST /api/v1/quests/{id}/confirm/` — `completed` → `paid` |
| Refund on cancellation | `POST /api/v1/quests/{id}/cancel/` — `open`/`applied` → `cancelled` |
| Refund on expiry | `manage.py expire_quests` — overdue → `expired` |

What is missing is everything between the trigger and the money:

- ~~**No ledger.**~~ Done.
- ~~**`paid` moves no money.**~~ Done: confirming releases the escrow account
  into the Adventurer's net and the platform's commission.
- ~~**No balance check at publish.**~~ Done: publishing answers `402` when the
  available balance does not cover the amount.
- ~~**No withdrawals.**~~ Done: funds are reserved into clearing before asking
  the gateway, settled to external on success, and reversed on failure.
  Destination name must match the verified identity.
- ~~**No gateway.**~~ Done: Xendit QRIS payment requests drawn in the app, a
  verified callback, and `manage.py reconcile_top_ups` for a payment whose
  webhook never arrived.
- ~~**No auto-release.**~~ Done: `manage.py auto_release` pays a `completed`
  quest out once its stored `confirmation_deadline_at` (`completed_at` +
  `AUTO_RELEASE_HOURS`, 24 by default) has passed without the Quest Giver
  confirming, through the same `_release_and_pay` the confirm endpoint uses.
  `AUTO_RELEASE_ENABLED=false` makes confirmation strictly manual and is
  reported to clients as `confirmation_deadline.auto_release_enabled: false`.
  It is scheduled: `manage.py sweep` runs it, and `deploy/` carries the timers.

### Decisions to settle before building it

1. ~~**Ledger shape.**~~ Settled: double-entry, balances derived. A `balance`
  column cannot express a hold and hides an imbalance.
2. **Where the commission goes.** A `PLATFORM_COMMISSION` account is specified.
  Whether it is one account or one per period matters for reporting, not for the
  MVP.
3. ~~**Top-up before gateway.**~~ Done: `manage.py credit_wallet` funds a wallet
   with no external dependency, and the webhook will reuse the same posting.
4. ~~**Rounding.**~~ Settled: `split_commission` rounds the commission half-up
   and gives the net the remainder, so the two parts always add back to the
   amount.

### Deliberately not in scope yet

- ~~Gateway integration, webhooks, reconciliation.~~ Done for money in (Xendit QRIS)
  and money out (Xendit Payouts).
- ~~Withdrawal.~~ Done.
- ~~Escrow release on the 24-hour auto-release deadline~~ Done, as a command.
- ~~**Scheduling.**~~ Done: `manage.py sweep` runs the four internal transitions
  in the contract's order (T13 before T14), and `deploy/` carries systemd timers
  plus a cron file for both cadences. The gateway reconciliation is a separate
  unit, so an Xendit outage cannot delay a quest from expiring. The intervals are
  settings and a test fails if the deployed timers disagree with them.

## Known defects, not yet fixed

Found during review of the error-contract change, left out of it deliberately so
that a cross-cutting API change does not also carry a UI fix.

- **`mobile/src/hooks/use-color-scheme.web.ts:11` fails the repo's ESLint.** The
  web branch calls `setState` synchronously inside an effect
  (`react-hooks/set-state-in-effect`), which cascades renders on first paint.
  Pre-existing since the monorepo restructure (`5b53f48`), not caused by the
  error-contract work; `eslint src/lib src/app` is clean, `eslint .` is not. The
  fix is to read the media query through `useSyncExternalStore` instead of
  mirroring it into state.

## Tracked separately

- **Request correlation.** The design contract's error envelope carries a
  `request_id`; this build's does not, because nothing correlates a log line to a
  request yet. `questly-api/README.md` records the gap in the deviations table.
  Adding it means a middleware that mints an id, a log format that carries it,
  and the field on every error — a change to the logging layer, not the envelope.
