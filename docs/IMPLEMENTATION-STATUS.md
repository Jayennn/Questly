# Questly — Implementation Status

**File:** `docs/IMPLEMENTATION-STATUS.md`
**Version:** 1.21
**Date:** 25 December 2026
**Status:** Authoritative. The codebase is the source of truth; this document is its map.

---

## 0. What this document is

The design documents ([`SPECIFICATION.md`](SPECIFICATION.md) v2.15,
[`API-CONTRACT.md`](API-CONTRACT.md) v1.22, [`IMPLEMENTATION.md`](IMPLEMENTATION.md),
[`ERD.md`](ERD.md)) describe the **intended** system. This document describes the
**built** one, endpoint by endpoint and feature by feature, and records every
place the two differ on purpose.

**Precedence.** When this document and a design document disagree, the code wins
and this document is correct. When this document and the code disagree, the code
still wins — and this document is a bug to be fixed.

**Verification basis.** Every route below was read from
`backend/apps/*/urls.py` and confirmed by walking Django's URL resolver
(`django.urls.get_resolver()`), which reports **79 API routes** under
`api/v1/`. Every limit, status code and field name was read from
`backend/config/settings.py`, the service layer, and the serializers. Test counts
come from `manage.py test apps` (1278 tests, 0 failures).

**Maintenance rule.** Any change to an endpoint, model, status transition or
retention rule must update this file in the same task — see `AGENTS.md`
§"Canonical Documentation".

---

## 1. Endpoint Matrix

Base path: **`/api/v1/`**. Every route ends with a trailing slash.

The contract's §2.3 said no version prefix would be introduced; the build uses
one. See §1.3 for that decision.

### 1.1 Contract endpoints E-01 … E-72

| ID | Contract title | Implemented route | Methods | Status |
|---|---|---|---|---|
| E-01 | Register an account | `/api/v1/auth/register/` | `POST` | ✅ Implemented (creates `is_email_verified=false`, emails a 6-digit OTP, returns `{email, verification_required: true}`; every field rule is a `400 VALIDATION_ERROR` naming its field; unverified duplicates revive/clear the stale signup, verified collisions still refused) |
| E-02 | Log in | `/api/v1/auth/login/` | `POST` | ✅ Implemented (refuses unverified accounts with `403 EMAIL_NOT_VERIFIED`, sending a fresh code when the cooldown allows) |
| E-03 | Refresh tokens | `/api/v1/auth/refresh/` | `POST` | ✅ Implemented (access only, not rotated) |
| E-04 | Log out | `/api/v1/auth/logout/` | `POST` | ✅ Implemented (`200` + body, not `204`) |
| E-05 | Submit a verification document | `/api/v1/users/me/verification/` | `POST` (multipart) | ✅ Implemented |
| E-06 | Read my verification status | `/api/v1/users/me/verification/` | `GET` | ✅ Implemented |
| E-07 | Admin: verification review queue | `/api/v1/admin/verifications/` | `GET` | ✅ Implemented |
| E-08 | Admin: read one verification submission | `/api/v1/admin/verifications/{id}/` | `GET` | ✅ Implemented (requires claim) |
| E-09 | Admin: approve a submission | `/api/v1/admin/verifications/{id}/approve/` | `POST` | ✅ Implemented |
| E-10 | Admin: reject a submission | `/api/v1/admin/verifications/{id}/reject/` | `POST` | ✅ Implemented |
| E-11 | Read my profile | `/api/v1/users/me/` | `GET` | ✅ Implemented |
| E-12 | Update my profile | `/api/v1/users/me/` | `PATCH`, `PUT` | ✅ Implemented (no photo) |
| E-13 | Read another user's public profile | `/api/v1/users/{id}/` | `GET` | ✅ Implemented |
| E-14 | Read my wallet | `/api/v1/wallet/` | `GET` | ✅ Implemented |
| E-15 | Read my wallet ledger | `/api/v1/wallet/transactions/` | `GET` | ✅ Implemented |
| E-16 | Request a top-up | `/api/v1/wallet/top-ups/` | `POST` | ✅ Implemented |
| E-17 | Read one top-up payment | `/api/v1/wallet/top-ups/{id}/` | `GET` | ✅ Implemented |
| E-18 | Request a withdrawal | `/api/v1/wallet/withdrawals/` | `POST` | ✅ Implemented (saved `bank_account_id`, not inline destination) |
| E-19 | Read my withdrawals | `/api/v1/wallet/withdrawals/` | `GET` | ✅ Implemented (+ `{id}/` detail) |
| E-20 | Receive a top-up callback | `/api/v1/wallet/top-ups/webhook/` | `POST` | ✅ Implemented |
| E-62 | Receive a payout callback | `/api/v1/wallet/withdrawals/webhook/` | `POST` | ✅ Implemented |
| **E-21** | **Read the escrow of a quest** | — | — | ⛔ **Post-MVP / Not Implemented** |
| E-22 | Create and publish a quest | `/api/v1/quests/` | `POST` | ✅ Implemented |
| E-23 | Browse the Guild | `/api/v1/quests/` | `GET` | ✅ Implemented |
| E-24 | Read one quest | `/api/v1/quests/{id}/` | `GET` | ✅ Implemented |
| E-25 | Cancel a quest | `/api/v1/quests/{id}/cancel/` | `POST` | ✅ Implemented |
| E-26 | Apply for a quest | `/api/v1/quests/{id}/apply/` | `POST` | ✅ Implemented |
| E-27 | List the applicants of my quest | `/api/v1/quests/{id}/applicants/` | `GET` | ✅ Implemented |
| E-28 | Approve an applicant | `/api/v1/quests/{id}/approve/` | `POST` | ✅ Implemented |
| E-29 | Reject an applicant | `/api/v1/quests/{id}/reject/` | `POST` | ✅ Implemented |
| E-30 | Cancel after approval (Adventurer) | `/api/v1/quests/{id}/application/cancel/` | `POST` | ✅ Implemented |
| E-31 | Start work | `/api/v1/quests/{id}/start/` | `POST` | ✅ Implemented |
| **E-32** | **Send a location update** | — | — | ⛔ **Post-MVP / Not Implemented** |
| **E-33** | **Read the latest location** | — | — | ⛔ **Post-MVP / Not Implemented** |
| E-34 | Upload completion evidence | `/api/v1/quests/{id}/evidence/` | `POST` (multipart) | ✅ Implemented — **evolved**, see §1.4 |
| E-35 | Read the evidence of a quest | `/api/v1/quests/{id}/evidence/` | `GET` | ✅ Implemented |
| E-36 | Confirm completion | `/api/v1/quests/{id}/confirm/` | `POST` | ✅ Implemented |
| E-37 | Submit a rating | `/api/v1/quests/{id}/rating/` | `POST` | ✅ Implemented |
| E-38 | Read the ratings of a quest | `/api/v1/quests/{id}/ratings/` | `GET` | ✅ Implemented |
| E-39 | Read and mark messages | `/api/v1/quests/{id}/chat/` | `GET` | ✅ Implemented with signed cursors and `after_seq` |
| E-40 | Send text or an image | `/api/v1/quests/{id}/chat/` | `POST` | ✅ Implemented for current participants |
| E-41 | Create a report | `/api/v1/reports/` | `POST` | ✅ Implemented |
| E-42 | Admin: list reports | `/api/v1/admin/reports/` | `GET` | ✅ Implemented |
| E-43 | Admin: read one report | `/api/v1/admin/reports/{id}/` | `GET` | ✅ Implemented |
| E-44 | Admin: forward a report | `/api/v1/admin/reports/{id}/forward/` | `POST` | ✅ Implemented |
| E-45 | Admin: reject a report | `/api/v1/admin/reports/{id}/reject/` | `POST` | ✅ Implemented |
| E-46 | Admin message removal | `/api/v1/admin/chat/{messageId}/` | `DELETE` | ✅ Implemented with an optional report |
| E-47 | List my notifications | `/api/v1/notifications/` | `GET` | ✅ Implemented (cursor listing + `after_seq`) |
| E-48 | Mark one notification as read | `/api/v1/notifications/{id}/read/` | `POST` | ✅ Implemented (idempotent) |
| E-49 | Mark all notifications as read | `/api/v1/notifications/read-all/` | `POST` | ✅ Implemented |
| E-50 | Register a push device | `/api/v1/devices/` | `POST` | ✅ Implemented (token reassigned when the device changed hands) |
| E-51 | Remove a push device | `/api/v1/devices/{expo_push_token}/` | `DELETE` | ✅ Implemented (`204`) |
| E-52 | Read my gamification profile | `/api/v1/gamification/me/` | `GET` | ✅ Implemented |
| E-53 | Read the leaderboard | `/api/v1/gamification/leaderboard/` | `GET` | ✅ Implemented (weekly + monthly) |
| E-54 | Admin: list reported quests | `/api/v1/admin/quests/reported/` | `GET` | ✅ Implemented |
| E-55 | Admin: read one quest for moderation | `/api/v1/admin/quests/{id}/` | `GET` | ✅ Implemented |
| E-56 | Admin: delete a violating quest | `/api/v1/admin/quests/{id}/` | `DELETE` | ✅ Implemented |
| E-57 | Admin: list reported users | `/api/v1/admin/users/reported/` | `GET` | ✅ Implemented |
| E-58 | Admin: read one user for moderation | `/api/v1/admin/users/{id}/moderation/` | `GET` | ✅ Implemented |
| E-59 | Admin: suspend a user | `/api/v1/admin/users/{id}/suspend/` | `POST` | ✅ Implemented |
| E-60 | Admin: ban a user | `/api/v1/admin/users/{id}/ban/` | `POST` | ✅ Implemented |
| E-61 | Admin: read the audit log | `/api/v1/admin/audit-logs/` | `GET` | ✅ Implemented |
| E-63 | Admin: claim a verification submission | `/api/v1/admin/verifications/{id}/claim/` | `POST` | ✅ Implemented |
| E-64 | Admin: lift a suspension or a ban | `/api/v1/admin/users/{id}/sanction/lift/` | `POST` | ✅ Implemented |
| E-65 | Admin: list withdrawals awaiting reconciliation | `/api/v1/admin/withdrawals/` | `GET` | ✅ Implemented |
| E-66 | Admin: reconcile one withdrawal | `/api/v1/admin/withdrawals/{id}/reconcile/` | `POST` | ✅ Implemented |
| E-67 | List closed conversations | `/api/v1/quests/{id}/chat/history/` | `GET` | ✅ Implemented for the giver |
| E-68 | Upload or remove my avatar | `/api/v1/users/me/avatar/` | `POST`, `DELETE` | ✅ Implemented (own private bucket, EXIF stripped) |
| E-69 | Deactivate my account | `/api/v1/users/me/` | `DELETE` | ✅ Implemented (soft; guarded by running quests and in-flight payouts) |
| E-70 | Verify email OTP | `/api/v1/auth/verify-otp/` | `POST` | ✅ Implemented (6-digit hashed code, 10-minute TTL, 5 attempts, issues JWT pair on success) |
| E-71 | Resend email OTP | `/api/v1/auth/resend-otp/` | `POST` | ✅ Implemented (60-second per-email cooldown, generic 200 for unknown/verified addresses) |
| E-72 | Tip the accepted Adventurer | `/api/v1/quests/{id}/tip/` | `POST` | ✅ Implemented with required `Idempotency-Key` |

**69 of 72 endpoints are implemented.** Three endpoints remain deferred.

| Group | Endpoints | Blocked on |
|---|---|---|
| Location tracking | `E-32`, `E-33` | No `LOCATION_UPDATE` table; location is static per quest |
| Escrow read | `E-21` | No escrow read endpoint; escrow state is reachable only through the quest and the admin queue |

### 1.2 Implemented routes beyond the original 67

These are real, tested routes that the contract does not define. They are grouped
by why they exist.

| Route | Methods | Why it exists |
|---|---|---|
| `/api/v1/health/` | `GET` | Liveness probe. Process alive, no dependency touched. |
| `/api/v1/health/ready/` | `GET` | Readiness probe. `SELECT 1` on the database plus a write-then-read on the shared cache; `503` naming the failing dependency, never the exception. |
| `/api/v1/quests/{id}/complete/` | `POST` | **Split from E-34.** The Adventurer asserts the work is done; refuses with `409 EVIDENCE_REQUIRED` when the quest carries no active evidence. |
| `/api/v1/quests/{id}/evidence/{evidence_id}/remove/` | `POST` | Admin removal of one photo. Required `reason` (10–300 chars), object deleted from the bucket, audited as `quest_evidence_removed`. |
| `/api/v1/wallet/bank-accounts/` | `GET`, `POST` | Saved payout destinations, checked against the verified legal name at save time. The first saved account is the default automatically. `account_number` is masked; owner-scoped `account_number_full` feeds the withdrawal screen. |
| `/api/v1/wallet/bank-accounts/{id}/` | `DELETE` | Soft-removal of a saved destination. Withdrawals keep a copy, so deleting never rewrites history. |
| `/api/v1/wallet/bank-accounts/{id}/default/` | `PATCH` | Moves or clears the default pre-selection; one per user, enforced by a partial unique index. |
| `/api/v1/wallet/banks/` | `GET` | The conventional-bank catalogue `POST` validates against; no e-wallets or virtual accounts. |
| `/api/v1/wallet/withdrawals/{id}/` | `GET` | One payout, owner-scoped. |
| `/api/v1/wallet/top-ups/{id}/simulate/` | `POST` | **Dev/staging only.** Settles a top-up without the gateway. |
| `/api/v1/wallet/withdrawals/{id}/simulate/` | `POST` | **Dev/staging only.** Settles a payout without the gateway. |
| `/api/v1/users/` | `GET` | Paginated account list, public shape only (no email, no phone). |
| `/api/v1/admin/users/` | `GET` | Admin account directory, filterable by account and verification status. |

**The `simulate` routes are not production endpoints.** They exist so the Bruno
collection and local development can settle money without a live gateway, and
they are gated by `SIMULATION_ENABLED` (off by default outside development). They
must not be exposed by a deployment.

### 1.3 Base path — an intentional contract evolution

| | |
|---|---|
| Contract v1.11 §2.3 | "An explicit version prefix (`/api/v1`) is deliberately not introduced." |
| Implementation | Every route is under `/api/v1/` and ends with a trailing slash. |

**Why the build diverged.** The contract's argument was that a version segment is
a compatibility surface nobody needs yet. That holds for a single unreleased
client; it stops holding the moment three clients exist (mobile, admin console,
Bruno collection) and a fourth consumer is a CI job asserting route shape. A
version segment costs one `include()` and buys a place to put v2 without editing
eight files — and `apps/audit/tests/test_api_version.py` enforces that *no* route
escapes the prefix, including the health probe.

The trailing slash is the same kind of decision: `APPEND_SLASH` can only redirect
a `GET`, so a `POST` to the unslashed path would fail rather than redirect. The
slash is required, and `POST /api/v1/auth/login` (no slash) answers **500**, not
a redirect — recorded as a deliberate sharp edge rather than papered over.

### 1.4 Evidence (E-34 / E-35) — the largest intentional evolution

The contract describes one call that uploads a photo *and* completes the quest,
with an asynchronous moderation state machine. The build separates the two and
moderates synchronously.

| Concern | Contract v1.11 | Implementation |
|---|---|---|
| Upload path | `POST /api/quests/{id}/proof` | `POST /api/v1/quests/{id}/evidence/` |
| Quest effect of upload | `in_progress → completed` on approval | **None.** Upload only attaches evidence. |
| Completion | Implicit in the upload | Separate `POST …/complete/`, refused `409 EVIDENCE_REQUIRED` without ≥1 active item |
| Files per quest | 1 | 5 (`EVIDENCE_MAX_ITEMS`) |
| Max size | 5 MB | 8 MB (`EVIDENCE_MAX_BYTES`) |
| Min dimensions | 320 × 240 | 320 × 240 (`EVIDENCE_MIN_WIDTH`/`_HEIGHT`) |
| Formats | JPEG/PNG/WebP | JPEG/PNG/WebP, decided from the **decoded bytes**, not the declared type |
| Metadata | `note` up to 300 chars | No `note` field |
| Moderation states | `approved`, `pending`, `rejected` | `approved`, `flagged`, `removed` — **no `pending`, no retry job** |
| Async `202` + retry every 5 min | Yes | No. Moderation is synchronous and deterministic. |
| `moderation_engine` | Reported | Not reported; the moderator is a configured seam (`EVIDENCE_MODERATOR`) |
| Removal | Not defined | `POST …/evidence/{evidence_id}/remove/`, Admin, reason required, object deleted |
| EXIF | Not stated | Stripped by re-encoding on the way in |

**Why.** Three separate reasons, each defensible on its own:

1. **Splitting upload from completion** makes the Quest Giver's decision explicit.
   One call that both stores a photo and declares the work finished leaves no
   request that means "the photo is not the finished work" — and the Quest Giver
   needs one, because they are the judge.
2. **No `pending` state** because there is no asynchronous moderator to be
   pending on. `LocalModerator` is deterministic and offline; it returns a verdict
   in the same request. Inventing a `pending` state for a decision already made
   would be a lie the client could observe.
3. **`flagged` instead of `rejected`** because a flagged photo is still stored and
   still shown to the two participants. A person is the judge, and removing their
   ability to see the photo would remove the thing they are judging.

**Known limit, stated rather than hidden:** there is no automated content
classification. `EvidenceModerator` is a one-method interface;
`LocalModerator` flags an image too coarse to show work and approves the rest. A
real provider is one class and one setting.

### 1.5 Withdrawal (E-18 / E-19 / E-65 / E-66) — shape evolution

| Concern | Contract v1.11 | Implementation |
|---|---|---|
| Request body | `amount` + inline `destination` | `amount` + `bank_account_id` of a saved account |
| Saved destinations | Not defined | `GET`/`POST /wallet/bank-accounts/`, `DELETE …/{id}/` |
| Status vocabulary | `requested`/`reserved`/`submitted`/`settled`/`failed`/`unknown` | `processing`/`succeeded`/`failed`/`reversed` |
| Read fields | `provider_reference`, `failure_reason`, `requested_at`, `state_history`, `reconciliation` | `provider_ref`, `failure_code`, `created_at`, `refundable`, `reconciliation {reconciled_by, reconciled_at, provider_reference, note}` |
| Admin detail | `GET /admin/withdrawals/{id}` implied | Not implemented — the contract defines no such route, so none was invented |
| Reconciliation | `POST …/reconcile` | Implemented. `outcome` + `provider_reference` + `reason` (10–500); reuses the callback's ledger idempotency keys |
| Fee | Not defined | `WITHDRAWAL_FEE` (2 500), refunded in full when a payout fails |

**Why a saved destination.** A payout that names its destination inline lets a
caller move money to an account nobody checked. Saving the account once, checking
its holder name against the verified legal name at save time, and then naming it
by id is the difference between "verified once" and "verified per request, if at
all". The withdrawal row still copies the destination, so deleting a saved account
never rewrites the history of money already sent.

### 1.6 Notifications (E-47 … E-51) — the inbox is the record

`apps/notifications/` holds `NOTIFICATION` and `PUSH_DEVICE`. Every endpoint the
contract defines is implemented at the contract's path, with the project's
trailing slash.

| Concern | Contract | Implementation |
|---|---|---|
| Listing | `cursor`, `limit`, `after_seq`, `unread_only`, `type`, `latest_seq`, `unread_count` | All implemented. `cursor` is a signed, filter-fingerprinted payload with a 24-hour TTL (`CURSOR_TTL_HOURS`); a tampered one is `400 INVALID_CURSOR`, one from another filter set is `400 CURSOR_FILTER_MISMATCH` |
| Ordering key | `seq`, monotonic per table | A PostgreSQL sequence behind a `bigint` column with `db_default=nextval(...)`, so `seq` is assigned by the database and read back on insert. It is not the primary key — the API identifies a row by UUID |
| Mark read | `200` with the original timestamp on a repeat | Implemented; `read_at` is written once |
| Another user's notification | `404 RESOURCE_NOT_FOUND` | Implemented; every queryset starts from `recipient=request.user` |
| Device registration | token unique across the platform, reassigned when the device changes hands | Implemented; one row per token, `last_seen_at` refreshed |
| Device removal | `204` | Implemented; another account's token is `404` |

**Emitted types (18).** `new_application`, `application_approved`,
`application_rejected`, `quest_cancelled`, `quest_reopened`, `quest_expired`,
`assignment_timed_out`, `evidence_uploaded`, `funds_released`, `new_rating`,
`verification_approved`, `verification_rejected`, `withdrawal_settled`,
`withdrawal_failed`, `sanction_lifted`, `tip_received`, `new_message` and `message_removed`.

**Transaction safety.** A row is written in the caller's transaction, so a
rollback takes it with the transition that produced it. Push dispatch is
scheduled with `transaction.on_commit`, so a phone is never told about something
that did not happen. `notify()` catches every failure: a notification that cannot
be stored never fails the quest, the payout, or the rating that produced it.

**Push delivery is a seam, not a provider.** `PUSH_DISPATCHER` resolves
`apps.notifications.services.push.PushDispatcher`; the shipped
`LocalDispatcher` logs and returns. There is no Expo credential in this build, so
the honest statement is: the in-app inbox is complete and authoritative, and
delivery to a device is wired but not configured. The same shape as
`EVIDENCE_MODERATOR`.

**One deliberate gap.** A ban (E-60) releases the assignments the banned account
held, which reopens those quests — but the contract's production matrix names no
type for "your assignment ended because the other party was banned", and
`quest_reopened` is attributed only to E-30. Rather than invent a type, the
emitter is omitted: the Quest Giver sees the reopened quest on the board, and the
notification gap is recorded here instead of papered over.

### 1.7 Assignment chat (E-39, E-40, E-46, E-67)

Chat was deferred until each assignment could have an isolated history, a reliable
polling cursor and moderation. `apps/chat/` now creates a conversation on approval
and backfills existing accepted applications. Withdrawal, replacement, release or
expiry closes the assignment's conversation. Only the giver can list and read those
archives. A new Adventurer starts with an empty thread.

The current participants can send while `accepted` or `in_progress` and read through
`completed` and `paid`. An optional `assignment_id` pins the recipient. A `client_id`
UUID deduplicates retries by sender and conversation. E-40 accepts up to 1,000
characters and/or a 5 MiB JPEG, PNG or WebP. `DJANGO_THROTTLE_CHAT` defaults to
`30/min` on sends. Approved messages emit `new_message` to the other participant.
E-46 clears the content, records the decision and emits `message_removed` to both.

E-39 returns the newest page in send order. `mark_read=true` acknowledges only
approved peer messages on that page. Poll with `after_seq` for new rows, receipts,
moderation decisions and tombstones. Drain all change pages before advancing to
`latest_seq`. Above `POLL_BACKFILL_MAX_ROWS` (500), reload the newest page.

Setting `CHAT_MODERATION_API_KEY` enables external moderation of chat text and
images. Without a decision, text uses a local keyword check and images remain
private to the sender pending review. `IMAGE_MODERATION_SIMULATION=false` instead
refuses unreviewed images with 503. `manage.py sweep` retries pending images when
a key is configured. `purge_orphan_objects` covers the private `chat/` prefix.

---

## 2. Functional & NFR Delta

### 2.1 Deferred features

| Feature | Contract reference | State | Why deferred |
|---|---|---|---|
| **Push transport** | FR-036–038 (the delivery half) | Built as a seam, not a provider | `E-47`…`E-51` are implemented and every live transition emits a `NOTIFICATION` row, so the in-app inbox is authoritative. Delivery to a phone is a `PushDispatcher` seam whose shipped implementation (`LocalDispatcher`) makes no network call: there is no Expo credential in this build. A deployment sets `PUSH_DISPATCHER` to its own implementation. |
| **Periodic location updates** | E-32, E-33; FR-022/023; US 26/35 | Not built | Needs `LOCATION_UPDATE`. Location is a static per-quest point; fuzzy before acceptance, precise after. |
| **Badges** | FR-033; `BADGE`/`USER_BADGE` | Not built | No catalogue exists. `GET /gamification/me/` returns `badges: []` — the truthful answer rather than a placeholder award. |
| **Terminal coordinate purge** | NFR Privacy ("precise coordinates deleted after terminal status") | Not built | Coordinates are hidden by the serializer at terminal status but still stored. No purge job exists. |
| **Gamification nightly reconciliation** | IMPL "Key Technical Decisions" | Not built | `recalculate()` is the function it would call; nothing schedules it. Reads already recompute, so the cached columns self-heal on access. |
| **`AUTH_USER_MODEL` unification** | IMPL "Django admin remains active" | Not done | `AUTH_USER_MODEL` is unset, so `/admin/` logs in against Django's own `auth.User` and cannot reach the accounts the API creates. The console in `admin/` is the real moderation surface, so this is tidying rather than a gap. |
| **Account-owner inquiry** | `name_checked_by: provider` | Not built | Needs a bank API answering "who owns this number". The field reports `identity`, which is the true claim. |
| **XP history cursor** | `xp_cursor`/`xp_limit` | Not built | Returns the 20 most recent awards plus `has_more`. |

### 2.2 Implemented behaviour that differs from the design

| Area | Design says | Build does | Why |
|---|---|---|---|
| **Password hashing** | bcrypt, 12 rounds (NFR) | Django's default PBKDF2-SHA256 | One fewer dependency; PBKDF2 is an accepted password KDF with a tunable work factor. The NFR's *intent* (a slow, salted KDF) is met; the named algorithm is not. |
| **Distance filtering** | "database spatial capabilities" / PostGIS | Latitude/longitude columns with a computed distance filter | The radius is fixed at 2 km and the dataset is a campus. A spatial index is the right answer at a different scale; `pyproject.toml` carries no GIS dependency and the schema has no geometry column. |
| **Payment gateway** | Midtrans sandbox (plan) | **Xendit** — QRIS in, Payouts out | Both sides of the money move through one provider with one credential pair. `XENDIT_MODE` refuses to start when the key and the mode disagree. |
| **Test runner** | pytest / pytest-django (plan) | Django's `TestCase` via `manage.py test` | No second test framework to configure; the suite is 1278 tests over two seams (HTTP API, escrow service). |
| **Auto-release** | `AUTO_RELEASE_HOURS = 24` | Implemented: 24 h default, `AUTO_RELEASE_ENABLED` default **true**, `confirmation_deadline_at` written at completion | The deadline is stored on the quest, not recomputed at sweep time, so changing the setting cannot move a promise already made. |
| **Assignment grace** | `ASSIGNMENT_START_GRACE_HOURS = 2` | Implemented, 2 h default | Read by both the start endpoint and the timeout sweep, so the two cannot disagree. |
| **Commission** | 10 %, a parameter | `COMMISSION_RATE = 0.10`, `split_commission` rounds half-up and gives the net the remainder | The two parts always add back to the payment. |
| **Tips** | E-72 | One optional transfer on `completed` or `paid`, 0% fee, `tip_sent` audit and `tip_received` inbox event | A giver can thank the runner independently of escrow and ratings |
| **Rating window** | 3 days | `RATING_WINDOW_DAYS = 3`; closed window answers `410`, not a delete | "This participant never rated" is worth keeping. |
| **Chat** | FR-024–026 and FR-038 | Assignment isolation, four-second mobile polling, page receipts and moderation are live | There is no presence signal. Every approved message produces an inbox event even when the recipient has chat open. |
| **Moderation of quest text** | FR-026 (AI moderation for descriptions) | Not built | Quest descriptions are validated for shape, not content. Reports and Admin deletion are the moderation path. |

### 2.3 Non-functional requirements — status

| Category | Requirement | Status |
|---|---|---|
| Security | TLS/HTTPS everywhere | ✅ Env-driven (`DJANGO_SECURE_SSL_REDIRECT`, HSTS, secure cookies); `check --deploy` passes with the production block |
| Security | RBAC and JWT | ✅ JWT with `role` read from the row per request, so a demotion takes effect immediately |
| Security | Passwords hashed | ✅ PBKDF2 (see §2.2) |
| Privacy | Fuzzy before acceptance, precise after | ✅ Serializer-enforced |
| Privacy | Coordinates deleted at terminal status | ⚠️ Hidden, not deleted (see §2.1) |
| Privacy | KTP in private storage, presigned URL to the reviewing Admin | ✅ Separate bucket, claim-gated URL, 600 s TTL, never logged |
| Privacy | KTP retention | ✅ **Changed**: 5 years from the decision, `retention_until` stored, `purge_expired_documents` enforces it — see §2.4 |
| Reliability | ACID escrow, balanced ledger | ✅ Double-entry, derived balances, idempotency key on every transaction |
| Reliability | Withdrawal funds in clearing until settlement | ✅ `withdrawal_reserve` → `withdrawal_settle` / `withdrawal_reversal` |
| Reliability | Auto-release worker every 5 min | ✅ `manage.py sweep` on `questly-sweep.timer` |
| Performance | Guild under 2 s | ✅ Measured well inside it; indexed filters |
| Performance | Location-update latency under 3 s | ⛔ Not applicable — no location updates |
| Availability | 99 % with redundant servers | Deployment concern, documented in `deploy/README.md` |
| Scalability | Horizontal API scaling | ✅ Stateless JWT, shared database cache for throttle counters |

### 2.4 KTP retention — a deliberate policy change

| | |
|---|---|
| Spec v2.11 §5.7 | "Retention is locked … **No purge runs** when a submission is approved or rejected" — `document_state = retained`, forever |
| Implementation | 5 years from the decision. `retention_until` is stored on the row and returned in `retention`; `manage.py purge_expired_documents` deletes the image when it passes, sets `document_state = purged`, clears `object_key`, and writes `ktp_document_purged`. The row survives. |

**Why the build diverged.** "Keep it forever" satisfies neither of the two
Indonesian obligations it would have to satisfy: UU 27/2022 Pasal 21 requires the
retention period to be **stated**, and Pasal 43 requires deletion once the data is
no longer needed. UU 8/2010 Pasal 21(2) and POJK 8/2023 Pasal 63(1)(a) set a
five-year floor for financial service providers. Questly is not enumerated in
UU 8/2010 Pasal 17 today, but would be if it is ever treated as a payment service
provider — so five years is the shortest period that satisfies all three readings.

The contract's `decision_status: locked` and `policy: retain_after_decision`
values are **kept**: a decision does not delete the document. What the build adds
is a deadline the policy states, and a job that keeps it.

**Orphans are still deleted within 24 hours** (`ORPHAN_OBJECT_MAX_AGE_HOURS`),
because an object with no committed row is not a submission — nothing explains why
it exists. `manage.py purge_orphan_objects` sweeps all three buckets in one run:
identity documents, completion evidence and profile photos.

---

## 3. Client Surface Coverage

### 3.1 Mobile (`mobile/`, React Native + Expo)

| Screen | Route | State |
|---|---|---|
| Welcome | `/welcome` | ✅ Built — a cycling four-pillar ticker (Publish / Quest / Earn / Trust) over a white-to-blue gradient, then the wordmark, the Indonesian tagline, and Log In + Create Account. No OAuth affordance: the backend supports email + password only |
| Login | `/login` | ✅ Built — email + password with per-field validation, a show/hide password toggle, a localized submit-error container, a link to `/register`, and a back affordance to `/welcome`. A `403 EMAIL_NOT_VERIFIED` answer routes to `/verify-otp?email=…` |
| **Register** | `/register` | ✅ Built — `E-01`. Username, email, phone number and password, all validated on the device against the server's rules; the phone is normalised from `0812…` to `+62…` before it is sent. A successful registration routes to `/verify-otp?email=…`, because `E-01` issues no session |
| **Verify OTP** | `/verify-otp` | ✅ Built — six-digit OTP boxes (auto-advance, backspace to previous, full-code paste), 60-second resend countdown, localized Indonesian OTP error messages; a valid code stores the JWT pair and `AuthGate` moves to `/(tabs)` |
| Home | `/(tabs)/index` | ✅ Built — wallet card, running mission, quest board teaser |
| **Explore** | `/(tabs)/explore` | ✅ Built — Guild list + **Map** toggle, category chips, on-page search, pin preview card, recenter; notification bell in the header. The nearby query and the map share one location source: it waits for the first fix, then re-reads from the real coordinates, and falls back to campus only after a failed attempt (with the reason shown and a Retry) |
| **Notifications** | `/notifications` | ✅ Built — All/Unread filters, mark-all, unread dot, deep link per type, pull-to-refresh, pagination. Bell with a live unread badge on Home and Explore |
| **Publish** | `/publish` | ✅ Built — quest form with an interactive **map pin picker** (`LocationPickerMap`), plus "use current location". The picker adopts the first real fix as the pin until the user taps or drags; a failed fix shows the location status pill |
| History | `/(tabs)/history` | ✅ Built — both scopes (`mine`, `assigned`) |
| Profile | `/(tabs)/profile` | ✅ Built — trust score, rating average, verification state, navigation, the **My Profile** row, and the uploaded photo when there is one |
| **My Profile** | `/my-profile` | ✅ Built — avatar upload/remove (`expo-image-picker`, camera on native only), editable Username/Bio/Social Media with per-field validation and a saved banner, masked private rows (legal name from the approved identity, phone, email) behind an eye toggle, identity section from `users/me/verification/`, and **Delete Account** as a warning → password → `DELETE /users/me/` flow |
| Quest detail sheet | `/quest/[id]` | ✅ Built — apply, **applicant list with approve / reject (E-27/E-28/E-29)** for the Quest Giver while the quest is `open`/`applied`, **start work (E-31)**, evidence, complete, confirm payout, two-way rating, **Location mini-map**. The footer offers Start work on an `accepted` quest to its assigned Adventurer; before that the only way to reach `in_progress` was the API |
| **Chat** | `/quest/[id]/chat` | ✅ Quest Detail Sheet and inbox links, participant and quest header, text and photos, receipts, older pages, retry and read-only states |
| **Quest map & route** | `/quest/[id]/route` | ✅ Built — full-screen in-app map, exact pin vs fuzzy ring, OSRM route polyline + distance/ETA, external-maps link as a secondary action |
| Top-up | `/top-up` | ✅ Built — QRIS |
| Withdraw | `/withdraw` | ✅ Built — destination account number shown with a `Kelola rekening` button (no bank picker), payout status; creating and deleting destinations live under `/bank-accounts` |
| **Withdrawal Bank Account** | `/bank-accounts` | ✅ Built — saved destinations, add (`+`), delete with confirmation, Verified/Default badges, pull-to-refresh, save confirmation |
| **Add Bank Account (intro)** | `/bank-accounts/intro` | ✅ Built — the holder-name-must-match notice, Continue / Maybe later |
| **Add Bank Account (form)** | `/bank-accounts/new` | ✅ Built — read-only legal name from the approved identity, searchable bank picker from `GET /wallet/banks/`, numeric account number with the server's 6–20-digit rule, CTA gated until both are valid; unverified callers are routed to verification |
| **Bank Account Detail** | `/bank-accounts/[id]` | ✅ Built — full bank name, masked number, holder, Verified status, default switch with an info dialog |
| Leave a Tip | Quest Detail Sheet and History | ✅ Giver-only presets, custom amount, optional note, available balance and persistent `tip_amount` badge |
| Statement | `/statement` | ✅ Built — paginated ledger |
| Verification | `/verification` | ✅ Built — KTP wizard |

**Known un-wired UI elements** (rendered but inert — do not mistake them for
working features):

| Element | Where | What is missing |
|---|---|---|
| **Quest photo on the sheet** | Removed from `components/quest-detail-sheet.tsx` | Quests carry no media field, so the sheet no longer reserves a photo frame. The old `image-outline` placeholder read as a broken image. |
| **Periodic live location** | — | `E-32`/`E-33` live location tracking stays deferred (no `LOCATION_UPDATE` table, no endpoint). The map reads a single foreground fix per attempt (`useCurrentLocation`); it does not stream positions. A failed fix is a visible state — `denied`, `unavailable`, `insecure_context`, `timeout` — with a Retry, never a silent fallback. |
| **Guild search** | `app/(tabs)/explore.tsx` | The listing has no free-text parameter, so the search box filters the page already fetched. It says "Search on this page" rather than implying a server-side search. |
| **Guild radius** | `app/(tabs)/explore.tsx` | Displayed, not adjustable: `radius_km` is fixed at 2 km server-side and any other value is a `400`. |

### 3.2 Admin console (`admin/`, React + Vite + TypeScript)

| Screen | Route | API it uses |
|---|---|---|
| Login | `/login` | `POST /auth/login/`, refuses a non-admin |
| Dashboard | `/` | `GET /health/` |
| Verifications | `/verifications` | `GET /admin/verifications/`, `POST …/claim/`, `GET …/{id}/`, `POST …/approve/` and `…/reject/` |
| Moderation | `/moderation` | Reports (`GET /admin/reports/`, `…/{id}/`, `POST …/forward/` and `…/reject/`), reported quests (`GET /admin/quests/reported/`, `GET` and `DELETE /admin/quests/{id}/`, plus the evidence listing and removal), reported accounts (`GET /admin/users/reported/`, `GET /admin/users/{id}/moderation/`, `POST …/suspend/` and `…/ban/`, `…/sanction/lift/`) |
| Accounts | `/users` | `GET /admin/users/`, `GET /admin/users/{id}/moderation/`, sanctions |
| Withdrawals | `/withdrawals` | `GET /admin/withdrawals/`, `POST …/{id}/reconcile/` |
| Audit log | `/audit-logs` | `GET /admin/audit-logs/` |

Every route above is exercised by the console; there is no screen without an
endpoint behind it and no endpoint without a screen, except the ones listed in
§1.2 that exist for probes or for the dev-only `simulate` path.

---

## 4. Data Model — live vs unbuilt

See [`ERD.md`](ERD.md) §"Implementation alignment" for the table-level markers. Summary:

**Live (Django tables exist):** `users_user`, `users_verification_submission`,
`users_revoked_token`, `quests_quest`, `quests_quest_application`,
`quests_quest_evidence`, `quests_tip`, `wallet_ledger_account`, `wallet_ledger_transaction`,
`wallet_ledger_entry`, `wallet_escrow_hold`, `wallet_top_up`, `wallet_withdrawal`,
`wallet_bank_account`, `ratings_rating`, `gamification_xp_transaction`,
`moderation_report`, `moderation_action`, `audit_audit_log`, `questly_cache`,
`notifications_notification`, `notifications_push_device`, `chat_conversation`, `chat_message`.

**Declared in the ERD but not built:** `LOCATION_UPDATE`, `BADGE`, `USER_BADGE`, `USER_GAMIFICATION`.

**Schema deviations from the ERD:**

| ERD | Implementation |
|---|---|
| `WITHDRAWAL.destination_account` (inline) | `WITHDRAWAL.bank_account_id` → `BANK_ACCOUNT`, with the destination **copied** onto the row |
| `WITHDRAWAL.status` (`unsettled`/`settled`/`late_settled`/`reconciling`) | `processing`/`succeeded`/`failed`/`reversed` |
| `WITHDRAWAL.reconciliation_state` | `reconciled_at` + `reconciled_by` + `reconciliation_reference` + `reconciliation_note` |
| `QUEST_LOCATION` as a separate table | `QUEST.latitude`/`longitude` + serializer-side fuzziness |
| `USER_GAMIFICATION` aggregate row | Level, `experience` and `trust_score` are columns on `USER`; XP history is `gamification_xp_transaction` |
| PostGIS geometry | Plain `Decimal` columns with a computed distance filter |

---

## 5. Verification snapshot

| Gate | Command | Result |
|---|---|---|
| Backend tests | `uv run python manage.py test apps` | 1278 tests, 0 failures, 0 errors |
| Backend lint | `uv run ruff check apps config` | clean |
| Backend format | `uv run ruff format --check apps config` | clean, 300 files |
| Type check | `uvx pyright apps config` | 0 errors |
| Django checks | `uv run python manage.py check` | no issues |
| Deploy checks | `uv run python manage.py check --deploy` (production env) | 0 warnings, 0 errors |
| Migrations | `uv run python manage.py makemigrations --check --dry-run` | no changes |
| Bruno chat and withdrawal flow | Bruno CLI against the local Django server, `quests/` sequences 23–32 | 10 requests passed, 17 tests passed |
| Mobile | `bun run test` / `bunx tsc --noEmit` / `bunx expo lint` | 276 tests pass, clean, clean |
| Admin | `bun run lint` / `bun run build` | Builds with an existing lint warning in `use-mobile.ts` |

---

## 6. Changelog

| Version | Date | Change |
|---|---|---|
| 1.21 | 25 Dec 2026 | E-39, E-40, E-46 and E-67 are live. Assignment chat adds read receipts, moderation, two inbox events and a mobile screen. |
| 1.20 | 24 Dec 2026 | E-72 adds one fee-free tip per quest, the runner inbox event and giver receipts on E-23/E-24. |
| 1.19 | 15 Dec 2026 | **One-way performance ratings (Quest Giver → Adventurer) & mobile quest reporting.** E-37 (`POST /api/v1/quests/{id}/rating/`) now accepts submissions only from the Quest Giver to rate the accepted Adventurer's work (refusing the Adventurer with `403 QUEST_NOT_RATEABLE`); both participants still read the rating via E-38 (`max_items: 1`). Mobile: `QuestRatingSection` shows the form only to the Quest Giver and read-only received rating to the Adventurer; added `QuestReportSection` (`E-41: POST /api/v1/reports/`) on `QuestDetailSheet` for non-owners; added full-screen proof-of-work image viewer route (`/quest/[id]/evidence`) and profile photo preview modal on `/my-profile`. |
| 1.18 | 15 Dec 2026 | **Quest description is optional; mobile Android OSM map + full-screen location picker.** E-23 (`POST /api/v1/quests/`) now accepts blank or omitted `description` (optional, max 2000 characters, defaults to `""`). Mobile: added `quest-map.android.tsx` (Leaflet + OpenStreetMap via `react-native-webview` so Android needs no Google Maps API key), full-screen location picker modal with Nominatim address autocomplete (`src/lib/geocoding.ts`), optional description field on `/publish`, and hides empty descriptions on the quest detail sheet. |
| 1.17 | 15 Dec 2026 | **Transactional email switched to Resend HTTPS API.** Added `config.mail.ResendEmailBackend` posting JSON to `https://api.resend.com/emails` so OTP delivery works on Railway tiers that block outbound SMTP ports (`25`/`465`/`587`). `MAILERS["default"]` now reads `RESEND_API_KEY`, `RESEND_API_URL` (default `https://api.resend.com/emails`) and `EMAIL_TIMEOUT` (default `10`), with `DEFAULT_FROM_EMAIL` defaulting to `Questly <onboarding@resend.dev>` when `RESEND_API_KEY` is set and falling back to the console backend when unset. CI, `.railway/railway.ts` and `deploy/README.md` updated to the Resend variables. No endpoint, model or status transition changed. |
| 1.16 | 15 Dec 2026 | **Quest Giver applicant decisions on mobile.** The quest detail sheet now renders `QuestApplicantsSection` for the owner while the quest is `open` or `applied`: it reads E-27 (`GET /quests/{id}/applicants/`) and offers Approve (E-28) and Reject (E-29) per undecided applicant, with ineligible applicants (suspended / unverified) listed but not approvable. New hooks `useQuestApplicants`, `useApproveApplicant`, `useRejectApplicant` and `queryKeys.questApplicants`; localized messages for the decision error codes. No endpoint, model or status transition changed. |
| 1.15 | 15 Dec 2026 | **Unverified duplicate registration recovery.** E-01 now refuses only collisions with *verified* accounts (`email`, `username`, `phone_number`). Re-registering on an unverified email revives that row with the submitted username/phone/password and a fresh OTP (respecting the 60-second cooldown); a username or phone held by a stale unverified row is deleted so a corrected registration succeeds. New `purge_unverified_users` management command, wired into the maintenance cron/systemd job, deletes unverified accounts older than 24 hours. Mobile `/verify-otp` gains a "Wrong email? Change email" link back to `/register`. |
| 1.14 | 15 Dec 2026 | **Transactional email switched to Gmail SMTP.** `MAILERS["default"]` now reads `EMAIL_HOST` (default `smtp.gmail.com`), `EMAIL_PORT` (default `587`), `EMAIL_USE_TLS` (default `true`), `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` and `DEFAULT_FROM_EMAIL`; `EMAIL_HOST_USER` selects SMTP and its absence falls back to the console backend. OTP delivery failures log the recipient, mailer backend/host and traceback at ERROR. CI and the Railway `api` declaration updated to the Gmail variables. No endpoint, model or status transition changed. |
| 1.13 | 15 Dec 2026 | **Email OTP verification.** `USER.is_email_verified` (default `false`, existing rows marked verified by migration `0010`). E-01 creates an unverified account, emails a hashed six-digit code (10-minute TTL, 5 attempts, 60-second resend cooldown) and returns `{email, verification_required: true}`. New E-70 `/api/v1/auth/verify-otp/` confirms the code, marks the address verified and issues JWTs; new E-71 `/api/v1/auth/resend-otp/` resends with a generic response. E-02 answers `403 EMAIL_NOT_VERIFIED` for unverified credentials and sends a fresh code when allowed. New codes: `EMAIL_NOT_VERIFIED`, `OTP_INVALID`, `OTP_EXPIRED`, `OTP_COOLDOWN`. Mobile: `/verify-otp` screen, `SessionProvider.verifyOtp/resendOtp`, register/login routing, Indonesian error messages. |
| 1.12 | 15 Dec 2026 | **Email transport configured.** Django's `MAILERS["default"]` now reads SMTP options from the environment and is wired to Resend (`smtp.resend.com:587`, STARTTLS, username `resend`, password from `RESEND_API_KEY` or `DJANGO_EMAIL_HOST_PASSWORD`), with `DEFAULT_FROM_EMAIL` defaulting to `Questly <onboarding@resend.dev>` until a custom domain is verified. The test settings pin the locmem backend so the suite never sends mail. The Railway `api` service declares the Resend variables (key `preserve()`d). No endpoint, model or status transition changed; no email-sending feature exists yet. |
| 1.11 | 15 Dec 2026 | Mobile layout standardization: `global.css` and `constants/theme.ts` now expose layout spacing/radius tokens and `LAYOUT` presets; new `components/layout/` primitives (`Screen`, `AppHeader`, `TabHeader`, `SectionHeader`, `SurfaceCard`, `StatusBlock`) replace per-screen gutters, headers and status blocks, and the old `ScreenHeader` / `feedback` state components were retired. No API, model or behavior changed. |
| 1.10 | 15 Dec 2026 | Bank-account creation and deletion are both owned by `/bank-accounts`. The withdrawal screen shows only the destination number and a manage button; the `/bank-accounts` list adds a delete action with a confirmation dialog. `GET`/`POST /wallet/bank-accounts/` and `PATCH …/{id}/default/` add owner-scoped `account_number_full` for the withdrawal confirmation while `account_number` stays masked; withdrawal history remains masked. No route, model or status transition changed. |
| 1.9 | 14 Dec 2026 | **The signed-out screens are redesigned.** `/welcome` is now a single gradient surface: a cycling four-pillar ticker (Publish / Quest / Earn / Trust) sits on its white half, the wordmark and the Indonesian tagline on its blue half, above Log In and Create Account pills. `/login` gains a blue header band with a back affordance, a bordered form card, mail/lock field icons, a show/hide password toggle, and the app's standard `rounded-2xl bg-destructive/10` error container in place of a bare red line. **The disabled "Continue with Google" button and its "coming soon" note are removed** — there is no OAuth flow on `E-01`/`E-02`, and the row is gone from the un-wired list below. Both screens cap their content at `MaxContentWidth` so a tablet does not stretch a text field across 1000 dp. No endpoint, model or status transition changed; `AuthGate` still owns the post-login redirect. |
| 1.8 | 14 Dec 2026 | **The orphan sweep covers profile photos.** `manage.py purge_orphan_objects` swept the identity and evidence buckets and not `AVATAR_BUCKET_NAME`, so an avatar object whose row never committed was deleted by nothing. `avatars.orphan_objects` / `purge_orphans` now apply the same rule as the other two classes — keys under `avatar/` that no `USER.avatar_key` references, older than `ORPHAN_OBJECT_MAX_AGE_HOURS` — and the command asks all three services in one run. No endpoint, model or status transition changed. |
| 1.7 | 14 Dec 2026 | **E-01's stated rules are enforced.** The serializer previously took whatever the model column accepted, so a local `0812…` phone number was stored as typed, `Case@x.com` and `case@x.com` were two accounts, and `12345678` was an acceptable password. Now: `email` is lowercased and unique ignoring case, `phone_number` must already be `+62…`, `password` needs 8+ characters with a letter and a digit and at most 72 **bytes**, and `password` is no longer whitespace-trimmed on `E-01` or `E-02` (DRF's default trimmed it, storing a credential nobody typed). The mobile `/register` screen mirrors every rule, reports the server's per-field refusals, refuses a double submit, and distinguishes "account created but sign-in failed" from a registration failure. |
| 1.6 | 14 Dec 2026 | **Sign-up in the app.** `mobile/` gains `/register` (`E-01`): username, email, phone number and password, validated on the device against the server's rules, with the phone normalised from `0812…` to `+62…` before it is sent. A successful registration signs in through `E-02`, because `E-01` issues no tokens. `app/login.tsx` no longer claims accounts are created by an administrator. Backend: a registration reusing a display name, in any case, answered `500 IntegrityError` — `username` is not a unique column, and `user_username_ci_unique` is invisible to DRF's field validators — so `RegisterSerializer` now checks it and answers `400 VALIDATION_ERROR` with `details.username`, and `register_user` maps a racing duplicate to the same refusal instead of a 500. |
| 1.5 | 14 Dec 2026 | **My Profile.** `USER` gains `avatar_key`, `bio` (160) and `social_media` (100), and `username` becomes unique case-insensitively (partial-free `Lower("username")` constraint; all existing rows were already unique). `E-11` now returns `full_name` (derived from the approved submission) and a signed `photo_url`; `E-12` accepts only `username`/`bio`/`social_media` and refuses phone/email/legal name/photo as read-only; `E-13` carries avatar, bio and social. New `E-68` (avatar, `questly-avatar` bucket, EXIF stripped, 5 MB / 96×96) and `E-69` (`DELETE /users/me/` → `deactivated`, password-confirmed, refused while quests run or a payout is in flight). Mobile: the `/my-profile` screen, the Profile row that opens it, `lib/mask.ts` for the private rows. `SID`, investor profile and FTIN were evaluated and rejected: they are securities-account fields. |
| 1.4 | 14 Dec 2026 | Three client-surface fixes, no endpoint or status transition changed. (1) The quest sheet offers **Start work** (`E-31`) to the assigned Adventurer on an `accepted` quest and shows `START_WINDOW_CLOSED`; `start/` already existed but the client could not reach `in_progress`, so it could never show the evidence section. (2) Home's running-mission card now requires the deadline to be in the future, not just `accepted`/`in_progress`, so a quest past `expires_at` before the sweep runs is no longer advertised as live. (3) `AWS_S3_PUBLIC_ENDPOINT_URL` lets presigned reads be signed for the host a reader uses — on a device that is not the loopback the API writes through, so completion photos rendered as blank tiles. |
| 1.3 | 14 Dec 2026 | Withdrawal Bank Account management: `BANK_ACCOUNT.is_default` (partial unique index, first account auto-default), `PATCH /wallet/bank-accounts/{id}/default/`, `GET /wallet/banks/`, and the four mobile screens under `/bank-accounts`. The withdrawal screen starts from the default. |
| 1.2 | 11 Dec 2026 | Client surface cleanup: the running-mission card no longer draws a dead Chat button, the quest sheet no longer reserves a photo frame for a field the API does not have, Google sign-in is disabled and labelled as coming soon, and every mobile screen's loading/empty/error presentation — including the location-failure notice in the Guild list — was normalized. No endpoint, model or status transition changed. |
| 1.1 | 2 Dec 2026 | In-app notifications (`E-47`…`E-51`) implemented: `NOTIFICATION` and `PUSH_DEVICE`, a cursor listing with `after_seq`, owner-scoped read/read-all, device registration and removal, and an emitter at each live transition (15 of the contract's 17 types). Endpoint totals move from 55/12 to 60/7. Push delivery is a `PUSH_DISPATCHER` seam whose shipped implementation makes no network call. §1.6 records the subsystem, its transaction rules, and the one emitter the contract does not name. |
| 1.0 | 2 Dec 2026 | First version. Created to reconcile `SPECIFICATION.md` v2.11, `API-CONTRACT.md` v1.11, `IMPLEMENTATION.md` and `ERD.md` with the built system. Records 55 implemented / 12 deferred endpoints, the `/api/v1/` decision, the evidence and withdrawal shape evolutions, the 5-year KTP retention policy, and the client surface gaps. |
