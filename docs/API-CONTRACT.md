# Questly — API Contract

**File:** `docs/API-CONTRACT.md`
**Version:** 1.22
**Date:** 25 December 2026
**Status:** Revised after lecturer decisions, then reconciled with the implementation. Supersedes version 1.11 and earlier versions, archived at `docs/archive/QUESTLY-API-CONTRACT-2026-001-v1.0.md`
**Document Owner:** Gian Alharitz Ueldy Secondri (NIM 11241033)
**Protocol:** HTTP/JSON (REST), Django REST Framework
**Audience:** Backend (Django/DRF), mobile client (React Native/Expo), admin SPA (React + Vite + TypeScript)

> **v1.12 — the code is now the authority.** This contract was written before the
> system existed. It has been reconciled with what was built: the base path, the
> evidence lifecycle, withdrawal destinations, and the routes the implementation
> added. Endpoints that are **not** live are tagged
> **`[Post-MVP / Not Yet Implemented]`** in their headings — a tag is the contract
> telling a reader "do not call this"; it is not a route. The
> endpoint-by-endpoint source of truth is `docs/IMPLEMENTATION-STATUS.md`, and
> §26 carries the v1.12 changelog. v1.13 (notifications) and v1.14 (the saved
> destination's default flag and the bank directory) follow it; apart from
> §25.6.1, no endpoint changes shape.

---

## 1. Document Control

### 1.1 Purpose

This document defines the HTTP API surface of the Questly MVP: the endpoint set, the actors allowed to call each endpoint, the request and response payloads, the validation rules, the error contract, and the state transitions each call produces. It is the contract between the Django backend and both clients (mobile and admin).

### 1.2 Authority and precedence

When two sources disagree, the higher source in this list wins:

1. [`SPECIFICATION.md`](SPECIFICATION.md) version 2.12 — single source of truth for all product decisions.
2. [`ERD.md`](ERD.md) — logical entity model, cardinalities, and cross-view invariants.
3. `diagram/sequence-diagram/SD-001` to `SD-020` — endpoint naming and call ordering as already documented.
4. [`IMPLEMENTATION.md`](IMPLEMENTATION.md) — implementation decisions and technical constraints.
5. This document — the binding HTTP contract. It resolves ambiguities and fills gaps, but it may never contradict sources 1 to 4. Where version 1.1 embeds a decision that exists only in this document, the decision is named as a proposal in Section 23 or as an open question in Section 24; Section 27 records which finding from the first review each change answers, and Section 28 does the same for the second review.

Every case where this document must fill a gap left by the specification is recorded explicitly in Section 23 (proposed constants) and Section 24 (deviations, gaps, and open questions), so that nothing invented here is mistaken for an approved product decision.

### 1.3 Related documents

| Reference | Role |
|---|---|
| `SPECIFICATION.md` | Product scope, business rules, state machine, FR/NFR |
| `ERD.md` | Entities, relations, cross-view invariants |
| `IMPLEMENTATION.md` | Module boundaries, testing seams, technical decisions |
| SD-001 to SD-020 | Per use-case call sequences and documented HTTP outcomes |
| `docs/reviews/` | Independent reviews of this contract, findings R-01 to R-23 and later passes, resolved in Section 27 |

### 1.4 Conventions used in this document

- `E-nn` is a stable endpoint identifier used by the traceability matrix in Section 22.
- Request and response examples are illustrative; field names, types, and constraints are normative.
- "Actor" means the authenticated role in the sense of Spec §2.4. A single account may act as both Quest Giver and Adventurer; the actor of a call is determined by the account's relation to the specific resource, not by a registration-time role.
- In prose, statuses are written in capitals (for example `IN_PROGRESS`) to match the specification's wording and the diagrams. In JSON payloads the same states are lowercase `snake_case` (§3.12). The mapping is one-to-one and never ambiguous.
- An `E-nn` identifier is stable, not positional. E-01 to E-61 keep the numbers they had in version 1.0. E-62 is defined in §8.3 because the payout callback belongs with the webhook contract it shares a signature scheme with, and E-63 to E-67 are collected in Section 25. A reader looking for an endpoint should use Section 22, the complete inventory, rather than assuming that identifiers follow document order.

---

## 2. Scope

### 2.1 In scope

Authentication, identity verification, profile, wallet (top-up, withdrawal, ledger), payment gateway webhooks, escrow effects, quests (create, browse, cancel), applications (apply, approve, reject, cancel after approval), work execution (start, location updates, evidence, confirmation), ratings, chat, reports, notifications, gamification (XP, level, Trust Score, leaderboard, badges), and Admin moderation (verification review, quest moderation, user moderation, report handling, audit log).

### 2.2 Explicitly out of scope

Per Spec §11.6 and §14, the API must not expose any of the following. No endpoint in this contract creates them, and no client may depend on them:

- Dispute UI or any dispute resource.
- Force-release of escrow for accepted work by an Admin. Deleting a quest that has not been accepted is a refund, not a force-release, and is unaffected by this prohibition.
- Bidding, price negotiation, or offers.
- Multiple Adventurers on one quest.
- Voice or video calls.
- Subscription or recurring payment.
- WebSocket, Server-Sent Events, or any server-push transport for API real-time behaviour. Real-time state is polling only. Expo Push delivery of notifications is a separate, permitted channel and is not a "server-push transport" in this prohibition.
- Automatic e-KYC or OCR verification; review is manual.
- KTM as a verification document; only KTP is accepted.
- An automatic release endpoint. Auto-release, when enabled, is a scheduled internal behaviour controlled by configuration (Section 21).

### 2.3 Base path

**As built (`v1.12`): every route is under `/api/v1/` and ends with a trailing
slash.** Example: `POST /api/v1/quests/{id}/apply/`.

The paths printed in the per-endpoint sections below are the ones the server
serves. Where an older section still shows the pre-v1.12 form (`/api/quests/…`),
the versioned, slashed path in this subsection wins.

**Why the original decision was reversed.** v1.11 argued that a version segment
is a compatibility surface nobody needs yet. That holds for one unreleased client.
It stopped holding once three consumers existed — the mobile app, the admin
console, and the Bruno collection — plus a CI job that asserts route shape. A
version segment costs one `include()` and buys a place to put v2 without editing
eight files. `apps/audit/tests/test_api_version.py` enforces that **no** route
escapes the prefix, including the health probe, so the rule has no exceptions to
carve out and nothing to copy wrongly.

**Why the trailing slash is required.** `APPEND_SLASH` can only redirect a `GET`.
A `POST` to the unslashed path therefore cannot redirect and answers **`500`**, not
a `301`. This is a deliberate sharp edge: the slash is part of the contract, and
`POST /api/v1/auth/login` (no slash) is a client bug that fails loudly rather than
a request that silently succeeds at a different URL.

---

## 3. Cross-Cutting Contracts

Everything in this section applies to every endpoint. Individual endpoint sections state only what is specific to them, so a rule repeated below is a deliberate exception, never a duplicate.

### 3.1 Transport

- HTTPS only. Plain HTTP is rejected by the server before authentication (NFR: TLS for all communications).
- Request bodies are `application/json; charset=utf-8` unless the endpoint is documented as `multipart/form-data` (file uploads) or `application/x-www-form-urlencoded`.
- Responses are `application/json; charset=utf-8`, except for object downloads, which are short-lived signed storage URLs returned inside JSON.
- The API is stateless with respect to transport. All state lives in the database; each request carries its own credentials.

### 3.2 Request headers

| Header | Required | Meaning |
|---|---|---|
| `Authorization` | On every authenticated endpoint | Value `Bearer <access_token>`; the scheme token is case-insensitive, the JWT is not |
| `Content-Type` | On requests with a body | See §3.1 |
| `Accept` | Optional | Must be `application/json` if sent |
| `Idempotency-Key` | Optional, documented per endpoint | Client-generated unique string (UUID recommended) that makes a repeatable mutation safe to retry |
| `X-Request-Id` | Optional | Client correlation identifier; echoed in the response and written to the audit trail for Admin and financial actions |
| `X-Callback-Signature` | Webhook only | Gateway signature over the raw body (Section 8) |

### 3.3 Authentication model

The API uses JWT (NFR: RBAC and JWT for authorization) with a server-side session record, which is what SD-002 ("save the user's login session") and SD-003 ("revoke the token and session") already describe.

| Token | Lifetime | Storage | Contents |
|---|---|---|---|
| Access token | 60 minutes (configurable, `JWT_ACCESS_TTL_MINUTES`) | Client memory; not persisted in plain storage | `sub` (user UUID), `sid` (session id), `role` (`user` or `admin`), `account_status`, `iat`, `exp`, `jti` |
| Refresh token | 30 days (configurable, `JWT_REFRESH_TTL_DAYS`) | Platform secure storage | `sub`, `sid`, `jti`, `exp` |

Rules:

1. The access token is a bearer credential. Every authenticated request re-checks `account_status` in the database, so a suspension or ban takes effect immediately rather than at token expiry.
2. `sid` binds the token to a `Session` row. Logout deletes that row; any token carrying a deleted `sid` is rejected with `401 TOKEN_REVOKED`.
3. Refresh rotates the refresh token: the presented refresh token is revoked and a new pair is issued. A replayed (already rotated) refresh token invalidates the whole session (`401 REFRESH_REPLAY_DETECTED`) and is written to the audit log.
4. Tokens are never accepted from query parameters, cookies, or request bodies, with one named exception: `POST /api/auth/refresh` (E-03) carries the refresh token in the body, because a refresh call has no other credential. Every other endpoint that receives a token in a body rejects the request with `400 VALIDATION_ERROR` naming the field.
5. `role: admin` is a separate principal (Spec §2.4). An Admin token has no wallet, cannot create quests, cannot apply for or accept work, and cannot call a non-Admin user endpoint. Admin accounts are provisioned by a management command; no HTTP path creates one.
6. Admin login uses the same endpoint as user login (E-02). Its response is a distinct variant: the wallet, gamification, and verification blocks are absent and an `admin` block is present. There is no separate admin login path, because SD-002 documents one login call and a second path would double the session surface without adding a decision (R-14).
7. An Admin token carries no `wallet_id`. No Admin endpoint aggregates across users: no total volume, no portfolio balance, no ranking by money. A single-user moderation view may expose that user's two derived totals, available and held, because a refund or sanction decision has to know whether money exists. E-58 is the only endpoint that returns them, and it never covers more than one user.
8. Suspension and banning are account state, not token state: a suspended token still authenticates so that the wallet can be read, and the write gate refuses transactions. A banned account's tokens are refused at authentication, but its ledger balances and history remain intact; ban does not confiscate funds.

### 3.4 Authorization model

Four checks apply to every request, in this order. A failure at any step short-circuits the call.

1. **Authentication** — is the caller identified and is the token valid? Failure: `401`.
2. **Sanction gate** — is `account_status` `active`? Failure: `403 ACCOUNT_SUSPENDED` for writes, `401 SESSION_TERMINATED` for a banned account at authentication.
3. **Verification gate** — is `verification_status` `verified` for a money-moving or work-taking capability? Failure: `403 ACCOUNT_NOT_VERIFIED`.
4. **Resource authorization** — is this caller the owner, the counterparty, or an Admin? Failure: `403 FORBIDDEN_RESOURCE` for a resource whose existence is already visible to any authenticated user, `404 RESOURCE_NOT_FOUND` for a private resource (§3.6.3).

Resource authorization rules used throughout:

| Resource | Allowed principals |
|---|---|
| Quest draft/create | Any account with `verification_status = verified` and `account_status = active` (becomes its Quest Giver) |
| Quest detail | Any authenticated account while the quest is `open`; only the participants (and Admin endpoints) for `applied` and every later status. Field-level filtering applies (§3.10) |
| Quest precise location, on every read path | Only the Quest Giver of that quest and the Adventurer of the **current** accepted assignment, and only while the quest is `accepted`, `in_progress`, or `completed`. The `completed` state is read-only history (E-33, Spec §8.4 item 5). The rule binds every response that could carry the point: E-23 (`scope=mine`, `scope=assigned`), E-24, E-21, E-33, E-35, and any embedded quest object. No Admin read path carries a precise point (§18.2). |
| Quest fuzzy location | Any authenticated account that may read the quest; the fuzzy area is stable for the quest's lifetime (§10.1) |
| Application list | Only the Quest Giver of that quest |
| Approval, rejection, confirmation | Only the Quest Giver of that quest |
| Start work, location updates, evidence upload | Only the Adventurer of the current accepted assignment |
| Chat history and messages | The Quest Giver and the Adventurer of the current assignment. A previous assignment's conversation is readable by the Quest Giver only, never by the previous Adventurer once reassignment occurs (R-08) |
| Rating | Only the two participants of a `paid` quest, one rating per direction |
| Wallet, ledger, withdrawal | Only the wallet owner |
| Report | Any authenticated account (reports are a safety feature and are not gated on verification). A suspended account may still report; a banned account cannot authenticate |
| Verification submission | Only the owner (submit, view); only the claiming Admin (review, E-63) |
| Admin endpoints | Admin token only |

**No inference through related objects.** An endpoint that may not return a precise coordinate must also not return a value computed from it in a way that reveals it: a distance measured from the precise point to a caller-supplied position (E-23 `distance_km`), a bounding box, a `nearest_first` ordering, or a history row timestamped at the moment the Adventurer passed a location. Distance in the Guild list is measured from the fuzzy area centre, not from the precise point, and is therefore identical for every viewer at the same coordinates.

### 3.5 Account status gate

Spec §4.5 separates two independent fields. `verification_status` answers "has an identity been checked?"; `account_status` answers "may this account operate at all?". Version 1.0 collapsed them into one column and let a verification decision write a sanction; version 1.1 keeps them separate and makes the sanction always win (R-05, R-14).

**`account_status`** — `active`, `suspended`, `banned`.
**`verification_status`** — `unverified`, `pending_review`, `verified`, `rejected`.

The verification gate is applied per capability:

| `verification_status` | Read Guild | Manage own profile | Submit verification | Read own wallet / ledger | Top up, withdraw | Create quest | Apply | Chat, location, evidence, confirm, rate | Report | Notifications |
|---|---|---|---|---|---|---|---|---|---|---|
| `unverified` | Yes | Yes | Yes | Yes | No | No | No | No | Yes | Yes |
| `pending_review` | Yes | Yes | No (`409 VERIFICATION_ALREADY_PENDING`) | Yes | No | No | No | No | Yes | Yes |
| `verified` | Yes | Yes | No (`409 ALREADY_VERIFIED`) | Yes | Yes | Yes | Yes | Yes | Yes | Yes |
| `rejected` | Yes | Yes | Yes | Yes | No | No | No | No | Yes | Yes |

The sanction overlay is applied after the verification gate and cannot be overridden by it:

| `account_status` | Effect | Error |
|---|---|---|
| `active` | Nothing beyond the verification matrix above | — |
| `suspended` | Every write is refused: top-up, withdrawal, quest create, cancel, apply, approve, reject, start, location update, evidence upload, confirm, rate, device registration. Reads of the own wallet, own ledger, own quests, own applications, own notifications, own profile, and the Guild remain available. A chat it is already a participant of remains readable but not writable. Report creation remains available so that a suspended account can still ask for help. | `403 ACCOUNT_SUSPENDED` |
| `banned` | Authentication is refused. Existing sessions are revoked at ban time; any outstanding token is refused with `401 SESSION_TERMINATED`; login is refused with `403 ACCOUNT_BANNED`. No read and no write succeeds. | `403 ACCOUNT_BANNED`, `401 SESSION_TERMINATED` |

Rules that bind the two fields:

1. A verification decision writes `verification_status` only. It never writes `account_status`. Approving a KTP for a suspended account leaves the account suspended and the approval is recorded as such (R-05).
2. A sanction decision writes `account_status` only. It never writes `verification_status`, so a ban does not erase the fact that an identity was once verified.
3. Lifting a sanction is a separate, audited Admin action (E-64) that restores `account_status = active` and leaves `verification_status` untouched.
4. Ban eligibility: any account whose `account_status` is `active` or `suspended` may be banned, at any `verification_status` including `pending_review`. Banning an already `banned` account returns `409 INVALID_STATE`. A ban is an escalation and does not require the account to be suspended first.
5. Replacement of a pending submission: `verification_status = pending_review` permits exactly one behaviour, which is chosen and stated here rather than left to the implementation: a resubmission is **rejected** with `409 VERIFICATION_ALREADY_PENDING`. It is not replaced, because replacing the document under review would let a rejected applicant erase the record an Admin is currently judging. A rejected submission may be resubmitted (E-05).
6. Rejection of a verification submission returns `verification_status` to `rejected`, not to `unverified`, so that "never submitted" and "submitted and rejected" stay distinguishable. Version 1.0 returned `unverified` here and contradicted its own `verification_status` enum.
7. The gate is implemented once, centrally (IMPL: "One centralized permission check"), not repeated per endpoint. Every endpoint below states its specific codes; none re-implements the order.

### 3.6 Error contract

#### 3.6.1 Error envelope

Every non-2xx response has this shape and no other top-level keys:

```json
{
  "error": {
    "code": "QUEST_NOT_AVAILABLE",
    "message": "This quest is no longer accepting applications.",
    "details": null,
    "request_id": "7c1f0b1e-6a2e-4d3f-9c3a-1b2c3d4e5f60"
  }
}
```

| Field | Type | Meaning |
|---|---|---|
| `code` | string, SCREAMING_SNAKE | Stable machine-readable identifier from the catalogue in Section 20. Clients branch on this, never on `message`. |
| `message` | string | Human-readable English sentence safe to show to a user. |
| `details` | array or null | Field-level problems (validation) or contextual data (§3.6.2). |
| `request_id` | string | Server correlation id; quoted by users in support reports and searchable in the audit trail. |

**`request_id` is the `X-Request-ID` response header** *(v1.12)*. Every response —
success or failure — carries that header, and the error body repeats the same
value. The server mints a UUID4 per request, or **adopts** the caller's
`X-Request-ID` when it is usable as an id (at most 64 characters of
`[A-Za-z0-9._-]`); an unusable value is replaced rather than echoed, because it
would otherwise reach a response header and a log file. A browser caller needs
the header listed on both sides of CORS — `Access-Control-Allow-Headers` to send
it, `Access-Control-Expose-Headers` to read it back — and the deployment sets both.

`code` is the only field a client may branch on. It comes from the closed
catalogue in §20 and a test enforces that no endpoint can emit a code outside it.

#### 3.6.2 Validation errors

`400` responses with `code: "VALIDATION_ERROR"` carry one entry per failing field:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "One or more fields are invalid.",
    "details": [
      { "field": "title", "issue": "must not exceed 100 characters" },
      { "field": "payment_amount", "issue": "must be at least 1000" }
    ],
    "request_id": "b2a1c9d8-3f4e-4a11-8f60-77de6a1b9c02"
  }
}
```

Rules: `field` uses dot notation for nested objects (`location.latitude`) and a zero-based bracket for arrays (`evidence_files[0]`). Multiple issues on the same field are separate entries. All failing fields are reported in one response so the client can highlight the whole form in a single pass (NFR: informative error messages).

#### 3.6.3 Status codes used

| Status | Used for | Example codes |
|---|---|---|
| `200 OK` | Successful read or successful state change | — |
| `201 Created` | A resource was created | — |
| `202 Accepted` | Work accepted but processed asynchronously | withdrawal submitted to the gateway (E-18) |
| `204 No Content` | Success with no body | — |
| `400 Bad Request` | Malformed body, failed validation, business rule violated by input | `VALIDATION_ERROR`, `INSUFFICIENT_BALANCE` |
| `401 Unauthorized` | Missing, malformed, expired, or revoked credential | `AUTHENTICATION_REQUIRED`, `TOKEN_EXPIRED`, `TOKEN_REVOKED` |
| `402 Payment Required` | Wallet balance cannot cover the requested amount | `INSUFFICIENT_BALANCE` (quest publish, SD-007) |
| `403 Forbidden` | Authenticated but not permitted | `ACCOUNT_NOT_VERIFIED`, `ACCOUNT_SUSPENDED`, `FORBIDDEN_ROLE`, `LEVEL_REQUIREMENT_NOT_MET`, `RATING_NOT_OPEN`, `CHAT_NOT_AVAILABLE` |
| `404 Not Found` | No such resource, or the caller may not learn of its existence | `RESOURCE_NOT_FOUND` |
| `409 Conflict` | The request is valid but the resource is in the wrong state, or a uniqueness rule is violated | `QUEST_NOT_AVAILABLE`, `ALREADY_VERIFIED`, `DUPLICATE_REPORT`, `RATING_ALREADY_SUBMITTED`, `QUEST_NOT_CONFIRMABLE` |
| `410 Gone` | The allowed window has closed permanently | `RATING_WINDOW_CLOSED` (SD-013) |
| `413 Payload Too Large` | Upload exceeds the size limit | `FILE_TOO_LARGE` |
| `415 Unsupported Media Type` | File type not accepted | `UNSUPPORTED_FILE_TYPE` |
| `422 Unprocessable Entity` | Content was understood but rejected by moderation | `CONTENT_PROHIBITED`, `EVIDENCE_REJECTED` |
| `429 Too Many Requests` | Rate limit exceeded | `RATE_LIMITED` |
| `500 Internal Server Error` | Unhandled fault | `INTERNAL_ERROR` |
| `503 Service Unavailable` | A dependency is unavailable and no fallback exists | `DEPENDENCY_UNAVAILABLE` |

Two deliberate conventions:

- `403` versus `404`. When a caller is a legitimate participant but the action is not permitted in the current state, the answer is `403` with a specific code (for example chat before `ACCEPTED`, as in SD-014). When the caller has no relationship to the resource at all, or the resource must not be disclosed to exist, the answer is `404`. This prevents the API from being used to enumerate other users' quests and wallets.
- Which rule applies is decided by the resource class, not per endpoint, so that a client can predict the answer (R-17). **Private resources** answer `404` to a caller with no relationship: wallet and ledger, withdrawal, verification submission, evidence, chat and messages, report, escrow, and precise location. **Guild-visible resources** answer `403` because any authenticated account may already learn that the quest or the application exists: quest decisions, cancellation, start, location writes, evidence upload, and confirmation. The endpoint tables below list one of the two and never both for the same condition.
- `409` versus `422`. `409` means "the state or a uniqueness rule conflicts with this request"; `422` means "the content itself is unacceptable" and is always the outcome of AI moderation.

#### 3.6.4 Idempotent error publication

Error responses are themselves idempotent: repeating a request that produced `409` or `422` produces the same code until the underlying state changes. Clients must not retry `402`, `403`, `409`, `410`, `413`, `415`, or `422` blindly; only `429` (after `Retry-After`) and `5xx` are retryable.

### 3.7 Pagination

All list endpoints are paginated with one of two shapes, and each endpoint states which one it uses. Ordering is total and every continuation is deterministic (R-16, R-20).

**Page-number pagination**, for Admin and history listings where stable counts matter:

```json
{
  "count": 137,
  "page": 2,
  "page_size": 20,
  "total_pages": 7,
  "results": []
}
```

Query parameters: `page` (1-based, default 1), `page_size` (default 20, maximum 100). Out-of-range `page` returns `200` with an empty `results` array and the correct `count`. `page_size` above the maximum is clamped, not rejected. Page-number listings order by their documented sort key and then by `id` as a tie-break, so two pages cannot overlap.

**Cursor pagination**, for feeds whose content changes while the user scrolls (Guild list, chat history, notifications, ledger, withdrawals, applicants, evidence, ratings, XP history). Parameters: `cursor` (opaque string from `next_cursor`), `limit` (default 20, maximum 100). Response:

```json
{
  "results": [],
  "next_cursor": "eyJzZXEiOjEwNDIsImZwIjoiN2MxZjAifQ",
  "has_more": true
}
```

Cursor rules (normative):

1. A cursor encodes the last row's total-order position and a fingerprint of the filter set. It is base64url of a server-signed payload; clients must not parse, construct, or persist it across sessions.
2. **Total order.** Every cursor listing has a stable sort key plus a monotonic tie-break: the row's `seq`, a `BIGINT` assigned from a sequence at insert time. Timestamps are never used as the continuation key, because second precision lets two rows share a value and lets one be skipped (R-16).
3. **Polling is not cursor pagination.** Endpoints that are polled expose `seq` on each row and accept `after_seq` (§3.10.1); a client that stores the highest `seq` it has rendered can never miss a row created in the same second.
4. A malformed, tampered, or expired cursor (older than `CURSOR_TTL_HOURS`, default 24) returns `400 INVALID_CURSOR`.
5. A cursor presented with a different filter set returns `400 CURSOR_FILTER_MISMATCH`. Changing caller coordinates is not a filter change and is allowed; distance is recomputed on each page.
6. `next_cursor` is `null` exactly when `has_more` is `false`.
7. **Bounded exceptions.** Five arrays are returned in full without a cursor because their size is bounded by a rule, and each states its bound: quest evidence (maximum 1 accepted proof per quest, E-34), quest ratings (exactly 2, E-38), badges (bounded by the `BADGE` catalogue, E-52), `held_breakdown` in E-14 (bounded by the number of quests a wallet can hold, capped at 100; above that the field is truncated and `held_breakdown_truncated: true` is returned), and the verification history in E-06 (maximum 10 submissions per user). A bounded array is still ordered: evidence newest first, ratings oldest first, badges by `awarded_at` ascending, verification history newest first. The leaderboard (E-53) is a third declared shape, not a cursor listing: it returns a complete top-`limit` (maximum 100) with no continuation, and `me` covers a caller outside that window.
8. Default ordering is stated per endpoint. Where an endpoint does not state one, the default is newest first by `seq` for cursor listings and oldest first by `created_at` for Admin queues, because a queue is worked in arrival order.

### 3.8 Filtering, sorting, and search conventions

- Every filter is an explicit query parameter with a documented type; unknown query parameters are ignored rather than rejected, so that adding a filter later is not a breaking change.
- Ranges use `<field>_min` and `<field>_max`, inclusive on both ends. A reversed range (`_min` greater than `_max`) returns `400 VALIDATION_ERROR` naming `_min`, never an empty page that looks like "no results" (R-20).
- Enumerated filters accept a comma-separated list and are ANDed with all other filters. **Enum values are case-insensitive on input and normalised to lowercase**: `status=OPEN,APPLIED` and `status=open,applied` are the same request. An unknown value returns `400 VALIDATION_ERROR` naming the parameter and the offending value; unknown values are not silently dropped, because a typo in a status filter would otherwise return the wrong set with no signal (R-17).
- Sorting uses `sort=<field>` and `sort=-<field>` for descending. Each endpoint lists its accepted sort fields; anything else returns `400 VALIDATION_ERROR` on `sort`, because sorting on an unauthorised field can leak ordering information.
- `sort=distance` requires caller coordinates and is valid only for `scope=guild`; requesting it for `scope=mine` or `scope=assigned` without coordinates returns `400 VALIDATION_ERROR`. The default sort for those two scopes is `-created_at`, not `distance` (R-20).
- Every cursor listing appends `id` ascending as the final tie-break so that equal sort values cannot produce an unstable page boundary.
- No endpoint exposes full-text search in the MVP.

### 3.9 Idempotency

Three identities are involved in a retryable mutation and they are deliberately disjoint. Version 1.0 stored the client key on a ledger row that a pending top-up does not have; version 1.1 persists an operation record before any external call is made (R-04).

**1. Client idempotency keys — `IDEMPOTENCY_RECORD`** (persistence introduced by this version, §24.1 D-7).

| Field | Meaning |
|---|---|
| `id` | UUID primary key |
| `actor_id` | The authenticated principal: user id or admin id |
| `operation` | Stable operation string, for example `wallet.topup`, `wallet.withdraw`, `quest.create`, `quest.apply` |
| `client_key` | The `Idempotency-Key` header value, opaque, 8 to 128 printable characters |
| `request_fingerprint` | SHA-256 over the canonical JSON body plus `operation` plus `actor_id` |
| `state` | `in_progress` or `completed` |
| `response_status`, `response_body` | The stored response, written when the operation commits |
| `created_at`, `expires_at` | `expires_at = created_at + IDEMPOTENCY_TTL_HOURS` (24, §21.2) |

Unique constraint: `(actor_id, operation, client_key)`. Consequences, all normative:

1. Two different principals using the same key never collide, and one principal cannot reach another principal's stored response.
2. The same key on a different endpoint is a different record, so a key can be reused across operations without replaying the wrong response.
3. The record is claimed with an `INSERT` that races on the unique constraint, so two concurrent identical requests cannot both proceed: the loser reads the winner's record.
4. Same key, same fingerprint, `completed` → the original status and body are returned, with `Idempotent-Replay: true`. Authentication and resource ownership are re-checked before replay; a stored response never bypasses the gate.
5. Same key, same fingerprint, `in_progress` → `409 IDEMPOTENCY_IN_PROGRESS` with `Retry-After: 1`. This is the concurrent-retry case that a naive "return the stored row" design silently duplicates.
6. Same key, different fingerprint → `409 IDEMPOTENCY_KEY_REUSED`.
7. A request without the header is not idempotent. Endpoints state `Idempotency-Key` as required or recommended; where it is required, a missing header returns `400 VALIDATION_ERROR`.
8. Records are removed by a cleanup job after `expires_at`. A key reused after expiry starts a new operation; that is the documented consequence of a 24-hour window.

**2. Provider event identity.** `PAYMENT_TRANSACTION.gateway_reference` is unique (top-ups) and `WITHDRAWAL.provider_reference` is unique (payouts). Both are server-written and prefixed `gw:`; they never share a value with a client key, and a provider value presented as an `Idempotency-Key` is rejected as malformed. A repeated callback for a known reference is acknowledged without a second ledger movement (§8.2).

**3. Ledger event identity.** `LEDGER_TRANSACTION.idempotency_key` is unique and server-generated per business event, in the form `<event_type>:<reference_type>:<reference_id>`, for example `escrow_release:quest:e77a...`. A second attempt to post the same business event violates the unique constraint and is refused rather than retried; the posting function is never called twice for one transition, and the database, not application logic, is the last line of defence (R-01).

What a repeated request must never do:

- Never create a second `PAYMENT_TRANSACTION`, `WITHDRAWAL`, quest, or application.
- Never post a second ledger transaction.
- Never return another actor's response.

### 3.10 Data representation

| Concept | Representation | Rule |
|---|---|---|
| Identifiers | UUID v4 string | Always a string; never an integer surrogate key |
| Timestamps | ISO 8601 with `Z`, second precision | `"2026-10-20T07:15:00Z"`; all stored and returned in UTC; clients localise. Timestamps are for display only and are never used as a continuation key |
| Sequence numbers | Integer `seq`, monotonically increasing per table | Present on every polled object (message, evidence, report, notification, ledger entry). Clients use the highest `seq` they have rendered as the polling watermark (§3.10.1). `seq` is opaque in meaning and must not be assumed contiguous |
| Money | Integer, whole Indonesian rupiah, field `amount` or `payment_amount` plus `"currency": "IDR"` | No decimals and no thousand separators; a fractional value is rejected with `400 VALIDATION_ERROR` |
| Percentages and scores | Decimal with two places, as a JSON number | `trust_score: 96.40`, `completion_rate: 100.00`, `rating_average: 4.70` |
| Coordinates | `latitude`, `longitude` as JSON numbers, WGS 84 | Six decimal places |
| Distances | Kilometres as a JSON number with one decimal | `"distance_km": 1.4` |
| Booleans | `true` / `false` | Never `0` / `1` or `"yes"` |
| Nulls | Explicit `null` | A field is omitted only where the endpoint says "absent"; otherwise it is present and may be null |
| Enumerations | Lowercase `snake_case` strings | Values listed in §3.12 |

#### 3.10.1 Polling contract (normative)

Every polled resource exposes `seq` and accepts `after_seq`:

1. A request with `after_seq=N` returns rows with `seq > N`, ordered by `seq` ascending, plus `latest_seq` (the highest `seq` that existed when the query ran) and `has_more`.
2. `seq` is assigned inside the same transaction that writes the row, so a row returned to any reader has a `seq` greater than every row returned earlier.
3. A moderated change to an existing row (message deleted, evidence rejected) is returned as an **update**, not as a new row: the tombstone keeps its original `seq`, gains `updated_seq`, and the poller receives it when `after_seq` is below `updated_seq`. For E-39, drain all pages for the original `after_seq` before saving the response's `latest_seq`. Chat orders these changes by `updated_seq`.
4. `after_seq` older than `POLL_BACKFILL_MAX_ROWS` (default 500) returns `400 POLL_CURSOR_TOO_OLD` and the client must refresh the collection from the start.
5. `since` (a timestamp) remains accepted on E-39 for compatibility with version 1.0 clients, but its semantics are **inclusive** (`sent_at >= since`) and the client must de-duplicate by `id`; `after_seq` is the documented mechanism and the only one that cannot lose a row.

### 3.11 File uploads

v1.11 declared four uploadable content classes. Version 1.0 named only two and thereby contradicted avatar upload and chat attachments (R-15).

All four classes are live. Chat uses a separate `chat/` prefix in the private evidence bucket.

| Class | Endpoint | Types | Max size | Minimum dimensions | Moderation | Retention |
|---|---|---|---|---|---|---|
| `ktp` | E-05 | JPEG, PNG, WebP | `KTP_MAX_BYTES` (5 MB) | `KTP_MIN_WIDTH` × `KTP_MIN_HEIGHT` (640 × 480) | None (never sent to AI, §3.13) | `KTP_RETENTION_YEARS` (5) from the decision, then purged — §5.7 |
| `quest_evidence` | E-34 | JPEG, PNG, WebP | `EVIDENCE_MAX_BYTES` (**8 MB**) | `EVIDENCE_MIN_WIDTH` × `EVIDENCE_MIN_HEIGHT` (320 × 240) | `LocalModerator`, synchronous (§12.4.1) | Retained while the quest is readable; `EVIDENCE_MAX_ITEMS` (5) per quest |
| `avatar` | E-68 | JPEG, PNG, WebP | `AVATAR_MAX_BYTES` (5 MB) | `AVATAR_MIN_WIDTH` × `AVATAR_MIN_HEIGHT` (96 × 96) | None — a profile photo is the one image a stranger is meant to see | Replaced or removed by the owner; the previous object is deleted after the new key commits |
| `chat_attachment` | E-40 | JPEG, PNG, WebP | 5 MiB | Decodable | §14.3 | Private while referenced. Removed on rejection or E-46. |

Upload procedure for the four content classes

1. Validate size and dimensions from the **decoded image**, not from the declared header. The format is whatever Pillow reports — a text file named `.jpg` is refused with `415`. EXIF is stripped by **re-encoding** the image, which is also what makes the stored bytes not the uploaded bytes.
2. Moderate per §3.13. For evidence, the verdict is recorded on the row but does **not** stop the write: a flagged photo is stored and shown to the participants (§12.4.1). KTP is never moderated.
3. Write the object to the private S3-compatible store under a server-generated key.
4. Commit the database row that references the key.
5. If step 4 fails after step 3 succeeded, the upload path deletes the object itself; `ORPHAN_OBJECT_MAX_AGE_HOURS` (24) is the upper bound on how long a residue can exist if the process dies in between. `manage.py purge_orphan_objects` sweeps **all three buckets** in one run, is idempotent, and logs every deletion.
6. If step 3 fails, no row is created and the response is `503 STORAGE_UNAVAILABLE`; the client may retry. No partial state exists.

Additional rules:

- Objects are never public and never served from a predictable URL. Reads happen only through an endpoint that returns a signed URL valid for `PRESIGNED_URL_TTL_SECONDS` (600 s, ten minutes).
- Signed URLs are never written to logs, audit rows, or notification payloads. `AUDIT_LOG` records the fact of issuance (`ktp_document_viewed`) and the object id, never the URL.
- **No response returns a bare object key.** E-08 returns a storage URL only to the claiming Admin (§5.4); E-35 returns a signed URL per evidence row to the quest's participants. The key is inside the signed URL's path — that is what a presigned URL is — but it is never a field, because a key is what a client would use to build a URL the platform did not authorize.
- Uploaded objects are treated as untrusted: image decoding happens in a bounded worker, and a decode failure is `415 UNSUPPORTED_FILE_TYPE`, not a `500`.

### 3.12 Enumeration catalogue

Values are lowercase `snake_case` in JSON. The specification's capitalised names map one-to-one. Every enum below is closed: a value not listed is rejected, never coerced.

**`account_status`** — `active`, `suspended`, `banned` (Spec §4.5). A sanction state only.

**`verification_status`** — `unverified`, `pending_review`, `verified`, `rejected` (Spec §4.5). Independent of `account_status`; approving a document changes this field only.

**`quest_status`** — `open`, `applied`, `accepted`, `in_progress`, `completed`, `paid`, `cancelled`, `expired`. `draft` exists as a concept in the state machine but is **not persisted**: it is the client-side form-filling phase, and `POST /api/quests` performs the `Draft → Open` transition atomically (§10.1). No API response ever contains `draft`. A deleted quest is not a status: deletion is a soft-delete flag (§18.3).

**`application_status`** — `applied`, `accepted`, `rejected`, `withdrawn`, `timed_out`, `expired`, `cancelled_by_giver`, `cancelled_by_admin`. `rejected` is set for the applicants who lose when another applicant is approved (SD-010) and by an explicit rejection. `withdrawn` is set when the accepted Adventurer cancels while `accepted` or `in_progress` (Spec §5.4). `timed_out` is set by the assignment-timeout worker when the Adventurer never started inside `start_by + ASSIGNMENT_START_GRACE_HOURS`. `cancelled_by_giver` is set for every pending application when the Quest Giver cancels an `open` or `applied` quest (Spec §5.5 item 3). `cancelled_by_admin` is set when an Admin deletes a quest. `expired` is set when the quest expires while applications are still undecided. `withdrawn` and `timed_out` count against the Trust Score; `expired`, `cancelled_by_giver`, and `cancelled_by_admin` are neutral outcomes.

**`quest_category`** — `deliver_or_collect`, `buy_on_behalf`, `light_physical_assistance`, `queue_or_wait`, `tutoring`, `cleaning`, `light_technical_assistance` (Spec §3.4). Prohibited activity is not a category value; it is detected by moderation (§3.13).

**`escrow_status`** — `held`, `released`, `refunded`.

**`ledger_event_type`** — `top_up`, `escrow_hold`, `escrow_release`, `tip`, `commission`, `escrow_refund`, `withdrawal_reserve`, `withdrawal_settle`, `withdrawal_reversal` (ERD View 2). `commission` is a separate event only when the platform is credited outside a release; the normal release is one `escrow_release` transaction with two credit lines.

**`ledger_account_code`** — a pattern, not a closed list: `USER_AVAILABLE:<user_id>`, `USER_ESCROW:<quest_id>`, `PLATFORM_COMMISSION`, `WITHDRAWAL_CLEARING`, `EXTERNAL_GATEWAY` (ERD View 2 notes).

**`ledger_direction`** — `debit`, `credit`. Debits and credits of one transaction are always equal.

**`payment_status`** — `pending`, `paid`, `failed`, `expired`.

**`withdrawal_status`** — `requested`, `reserved`, `submitted`, `settled`, `failed`, `unknown` (Spec §5.2.2). `unknown` is not a failure and never returns funds automatically.

**`moderation_status`** — `pending`, `approved`, `rejected`. Applies to evidence and message content. `pending` means stored but not yet deliverable to anyone except the uploader.

**`moderation_engine`** — `openai_moderation`, `image_moderation`, `keyword_fallback`, `simulated_image_review`. `openai_moderation` judges text, `image_moderation` judges non-identity images, and the two simulation and fallback values are never reported as a real decision (§3.13). Returned only on Admin reads and on the uploader's own object (§3.13).

**`report_target_type`** — `quest`, `user`, `message` (ERD View 3: polymorphic target).

**`report_status`** — `open`, `forwarded`, `resolved`, `rejected`. `resolved` is reachable only through an Admin decision that names the report (§15.5, §15.7).

**`report_resolution`** — `quest_deleted`, `message_deleted`, `user_suspended`, `user_banned`, `no_violation`. Written with `resolved` or `rejected` respectively.

**`notification_type`** — `new_application`, `application_approved`, `application_rejected`, `assignment_timed_out`, `quest_cancelled`, `evidence_uploaded`, `funds_released`, `new_message`, `tip_received`, `verification_approved`, `verification_rejected`, `quest_reopened`, `new_rating`, `quest_expired`, `message_removed`, `withdrawal_settled`, `withdrawal_failed`, `sanction_lifted`. The first eight map onto FR-036 to FR-038 and SD-019; `quest_reopened`, `new_rating`, `quest_expired`, and `message_removed` were added in version 1.0 (§24.2); `assignment_timed_out` is required because an assignment timeout is neither a cancellation nor a rejection (§3.14 T13); `quest_cancelled` distinguishes a cancelled quest from a rejected application (§3.12); `withdrawal_settled` and `withdrawal_failed` are required by the withdrawal state machine (§7.5); `sanction_lifted` is required because lifting a sanction is a separate action (E-64).

**`sanction_reason_code`** — `appeal_accepted`, `false_positive`, `sanction_period_completed`, `case_resolved`, `admin_error`. Used when a sanction is lifted or expires. `sanction_period_completed` applies only to a suspension, never to a ban.

**`moderation_action`** — `quest_deleted`, `quest_delete_refused`, `user_suspended`, `user_banned`, `sanction_lifted`, `report_forwarded`, `report_resolved`, `report_rejected`, `message_deleted`, `verification_approved`, `verification_rejected`. `report_resolved` is written when a destination decision resolves a report without naming a more specific action, so that the action vocabulary has an explicit value for that case instead of overloading `report_rejected`. Every value here is also a legal `action` filter value on E-61; `report_forwarded` and `sanction_lifted` were missing from the version 1.0 catalogue while being written by endpoints (R-17).

**`audit_action`** — the union of `moderation_action` and `escrow_held`, `escrow_released`, `tip_sent`, `escrow_refunded`, `payment_top_up_applied`, `payment_reconciliation_required`, `withdrawal_reserved`, `withdrawal_submitted`, `withdrawal_settled`, `withdrawal_failed`, `withdrawal_reconciled`, `assignment_cancelled`, `ktp_document_viewed`, `ktp_document_purged`, `session.refresh_replay`, `verification_review_claimed`.

**`badge_code`** — defined by the `BADGE.criteria` data rows, not by the API. The API returns whatever codes the badge catalogue contains.

### 3.13 Content moderation contract

E-40 moderates chat before delivery (§14.3). `CHAT_MODERATION_API_KEY` is
optional and empty by default. A rejected submission returns `422 CONTENT_PROHIBITED`
without recording a message. An asynchronous rejection erases pending content.
The sender receives `moderation_engine`. The recipient sees only the status.

| Class | Fields | Primary | Fallback |
|---|---|---|---|
| Chat text | `body` | OpenAI moderation when configured | Local keyword checks after an unavailable decision |
| Chat image | `file` | OpenAI moderation when configured | Sender-only pending image with `IMAGE_MODERATION_SIMULATION=true`, otherwise `503 DEPENDENCY_UNAVAILABLE` |
| Evidence | E-34 photo | Local evidence moderator (§12.4.1) | See the evidence policy |
| Identity document | KTP photo | Never submitted to a moderation provider | — |

Chat moderation is scoped to E-40. Quest description moderation remains
`[Post-MVP / Not Yet Implemented]`. The chat provider receives no avatars,
application messages, reviews or report reasons.

### 3.14 Quest state machine reference

Every state change in this document is one of the transitions below. No endpoint sets a quest status directly (IMPL: "Quest state machine as the single source of transitions").

| # | From | To | Trigger | Preconditions | Escrow effect |
|---|---|---|---|---|---|
| T1 | (draft) | `open` | `POST /api/quests` | `verification_status = verified`, `account_status = active`, validation passes, available balance ≥ payment, category permitted, moderation passes | `escrow_hold` journal entry: available → escrow account |
| T2 | `open` **or** `applied` | `applied` | `POST /api/quests/{id}/apply` | Verified, level ≥ `minimum_level`, quest in `open` or `applied`, `expires_at` still in the future at commit time, no live application by the caller, not the caller's own quest | None |
| T3 | `applied` | `accepted` | `POST /api/quests/{id}/approve` | Quest Giver only, quest `applied`, chosen application `applied`, applicant still eligible; every other `applied` application becomes `rejected` in the same transaction | None |
| T4 | `applied` | `applied` (stays) or `open` | `POST /api/quests/{id}/reject` | Quest Giver only; returns to `open` only when no `applied` application remains | None |
| T5 | `accepted` | `in_progress` | `POST /api/quests/{id}/start` | Adventurer of the current assignment | None |
| T6 | `accepted` or `in_progress` | `open` or `expired` | `POST /api/quests/{id}/application/cancel` | Adventurer of current assignment; before deadline reopens, after deadline expires and refunds | Trust Score decreases; escrow held if reopened, refunded if expired |
| T7 | `in_progress` | `completed` | `POST /api/quests/{id}/proof` accepted by moderation | Adventurer of the current assignment | None |
| T8 | `completed` | `paid` | `POST /api/quests/{id}/confirm` | Quest Giver only | `escrow_release`: 90 % to the Adventurer's available account, 10 % to `PLATFORM_COMMISSION` |
| T9 | `completed` | `paid` | Scheduled auto-release after 24 hours without QG action | Worker only; auto-release enabled by configuration | Identical to T8 |
| T10 | `open` **or** `applied` | `expired` | Scheduled expiry worker | No accepted assignment, `expires_at` passed; every undecided application becomes `expired` in the same transaction | `escrow_refund`: full amount back to the Quest Giver's available account |
| T11 | `open` **or** `applied` | `cancelled` | `POST /api/quests/{id}/cancel` | Quest Giver only, and no accepted assignment; every pending application closed in the same transaction | `escrow_refund`: full amount; no commission line |
| T12 | `open`, `applied`, `cancelled`, or `expired` | deleted | `DELETE /api/admin/quests/{id}` | Admin only; refused for `accepted`, `in_progress`, `completed`, `paid` | `escrow_refund` **only if the hold is still `held`**; an already-refunded hold produces no second movement |
| T13 | `accepted` | `open` or `expired` | Assignment-timeout worker | The Adventurer has not started by `start_by + ASSIGNMENT_START_GRACE_HOURS`; the application becomes `timed_out`; Trust Score decreases | `escrow_refund` only on the `expired` branch; the hold stays `held` on the `open` branch |
| T14 | `accepted` or `in_progress` | `expired` | Scheduled deadline worker | `expires_at` passed while the assignment is still live and T13 has not already resolved it; the application becomes `expired`; Trust Score decreases because an Adventurer held the assignment and did not deliver | `escrow_refund`: full amount, no commission |
| — | `accepted`, `in_progress`, `completed`, `paid` | refused | `DELETE /api/admin/quests/{id}` | Admin only | None; the refusal is audited as `quest_delete_refused` |

Terminal-status effects shared by T8, T10, T11, T12, T14, and the `expired` branch of T6 and T13: precise coordinates and every `LOCATION_UPDATE` row are deleted, and precise location is no longer returned to anyone, including the participants (FR-023, ERD invariant 9).

T4 and T11 deserve emphasis. With several applications, rejecting one applicant does not cancel the quest: the quest stays `applied` while at least one undecided application remains, and returns to `open` only when none does. Cancelling an `applied` quest is permitted and closes every pending application atomically (Spec §5.5 items 1 to 4); version 1.0 refused it and contradicted both the specification and its own "cancel before acceptance" prose (R-07).

### 3.15 Rate limiting

Limits are per authenticated account (per IP for unauthenticated calls). Exceeding a limit returns `429 RATE_LIMITED` with `Retry-After` in seconds. Values are configuration, listed in Section 23.

| Endpoint group | Limit |
|---|---|
| `POST /api/auth/login`, `POST /api/auth/register` | 10 per 15 minutes per IP + account identifier |
| `POST /api/quests` | 10 per hour |
| `POST /api/quests/{id}/apply` | 30 per hour |
| `POST /api/v1/quests/{id}/chat/` | 30 per minute |
| `POST /api/wallet/withdraw` | 5 per hour |
| `POST /api/reports` | 10 per day |
| `POST /api/quests/{id}/location` | 1 per 3 seconds (polling is 3 to 5 seconds; a faster client is throttled, not disconnected) |
| All other authenticated endpoints | 120 per minute |

Quota state is not exposed through the API in the MVP; the 429 body carries `details[0] = { "retry_after_seconds": 30 }`.

---

## 4. Authentication

Actor for this section: Guest (unauthenticated) for register and login; authenticated account for refresh and logout.

### 4.1 E-01 — Register an account

`POST /api/auth/register` — public — UC-001, FR-001, FR-002, SD-001

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `email` | string | Yes | Valid RFC 5322 address, normalised to lowercase, maximum 254 characters, unique ignoring case |
| `phone_number` | string | Yes | Already E.164, Indonesian numbers written `+62…`; 10 to 14 digits, because the column is 15 characters and holds the plus sign; unique |
| `password` | string | Yes | At least 8 characters and at most 72 **UTF-8 bytes**; must contain at least one letter and one digit; stored with a salted, slow KDF (PBKDF2-SHA256 in the build — see §2.2 of `IMPLEMENTATION-STATUS.md`) |
| `username` | string | Yes | 2 to 150 characters, trimmed, must not be only whitespace, unique ignoring case. The initial display name; editable through E-12 |

There is no role field. Registration never distinguishes Quest Giver from Adventurer (Spec §2.4) and never creates an Admin.

Two boundaries deserve precision (R-19):

- **Password length is byte-based.** The ceiling comes from bcrypt, which hashes at most 72 bytes of input and silently ignores the rest; the build uses PBKDF2, which has no such limit, but the rule is kept so a stored hash can be moved to bcrypt without a password becoming ambiguous. A 60-character password written in multibyte script can encode to more than 72 bytes, and a 72-character limit counted in characters would accept it. The limit is therefore checked on the UTF-8 encoded length: a password whose encoding exceeds 72 bytes is rejected with `400 VALIDATION_ERROR` on `password`, never truncated. The 8-character minimum is checked on characters, because it is a usability floor rather than a cryptographic boundary.
- **`username` replaces the proposed `full_name`.** FR-001 and SD-001 name only email, phone, and password. A display name is still required — every screen that shows a participant needs one, and deriving it from the email local part produces unusable labels — but the build calls it `username`, the same field E-12 edits, rather than introducing a second name that a user would then have to keep in step. `full_name` survives only as a **read-only, derived** field on E-11: the legal name on the approved identity submission, `null` until there is one (§6). It is not accepted here.

Email and phone are account identifiers and are treated as sensitive: neither is exposed to another user (E-13), and the duplicate checks below do not reveal which field matched beyond the code itself. The email is stored lowercased — see the enforcement table below for why that matters to E-02.

**Response `201 Created`** (as built, v1.19 — email OTP verification)

```json
{
  "success": true,
  "message": "User registered successfully",
  "data": {
    "email": "adventurer@example.com",
    "verification_required": true
  }
}
```

The account is created with `is_email_verified = false`. A six-digit numeric
code is generated, stored hashed in the shared cache with a 10-minute TTL, and
emailed through the configured mailer (Resend HTTPS when `RESEND_API_KEY` is set,
console backend locally). No JWT is issued until
the code is confirmed by E-70. `USER.is_email_verified` defaults to `false` for
new rows; accounts that predate this rule were marked verified by the migration
so existing logins keep working.

`account_status` and `verification_status` are reported separately from version 1.1 onward (Spec §4.5).

**Three shapes differ from the pre-build design, and the build is authoritative
(v1.17).** Each is deliberate, not an omission:

- **No tokens.** E-01 issues none; the client confirms the emailed code at E-70
  and receives a session there. That keeps exactly one code path responsible for
  starting a session, so a registration cannot leave a half-created session
  behind. The pre-build example's `access_token` / `refresh_token` pair is not
  returned.
- **No wallet object.** The wallet and its ledger account are still created
  lazily on first use (side effect 2 below), and the response carries only the
  address and the verification flag — the balance is E-14's answer, and
  duplicating it here would be a second source for a number that starts at zero.
- **`xp` is `experience`, and money is a string.** The gamification column is
  `experience` (E-11's shape), and every `Decimal` is serialised as a string, so
  `trust_score` is `"0.00"`, not `0.00`.

**Unverified signup recovery (v1.20).** A duplicate is judged against
**verified** accounts only. An unverified row on the submitted `email` is the
same person finishing a signup whose code never arrived: E-01 updates that
row's `username`, `phone_number` and `password`, issues a fresh code (inside
the 60-second resend cooldown it skips sending — the code already in the inbox
is still valid) and answers the same `201` shape. When the submitted
`username` or `phone_number` is held by a *different* unverified row, that
stale row is deleted first and registration proceeds. An email, username or
phone held by a **verified** account is still refused with `400
VALIDATION_ERROR` on that field, before anything is deleted.

**Validation and errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Any field fails its rules; `details` lists every failure, keyed by field |
| `429` | `RATE_LIMITED` | Registration throttling (`register` scope) |

A duplicate email or phone number is a `400`, not a `409`: the model fields are unique, so the serializer's uniqueness validator rejects them like any other field error and names the field in `details` (`{"email": [...]}` or `{"phone_number": [...]}`). Version 1.14 and earlier listed `EMAIL_ALREADY_REGISTERED` / `PHONE_ALREADY_REGISTERED` here; neither code has ever been raised by this endpoint, and the phone one lost its only other writer when `phone_number` became read-only (§6).

A duplicate `username` is the same refusal with the same shape — `400 VALIDATION_ERROR`, `details.username` — although the column is not unique: uniqueness is the case-insensitive `user_username_ci_unique` constraint, which no DRF field validator can see, so the serializer checks it explicitly. It is deliberately **not** the `409 USERNAME_TAKEN` that `E-12` answers: there the caller is already registered and is choosing a new display name, while here nothing has been created yet and the client is correcting a form field.

**Which of these rules the server enforces (`v1.17`).** The column types express
none of them, so each is a serializer rule rather than a database one:

| Field | Rule the server applies | Refusal |
|---|---|---|
| `username` | 2–150 characters, trimmed, unique ignoring case | `details.username` |
| `email` | Valid address, at most 254 characters, **stored lowercased**, unique ignoring case | `details.email` |
| `phone_number` | `+62` followed by 8–12 digits whose first digit is 2–9; no spaces, no local `0` prefix | `details.phone_number` |
| `password` | At least 8 characters, at most 72 **bytes**, containing a letter and a digit; stored exactly as sent, surrounding spaces included | `details.password` |

Two of those deserve the reason rather than the rule. **Email is normalised and
compared ignoring case** because the column is case-sensitive: without both
halves, `Case@x.com` and `case@x.com` are two accounts a person cannot tell
apart, and `E-02` — which matches `iexact` — would sign into whichever row it
found. **The phone number is refused unless it is already in stored form**
because no other endpoint or screen formats one: a row holding `0812…` is a
contact detail that cannot be dialled, and `phone_number` is read-only after
sign-up (`§6`), so it could never be corrected.

**Side effects (atomic, single transaction)**

1. **One row.** `USER` created with `account_status = active`,
   `verification_status = unverified`, `level = 1`, `experience = 0`,
   `trust_score = 0.00`.
2. **Nothing else, and the design's other rows are created later.** The
   pre-build design created a `WALLET`, a `LEDGER_ACCOUNT` and a
   `USER_GAMIFICATION` row here. The build does not (v1.17):
   - `WALLET` and `LEDGER_ACCOUNT` are created on first use by `wallet_for()` /
     `account_for()` (`apps/wallet/services/ledger.py`), which are
     `get_or_create`. Accounts that predate the wallet still need one, so a lazy
     create covers both populations with one code path; the row appears the first
     time a balance is read or money moves.
   - There is no `USER_GAMIFICATION` table. Level, experience and Trust Score are
     columns on `USER`, and XP history is `XP_TRANSACTION`. `ERD.md` still draws
     `USER_GAMIFICATION`; this is the delta, and the columns are the authority.
3. **No `Session` row and no tokens:** the client calls E-70 with the emailed
   code, which is the only path that issues a session for a new account.
4. **One verification code:** generated with 6 digits, stored hashed in the
   shared cache for 10 minutes, and emailed to the registered address. A
   60-second resend cooldown starts at the same time.
5. **No `USER_VERIFICATION` row exists yet;** `verification_status` is
   `unverified`, so `full_name` reads `null` until an identity submission is
   approved.

### 4.2 E-02 — Log in

`POST /api/auth/login` — public — UC-002, FR-003, SD-002

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `email` | string | Yes | Case-insensitive match |
| `password` | string | Yes | Compared against the bcrypt hash, byte-boundary policy of E-01 applied |

**Response `200 OK` — user variant**

```json
{
  "user": {
    "id": "…",
    "email": "…",
    "phone_number": "+628****7890",
    "full_name": "Rani Puspita",
    "photo_url": null,
    "account_status": "active",
    "verification_status": "verified",
    "level": 3,
    "xp": 20,
    "trust_score": 96.40,
    "completion_rate": 100.00
  },
  "wallet_available_balance": 45000,
  "wallet_ledger_range": { "from_seq": 1040, "to_seq": 1089, "entry_count": 50 },
  "access_token": "…",
  "refresh_token": "…",
  "token_type": "Bearer",
  "expires_in": 3600
}
```

**Response `200 OK` — Admin variant**

An Admin account has no wallet and no gamification record (Spec §2.4), so the response is a distinct shape rather than the same shape with nulls. Version 1.0 promised gamification fields and `wallet_available_balance` to an Admin identity that cannot have either (R-14).

```json
{
  "admin": { "id": "a0c3…", "full_name": "Admin Sari", "role": "admin" },
  "access_token": "…",
  "refresh_token": "…",
  "token_type": "Bearer",
  "expires_in": 3600
}
```

The variant is selected by the account's role, never by a request field. A client that posts an `as_admin` flag is ignored; there is no privilege escalation surface on this endpoint.

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Missing or malformed field |
| `401` | `INVALID_CREDENTIALS` | Email unknown **or** password wrong — deliberately the same code for both (SD-002), so accounts cannot be enumerated |
| `403` | `EMAIL_NOT_VERIFIED` | Credentials match but `is_email_verified = false`. A fresh code is emailed unless the 60-second cooldown is active; the client continues at E-70 |
| `403` | `ACCOUNT_BANNED` | `account_status = banned` (SD-002 "blocked or suspended"; a ban blocks login entirely) |
| `429` | `RATE_LIMITED` | Throttling |

`ACCOUNT_SUSPENDED` is **not** returned by login. A suspended account logs in and receives the user variant; the write gate (§3.5) refuses every transaction, and SD-002's "blocked or suspended" branch is read as the ban case for authentication. Version 1.0 returned `403` here and simultaneously said login was permitted, and its explanation then allowed a suspended account to withdraw earned money, which contradicts Spec §4.5 ("all transactions refused"). Version 1.1 removes both contradictions: suspended means read-only, including withdrawal (R-14).

**Side effects**

1. New `Session` row; failure counter reset for the identifier.
2. Successful login is not written to `AUDIT_LOG` (which records Admin actions and transactions per FR-042); it goes to the authentication log.
3. Five consecutive `INVALID_CREDENTIALS` for one identifier within 15 minutes produce `429` for that identifier even with the correct password. This is the credential-stuffing defence that lets user story 8 stay a simple form without becoming a guessing oracle.
4. When credentials match an unverified account, the response is `403 EMAIL_NOT_VERIFIED` and a fresh code is issued if the resend cooldown is clear.

### 4.3 E-03 — Refresh tokens

`POST /api/auth/refresh` — public (requires the refresh token) — supports the long-lived session implied by user story 8; listed in the IMPL core endpoint table

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `refresh_token` | string | Yes | A valid, unrevoked, unrotated refresh token. This body field is the single exception to the rule that credentials never travel in a body (§3.3 rule 4) |

The endpoint is also the only place where a token is accepted from JSON, and it accepts nothing else: a request carrying `access_token`, `email`, or `user_id` alongside the refresh token is rejected with `400 VALIDATION_ERROR`, so the exception cannot be widened into a general credential channel.

**Response `200 OK`**

```json
{ "access_token": "…", "refresh_token": "…", "token_type": "Bearer", "expires_in": 3600 }
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Token missing |
| `401` | `TOKEN_EXPIRED` | Refresh token past `exp` |
| `401` | `TOKEN_REVOKED` | Session revoked by logout or ban |
| `401` | `REFRESH_REPLAY_DETECTED` | A rotated refresh token was presented again; the entire session is revoked |
| `403` | `ACCOUNT_BANNED` | Account banned since the token was issued; the session is revoked at ban time, so this is the belt-and-braces check |
| `403` | `FORBIDDEN_ROLE` | The refresh token was presented at a path that does not match its `role` claim |

**Side effects** — rotation: the presented token is marked rotated, a new pair is issued under the same `sid`, and `AUDIT_LOG` receives `session.refresh_replay` only in the replay case.

### 4.4 E-04 — Log out

`POST /api/auth/logout` — authenticated (any status) — UC-003, FR-004, SD-003

**Request body** — none required. Optional:

| Field | Type | Required | Rules |
|---|---|---|---|
| `all_devices` | boolean | No, default `false` | `true` revokes every session of the account, not only the current one |

**Response `204 No Content`**

**Errors** — `401 AUTHENTICATION_REQUIRED` or `401 TOKEN_REVOKED` when the token is already invalid. Logout with an already-revoked token is answered `401` rather than `204` so that the client can distinguish "logged out now" from "was already logged out".

**Side effects**

1. The `Session` row identified by `sid` is deleted (or, with `all_devices`, all sessions of the account).
2. Every access and refresh token bound to that `sid` becomes unusable immediately, because `sid` is checked against the session table on every request.
3. No audit entry (logout is not an Admin action and moves no money).

---

### 4.5 E-70 — Verify email OTP

`POST /api/v1/auth/verify-otp/` — public — email verification

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `email` | string | Yes | The registered address; matched case-insensitively |
| `code` | string | Yes | Six-digit numeric OTP emailed at registration or by E-71 |

**Response `200 OK`** — same shape as E-02's user variant

```json
{
  "success": true,
  "message": "Email verified successfully",
  "data": {
    "user": { "id": "…", "email": "…" },
    "tokens": { "access": "…", "refresh": "…" }
  }
}
```

A valid code sets `USER.is_email_verified = true`, deletes the code, and issues
an access/refresh pair.

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Missing or malformed `email` / `code` field |
| `400` | `OTP_INVALID` | Wrong code, malformed code, unknown address, or the code was burned by 5 wrong guesses |
| `400` | `OTP_EXPIRED` | No code on file, or the 10-minute TTL has elapsed |
| `429` | `RATE_LIMITED` | `otp-verify` throttling |

**Side effects**

1. The code record is deleted from the cache (single-use).
2. `USER.is_email_verified = true`.
3. The 60-second resend cooldown is cleared.
4. Access and refresh JWTs are returned; no session row is created beyond the
   existing token model.

### 4.6 E-71 — Resend email OTP

`POST /api/v1/auth/resend-otp/` — public

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `email` | string | Yes | Valid email address |

**Response `200 OK`**

```json
{
  "success": true,
  "message": "If the account needs verification, a new code has been sent."
}
```

The response is deliberately identical for unknown addresses and already-verified
accounts, so the endpoint cannot be used to enumerate accounts.

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Missing or malformed `email` |
| `429` | `OTP_COOLDOWN` | A code was issued for this address less than 60 seconds ago |
| `429` | `RATE_LIMITED` | `otp-resend` throttling |

**Side effects** — for an unverified account, a fresh six-digit code replaces the
previous one in the cache (10-minute TTL), is emailed, and restarts the
60-second cooldown.

---

## 5. Identity Verification

Actor overview: the account submits and reads its own submission; only an Admin reviews. Spec §4.2 and §4.5; SD-019. KTP is the only accepted document (Spec §14 item 7). SD-019 version 2.0 was aligned to this rule and no longer mentions any other document type.

### 5.1 E-05 — Submit a verification document

`POST /api/users/me/verification` — authenticated account owner — FR (identity verification, unnumbered), SD-019

**Content type:** `multipart/form-data`

| Part | Type | Required | Rules |
|---|---|---|---|
| `document_type` | string | Yes | Must be exactly `ktp`; any other value is `400 UNSUPPORTED_DOCUMENT_TYPE` |
| `file` | binary | Yes | JPEG/PNG/WebP, ≤ 5 MB, ≥ 640 × 480 (§3.11) |

**Response `201 Created`**

```json
{
  "verification": {
    "id": "c1a7e5d2-4f63-4a90-8d21-3f7b9c6a2e14",
    "document_type": "ktp",
    "status": "pending",
    "submitted_at": "2026-10-20T07:20:00Z",
    "reviewed_at": null,
    "rejection_reason": null,
    "reviewed_by": null,
    "document_state": "retained"
  },
  "verification_status": "pending_review",
  "account_status": "active"
}
```

`account_status` is returned unchanged. Submitting a document never writes a sanction field and never sets `account_status` to a verification value (R-05).

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Missing part |
| `400` | `UNSUPPORTED_DOCUMENT_TYPE` | `document_type` not `ktp` |
| `403` | `ACCOUNT_SUSPENDED` | Suspended accounts cannot submit; submission is a write (§3.5) |
| `403` | `ACCOUNT_BANNED` | Banned accounts cannot authenticate at all |
| `409` | `ALREADY_VERIFIED` | `verification_status = verified` |
| `409` | `VERIFICATION_ALREADY_PENDING` | A `pending_review` submission exists. A `rejected` submission does not block resubmission (Spec §4.5); a pending one is **not replaced**, because replacing the document under review would erase the record an Admin is judging (§3.5 rule 5) |
| `413` | `FILE_TOO_LARGE` | File above the size ceiling |
| `415` | `UNSUPPORTED_FILE_TYPE` | Type not accepted, or the image cannot be decoded |
| `429` | `RATE_LIMITED` | 3 submissions per 24 hours per account |

**Side effects**

1. `USER_VERIFICATION` row with `status = pending`, `object_key` pointing at the private object, `submitted_at` set.
2. `USER.verification_status = pending_review`. `USER.account_status` is untouched.
3. Notification `verification_pending` is **not** sent to the user; the submission response already tells them. No Admin push is sent either — Admins poll the queue (E-07).

**Privacy rules applied here**

- The object is written with no public ACL and no public URL.
- The object key is never returned to the submitter; only the submission metadata is.
- The file is not passed to AI moderation (§3.13).
- The submission is subject to the retention policy in §5.7 from the moment the object is written, not from the moment it is reviewed.

### 5.2 E-06 — Read my verification status

`GET /api/users/me/verification` — authenticated account owner — SD-019, user stories 5 and 6

**Response `200 OK`**

```json
{
  "verification_status": "rejected",
  "account_status": "active",
  "can_resubmit": true,
  "latest": {
    "id": "c1a7e5d2-4f63-4a90-8d21-3f7b9c6a2e14",
    "document_type": "ktp",
    "status": "rejected",
    "submitted_at": "2026-10-20T07:20:00Z",
    "reviewed_at": "2026-10-20T09:02:00Z",
    "rejection_reason": "The photograph is blurred and the identity number is unreadable.",
    "document_state": "retained"
  },
  "retention": {
    "decision_status": "locked",
    "policy": "retain_after_decision",
    "presigned_url_ttl_seconds": 600,
    "pending_max_age_hours": 168,
    "metadata_retained": ["document_type", "status", "submitted_at", "reviewed_at", "reviewed_by", "rejection_reason"]
  },
  "history": [
    { "id": "…", "status": "rejected", "submitted_at": "2026-10-20T07:20:00Z", "reviewed_at": "2026-10-20T09:02:00Z", "document_state": "retained" }
  ]
}
```

`latest` is `null` when nothing was ever submitted. `history` is ordered newest first and is bounded at 10 entries. `rejection_reason` is present only for `rejected`. `document_state` remains `retained` after the decision under the MVP retention policy; metadata and the private object remain available to the authorized reviewer (§5.7).

**Errors** — `401 AUTHENTICATION_REQUIRED`. A suspended account may call this endpoint: reading one's own verification state is not a transaction.

### 5.3 E-07 — Admin: verification review queue

`GET /api/admin/verifications` — Admin only — SD-019, user story 60

**Query parameters**

| Parameter | Type | Default | Rules |
|---|---|---|---|
| `status` | enum list | `pending` | `pending`, `approved`, `rejected` |
| `claimed` | boolean | — | `true` returns only submissions claimed by the calling Admin; `false` returns only unclaimed submissions |
| `submitted_from` | ISO 8601 date-time | — | Inclusive lower bound on `submitted_at` |
| `submitted_to` | ISO 8601 date-time | — | Inclusive upper bound |
| `sort` | enum | `submitted_at` | `submitted_at` (oldest first, so the queue is worked in order), `-submitted_at` |
| `page`, `page_size` | integer | 1, 20 | Page-number pagination |

**Response `200 OK`** (page-number envelope)

```json
{
  "count": 12,
  "page": 1,
  "page_size": 20,
  "total_pages": 1,
  "results": [
    {
      "id": "c1a7e5d2-4f63-4a90-8d21-3f7b9c6a2e14",
      "status": "pending",
      "submitted_at": "2026-10-20T07:20:00Z",
      "claimed_by": null,
      "claimed_at": null,
      "document_state": "retained",
      "user": {
        "id": "9f2c7a10-3d51-4d8e-9a51-6a0c1f2b7d13",
        "full_name": "Rani Puspita",
        "email": "adventurer@example.com",
        "account_status": "active",
        "verification_status": "pending_review",
        "previous_submissions": 0
      }
    }
  ]
}
```

The queue never contains the document image. That requires E-08, which returns a short-lived signed URL; this separation means a queue listing cannot be scraped for identity documents.

`claimed_by` is the reviewer authorization mechanism (R-10): an Admin gains access to a document only by claiming the submission (E-63), and the claim is visible here so that two reviewers do not judge one submission in parallel.

**Errors** — `401 AUTHENTICATION_REQUIRED`, `403 FORBIDDEN_ROLE`.

**Audit** — no audit entry; reads are not moderation actions.

### 5.4 E-08 — Admin: read one verification submission

`GET /api/admin/verifications/{id}` — Admin only, and only the Admin holding the review claim (E-63) — SD-019

**Response `200 OK`**

```json
{
  "id": "c1a7e5d2-4f63-4a90-8d21-3f7b9c6a2e14",
  "status": "pending",
  "document_type": "ktp",
  "submitted_at": "2026-10-20T07:20:00Z",
  "reviewed_at": null,
  "rejection_reason": null,
  "document_state": "retained",
  "document_url": "https://storage.example.com/ktp/9f2c…/c1a7….jpg?X-Amz-Signature=…",
  "document_url_expires_at": "2026-10-20T10:10:00Z",
  "claimed_by": { "id": "a0c3…", "full_name": "Admin Sari" },
  "user": {
    "id": "9f2c7a10-3d51-4d8e-9a51-6a0c1f2b7d13",
    "full_name": "Rani Puspita",
    "email": "adventurer@example.com",
    "phone_number": "+628****7890",
    "account_status": "active",
    "verification_status": "pending_review",
    "registered_at": "2026-10-18T11:02:00Z",
    "completed_quests": 0
  },
  "retention": {
    "decision_status": "locked",
    "policy": "retain_after_decision",
    "presigned_url_ttl_seconds": 600,
    "pending_max_age_hours": 168,
    "metadata_retained": ["document_type", "status", "submitted_at", "reviewed_at", "reviewed_by", "rejection_reason"]
  }
}
```

`document_url` is a signed URL valid for 10 minutes and is the **only** route to a KTP image in the whole API. It is issued only when three conditions hold at the same moment, re-checked in one query: the caller holds an Admin token; the caller holds the review claim on **this** submission; and the object still exists (`document_state = retained`). A role check alone is not reviewer authorization, and version 1.0 defined only the role check (R-10).

After the decision, the endpoint returns the metadata and the private object remains available to the authorized reviewing Admin under the locked MVP retention policy. A future policy may introduce a purge date; until then `document_state` remains `retained`. The signed URL is never written to logs.

**Errors** — `401`, `403 FORBIDDEN_ROLE`, `403 REVIEW_NOT_CLAIMED` (the caller is an Admin but holds no claim on this submission; the claim is taken with E-63), `404 RESOURCE_NOT_FOUND`.

**Audit** — every issuance of a KTP signed URL writes `AUDIT_LOG` with `action = "ktp_document_viewed"`, `object_type = "user_verification"`, `object_id`. The URL itself is never written to the log, the audit metadata, a notification, or an error message (R-10). Issuance after purge writes nothing, because nothing was issued.

### 5.5 E-09 — Admin: approve a submission

`POST /api/admin/verifications/{id}/approve` — Admin only, holding the review claim — SD-019, user story 61

**Request body** — none.

**Response `200 OK`**

```json
{
  "verification": { "id": "c1a7…", "status": "approved", "reviewed_at": "2026-10-20T09:02:00Z", "reviewed_by": "a0c3…", "document_state": "retained" },
  "user": { "id": "9f2c…", "account_status": "active", "verification_status": "verified" },
  "sanction_unchanged": true
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `403` | `FORBIDDEN_ROLE` | Not an Admin |
| `403` | `REVIEW_NOT_CLAIMED` | The caller does not hold the claim on this submission |
| `404` | `RESOURCE_NOT_FOUND` | No such submission |
| `409` | `INVALID_STATE` | Submission already `approved` or `rejected` |

**Side effects (single transaction)** — the transaction locks the submission row and the `USER` row, and re-reads both before writing (R-05):

1. `USER_VERIFICATION.status = approved`, `reviewed_by`, `reviewed_at`, and the claim is released. The object stays `document_state = retained`; approval does not delete the document (§5.7).
2. `USER.verification_status = verified` **only**. `USER.account_status` is not read into the write at all, so it cannot be overwritten by accident.
3. `AUDIT_LOG`: `action = "verification_approved"`, `object_type = "user_verification"`, metadata records `verification_status_before`, `verification_status_after`, and `account_status` unchanged.
4. `MODERATION_ACTION`: `action = "verification_approved"`.
5. Notification `verification_approved` to the user (user story 74, SD-019 "transaction access opened"). For a suspended account the notification text states that the identity was approved and that the suspension remains in force, because "transaction access opened" would be false.

**Approval never clears a sanction.** If the account is `suspended`, the approval stands and transaction access stays blocked by §3.5. If the account is `banned`, the approval also stands for the record, but the account cannot log in; the response reports `account_status: "banned"` and `sanction_unchanged: true`. Lifting the sanction is a separate action (E-64) with its own reason, its own audit row, and its own notification (`sanction_lifted`). There is no request field on this endpoint that can request a lift, which is what prevents an approval from becoming an undocumented un-ban.

### 5.6 E-10 — Admin: reject a submission

`POST /api/admin/verifications/{id}/reject` — Admin only, holding the review claim — SD-019, user story 61

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `rejection_reason` | string | Yes | 10 to 500 characters, plain text, shown verbatim to the user |

**Response `200 OK`**

```json
{
  "verification": { "id": "c1a7…", "status": "rejected", "rejection_reason": "The photograph is blurred and the identity number is unreadable.", "reviewed_at": "2026-10-20T09:02:00Z", "document_state": "retained" },
  "user": { "id": "9f2c…", "account_status": "active", "verification_status": "rejected", "can_resubmit": true },
  "sanction_unchanged": true
}
```

**Errors** — `400 VALIDATION_ERROR` (reason absent or too short), `403 FORBIDDEN_ROLE`, `403 REVIEW_NOT_CLAIMED`, `404 RESOURCE_NOT_FOUND`, `409 INVALID_STATE`.

**Side effects**

1. `USER_VERIFICATION.status = rejected` plus the reason, reviewer, timestamp; the claim is released.
2. `USER.verification_status = rejected`. The account is not deleted and keeps its history; `account_status` is untouched (Spec §4.5, user story 7). Version 1.0 wrote `unverified` here, which erased the distinction between "never submitted" and "submitted and rejected"; version 1.1 keeps `rejected` (R-05).
3. `MODERATION_ACTION`: `action = "verification_rejected"`.
4. `AUDIT_LOG`: `action = "verification_rejected"` with the reason category and `verification_status_before` / `after`.
5. Notification `verification_rejected` carrying the reason (SD-019, user story 74).
6. The object is **retained** under the locked retention policy (§5.7). No purge runs at decision time; the document stays in private storage and remains reachable only through a claim-scoped signed URL.

### 5.7 KTP retention policy — locked

The lecturer approved retaining the identity document after the verification decision, for identity accountability and later review. The policy is therefore **locked**: no purge is triggered by approving or rejecting a submission. Version 1.0 specified only a 10-minute signed URL, which limits a link rather than a document (R-10); version 1.4 made the policy configurable; version 1.10 fixes its value.

The policy object (returned as `retention` by E-06 and E-08):

| Field | Type | Value in version 1.10 | Meaning |
|---|---|---|---|
| `decision_status` | enum | `locked` | The retention decision is final for the MVP |
| `policy` | enum | `retain_after_decision` | The object remains in private storage after approval or rejection |
| `pending_max_age_hours` | integer | `168` (7 days) | Maximum age of an undecided submission before it is escalated to the Admin queue and, if still undecided at twice this age, expired with a notification |
| `presigned_url_ttl_seconds` | integer | `600` | Short-lived URL for the claiming reviewer |
| `metadata_retained` | array | `document_type`, `status`, `submitted_at`, `reviewed_at`, `reviewed_by`, `rejection_reason` | The minimum record that accompanies the object, needed for audit and for E-06 |
| `orphan_upload_max_age_hours` | integer | `24` | An object written without a committed row is deleted within this bound |
| `document_state` | enum | `retained` | Reported per submission. `purged` is reserved for a future retention schedule and is never produced by the MVP |

Rules (normative):

1. A verification decision does **not** delete the object. `document_state` stays `retained` after approval or rejection, and `object_key` stays populated.
2. No purge job runs against a decided submission in the MVP. A future retention schedule requires a separate owner decision and would be introduced as a new policy value, not by changing this rule.
3. Orphan objects (written, row not committed) are still deleted by the compensating job within `orphan_upload_max_age_hours` (§3.11 step 5). An orphan is not a submission and is not covered by the retention policy.
4. Signed URLs are never logged, never cached in a CDN, never embedded in a notification payload, and never returned to a non-claiming principal. An identity image is not cached by the API beyond the request that streams the signed URL.
5. Access remains claim-scoped: only the Admin holding the review claim on that submission may obtain a signed URL (E-08), and every issuance writes `ktp_document_viewed` to the audit log.
6. `pending_max_age_hours` governs queue hygiene, not storage: it escalates an undecided submission, and it never deletes a document.

---

## 6. Profile

Actor: the account owner. Public reads are limited to what another participant legitimately needs in order to decide on an application.

### 6.1 E-11 — Read my profile

`GET /api/users/me` — authenticated — UC-004, FR-005

**Response `200 OK`** — as built (`v1.13`)

```json
{
  "id": "9f2c7a10-3d51-4d8e-9a51-6a0c1f2b7d13",
  "username": "adventurer",
  "email": "adventurer@example.com",
  "phone_number": "+6281234567890",
  "full_name": "Rani Puspita",
  "photo_url": "https://storage.example.com/questly-avatar/avatar/9f2c….jpg?X-Amz-Signature=…",
  "bio": "Runs errands around Balikpapan on weekends.",
  "social_media": "@adventurer",
  "role": "user",
  "account_status": "active",
  "verification_status": "verified",
  "level": 3,
  "experience": 120,
  "trust_score": "87.40",
  "created_at": "2026-10-18T11:02:00Z",
  "updated_at": "2026-12-14T09:00:00Z"
}
```

`photo_url` is null until a photo is uploaded; when present it is a signed URL valid for 10 minutes and is reissued on every read (E-68). `full_name` is derived from the newest approved identity submission — the same row the withdrawal name-match rule reads — and is null for an account with no approved submission on file (a seeded account) or no verification at all. It is never invented.

Gamification figures (level, experience, trust score) appear on E-11 as cached columns; the authoritative, recomputed values are on E-52.

### 6.2 E-12 — Update my profile

`PATCH /api/users/me` (partial) or `PUT /api/users/me` (full) — authenticated — UC-004, FR-005, SD-004

**Content type:** `application/json`. The photo is not part of this body; it has its own endpoint (E-68).

| Field | Type | Required | Rules |
|---|---|---|---|
| `username` | string | No | 2 to 150 characters, trimmed, **unique case-insensitively**. This is the public display name on quest cards and applicant lists |
| `bio` | string | No | ≤ 160 characters, may be empty |
| `social_media` | string | No | ≤ 100 characters, one handle or URL, may be empty |

`email` and `phone_number` are **not** updatable: both are login/contact identifiers, and changing either without a verification step would be an account takeover path — no SMS provider exists in this build. `full_name` is not updatable because it comes from an identity review. `photo_url` and `avatar_key` are not fields a client may write; the photo is E-68. Any of them in the body returns `400 VALIDATION_ERROR` with that field's `"is read-only"` issue rather than being silently dropped.

**Response `200 OK`** — the same body as E-11.

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Any field fails; includes an attempt to change `email`, `phone_number` or `full_name` |
| `409` | `USERNAME_TAKEN` | Username belongs to another account, compared case-insensitively |

**Side effects** — `USER` row updated. A concurrent claim of the same username lands on the database's case-insensitive constraint and answers the same `409`, not a `500`.

### 6.3 E-13 — Read another user's public profile

`GET /api/users/{id}` — authenticated — read-only view used by the applicant list (SD-010) and by the report form (SD-020)

**Response `200 OK`**

```json
{
  "id": "9f2c…",
  "username": "adventurer",
  "photo_url": "https://…signed…",
  "bio": "Runs errands around Balikpapan on weekends.",
  "social_media": "@adventurer",
  "level": 3,
  "trust_score": "87.40",
  "created_at": "2026-10-18T11:02:00Z"
}
```

Deliberately absent: `email`, `phone_number`, `full_name`, `account_status`, `verification_status`, wallet figures, and any location. Avatar, bio and one social handle are present because they are what an applicant list is for — deciding who to accept; the rest is identifier or moderation state.

**Errors** — `401`, `404 RESOURCE_NOT_FOUND` (including when `{id}` is the caller's own id — use E-11 instead).

### 6.4 E-68 — Upload or remove my avatar

`POST /api/v1/users/me/avatar/` — multipart `file` — and `DELETE /api/v1/users/me/avatar/` — authenticated

**Rules.** The bytes decide, not the filename or the declared type: JPEG, PNG and WebP only, ≤ 5 MB (`AVATAR_MAX_BYTES`), at least 96 × 96 (`AVATAR_MIN_WIDTH`/`AVATAR_MIN_HEIGHT`), and at most 20 megapixels decoded. The image is re-encoded from its pixels, which strips EXIF — a phone photo carries the coordinates of where it was taken. The key is generated by the server per upload, so a cached signed URL cannot serve the previous photo.

**Response `200 OK`** — the whole E-11 body, with `photo_url` set (`POST`) or null (`DELETE`).

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | No file, or an empty one |
| `413` | `DOCUMENT_TOO_LARGE` | Above `AVATAR_MAX_BYTES` |
| `415` | `DOCUMENT_FORMAT_UNSUPPORTED` | Not JPEG, PNG or WebP |
| `415` | `DOCUMENT_UNREADABLE` | The bytes do not decode |
| `415` | `DOCUMENT_TOO_SMALL` | Below `AVATAR_MIN_WIDTH` × `AVATAR_MIN_HEIGHT` |
| `415` | `DOCUMENT_UNPROCESSABLE` | Above 20 megapixels decoded |
| `503` | `STORAGE_UNAVAILABLE` | Object storage is unreachable |

**Side effects** — the previous object is deleted only after the row's new key commits, so a failed upload leaves the old photo intact. `DELETE` on an account with no photo is a `200` no-op.

### 6.5 E-69 — Deactivate my account

`DELETE /api/v1/users/me/` — authenticated

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `password` | string | Yes | Re-checked server-side; a session token is not proof of identity |

**Response `200 OK`**

```json
{ "account_status": "deactivated" }
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | `password` missing |
| `403` | `INVALID_CREDENTIALS` | Password does not match |
| `409` | `ACCOUNT_HAS_ACTIVE_QUESTS` | A quest is `open`/`applied`/`accepted`/`in_progress` as giver, or `accepted`/`in_progress` as the assigned Adventurer |
| `409` | `ACCOUNT_HAS_PENDING_WITHDRAWAL` | A payout is still `processing` |

**It is deactivation, not deletion.** The `USER` row is kept because quests (`PROTECT`), ledger postings, audit entries and the five-year identity-document retention all reference it. `account_status` becomes `deactivated`, which both `POST /auth/login/` and `UserJWTAuthentication` refuse — so the session ends immediately, not when the access token expires. There is no endpoint to reverse it; reopening a closed account is a support decision, not a client action.

---

## 7. Wallet

Actor: the wallet owner. All amounts are whole rupiah.

Money is recorded in a **double-entry ledger** (Spec §5.2.1, ERD View 2). `WALLET` is an identity record with no balance column; `LEDGER_TRANSACTION` is the journal header for one business event and carries a unique idempotency key; `LEDGER_ENTRY` is one line of that event, either a debit or a credit. Every transaction balances, and every balance in this section is derived by summing entries for an account:

- `USER_AVAILABLE:<user_id>` — money the user may spend or withdraw.
- `USER_ESCROW:<quest_id>` — money held for one quest, and the source of the Quest Giver's `held_balance`.
- `PLATFORM_COMMISSION` — accumulated platform revenue.
- `WITHDRAWAL_CLEARING` — money in flight to a bank account.
- `EXTERNAL_GATEWAY` — the boundary account for money entering or leaving the platform.

Version 1.0 kept a mutable balance column and simultaneously required a ledger conservation identity. The two could not both hold: after a 60 000 top-up and a 50 000 hold, its ledger nets to 10 000 while its balances sum to 60 000 (R-01). Version 1.1 removes the column entirely, so the question "which number is authoritative?" has one answer: the entries.

Every response that reports a balance also reports the ledger window it was aggregated from, as `ledger_range`:

```json
"ledger_range": { "from_seq": 1040, "to_seq": 1112, "entry_count": 73 }
```

`from_seq` and `to_seq` are the lowest and highest `LEDGER_ENTRY.seq` included, or `null` when the account has no entries. `ledger_range` is present on E-01, E-14, E-18, E-22, E-25, E-36, E-20's internal effect, and on each E-15 row as a per-row running range. Version 1.0 promised this range globally and then omitted it from E-14, which is corrected here (R-17).

### 7.1 E-14 — Read my wallet

`GET /api/wallet` — authenticated — UC-005, UC-006, user stories 16 and 17

**Response `200 OK`**

```json
{
  "id": "4b8f1c92-77de-4a2b-b0c1-2e5d9f3a6c48",
  "currency": "IDR",
  "available_balance": 45000,
  "held_balance": 50000,
  "total_balance": 95000,
  "clearing_balance": 0,
  "available_ledger_range": { "from_seq": 1040, "to_seq": 1112, "entry_count": 73 },
  "held_ledger_range": { "from_seq": 1061, "to_seq": 1062, "entry_count": 2 },
  "held_breakdown": [
    { "quest_id": "e77a…", "quest_title": "Buy medicine at the pharmacy", "amount": 50000, "escrow_account": "USER_ESCROW:e77a…", "held_at": "2026-10-19T14:00:00Z", "escrow_status": "held" }
  ],
  "held_breakdown_truncated": false,
  "updated_at": "2026-10-20T07:15:00Z"
}
```

Derivation, stated so that a client or a test can reproduce every number:

- `available_balance` = total credits minus total debits on `USER_AVAILABLE:<caller>`.
- `held_balance` = total credits minus total debits on every `USER_ESCROW:<quest>` for quests whose `ESCROW_HOLD.status = held` and whose Quest Giver is the caller. A released or refunded quest contributes zero, because its escrow account was debited back to zero.
- `clearing_balance` = the caller's share of `WITHDRAWAL_CLEARING`, that is, the sum of withdrawals in `reserved`, `submitted`, or `unknown`. It is shown separately rather than added to `total_balance`, because it is neither spendable nor held for a quest.
- `total_balance` = `available_balance + held_balance`. It is provided so the client does not have to add two values and risk a display inconsistency (user story 17).
- `updated_at` is the timestamp of the newest entry that determines any of the three figures.

`held_breakdown` lists one item per held quest and is capped at 100 items; when the cap is reached, `held_breakdown_truncated` is `true` and the totals remain exact (§3.7 rule 7).

**Errors** — `401 AUTHENTICATION_REQUIRED`. `403 ACCOUNT_SUSPENDED` does **not** apply to this read (§3.5): a suspended account must be able to see the money it already earned.

### 7.2 E-15 — Read my wallet ledger

`GET /api/wallet/transactions` — authenticated — user story 16, ERD `LEDGER_ENTRY`

**Query parameters**

| Parameter | Type | Default | Rules |
|---|---|---|---|
| `event_type` | enum list | all | `top_up`, `escrow_hold`, `escrow_release`, `tip`, `commission`, `escrow_refund`, `withdrawal_reserve`, `withdrawal_settle`, `withdrawal_reversal` |
| `direction` | enum | all | `debit`, `credit`, from the point of view of the caller's account |
| `account_code` | string | all | `USER_AVAILABLE:<caller>` or `USER_ESCROW:<quest>` for a quest the caller owns; any other value returns `403 FORBIDDEN_RESOURCE` |
| `quest_id` | UUID | — | Only rows whose transaction references that quest |
| `created_from`, `created_to` | ISO 8601 date-time | — | Inclusive bounds |
| `cursor`, `limit` | — | — | Cursor pagination, newest first by `seq` |

**Response `200 OK`**

```json
{
  "results": [
    {
      "id": "5e1b…",
      "transaction_id": "9c02…",
      "event_type": "escrow_release",
      "direction": "credit",
      "amount": 45000,
      "currency": "IDR",
      "account_code": "USER_AVAILABLE:9f2c…",
      "balance_after": 45000,
      "ledger_range": { "from_seq": 1040, "to_seq": 1163, "entry_count": 74 },
      "quest_id": "e77a…",
      "reference_type": "quest",
      "reference_id": "e77a…",
      "description": "Payment released for quest “Buy medicine at the pharmacy” (90 percent of IDR 50,000)",
      "created_at": "2026-10-20T07:15:00Z"
    }
  ],
  "next_cursor": null,
  "has_more": false
}
```

`id` is the `LEDGER_ENTRY` id, not the transaction id: one transaction can produce two lines (a release credits the Adventurer and the platform), and a Ledger screen that showed one line per transaction would hide the split. `transaction_id` groups the lines of one event.

`balance_after` is the account balance after this entry, computed from the entries up to and including this one. `description` is a server-rendered English sentence; clients must not parse it.

**Errors** — `400 VALIDATION_ERROR` (bad enum, malformed UUID, reversed range), `400 INVALID_CURSOR`, `401`, `403 FORBIDDEN_RESOURCE` (an `account_code` that is not the caller's).

### 7.3 E-16 — Request a top-up

`POST /api/wallet/topup` — authenticated, `verification_status = verified`, `account_status = active` — UC-005, FR-006, SD-005

**Headers** — `Idempotency-Key` required. A missing header returns `400 VALIDATION_ERROR`, because a top-up is an external side effect and an unguarded retry can create two payment instructions.

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `amount` | integer | Yes | 10 000 to 10 000 000 rupiah, whole rupiah only |
| `payment_method` | enum | Yes | `qris`, `bank_transfer`, `ewallet` (gateway sandbox channels) |

**Response `201 Created`**

```json
{
  "payment": {
    "id": "b91d…",
    "status": "pending",
    "amount": 50000,
    "currency": "IDR",
    "payment_method": "qris",
    "gateway_reference": "gw:QRIS-9f2c7a10-20261020-0001",
    "expires_at": "2026-10-20T08:15:00Z",
    "created_at": "2026-10-20T07:15:00Z",
    "event_seq": 0
  },
  "payment_instructions": {
    "type": "qris",
    "qr_string": "00020101021226670016COM.NOBUBANK.WWW…",
    "deep_link": null,
    "display_text": "Scan the QR code with any Indonesian banking or e-wallet application."
  }
}
```

The wallet balance is **not** changed by this call. Money moves only when the gateway confirms settlement (§8), which is what makes user story 14 ("balance increases automatically after payment succeeds") and user story 15 ("not twice") both true.

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Amount out of range, not whole rupiah, unknown method, or `Idempotency-Key` absent |
| `403` | `ACCOUNT_NOT_VERIFIED` | `verification_status` is not `verified` |
| `403` | `ACCOUNT_SUSPENDED` | `account_status = suspended` |
| `409` | `IDEMPOTENCY_KEY_REUSED` | Same key, different body |
| `409` | `IDEMPOTENCY_IN_PROGRESS` | Same key, an identical request is still executing |
| `429` | `RATE_LIMITED` | 5 per hour |
| `503` | `DEPENDENCY_UNAVAILABLE` | Gateway returned no payment instructions; no payment row is left in a usable state |

**Side effects**

1. `IDEMPOTENCY_RECORD` row `wallet.topup` / caller / key, state `in_progress`, written **before** the gateway call. This is what gives a pending top-up a durable identity even though no ledger row exists yet.
2. `PAYMENT_TRANSACTION` row with `status = pending` and a generated unique `gateway_reference` prefixed `gw:`.
3. No `LEDGER_TRANSACTION`, no `LEDGER_ENTRY`, and no balance change.
4. On success the operation record becomes `completed` with the stored response; a retry replays it (§3.9 rule 4).

### 7.4 E-17 — Read one top-up payment

`GET /api/wallet/topup/{id}` — authenticated owner — supports the polling that replaces push in the MVP (IMPL: "Polling, not WebSocket")

**Response `200 OK`** — the `payment` object of E-16, plus:

| Field | Meaning |
|---|---|
| `paid_at` | Settlement time reported by the gateway, `null` until settled |
| `settlement_state` | `unsettled`, `settled`, `late_settled`, `reconciling` |
| `balance_after` | Present only when `status = paid`; the caller's available balance after the top-up entry |
| `ledger_range` | The ledger window that produced `balance_after` |
| `event_seq` | Sequence of the newest gateway event applied to this payment, `0` before any event. This is the polling watermark (§3.10.1) |

`settlement_state` is what stops a client from equating "our record says paid" with "the gateway says settled". `late_settled` means the gateway confirmed a payment whose local instruction had already expired; the payment is settled financially and the ledger is posted with `late_settlement = true` metadata, while the client shows the funds (R-03).

**Errors** — `401`, `404 RESOURCE_NOT_FOUND` (another user's payment is indistinguishable from a missing one).

**Polling guidance** — clients poll every 3 to 5 seconds while the payment screen is open, pass `after_seq`, and stop on `settled`, `late_settled`, `failed`, or `expired`.

### 7.5 E-18 — Request a withdrawal

`POST /api/v1/wallet/withdrawals/` — authenticated, `verification_status = verified`, `account_status = active` — UC-006, FR-011, SD-006

**Request body** *(v1.12: the destination is a saved account, not inline fields)*

| Field | Type | Required | Rules |
|---|---|---|---|
| `amount` | integer | Yes | ≥ `WITHDRAWAL_MIN_AMOUNT` (10 000) and ≤ `WITHDRAWAL_MAX_AMOUNT` (10 000 000); whole rupiah; the total debited is `amount + WITHDRAWAL_FEE` |
| `bank_account_id` | uuid | Yes | A saved account owned by the caller (§25.6.1) |

**Why `bank_account_id` and not `bank_code`/`account_number`/`account_holder_name`.**
v1.11 accepted the destination inline. That lets a caller move money to an account
nobody ever checked — and the holder-name rule ("must match the destination
account") is unenforceable when the caller supplies both the name and the account
in the same request. The implementation saves the destination once
(`POST /api/v1/wallet/bank-accounts/`), checks the holder name against the
**verified legal name** at save time, and then names it by id. The withdrawal row
**copies** the destination, so the history of money already sent cannot be
rewritten by editing or deleting a saved account.

**Idempotency.** A retry that reuses the same `amount` while an equivalent payout
is already in flight returns the existing row with `200` rather than creating a
second payout. The ledger's `withdrawal_reserve:{id}` key is the authority, so two
concurrent requests cannot both reserve.

**Response `202 Accepted`**

```json
{
  "withdrawal": {
    "id": "d20f…",
    "amount": 45000,
    "currency": "IDR",
    "status": "reserved",
    "provider_reference": null,
    "destination": { "bank_code": "BCA", "account_number": "••••••1234", "account_holder_name": "Rani Puspita" },
    "requested_at": "2026-10-20T07:30:00Z",
    "state_history": [ { "state": "requested", "at": "2026-10-20T07:30:00Z" }, { "state": "reserved", "at": "2026-10-20T07:30:00Z" } ]
  },
  "wallet": {
    "available_balance": 0,
    "held_balance": 0,
    "clearing_balance": 45000,
    "ledger_range": { "from_seq": 1040, "to_seq": 1164, "entry_count": 75 }
  }
}
```

`account_number` is masked to the last four digits in every response and in the audit log.

**Withdrawal state machine (normative, Spec §5.2.2)**

| State | Entered when | Ledger position | Spendable? | Terminal? |
|---|---|---|---|---|
| `requested` | Request accepted, before the reserve is posted | `USER_AVAILABLE` unchanged | Yes, briefly; the reserve is posted in the same transaction, so this state is not observable after commit | No |
| `reserved` | Reserve posted, before the gateway call | `USER_AVAILABLE` debited, `WITHDRAWAL_CLEARING` credited | No | No |
| `submitted` | Gateway accepted the instruction and returned a `provider_reference` | Unchanged from `reserved` | No | No |
| `settled` | Gateway confirmed the transfer | `WITHDRAWAL_CLEARING` debited, `EXTERNAL_GATEWAY` credited | No | Yes |
| `failed` | Gateway returned a **definite** rejection | Reversal posted: `WITHDRAWAL_CLEARING` debited, `USER_AVAILABLE` credited | Yes, restored | Yes |
| `unknown` | Timeout, transport failure, or an unreadable response | Unchanged from `reserved`/`submitted`; funds stay in clearing | No | No |

Rules:

1. `reserved` is entered before the gateway is called, inside the same transaction as the balance check, with `select_for_update()` on the ledger accounts. The same balance therefore cannot be withdrawn twice (R-02).
2. A definite rejection moves the request to `failed` and posts `withdrawal_reversal`. Exactly one reversal can exist per withdrawal, enforced by the ledger idempotency key `<...>:withdrawal_reversal:<withdrawal_id>`.
3. A timeout or unreadable response moves the request to `unknown`. **Funds are never returned automatically**, because the platform cannot distinguish a failed payout from a lost response. Version 1.0 reversed the debit on any failure, which could refund a payout the bank had already made.
4. `unknown` is resolved only by a payout callback (§8.3) or by Admin reconciliation (E-66), both of which write the terminal state and the corresponding journal entry exactly once.
5. The withdrawal carries a unique `provider_reference` once submitted, and a unique `idempotency_key` from the first request; both are unique constraints in the ERD.
6. A withdrawal in `requested`, `reserved`, `submitted`, or `unknown` blocks a second withdrawal for the same wallet. `failed` and `settled` do not.
7. The synchronous gateway call has a hard client timeout of 10 seconds (`WITHDRAWAL_SUBMIT_TIMEOUT_SECONDS`). Reaching it produces `unknown`, never `failed`, and the HTTP response is still `202` with `status: "unknown"`, because the request itself was accepted.
8. The sandbox may be configured to answer synchronously (`WITHDRAWAL_SANDBOX_SYNC = true`), in which case the response may already be `submitted` or `failed`. That is a sandbox variation of the same contract, not a different one, and it is the only place where a `202` body can carry a terminal state.

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Malformed field, amount below the minimum, or `Idempotency-Key` absent |
| `400` | `INSUFFICIENT_BALANCE` | `amount` exceeds the derived available balance (SD-006 returns `400`; contrast SD-007's `402` when publishing a quest) |
| `403` | `ACCOUNT_NOT_VERIFIED` | `verification_status` is not `verified` |
| `403` | `ACCOUNT_SUSPENDED` | `account_status = suspended`, including for a withdrawal of money already earned, because Spec §4.5 refuses all transactions |
| `409` | `IDEMPOTENCY_KEY_REUSED` | Same key, different body |
| `409` | `IDEMPOTENCY_IN_PROGRESS` | Same key, identical request still executing |
| `409` | `WITHDRAWAL_IN_PROGRESS` | Another withdrawal is `requested`, `reserved`, `submitted`, or `unknown` |
| `429` | `RATE_LIMITED` | 5 per hour |
| `503` | `DEPENDENCY_UNAVAILABLE` | The gateway could not be reached **and** the reserve could not be rolled back; the withdrawal is `unknown`, the balance is not spendable, and reconciliation will resolve it. Version 1.0 claimed "the balance is untouched" while describing a persisted debit followed by a reversal, which was false |

**Side effects (one transaction, then the gateway call)**

1. `WITHDRAWAL` row with `status = reserved`, `provider_reference = null`, `idempotency_key` from the header.
2. `LEDGER_TRANSACTION` `withdrawal_reserve`: debit `USER_AVAILABLE:<caller>`, credit `WITHDRAWAL_CLEARING`, amount W. Available balance drops immediately, so the funds cannot be spent while in flight.
3. `AUDIT_LOG` `action = "withdrawal_reserved"` with the masked destination and the amount.
4. After the gateway call, `status = submitted` with `provider_reference` (`AUDIT_LOG` `withdrawal_submitted`), `failed` with the reversal (`withdrawal_failed`), or `unknown` (`withdrawal_submitted` is not written; a reconciliation task is created and `payment_reconciliation_required` is audited).
5. Notification `withdrawal_settled` or `withdrawal_failed` on a terminal outcome; `unknown` sends nothing, because it is not an outcome.

### 7.6 E-19 — Read my withdrawals

`GET /api/wallet/withdrawals` — authenticated — SD-006 history

**Query parameters** — `status` (enum list of `withdrawal_status`), `cursor`, `limit` (cursor pagination, newest first by `seq`).

**Response `200 OK`** — cursor envelope whose `results` items have the shape of E-18's `withdrawal` object plus:

| Field | Meaning |
|---|---|
| `provider_reference` | The gateway's own identifier once `submitted`; `null` before that |
| `failure_reason` | Present on `failed`; a stable enum (`rejected_by_provider`, `invalid_destination`, `insufficient_provider_balance`) plus a human sentence |
| `settled_at` | Terminal timestamp |
| `state_history` | Ordered list of `{ state, at, actor }` where `actor` is `user`, `gateway`, `admin`, or `system` |
| `reconciliation` | Present on `unknown`: `{ open_since, attempts, next_attempt_at }` |

`state_history` is what makes an `unknown` withdrawal explainable to its owner: the user can see that the request was reserved and submitted, and that the result is not yet known, without being told a figure that has not been established.

**Errors** — `400 VALIDATION_ERROR`, `400 INVALID_CURSOR`, `401`.

## 8. Payment Gateway Webhook

### 8.1 Provider boundary and adapter

The specification selects "Midtrans or Xendit sandbox" (Spec §2.2) without fixing which one. This contract therefore defines an **internal adapter schema at the boundary**, and names the adapter as the only component that knows a provider's wire format. Everything in this section is normative for the adapter's output, and the provider-specific mapping is configuration, not contract (R-03).

- The public path is `POST /api/payments/webhook` for top-up events and `POST /api/payments/payout-webhook` for payout events. Two paths exist because the two flows have different terminal semantics and must not share one handler's assumptions.
- The adapter verifies authenticity **before parsing**: the signature covers the raw request body bytes and the timestamp, using the provider's documented scheme. The normalized body below is what the adapter emits after verification; it is not a claim about any provider's own JSON.
- `X-Callback-Timestamp` is part of the signed material, not merely a header: the adapter recomputes the signature over `timestamp + "." + raw_body`, so a replayed body with a fresh timestamp fails. A timestamp more than 5 minutes from server time is rejected regardless.
- `event_id` is the provider's own event identifier. It is unique per event and is stored in `WEBHOOK_EVENT` (§24.1 D-8) with a unique constraint, which is what makes a repeated delivery recoverable rather than merely tolerable.
- `currency` is mandatory and validated. Version 1.0 showed it in an example and never validated it (R-03).

### 8.2 E-20 — Receive a top-up callback

`POST /api/payments/webhook` — provider-authenticated, no user authentication — FR-007, SD-005, ERD `PAYMENT_TRANSACTION`

**Headers**

| Header | Required | Meaning |
|---|---|---|
| `X-Callback-Signature` | Yes | Provider signature over `timestamp + "." + raw body`; the algorithm is fixed per adapter in configuration |
| `X-Callback-Timestamp` | Yes | Unix seconds, part of the signed material; more than 5 minutes skew is rejected |
| `Content-Type` | Yes | `application/json` |

**Normalized body**

```json
{
  "event_id": "evt_01H8Z…",
  "event_type": "payment.settled",
  "gateway_reference": "gw:QRIS-9f2c7a10-20261020-0001",
  "transaction_status": "settlement",
  "amount": 50000,
  "currency": "IDR",
  "paid_at": "2026-10-20T07:18:41Z"
}
```

| Field | Type | Required | Rules |
|---|---|---|---|
| `event_id` | string | Yes | Unique provider event id; the replay key |
| `event_type` | enum | Yes | `payment.settled`, `payment.failed`, `payment.expired`, `payment.pending` |
| `gateway_reference` | string | Yes | Must match an existing `PAYMENT_TRANSACTION` |
| `transaction_status` | enum | Yes | `settlement`, `capture` → success; `deny`, `cancel`, `expire`, `failure` → failure; `pending` → no state change |
| `amount` | integer | Yes | Must equal the stored amount; a mismatch is never a partial credit |
| `currency` | string | Yes | Must equal the stored currency (`IDR`); a mismatch is `400 CURRENCY_MISMATCH` |
| `paid_at` | ISO 8601 | Yes on success | Stored as `received_at` |

**Responses**

| Status | Body | Condition | Gateway behaviour |
|---|---|---|---|
| `200` | `{"status":"applied","settlement":"settled"}` | Ledger posted in this request. The only response that means "financially resolved" | Do not retry |
| `200` | `{"status":"duplicate","settlement":"settled"}` | Same `event_id` or same `gateway_reference` already applied; nothing changed | Do not retry |
| `200` | `{"status":"pending","settlement":"unsettled"}` | `transaction_status = pending`; recorded, nothing posted | Do not retry |
| `202` | `{"status":"accepted","settlement":"reconciling","reason":"late_settlement"}` | A success arrived for a payment already marked `expired` or `failed`. Recorded in `WEBHOOK_EVENT` and queued for reconciliation and refund. **Not credited in this request** | Do not retry; the platform owns the follow-up |
| `202` | `{"status":"accepted","settlement":"reconciling","reason":"unknown_reference"}` | No `PAYMENT_TRANSACTION` for this reference. Recorded and queued; the platform searches the provider ledger | Do not retry |
| `400` | `{"error":{"code":"INVALID_SIGNATURE"}}` | Signature or timestamp invalid | Provider may retry with correct signing |
| `400` | `{"error":{"code":"AMOUNT_MISMATCH"}}` | Amount differs from the stored payment | No retry; alert |
| `400` | `{"error":{"code":"CURRENCY_MISMATCH"}}` | Currency differs | No retry; alert |
| `500` | `{"error":{"code":"INTERNAL_ERROR"}}` | Processing failed before any commit | Retry |

Three properties are deliberate (R-03):

1. **Acknowledgement is not settlement.** Only the `applied` and `duplicate` responses mean the money is recorded. `accepted` means "we have durably recorded the event and now owe you a reconciliation"; the body says so, and a client or an operator cannot read it as a credit.
2. **Late settlement is not discarded.** Version 1.0 acknowledged and ignored a success that arrived after local expiry. A late settlement is real money: it is recorded, reconciled against the provider, posted to the ledger with `late_settlement = true`, and either honoured or refunded through the ordinary refund path. Ignoring it would silently keep a customer's funds.
3. **Unknown references are not lost.** They enter the reconciliation queue; a reference that never matches is closed after `RECONCILIATION_MAX_AGE_HOURS` (72) with an audit row and a manual-review flag.

**Idempotency contract (normative)**

1. `WEBHOOK_EVENT.event_id` is unique; a repeated delivery inserts nothing and returns `duplicate`.
2. `PAYMENT_TRANSACTION.gateway_reference` is unique; a different event id for the same reference is resolved by the reference, and the second event is stored with `applied = false` and a link to the first.
3. The handler locks the payment row with `select_for_update()` and checks `status` before writing.
4. A success on a `pending` payment performs, in one transaction: mark payment `paid`; insert `LEDGER_TRANSACTION` `top_up` (debit `EXTERNAL_GATEWAY`, credit `USER_AVAILABLE:<payer>`, amount); set `PAYMENT_TRANSACTION.ledger_transaction_id`; mark the webhook event `applied`. The ledger transaction's idempotency key is `top_up:payment_transaction:<payment_id>`, so even a handler bug cannot post twice.
5. A failure event marks the payment `failed` and posts no ledger entry.
6. No handler acknowledges with `200 applied` before the transaction has committed. If the commit fails, the response is `500` and the provider retries; the ledger constraint makes the retry safe.

**Privacy and safety** — the endpoint echoes no wallet balance, no user identifier, and no ledger id. It answers with a state word only, so a leaked webhook URL cannot be used to read account data.

**Audit** — every applied callback writes `AUDIT_LOG` with `action = "payment_top_up_applied"`, `object_type = "payment_transaction"`, the amount, and the event id. Every reconciliation entry writes `payment_reconciliation_required`.

### 8.3 E-62 — Receive a payout callback

`POST /api/payments/payout-webhook` — provider-authenticated, no user authentication — FR-011, ERD `WITHDRAWAL`

**Normalized body** — the same envelope, with `event_type` in `payout.settled`, `payout.failed`, `payout.rejected`, and `provider_reference` instead of `gateway_reference`.

| Provider state | Local transition | Journal |
|---|---|---|
| `settled` | `submitted` or `unknown` → `settled` | `withdrawal_settle`: debit `WITHDRAWAL_CLEARING`, credit `EXTERNAL_GATEWAY` |
| `rejected` / `failed` | `submitted` or `unknown` → `failed` | `withdrawal_reversal`: debit `WITHDRAWAL_CLEARING`, credit `USER_AVAILABLE` |
| `pending` | No change; the event is recorded | None |

Rules:

1. A terminal callback on an already terminal withdrawal returns `200 duplicate` and posts nothing.
2. A `settled` callback for a withdrawal that is already `failed` is a provider contradiction. It is recorded, the withdrawal is **not** silently moved, and a `payment_reconciliation_required` task is opened with the highest priority, because either the payout happened twice or the local reversal was wrong.
3. A `failed` callback for a withdrawal already `settled` is treated the same way: recorded, not applied, escalated.
4. The same `event_id` uniqueness and signature rules as §8.2 apply.

This endpoint is the callback half of R-02. The reconciliation half is E-66 (§25.4), which resolves an `unknown` withdrawal when no callback arrives.

## 9. Escrow

Escrow has no user-driven release endpoint. It is a set of effects produced inside the quest transitions T1, T6 (expired branch), T8, T9, T10, T11, T12, T13 (expired branch), and T14. This section states the accounting rules once, and exposes a read-only view so that a Quest Giver can see what is held and why.

### 9.1 Ledger rules (normative)

Let `P` be `QUEST.payment_amount`, `c` the commission rate (`COMMISSION_RATE = 0.10`, configurable but locked at 10 percent by Spec §14 item 3), `commission = round_half_up(P × c)`, and `net = P − commission`.

**Complete posting table.** Every row is one `LEDGER_TRANSACTION` with the lines shown; debits and credits of a row are equal, always.

| Business event | `event_type` | Debit | Credit | Amounts |
|---|---|---|---|---|
| Gateway confirms a top-up | `top_up` | `EXTERNAL_GATEWAY` | `USER_AVAILABLE:<payer>` | top-up value |
| Quest published (T1) | `escrow_hold` | `USER_AVAILABLE:<giver>` | `USER_ESCROW:<quest>` | `P` |
| Quest confirmed (T8, T9) | `escrow_release` | `USER_ESCROW:<quest>` | `USER_AVAILABLE:<adventurer>` and `PLATFORM_COMMISSION` | `net` and `commission` |
| Quest expired, cancelled, or deleted (T6 expired branch, T10, T11, T12, T13 expired branch, T14) | `escrow_refund` | `USER_ESCROW:<quest>` | `USER_AVAILABLE:<giver>` | `P` |
| Withdrawal requested (reserve) | `withdrawal_reserve` | `USER_AVAILABLE:<user>` | `WITHDRAWAL_CLEARING` | `W` |
| Withdrawal settled (callback or reconciliation) | `withdrawal_settle` | `WITHDRAWAL_CLEARING` | `EXTERNAL_GATEWAY` | `W` |
| Withdrawal definitely failed | `withdrawal_reversal` | `WITHDRAWAL_CLEARING` | `USER_AVAILABLE:<user>` | `W` |

Rules:

1. **Hold at publication (T1).** The Quest Giver's available account is debited `P` and the quest's escrow account is credited `P`, in one transaction. `ESCROW_HOLD` is created with `amount = P`, `status = held`, `held_at = now`, `ledger_account_id` pointing at `USER_ESCROW:<quest>`. A `CHECK` on the database rejects any transaction whose debit total differs from its credit total.
2. **Release on confirmation (T8).** One `escrow_release` transaction debits the escrow account `P` and credits `net` to the Adventurer's available account and `commission` to `PLATFORM_COMMISSION`. `ESCROW_HOLD.status = released`, `released_at = now`. The Quest Giver is charged nothing at this step because the whole amount was taken at T1 (Spec §5.2 Stage 3). A standalone `commission` event is not posted for a normal release; if it were, the platform would be credited twice.
3. **Refund on expiry, cancellation, or Admin deletion (T6 expired branch, T10, T11, T12, T13 expired branch, T14).** One `escrow_refund` transaction debits the escrow account `P` and credits the Quest Giver's available account `P`. `ESCROW_HOLD.status = refunded`, `released_at = now`. No commission line: a quest that ends without completion earns the platform nothing (Spec §5.5).
4. **Refund is conditional on the hold being held.** The transition locks `ESCROW_HOLD` and applies `held → refunded`. If the hold is already `released` or `refunded`, no entry is posted and the operation is either refused (`409 ESCROW_ALREADY_RELEASED`) or, for an idempotent Admin delete, acknowledged as a no-op (§18.3). This is the guard that prevents a second refund of an already refunded hold (R-11).
5. **No other transitions may move escrow.** On the reopen branch, `Accepted → Open` (T6) and `Accepted → Open` (T13) leave the hold untouched, because the quest may still be completed by someone else (Spec §5.4 item 4). On the expired branch both transitions post the same single refund as T10, guarded by `held → refunded`. T12 on an already `cancelled` or `expired` quest posts no second refund.
6. **Derived balances.** `available = Σcredits − Σdebits` over `USER_AVAILABLE:<user>`; `held = Σcredits − Σdebits` over `USER_ESCROW:<quest>` while the hold is `held`; `total = available + held`. No balance is ever written.
7. **Global conservation.** Because `EXTERNAL_GATEWAY` is a real account, the sum of all account balances is zero at every commit: money entering the platform debits the boundary account, and money leaving it credits it. A non-zero total is a defect, and a nightly invariant job asserts it and alerts on any difference.
8. **Append-only.** No endpoint, worker, or migration updates or deletes a `LEDGER_ENTRY`. Corrections are new compensating transactions with their own idempotency key.
9. **Journal identity.** Each transaction's key is `<event_type>:<reference_type>:<reference_id>` (`escrow_release:quest:<id>`, `top_up:payment_transaction:<id>`, `withdrawal_settle:withdrawal:<id>`). A repeated call to the posting function hits the unique constraint and is refused, not retried.

**Worked journal** — a Rp50.000 quest funded from a Rp100.000 top-up, then confirmed:

```
TOP_UP            debit  EXTERNAL_GATEWAY              100.000
                  credit USER_AVAILABLE (giver)        100.000

ESCROW_HOLD       debit  USER_AVAILABLE (giver)         50.000
                  credit USER_ESCROW (quest)            50.000

ESCROW_RELEASE    debit  USER_ESCROW (quest)            50.000
                  credit USER_AVAILABLE (adventurer)    45.000
                  credit PLATFORM_COMMISSION             5.000
```

Balances derived from that journal: giver available 50.000, giver held 0, adventurer available 45.000, platform 5.000, boundary −100.000. Sum: 0.

**Rounding example** (from Spec §5.2): `P = 50 000` → `commission = 5 000`, `net = 45 000`. `P = 33 333` → `commission = round_half_up(3 333.3) = 3 333`, `net = 30 000`. Net is always `P − commission`, so the parts always add to `P`; this is the "odd values" case in the IMPL test list.

**Invariants enforced in code and tested at the seam:** debit total equals credit total per transaction; the global sum of balances is zero; each quest has exactly one `ESCROW_HOLD` whose `amount` equals its `payment_amount`; replaying top-up → hold → release and top-up → hold → refund yields the expected balances and an unchanged ledger when a transaction rolls back.

### 9.2 E-21 — Read the escrow of a quest `[Post-MVP / Not Yet Implemented]`

`GET /api/quests/{id}/escrow` — Quest Giver of that quest, or the Adventurer of the current assignment (read-only) — derived from `ESCROW_HOLD` and its ledger account

**Response `200 OK`**

```json
{
  "quest_id": "e77a…",
  "status": "held",
  "amount": 50000,
  "currency": "IDR",
  "commission_rate": 0.10,
  "projected_split": { "platform_commission": 5000, "adventurer_net": 45000 },
  "escrow_account": "USER_ESCROW:e77a…",
  "held_balance": 50000,
  "held_at": "2026-10-19T14:00:00Z",
  "released_at": null,
  "commission_charged": 0,
  "journal": [
    { "transaction_id": "…", "event_type": "escrow_hold", "amount": 50000, "created_at": "2026-10-19T14:00:00Z" }
  ]
}
```

`projected_split` is present only while `status = held`; after release the actual figures are `commission_charged`, `held_balance = 0`, and the release transaction in `journal`. `held_balance` is derived from the escrow account, not from the hold row, so the two can never disagree.

**Errors** — `401 AUTHENTICATION_REQUIRED`; `404 RESOURCE_NOT_FOUND` for a caller who is neither the Quest Giver nor the current Adventurer (escrow is a private resource, §3.6.3). No state condition can refuse this read: a participant may inspect the escrow in every status, because that is the only way to understand why their money is where it is.

**Admin note** — an Admin reads the same object through `GET /api/admin/quests/{id}` (E-55), which includes an `escrow` block so the moderation screen can tell whether a deletion will refund or whether a quest is past the point of safe deletion. The Admin block carries the escrow state and amounts, never a precise coordinate (§18.2).

## 10. Quests

### 10.1 Quest object

The `quest` object is reused by every endpoint in this section. Fields differ by viewer; the full viewer-specific version is returned by E-23.

```json
{
  "id": "e77a4c31-5b92-4f0a-9d17-0c1e2f3a4b55",
  "title": "Buy medicine at the pharmacy",
  "description": "Please buy metformin 500 mg, two boxes, at the pharmacy on Jalan Kaliurang. The prescription photo is in the chat.",
  "category": "buy_on_behalf",
  "payment_amount": 50000,
  "currency": "IDR",
  "minimum_level": 2,
  "status": "open",
  "location": {
    "precision": "fuzzy",
    "center": { "latitude": -7.771234, "longitude": 110.377890 },
    "radius_m": 500,
    "label": "Depok, Sleman (approximate area)"
  },
  "distance_km": 1.4,
  "quest_giver": {
    "id": "3a7c…",
    "full_name": "Bima Saputra",
    "photo_url": "https://…signed…",
    "level": 4,
    "trust_score": 92.10,
    "completed_quests": 31
  },
  "application_count": 3,
  "start_by": "2026-10-21T18:00:00Z",
  "expires_at": "2026-10-22T18:00:00Z",
  "created_at": "2026-10-19T14:00:00Z",
  "my_application": null,
  "my_role": "viewer"
}
```

- `location.precision` is `fuzzy` for every viewer except the Quest Giver and the Adventurer of the **current** assignment, for whom it becomes `precise` while the quest is `accepted` or `in_progress` (FR-020, FR-021). For `fuzzy`, `center` is the area centre and `radius_m` is the uncertainty; the true coordinate is inside the area but is **not** returned (IMPL: "a shifted point with reduced precision").
- The fuzzy area is **stable for the lifetime of the quest**: it is computed once at publication and stored in `QUEST_LOCATION.fuzzy_area`. It is not re-randomised per read and not computed from the caller's position, because a per-read displacement lets an observer average several readings back to the precise point (R-09).
- After `paid`, `cancelled`, `expired`, or deletion, `precision` is `none` for every viewer and both `point` and `center` are `null`, because the underlying coordinates no longer exist (§10.4).
- `application_count` is present only to the Quest Giver; other viewers get `null` so that a quest's popularity is not publicly broadcast.
- `my_application` is present only for the caller's own application: `{ "id": "...", "status": "applied", "applied_at": "..." }`, otherwise `null`.
- `my_role` is one of `quest_giver`, `accepted_adventurer`, `applicant`, `viewer`.
- `distance_km` is present only when the request supplied the caller's coordinates.

### 10.2 E-22 — Create and publish a quest

`POST /api/quests` — authenticated, `verification_status = verified`, `account_status = active` — UC-007, FR-012, FR-013, FR-008, SD-007

Performs transition **T1 (draft → open)**: validation, moderation, balance check, escrow hold, and quest creation happen in one database transaction. `draft` is never persisted, which is how the state machine's `Draft` state and SD-007's single "publish" call are reconciled.

**Headers** — `Idempotency-Key` required; a missing header is `400 VALIDATION_ERROR`, because a retried publish that silently created two quests would lock escrow twice.

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `title` | string | Yes | 5 to 100 characters (100 is the locked maximum in Spec §13.1); trimmed; moderated |
| `description` | string | No | Optional; up to 2000 characters (defaults to `""`); trimmed; moderated |
| `category` | enum | Yes | One of the seven `quest_category` values |
| `location.latitude` | number | Yes | −90 to 90, six decimals |
| `location.longitude` | number | Yes | −180 to 180, six decimals |
| `location.label` | string | No | Up to 120 characters, human-readable area name shown with the fuzzy location |
| `payment_amount` | integer | Yes | 10 000 to 5 000 000 rupiah, whole rupiah; must be ≤ the derived available balance |
| `minimum_level` | integer | Yes | 1 to 50; the caller's own level is irrelevant because a Quest Giver does not work their own quest |
| `start_by` | ISO 8601 date-time | Yes | Must be after the current time and before `expires_at`; the Quest Giver chooses this per quest based on the expected preparation/start time |
| `expires_at` | ISO 8601 date-time | Yes | At least 1 hour and at most 14 days in the future; must be later than `start_by` |

**Response `201 Created`** — the full quest object (§10.1) with `status: "open"`, plus an `escrow` block and the derived wallet:

```json
{
  "quest": { "id": "e77a…", "status": "open", "…": "…" },
  "escrow": { "status": "held", "amount": 50000, "commission_rate": 0.10, "projected_split": { "platform_commission": 5000, "adventurer_net": 45000 } },
  "wallet": {
    "available_balance": 10000,
    "held_balance": 50000,
    "total_balance": 60000,
    "ledger_range": { "from_seq": 1040, "to_seq": 1064, "entry_count": 25 }
  }
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Any field fails its rules, or `Idempotency-Key` absent |
| `403` | `ACCOUNT_NOT_VERIFIED` | `verification_status` is `unverified`, `pending_review`, or `rejected` (SD-007) |
| `403` | `ACCOUNT_SUSPENDED` | `account_status = suspended` |
| `402` | `INSUFFICIENT_BALANCE` | `payment_amount` exceeds the derived available balance (SD-007) |
| `422` | `CONTENT_PROHIBITED` | Moderation rejects `title` or `description` (§3.13) |
| `409` | `IDEMPOTENCY_KEY_REUSED` | Same key, different body |
| `409` | `IDEMPOTENCY_IN_PROGRESS` | Same key, identical request still executing |
| `503` | `DEPENDENCY_UNAVAILABLE` | Moderation and its fallback are both unavailable |

**Side effects (one transaction, `select_for_update()` on the caller's ledger account)**

1. `LEDGER_TRANSACTION` `escrow_hold`: debit `USER_AVAILABLE:<caller>` and credit `USER_ESCROW:<quest>` for `P`, with idempotency key `escrow_hold:quest:<quest_id>`. No balance column is written, because none exists.
2. `ESCROW_HOLD` row, `status = held`, `ledger_account_id` set.
3. `QUEST` row with `status = open`, `quest_giver_id` = caller.
4. `QUEST_LOCATION` row holding both `precise_point` (exact) and `fuzzy_area` (derived once, stable) — one row, per ERD View 1.
5. `AUDIT_LOG` entry `action = "escrow_held"` with amount, quest id, and transaction id (FR-042: transactions are audited).
6. No notification; the Quest Giver is the actor.

**Design note — why the hold cannot be a separate call.** If publication and holding were two requests, a failure between them would leave a published quest without escrow, violating ERD invariant 3 and the ACID requirement in NFR "Reliability". This is the reason the endpoint is a single atomic operation rather than a two-step draft/publish API.

### 10.3 E-23 — Browse the Guild

`GET /api/quests` — authenticated (any verification status, `account_status = active`) — UC-008, FR-014, FR-015, SD-008

**Query parameters**

| Parameter | Type | Required | Default | Rules |
|---|---|---|---|---|
| `scope` | enum | No | `guild` | `guild` (quests around the caller), `mine` (quests the caller created), `assigned` (quests where the caller is or was the Adventurer of an assignment) |
| `latitude`, `longitude` | number | Yes for `scope=guild` | — | Caller position; the radius is measured from here, against the **fuzzy** area centre |
| `radius_km` | number | No | `2` | **Must equal 2** when supplied. Any other value returns `400 VALIDATION_ERROR` on `radius_km`, because Spec §14 item 1 forbids changing the radius |
| `category` | enum list | No | all | One or more `quest_category` values |
| `payment_min`, `payment_max` | integer | No | — | Inclusive bounds in rupiah |
| `distance_max_km` | number | No | — | 0 to 2; a value above 2 is rejected for the same reason as `radius_km` |
| `minimum_level_max` | integer | No | — | Only quests whose `minimum_level` is ≤ this value |
| `status` | enum list | No | `open` for `guild`; all for `mine` and `assigned` | For `guild`, only `open` is accepted |
| `sort` | enum | No | `distance` for `guild`, `-created_at` for `mine` and `assigned` | `distance`, `-distance`, `payment_amount`, `-payment_amount`, `expires_at`, `-expires_at`, `created_at`, `-created_at` |
| `cursor`, `limit` | — | No | — | Cursor pagination, ordered by the sort key then `id` |

For `scope=guild` the server returns only quests that are `open`, excludes the caller's own quests, and applies the 2 km radius with a PostGIS predicate on `QUEST_LOCATION.fuzzy_area`. **A quest in `applied` is not in the Guild listing** (Spec §6.2: "the quest no longer appears as Open in the Guild"). It remains reachable by direct E-24 read for its participants, and by `scope=mine` for its owner; a non-participant receives `404 RESOURCE_NOT_FOUND`, which is the single visibility rule stated in §3.4. Version 1.0 excluded `applied` implicitly by filtering `status = open` and then claimed the endpoint accepted applications while the quest was `applied`; version 1.1 states the two rules together so that they cannot be read as contradictory (R-06).

Past-deadline quests are excluded even if the expiry worker has not yet run, so a user never sees a quest they cannot apply for. The same deadline is enforced again, atomically, in E-26.

**Response `200 OK`** — cursor envelope of quest objects (§10.1, Guild view) plus applied filters echoed for client-side display:

```json
{
  "results": [ { "id": "e77a…", "title": "…", "distance_km": 0.8, "payment_amount": 50000, "location": { "precision": "fuzzy" } } ],
  "next_cursor": "eyJzZXEiOjEwNDIsImZwIjoiN2MxZjAifQ",
  "has_more": true,
  "applied_filters": { "radius_km": 2, "category": ["buy_on_behalf"], "sort": "distance", "scope": "guild" }
}
```

`distance_km` is measured from the caller's coordinates to the fuzzy area centre and is therefore the same value any other viewer at the same coordinates would see. It cannot be used to recover the precise point, which is the reason the measurement is taken against the fuzzy geometry rather than the stored point (R-09).

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Missing coordinates for `guild`, `radius_km ≠ 2`, `distance_max_km > 2`, unknown `sort`, reversed range, `sort=distance` without coordinates |
| `400` | `INVALID_CURSOR` | Malformed or expired cursor |
| `400` | `CURSOR_FILTER_MISMATCH` | The filter set changed between pages |
| `401` | `AUTHENTICATION_REQUIRED` | No token. The Guild is not public: the MVP has no guest browsing (Spec §2.4) |

**Side effects** — none. This endpoint is read-only and must stay under the 2-second response target in the NFR; the PostGIS index on `QUEST_LOCATION.fuzzy_area` is the mechanism.

### 10.4 E-24 — Read one quest

`GET /api/quests/{id}` — authenticated — UC-008, SD-008 detail step

**Response `200 OK`** — the quest object with the viewer-specific fields of §10.1. For the Quest Giver and the Adventurer of the current assignment while `accepted` or `in_progress`, `location` becomes:

```json
"location": { "precision": "precise", "point": { "latitude": -7.770981, "longitude": 110.378112 }, "label": "Jalan Kaliurang KM 5, Sleman" }
```

The precise block is produced by one shared serializer that every quest-bearing response uses. An endpoint cannot opt in to it by building its own DTO, which is how a list endpoint or a history endpoint would otherwise leak the point (R-09).

**Errors**

| Status | Code | Condition |
|---|---|---|
| `401` | `AUTHENTICATION_REQUIRED` | No token |
| `404` | `RESOURCE_NOT_FOUND` | No such quest, or the quest is not `open` and the caller is not a participant |

**Privacy rule** — after the quest reaches `paid`, `cancelled`, or `expired`, or is deleted, the precise coordinate and every `LOCATION_UPDATE` row are deleted by the transition handler (FR-023, ERD invariant 9). `location.precision` then becomes `none` with `point` and `center` null for every viewer, including the participants and any Admin. Completion is not a terminal status for this purpose: a quest can sit in `completed` for up to 24 hours while the auto-release deadline is pending, so the point survives until confirmation or scheduled auto-release transitions it to `paid`.

### 10.5 E-25 — Cancel a quest

`POST /api/quests/{id}/cancel` — Quest Giver of that quest — UC-007, FR-008, SD-006 analogue, transition **T11**

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `reason` | string | No | Up to 300 characters; stored for support, never shown publicly |

**Response `200 OK`**

```json
{
  "quest": { "id": "e77a…", "status": "cancelled", "cancelled_at": "2026-10-19T16:10:00Z" },
  "escrow": { "status": "refunded", "amount": 50000, "released_at": "2026-10-19T16:10:00Z" },
  "closed_applications": 3,
  "wallet": {
    "available_balance": 60000,
    "held_balance": 0,
    "total_balance": 60000,
    "ledger_range": { "from_seq": 1040, "to_seq": 1065, "entry_count": 26 }
  }
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `403` | `FORBIDDEN_RESOURCE` | Not the Quest Giver |
| `404` | `RESOURCE_NOT_FOUND` | No such quest |
| `409` | `QUEST_NOT_CANCELLABLE` | Status is `accepted`, `in_progress`, `completed`, or `paid` — that is, an Adventurer has been accepted. This code is **stable**: it does not change with the quest's later status, so a client that branches on it does not need a second code per state. Once an Adventurer is accepted the Quest Giver cannot cancel unilaterally, because a cancellation would need a decision about work already performed — precisely the dispute territory that Spec §11.6 excludes |

`QUEST_NOT_CANCELLABLE` is the only refusal: `open` and `applied` are both cancellable, per Spec §5.5 item 1 and Spec §6.1 ("Cancelled: Quest Giver cancels while Open or Applied"). Version 1.0 allowed only `open`, which made an `applied` quest impossible to cancel even though no Adventurer had been accepted, and contradicted the specification it cites (R-07).

**Side effects (one transaction, `select_for_update()` on the quest, the hold, and the escrow account)**

1. `QUEST.status = cancelled`; every application in `applied` becomes `cancelled_by_giver` with `decided_at = now`. `accepted` applications cannot exist at this point, because cancellation is refused after acceptance.
2. `ESCROW_HOLD` is locked and moved `held → refunded`; if it is already `refunded` or `released`, the operation is a no-op that returns the current state (idempotent cancellation, Spec §5.5 item 5).
3. `LEDGER_TRANSACTION` `escrow_refund`: debit `USER_ESCROW:<quest>`, credit `USER_AVAILABLE:<giver>`, amount `P`. Exactly one refund can exist, because the transaction key is `escrow_refund:quest:<quest_id>`.
4. Location rows and precise coordinates are deleted; chat becomes read-only (E-40 gates on `accepted`/`in_progress`).
5. `AUDIT_LOG` `action = "escrow_refunded"` with reason `quest_cancelled` and the transaction id.
6. Notification `quest_cancelled` is sent to every applicant whose application was closed by this cancellation. Notification `quest_reopened` is **not** sent, because no Adventurer was assigned. The applicants are told the quest was cancelled, not that they were rejected, because the two outcomes carry different meanings (§3.12).

### 10.6 Scheduled transitions (no endpoint)

Five scheduled jobs have no HTTP trigger and must be implemented by the worker named in the IMPL component list. The first three are quest transitions; the fourth is account-level:

| Transition | Schedule | Behaviour |
|---|---|---|
| **T13** `accepted` → `open` or `expired` | Every 5 minutes (`ASSIGNMENT_TIMEOUT_SWEEP_INTERVAL_MINUTES`) | Quests in `accepted` whose `start_by + ASSIGNMENT_START_GRACE_HOURS` has passed. The application becomes `timed_out`, Trust Score is recomputed, chat and precise location are revoked, and the Quest Giver is notified with `assignment_timed_out`. If `expires_at` has not passed the quest returns to `open` and the hold stays `held`; otherwise it becomes `expired` with a full refund and no commission |
| **T14** `accepted` or `in_progress` → `expired` | Every 5 minutes (`EXPIRY_SWEEP_INTERVAL_MINUTES`) | Quests whose `expires_at` has passed while an assignment is still live. T13 is evaluated first: if the start window has also closed, the timeout owns the transition and T14 skips the row, so a quest is never expired and timed out twice. The application becomes `expired`, Trust Score is recomputed as a failure to deliver, chat and precise location are revoked, escrow is refunded in full with no commission, the Quest Giver receives `quest_expired`, and the Adventurer receives `quest_cancelled` with `cancelled_by: system_expiry`. This is the only transition that resolves a quest stuck `in_progress` past its deadline, which would otherwise hold escrow indefinitely |
| **T10** `open` or `applied` → `expired` | Every 5 minutes (`EXPIRY_SWEEP_INTERVAL_MINUTES`) | Quests whose `expires_at < now()` and which have no accepted assignment become `expired`; escrow refunded in full; undecided applications closed as `expired`; location deleted; Quest Giver notified (user story 30) and each closed applicant notified (user story 70) |
| **T9** `completed` → `paid` (auto-release) | Every 5 minutes when `AUTO_RELEASE_ENABLED = true`, which is the MVP default | Quests in `completed` whose `completed_at + AUTO_RELEASE_HOURS` (24) has passed become `paid` through the same service and ledger path as E-36. See §21.1 |
| **Sanction expiry** `suspended` → `active` | Every 15 minutes (`SANCTION_EXPIRY_SWEEP_INTERVAL_MINUTES`) | Accounts in `suspended` whose `sanction_expires_at` has passed return to `active`, `sanction_expires_at` is cleared, a `MODERATION_ACTION` row records `action = "sanction_expired"`, and the user receives `sanction_lifted` with `reason_code: sanction_period_completed` and `self_lift: false`. A `banned` account is never selected, because `sanction_expires_at` is always null for a ban |

The worker holds no privileges beyond the same service functions the endpoints call, so an escrow operation can never exist only in the worker. Each sweep iteration processes one quest per transaction, so a single failure cannot strand a batch, and re-running a sweep on an already-terminal quest is a no-op because the transition is guarded by the current status and by the refund idempotency key.

**Deadline semantics.** The deadline belongs to the quest, not to its status: an `applied` quest whose `expires_at` passes expires, and its pending applications are closed. Spec §6.1 writes "Expired: deadline passes without an applicant", which does not cover the undecided-application case; this contract chooses the stricter reading, records it in Section 24.4, and enforces the same deadline in E-26 so that the five-minute sweep window cannot be used to apply to a dead quest (R-07).

## 11. Applications and Approval

### 11.1 Application object

```json
{
  "id": "b0f4e2a1-9c37-4d68-8a52-1e7f3c9b4d20",
  "quest_id": "e77a…",
  "adventurer": {
    "id": "9f2c…",
    "full_name": "Rani Puspita",
    "photo_url": "https://…signed…",
    "level": 3,
    "trust_score": 87.40,
    "completion_rate": 94.00,
    "completed_quests": 17,
    "cancelled_after_approval": 1
  },
  "status": "applied",
  "applied_at": "2026-10-19T15:02:00Z",
  "decided_at": null
}
```

`cancelled_after_approval` is included because Spec §5.4 item 3 makes this the visible consequence of a cancellation and the Quest Giver needs it when choosing (user story 23).

### 11.2 E-26 — Apply for a quest

`POST /api/quests/{id}/apply` — authenticated, `verification_status = verified`, `account_status = active`, not the Quest Giver — UC-009, FR-016, FR-018, SD-009, transition **T2**

**Request body** (optional)

| Field | Type | Required | Rules |
|---|---|---|---|
| `message` | string | No | Up to 300 characters, shown to the Quest Giver with the application; moderated as text |

**Response `201 Created`**

```json
{
  "application": { "id": "b0f4…", "status": "applied", "applied_at": "2026-10-19T15:02:00Z" },
  "quest": { "id": "e77a…", "status": "applied", "my_role": "applicant", "application_count": 3 }
}
```

**Multiple applications are explicitly supported.** A quest accepts applications while it is `open` **and** while it is `applied` (Spec §6.1: "Applied → Applied, additional Adventurers apply; no status change"). The first application moves the quest `open → applied` and removes it from the Guild listing; it does not close the quest. This is the single change that makes the multi-applicant selection of E-28/E-29 reachable at all; version 1.0 required `open` in the preconditions while also claiming a second application was accepted (R-06).

**Errors** — evaluated in this fixed order, so that a request failing several conditions always receives the same code (R-17):

| Order | Status | Code | Condition |
|---|---|---|---|
| 1 | `401` | `AUTHENTICATION_REQUIRED` | No token |
| 2 | `403` | `ACCOUNT_SUSPENDED` | `account_status = suspended` |
| 3 | `403` | `ACCOUNT_NOT_VERIFIED` | `verification_status` is not `verified` |
| 4 | `404` | `RESOURCE_NOT_FOUND` | No such quest |
| 5 | `403` | `SELF_APPLICATION_FORBIDDEN` | The caller is the Quest Giver (SD-009, user story 37) |
| 6 | `409` | `QUEST_NOT_AVAILABLE` | Quest is `accepted`, `in_progress`, `completed`, `paid`, `cancelled`, or `expired` |
| 7 | `409` | `QUEST_EXPIRED` | Quest is `open` or `applied` but `expires_at` has passed at commit time |
| 8 | `403` | `LEVEL_REQUIREMENT_NOT_MET` | `caller.level < quest.minimum_level` (SD-009, FR-016, user story 36) |
| 9 | `409` | `APPLICATION_ALREADY_EXISTS` | The caller already has an `applied` or `accepted` application for this quest |
| 10 | `422` | `CONTENT_PROHIBITED` | The optional `message` was rejected by moderation |
| 11 | `429` | `RATE_LIMITED` | 30 per hour |

Version 1.0 said its error order followed SD-009, which checks quest state before level; the table above is the order actually implemented, and the diagram's ordering is preserved for the two conditions it shows (state at 6, level at 8). Moderation failure is included because this endpoint moderates an optional message and version 1.0 omitted it from its own error list (R-17).

**Side effects (one transaction, `select_for_update()` on the quest row)**

1. `QUEST_APPLICATION` row with `status = applied`, `applied_at = now`. A partial unique index on `(quest_id, adventurer_id) WHERE status IN ('applied','accepted')` prevents a duplicate live application even under a race.
2. `QUEST.status = applied` if it was `open`; a further application leaves it at `applied`.
3. Notification `new_application` to the Quest Giver (FR-036, user story 69).
4. No escrow effect: the hold from T1 continues to cover the quest.
5. No chat access and no precise location are granted at this point (FR-020, FR-024).

### 11.3 E-27 — List the applicants of my quest

`GET /api/quests/{id}/applicants` — Quest Giver of that quest — UC-010, SD-010

**Query parameters** — `status` (enum list, default all except `rejected`), `trust_score_min` and `trust_score_max` (numbers 0 to 100, inclusive, used by the Quest Giver to narrow the applicant list), `sort` (`applied_at`, `-applied_at`, `-trust_score`, `-level`, with `id` as the tie-break), `cursor`, `limit`.

**Response `200 OK`**

```json
{
  "results": [ { "id": "b0f4…", "adventurer": { "…": "…" }, "status": "applied", "applied_at": "2026-10-19T15:02:00Z" } ],
  "next_cursor": null,
  "has_more": false,
  "pending_decision": 1
}
```

`pending_decision` counts applications in `applied`, so the client can show "1 applicant waiting for your decision". Each item carries `adventurer.account_status` and `adventurer.verification_status` so that a Quest Giver can see that a candidate has since been suspended before deciding; an application from a suspended Adventurer is listed but cannot be approved (E-28).

**Errors** — `401`, `403 FORBIDDEN_RESOURCE` (not the Quest Giver; the quest's existence is already known to the caller), `404 RESOURCE_NOT_FOUND` (no such quest), `400 INVALID_CURSOR`.

### 11.4 E-28 — Approve an applicant

`POST /api/quests/{id}/approve` — Quest Giver of that quest — UC-010, FR-017, FR-018, SD-010, transition **T3**

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `application_id` | UUID | Yes | Must belong to this quest and be in `applied` |

**Response `200 OK`**

```json
{
  "quest": { "id": "e77a…", "status": "accepted" },
  "application": { "id": "b0f4…", "status": "accepted", "decided_at": "2026-10-19T15:20:00Z" },
  "rejected_application_count": 2
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `403` | `FORBIDDEN_RESOURCE` | Not the Quest Giver |
| `404` | `RESOURCE_NOT_FOUND` | Quest or application not found, or the application belongs to another quest |
| `409` | `QUEST_NOT_AVAILABLE` | Quest is no longer `applied` (for example it was already accepted) — the one-Adventurer rule of FR-018 |
| `409` | `APPLICATION_NOT_DECIDABLE` | Application is not in `applied` |
| `409` | `APPLICANT_NOT_ELIGIBLE` | The applicant's `account_status` is `suspended` or `banned`, or `verification_status` is no longer `verified` after applying. The Quest Giver must choose another applicant; the application is not silently accepted |

**Side effects (one transaction)** — the transaction locks the quest row and every application row for the quest, then re-reads them (R-06, R-14):

1. Chosen application → `accepted`.
2. Every other `applied` application → `rejected` automatically (SD-010: "automatically reject the other applicants"), with `decided_at = now`. The reason is recorded in the audit trail as `rejected_on_selection`, not as an application field.
3. `QUEST.status = accepted`. Only one application can be `accepted`, enforced by a partial unique index on `(quest_id) WHERE status = 'accepted'`.
4. A `CONVERSATION` row is created **for this assignment**, with `assignment_id` pointing at the accepted application and `closed_at = null`. The Quest Giver's conversation from a previous assignment stays linked to the previous application and is not reopened (R-08, §24.1 D-1).
5. Precise location becomes visible to both participants (FR-021).
6. Notification `application_approved` to the accepted Adventurer and `application_rejected` to every rejected one (FR-037, user story 70).
7. `AUDIT_LOG` is **not** written: approval is a user action, not an Admin action, and it moves no money.

**Counterparty eligibility is re-checked here, not only at apply time.** An Adventurer who was verified when applying may have been suspended since; approving would hand work and a precise location to a sanctioned account. The check is atomic with the status change, so a sanction cannot slip between the check and the write (R-14).

**Concurrency** — two simultaneous approvals of different applications for one quest must not both succeed. The handler locks the quest row and re-reads its status, so the second request returns `409 QUEST_NOT_AVAILABLE` rather than producing a quest with two accepted Adventurers.

### 11.5 E-29 — Reject an applicant

`POST /api/quests/{id}/reject` — Quest Giver of that quest — UC-010, SD-010, transition **T4**

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `application_id` | UUID | Yes | Must belong to this quest and be in `applied` |
| `reason` | string | No | Up to 300 characters; never shown to the Adventurer |

**Response `200 OK`**

```json
{
  "quest": { "id": "e77a…", "status": "applied", "reopened": false },
  "application": { "id": "b0f4…", "status": "rejected", "decided_at": "2026-10-19T15:22:00Z" },
  "remaining_applications": 2
}
```

**Errors** — as E-28 except that `409 APPLICATION_NOT_DECIDABLE` fires when the application is not `applied`, and there is no eligibility check because rejecting needs none.

**Side effects**

1. Application → `rejected`.
2. **Quest status rule.** If at least one other application is still `applied`, the quest stays `applied` and `reopened` is `false`. If no undecided application remains, the quest returns to `open` and `reopened` is `true`, matching SD-010's `Applied → Open`. The quest stays inside `open`/`applied` and never becomes `expired` early.
3. No escrow change; the hold remains so another Adventurer can still take the quest.
4. Notification `application_rejected` to the Adventurer (FR-037).
5. The rejected Adventurer never receives precise location or chat access.

### 11.6 E-30 — Cancel after approval (Adventurer)

`POST /api/quests/{id}/application/cancel` — Adventurer of the current assignment — Spec §5.4, transition **T6**, user stories 41 and 42

The Adventurer may cancel while the quest is `accepted` **or `in_progress`.** In both states the application becomes `withdrawn`, Trust Score is recalculated, access is closed, and the quest can be reassigned. If the quest deadline has already passed, the quest becomes `expired` and escrow is refunded instead of reopening.

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `reason` | string | No | Up to 300 characters; stored for support |

**Response `200 OK`**

```json
{
  "quest": { "id": "e77a…", "status": "open", "reopened": true },
  "application": { "id": "b0f4…", "status": "withdrawn", "decided_at": "2026-10-19T16:40:00Z" },
  "gamification": { "trust_score": "88.00", "completion_rate": "88.24", "level": 3, "xp": 20 }
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `403` | `FORBIDDEN_RESOURCE` | Not the Adventurer of the current assignment |
| `409` | `QUEST_NOT_CANCELLABLE_BY_ADVENTURER` | Quest is not `accepted` or `in_progress`, or evidence has already been accepted as `completed` |
| `409` | `QUEST_DEADLINE_PASSED` | The quest deadline has passed; the cancellation is processed as expiry and cannot be reopened |
| `404` | `RESOURCE_NOT_FOUND` | No such quest |

**Side effects (one transaction)**

1. Application → `withdrawn`; if the current time is before `expires_at`, `QUEST.status = open`; otherwise `QUEST.status = expired` and the hold is refunded in full without commission.
2. **The conversation is closed, not merely frozen.** `CONVERSATION.closed_at` is set and `assignment_outcome = adventurer_cancelled`. Chat access is revoked for the previous Adventurer: E-39 answers `404 RESOURCE_NOT_FOUND` and E-40 answers `403 CHAT_NOT_AVAILABLE` for that principal, on that quest, permanently, because the participant list of a closed assignment excludes them. The Quest Giver retains read access to the closed conversation as history. Precise location access is revoked for both parties at the same moment, because the quest is no longer `accepted` (Spec §5.4 items 2 and 4; R-08).
3. A new conversation is created only when a new applicant is accepted (E-28 step 4). One quest can therefore accumulate several conversations, one per assignment, and no message is ever readable by a later Adventurer.
4. **Escrow handling.** If the quest reopens, escrow stays `held`. If the quest expires because its deadline has passed, the hold moves to `refunded` and the full amount returns to the Quest Giver without commission.
5. Trust Score is recomputed from stored events, not decremented arithmetically (R-13): `completion_rate = round_half_up(completed_paid / (completed_paid + cancelled_after_approval) × 100, 2)` using `0.00` when the denominator is zero, and `trust_score = round_half_up(rating_percentage × 0.6 + completion_rate × 0.4, 2)` where `rating_percentage = rating_average / 5 × 100` (§13.2). Level and XP are untouched, because a level never decreases (Spec §10.2).
6. Notification `quest_reopened` to the Quest Giver (user story 31).
7. `AUDIT_LOG` entry `action = "assignment_cancelled"` recording the trust-score delta computed from the inputs, because the change is a consequence of a rule rather than a user-entered value and must be explainable.

**No XP penalty** — XP is awarded only on `paid` (FR-029), so a cancellation cannot remove XP that was never granted. The punishment is confined to Trust Score, which is exactly the division of roles in Spec §10.2 and §10.3. A cancellation at the Trust Score floor (0.00) does change `completion_rate`, so the claim "every cancellation lowers the score" is stated as "every cancellation lowers `completion_rate`, and lowers `trust_score` unless it is already 0.00", which is what the formula actually guarantees (R-13).

## 12. Work Execution: Start, Location, Evidence, Confirmation

### 12.1 E-31 — Start work

`POST /api/quests/{id}/start` — Adventurer of the current assignment — FR-022, SD-011, transition **T5**

**Request body** — none. Optionally `{ "latitude": …, "longitude": … }` to record the starting point as the first location update; if supplied, the same validation as E-32 applies.

**Response `200 OK`**

```json
{
  "quest": { "id": "e77a…", "status": "in_progress", "started_at": "2026-10-19T15:40:00Z" },
  "location_polling": { "enabled": true, "interval_seconds": 5, "upload_endpoint": "/api/quests/e77a…/location" }
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `403` | `FORBIDDEN_RESOURCE` | Not the Adventurer of the current assignment |
| `409` | `QUEST_NOT_STARTABLE` | Quest is not `accepted` |
| `409` | `ASSIGNMENT_START_TIMEOUT` | `start_by + ASSIGNMENT_START_GRACE_HOURS` has passed; the worker will reopen or expire the quest |

**Start window.** The Adventurer may call this endpoint while the quest is `accepted` and the current time is no later than `start_by + ASSIGNMENT_START_GRACE_HOURS`. If the grace period has passed, the endpoint returns `409 ASSIGNMENT_START_TIMEOUT`. The scheduled worker then applies the same timeout transition if the Adventurer still has not started.

### 12.2 E-32 — Send a location update `[Post-MVP / Not Yet Implemented]`

`POST /api/quests/{id}/location` — Adventurer of the current assignment — FR-022, ERD `LOCATION_UPDATE`

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `latitude` | number | Yes | −90 to 90 |
| `longitude` | number | Yes | −180 to 180 |
| `accuracy_m` | number | No | 0 to 5000; stored for quality assessment, never returned to the Quest Giver |
| `recorded_at` | ISO 8601 | No | Device timestamp; if more than 2 minutes from server time, server time is used instead |

**Response `202 Accepted`**

```json
{ "accepted": true, "recorded_at": "2026-10-19T15:45:10Z", "seq": 4412, "next_allowed_at": "2026-10-19T15:45:13Z" }
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `403` | `FORBIDDEN_RESOURCE` | Not the Adventurer of the current assignment, including a previous Adventurer after reassignment |
| `409` | `LOCATION_TRACKING_INACTIVE` | Quest is not `in_progress` (FR-023: updates stop when the quest is `paid` or `cancelled`) |
| `429` | `RATE_LIMITED` | Faster than one update per 3 seconds |

**Side effects** — one `LOCATION_UPDATE` row with its `seq`. The latest row is what E-33 returns. Rows are deleted, together with the precise point, when the quest reaches `paid`, `cancelled`, `expired`, or is deleted (FR-023, privacy NFR); a previous Adventurer's rows are deleted at reassignment, so a new Adventurer never inherits positional history (R-08).

### 12.3 E-33 — Read the latest location `[Post-MVP / Not Yet Implemented]`

`GET /api/quests/{id}/location` — Quest Giver or the Adventurer of the current assignment — FR-021, FR-022. Readable while the quest is `accepted`, `in_progress`, or `completed`; the `completed` read is history only and never extends tracking.

**Response `200 OK`**

```json
{
  "quest_id": "e77a…",
  "precision": "precise",
  "point": { "latitude": -7.770981, "longitude": 110.378112 },
  "recorded_at": "2026-10-19T15:45:10Z",
  "is_stale": false,
  "tracking_active": true
}
```

`is_stale` is `true` when no update arrived for more than 60 seconds, so the Quest Giver's map can show "last seen" instead of a live dot — the honest representation of polling rather than streaming. `point` is `null` and `precision` is `"none"` when no update exists yet, and permanently after a terminal transition, because the rows are deleted rather than hidden.

While the quest is `completed`, both participants keep read access to the latest recorded point and to the history, because the confirmation step is exactly when a dispute about where the work happened is most likely (Spec §8.4 item 5). The read is historical: `tracking_active` is `true` only while the quest is `in_progress`, and E-32 refuses new updates with `409 LOCATION_TRACKING_INACTIVE`. Access ends at the next terminal transition, when the rows are deleted.

**Errors**

| Status | Code | Condition |
|---|---|---|
| `401` | `AUTHENTICATION_REQUIRED` | No token |
| `403` | `LOCATION_TRACKING_INACTIVE` | The caller is a participant, but the quest is `paid`, `cancelled`, `expired`, or deleted, so the rows no longer exist |
| `404` | `RESOURCE_NOT_FOUND` | No such quest, or the caller was never a participant and is not the current one. A previous Adventurer receives `404`, not `403`: their relationship to the quest no longer exists, and confirming that it once did would disclose the reassignment (R-08) |

### 12.4 E-34 — Upload completion evidence

`POST /api/v1/quests/{id}/evidence/` — the assigned Adventurer, while the quest is `in_progress` — user story 39, FR-027

**Content type:** `multipart/form-data`

| Part | Type | Required | Rules |
|---|---|---|---|
| `file` | binary | Yes | JPEG, PNG or WebP; ≤ `EVIDENCE_MAX_BYTES` (8 MB); ≥ `EVIDENCE_MIN_WIDTH` × `EVIDENCE_MIN_HEIGHT` (320 × 240) |

**The format is decided from the decoded bytes**, never from the declared
`Content-Type` or the filename: a text file named `.jpg` is refused. The image is
re-decoded and **re-encoded** on the way in, which is what strips EXIF — a photo
of a doorstep must not carry the coordinates of the doorstep. The object is
written under a server-generated key; the uploaded filename is never part of it.

**Response `201 Created`**

```json
{
  "success": true,
  "message": "Evidence uploaded",
  "data": {
    "evidence": {
      "id": "a83c…",
      "url": "https://storage.example.com/evidence/…?X-Amz-Signature=…",
      "url_expires_at": "2026-12-02T17:12:00Z",
      "content_type": "image/jpeg",
      "width": 900,
      "height": 675,
      "byte_size": 28411,
      "moderation_status": "approved",
      "moderation_reason": null,
      "created_at": "2026-12-02T17:02:00Z"
    }
  }
}
```

**This call does not complete the quest.** It attaches evidence and returns. The
Adventurer marks the work done separately with
`POST /api/v1/quests/{id}/complete/`, which is what moves the quest to
`completed`. See §12.4.4 for why the two are split.

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `EVIDENCE_INVALID` | No `file` part, or an empty one |
| `403` | `EVIDENCE_FORBIDDEN` | Caller is not the assigned Adventurer |
| `409` | `QUEST_NOT_IN_PROGRESS` | The quest is not `in_progress` |
| `409` | `EVIDENCE_LIMIT_REACHED` | `EVIDENCE_MAX_ITEMS` (5) non-removed items already exist |
| `413` | `DOCUMENT_TOO_LARGE` | Above `EVIDENCE_MAX_BYTES` |
| `415` | `DOCUMENT_UNPROCESSABLE` / `DOCUMENT_FORMAT_UNSUPPORTED` | Cannot be decoded, or not JPEG/PNG/WebP, or too small |
| `429` | `RATE_LIMITED` | `EVIDENCE` throttle scope (60/hour) |
| `503` | `STORAGE_UNAVAILABLE` | The evidence bucket is unreachable |

**Side effects.** Object written to the private evidence bucket; one
`QUEST_EVIDENCE` row; audit entry `quest_evidence_added` carrying the evidence id,
the moderation verdict and the byte size. **No escrow movement** and no quest
status change — attaching proof costs nothing.

#### 12.4.1 Moderation — synchronous, and honest about it

| State | Meaning |
|---|---|
| `approved` | The moderator accepted the photo. Default verdict. |
| `flagged` | The moderator marked it for a person to look at. **Still stored and still shown to both participants** — a person is the judge, and hiding the photo would hide the thing being judged. `moderation_reason` says why. |
| `removed` | An Admin removed it. The object is **deleted** from the bucket and the row is filtered out of every read. |

There is **no `pending` state and no retry job**. `EvidenceModerator` is a
one-method interface; the shipped `LocalModerator` is deterministic and offline and
returns a verdict in the same request. A `pending` state for a decision already
made would be a lie the client could observe. There is also **no automated content
classification**: the local moderator flags an image too coarse to show work and
approves the rest. A real provider is one class plus `EVIDENCE_MODERATOR`.

The response reports `moderation_status` and `moderation_reason`. It does **not**
report a `moderation_engine`: the engine is deployment configuration, and naming
it per row would imply a per-row provenance the schema does not keep.

#### 12.4.2 Removal — an Admin action with a reason

`POST /api/v1/quests/{id}/evidence/{evidence_id}/remove/` — **Admin only**

```json
{ "reason": "The photo shows a person who did not consent to being in it." }
```

`reason` is required and must be 10–300 characters. The object is **deleted from
the bucket**, not merely hidden: a removal that leaves the bytes reachable is not a
removal. The row keeps `object_key` as the record of what was removed, gains
`moderation_status = removed`, `removed_at`, `removed_by`, and the reason, and is
written to the audit log as `quest_evidence_removed`. A removed item no longer
counts toward completion.

**Errors:** `400 EVIDENCE_INVALID` (reason too short), `401`, `403` (not an
Admin), `404 EVIDENCE_NOT_FOUND`. A second removal answers `200` with the same
row — the outcome the operator asked for is already true.

#### 12.4.3 Extension — mark the work complete

`POST /api/v1/quests/{id}/complete/` — the assigned Adventurer — **not in the
v1.11 contract; added by the implementation**

**Request body:** none.

Moves the quest `in_progress → completed`, records `completed_at`, and fixes
`confirmation_deadline_at` at `completed_at + AUTO_RELEASE_HOURS` (24) when
auto-release is enabled. It refuses with **`409 EVIDENCE_REQUIRED`** unless the
quest carries at least one non-removed evidence item — a removed photo does not
count, so removing the proof cannot leave a completable quest with nothing to
show.

**Response `200 OK`**

```json
{
  "success": true,
  "message": "Work marked complete",
  "data": {
    "quest": { "id": "e77a…", "status": "completed", "completed_at": "2026-12-02T17:02:00Z" },
    "confirmation_deadline": {
      "auto_release_enabled": true,
      "auto_release_at": "2026-12-03T17:02:00Z"
    }
  }
}
```

The deadline is **written onto the quest**, not recomputed at sweep time, so
changing `AUTO_RELEASE_HOURS` later cannot move a promise already made. With
`AUTO_RELEASE_ENABLED=false` no deadline is written and
`auto_release_enabled` reports `false`, so the API never promises a release the
worker will not perform.

**Errors:** `401`; `404 QUEST_NOT_FOUND` (not the assigned Adventurer — a
non-participant learns nothing); `409 QUEST_NOT_IN_PROGRESS` (including a second
call); `409 EVIDENCE_REQUIRED`.

**Side effects:** quest status and timestamps only. **No escrow movement** —
completion opens the confirmation step; the money moves on `E-36`.

#### 12.4.4 Why upload and completion were split (v1.12)

v1.11 defined one call, `POST /api/quests/{id}/proof`, that uploaded a photo *and*
moved the quest to `completed`. The implementation splits them:

- **The Quest Giver needs a request that means "this is not the finished work".**
  When one call does both, every upload is a completion claim, and the only way to
  disagree is to withhold confirmation — which leaves the quest `completed` and
  the escrow locked for 24 hours until auto-release pays it anyway.
- **Completion is a statement, evidence is an artifact.** The Adventurer may attach
  five photos over two minutes and then declare the work done; five separate
  completion events would be five state transitions with four of them wrong.
- **The gate lives where it is enforced.** `POST …/complete/` refuses with `409
  EVIDENCE_REQUIRED` unless at least one non-removed item exists, so the Quest
  Giver is never asked to release escrow against the Adventurer's word.

### 12.5 E-35 — Read the evidence of a quest

`GET /api/v1/quests/{id}/evidence/` — the Quest Giver, the assigned Adventurer, or an Admin — user story 27

**Response `200 OK`** — a bounded array: at most `EVIDENCE_MAX_ITEMS` (5) rows,
oldest first, no cursor. Every row carries a **fresh** short-lived presigned URL
(`PRESIGNED_URL_TTL_SECONDS`, 600 s) and its expiry, because re-reading issues a
new grant:

```json
{
  "success": true,
  "message": "Evidence retrieved successfully",
  "data": {
    "count": 1,
    "results": [
      {
        "id": "a83c…",
        "url": "https://storage.example.com/evidence/…?X-Amz-Signature=…",
        "url_expires_at": "2026-12-02T17:12:00Z",
        "content_type": "image/jpeg",
        "width": 900,
        "height": 675,
        "byte_size": 28411,
        "moderation_status": "approved",
        "moderation_reason": null,
        "created_at": "2026-12-02T17:02:00Z"
      }
    ]
  }
}
```

**The listing never returns an object key.** The key is inside the signed URL's
path — that is what a presigned URL is — but it is not a field, because a key is
what a client would use to build a URL the platform did not authorize.

**Removed items are not listed at all.** Removal deletes the object *and* filters
the row, so the photo stops being reachable rather than merely being hidden.

**Errors** — `401`; `403 EVIDENCE_FORBIDDEN` for anyone who is not a participant
or an Admin; `404 QUEST_NOT_FOUND` for an unknown quest. A stranger who can guess
a quest id learns that the evidence is not theirs, not that it exists.


### 12.6 E-36 — Confirm completion

`POST /api/quests/{id}/confirm` — Quest Giver — UC-012, FR-009, SD-012, transition **T8**

**Request body** — none.

**Response `200 OK`**

```json
{
  "quest": { "id": "e77a…", "status": "paid", "paid_at": "2026-10-19T18:10:00Z" },
  "payout": {
    "payment_amount": 50000,
    "platform_commission": 5000,
    "adventurer_net": 45000,
    "escrow_status": "released",
    "ledger_transaction_id": "9c02…"
  },
  "gamification": { "xp_awarded": 10, "adventurer_xp": 30, "adventurer_level": 2, "level_up": false, "trust_score": 96.40, "completion_rate": 100.00 },
  "rating_window": { "opens_at": "2026-10-19T18:10:00Z", "closes_at": "2026-10-22T18:10:00Z" }
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `403` | `FORBIDDEN_RESOURCE` | Not the Quest Giver |
| `409` | `QUEST_NOT_CONFIRMABLE` | Quest is not `completed` (SD-012: "quest not yet confirmable") |
| `409` | `ESCROW_ALREADY_RELEASED` | The hold is already `released` (defensive guard for the ERD invariant "a quest cannot become Paid unless its escrow is released exactly once") |

**Side effects (one transaction, `select_for_update()` on the quest, the hold, the escrow account, and the Adventurer's available account)**

1. `ESCROW_HOLD` is locked and moved `held → released`; `released_at = now`.
2. One `LEDGER_TRANSACTION` `escrow_release`: debit `USER_ESCROW:<quest>` for `P`, credit `USER_AVAILABLE:<adventurer>` for `net`, credit `PLATFORM_COMMISSION` for `commission`; idempotency key `escrow_release:quest:<quest_id>`. The giver's held balance falls to zero because the escrow account was debited, which is the movement version 1.0 was missing (R-01).
3. `QUEST.status = paid`, `paid_at = now`.
4. `XP_TRANSACTION` of `+10` for the Adventurer with `quest_id` and `reason = "quest_paid"`; `USER_GAMIFICATION.xp` is recomputed as the sum of `XP_TRANSACTION` amounts, and the level is recomputed against the threshold table (FR-029, FR-030). Level never decreases.
5. `completion_rate` and `trust_score` are recomputed from stored events, because a paid quest changes the completion ratio even when no rating is ever submitted. Version 1.0 recalculated only on rating and cancellation, so an unrated paid quest left a stale Trust Score (R-13).
6. Location tracking stops and all `LOCATION_UPDATE` rows and the precise point are deleted (FR-023, privacy NFR).
7. Rating window opens for 3 days (FR-034, FR-035).
8. `AUDIT_LOG` `action = "escrow_released"` with `payment_amount`, `platform_commission`, `adventurer_net`, and the ledger transaction id (FR-042).
9. Notification `funds_released` to the Adventurer (FR-037, user story 72).

### 12.7 E-72 — Leave a tip

`POST /api/v1/quests/{id}/tip/` accepts the authenticated Quest Giver on
`completed` or `paid` quests, including automatic confirmation. Supply
`Idempotency-Key` (8–128 printable characters, nonblank, reserved `gw:` prefix excluded) and a JSON body.

```json
{"amount": 5000, "note": "Terima kasih!"}
```

`amount` is 1–999999999999 whole IDR, within ledger precision. The optional
`note` is trimmed, defaults to an empty string and allows 200 characters.
The server resolves the accepted Adventurer. A **200** response contains
`data` with `quest_id`, `amount`, `note` and the ISO timestamp `created_at`.
E-23 and E-24 include `tip_amount` for the giver only, null until tipped.

The quest lock and unique `TIP.quest_id` enforce one tip across both states.
The receipt stores the giver and key. A matching retry returns that receipt,
including the original timestamp. Concurrent requests serialize. A failed
transfer consumes no key. The journal key is `tip:quest:<quest_id>`.
A single atomic operation debits the giver's available account, credits the
runner's available account in full, records `tip_sent` without the note and
emits `tip_received`. Escrow, commission, quest status and XP are unchanged.

| HTTP | Code | Condition |
|---|---|---|
| 400 | `VALIDATION_ERROR` | Missing or invalid key, amount or note |
| 400 | `INSUFFICIENT_BALANCE` | Available funds cannot cover the tip |
| 401 | Authentication required | No valid session |
| 404 | `QUEST_NOT_FOUND` | Missing, deleted or owned by someone else |
| 409 | `QUEST_NOT_TIPPABLE` | Wrong status or self-transfer |
| 409 | `QUEST_NO_ASSIGNED_ADVENTURER` | Missing accepted assignment |
| 409 | `TIP_ALREADY_SENT` | A different key already funded this quest |
| 409 | `IDEMPOTENCY_KEY_REUSED` | The giver used this key with different quest, amount or note |

## 13. Ratings

### 13.1 Rating object

```json
{
  "id": "f41a…",
  "quest_id": "e77a…",
  "reviewer": { "id": "3a7c…", "full_name": "Bima Saputra", "photo_url": "https://…signed…" },
  "reviewee_id": "9f2c…",
  "score": 5,
  "review": "Bought exactly the right medicine and delivered it in twenty minutes.",
  "created_at": "2026-10-19T19:00:00Z"
}
```

### 13.2 E-37 — Submit a rating

`POST /api/quests/{id}/rating` — either participant of a `paid` quest — UC-013, FR-034, FR-035, SD-013

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `score` | integer | Yes | 1 to 5 inclusive; no half stars (Spec §13.1) |
| `review` | string | No | Up to 500 characters; moderated as text |

The reviewee is implied: if the caller is the Quest Giver the reviewee is the Adventurer of the paid assignment, and vice versa. The client cannot choose a reviewee, which prevents rating a third party.

**Response `201 Created`**

```json
{
  "rating": { "id": "f41a…", "score": 5, "review": "…", "created_at": "2026-10-19T19:00:00Z" },
  "reviewee": { "id": "9f2c…", "trust_score_before": 96.40, "trust_score_after": 96.40, "rating_average": 4.70, "completion_rate": 100.00 },
  "window": { "closes_at": "2026-10-22T18:10:00Z", "rating_submitted": true }
}
```

**Errors** (SD-013 order, with the moderation outcome included)

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | `score` out of range or not an integer; review too long |
| `401` | `AUTHENTICATION_REQUIRED` | No token |
| `403` | `FORBIDDEN_RESOURCE` | Caller is not a participant of this quest |
| `403` | `RATING_NOT_OPEN` | Quest is not `paid` (SD-013: "rating not yet opened") |
| `404` | `RESOURCE_NOT_FOUND` | No such quest |
| `409` | `RATING_ALREADY_SUBMITTED` | The caller already rated this quest; ratings are immutable (user story 51) |
| `410` | `RATING_WINDOW_CLOSED` | More than 3 days after `paid_at` (FR-035) |
| `422` | `CONTENT_PROHIBITED` | Review text rejected by moderation |

**Side effects**

1. `RATING` row with `reviewer_id` and `reviewee_id` resolved by role, unique per `(quest_id, reviewer_id)`.
2. Trust Score and completion rate are recomputed **from stored events**, in the same transaction (FR-031, R-13):

   | Input | Definition |
   |---|---|
   | `completed_paid` | Count of quests where the user was the accepted Adventurer and `QUEST.status = paid` |
   | `cancelled_after_approval` | Count of `QUEST_APPLICATION` rows for the user with `status` in (`withdrawn`, `timed_out`): the accepted Adventurer left after acceptance, either voluntarily or by missing the start window |
   | `completion_rate` | `round_half_up(completed_paid / (completed_paid + cancelled_after_approval) × 100, 2)`; `0.00` when the denominator is zero |
   | `rating_average` | Mean of `RATING.score` received, 2 decimals; `0.00` when there is none |
   | `rating_percentage` | `round_half_up(rating_average / 5 × 100, 2)` |
   | `trust_score` | `round_half_up(rating_percentage × 0.6 + completion_rate × 0.4, 2)` |

   The normalisation of the rating to a percentage is the one interpretive decision in this formula, and it is deliberate. Spec §13.1 locks the weights at 0.6 and 0.4 and the rating scale at 1 to 5; multiplying a 1–5 value by 0.6 and adding a 0–100 percentage produces a maximum of 43.00, which is not a score on any scale a user or a Quest Giver can interpret. Version 1.0 printed an example that evaluated to 40.42 while claiming 87.40, and its documented maximum was 43.00. Version 1.1 keeps the locked weights, converts the rating to the same unit as the completion rate, and thereby produces a 0–100 score. The decision is recorded in §24.4 and its consequence in §24.3 (R-13).
3. `USER_GAMIFICATION.recalculated_at = now`.
4. Notification `new_rating` to the reviewee, one of the four types added in §24.2.
5. `AUDIT_LOG` is not written: a rating is a user action, not a financial or moderation one.
6. No XP change; XP is granted at `paid`, not at rating.
7. A `410` is returned for a closed window rather than deleting anything, so the record of "window missed" stays observable.

### 13.3 E-38 — Read the ratings of a quest

`GET /api/quests/{id}/ratings` — participants of the quest — SD-013 display, user stories 49 and 50

**Response `200 OK`** — a bounded array (at most two ratings, one per direction), ordered oldest first, no cursor (§3.7 rule 7):

```json
{
  "results": [
    { "id": "f41a…", "reviewer": { "id": "3a7c…", "full_name": "Bima Saputra" }, "score": 5, "review": "…", "created_at": "2026-10-19T19:00:00Z" },
    { "id": "c02b…", "reviewer": { "id": "9f2c…", "full_name": "Rani Puspita" }, "score": 4, "review": "…", "created_at": "2026-10-19T20:15:00Z" }
  ],
  "window": { "opens_at": "2026-10-19T18:10:00Z", "closes_at": "2026-10-22T18:10:00Z", "is_open": true, "my_rating_submitted": true },
  "bounded": true,
  "max_items": 2
}
```

`reviewer` never includes the reviewer's `email` or phone number. A rating becomes readable to both participants as soon as it is submitted; there is no double-blind delay, because the specification does not define one.

**Errors** — `401`, `403 FORBIDDEN_RESOURCE` (a caller who is not a participant; the quest itself is Guild-visible, so this is `403` and not `404`), `404 RESOURCE_NOT_FOUND` (no such quest).

## 14. Chat

E-39, E-40, E-46 and E-67 require a bearer token. Anonymous requests receive
`401`. Success examples in these sections show the envelope's `data` field.
All participant summaries use the public username for `full_name` and a nullable
signed `photo_url`. A legal identity is never exposed through chat.

### 14.1 Message object

```json
{
  "id": "7d3e…",
  "conversation_id": "5c9d…",
  "assignment_id": "b0f4…",
  "seq": 8814,
  "updated_seq": 8814,
  "sender": { "id": "9f2c…", "full_name": "rani", "photo_url": "https://…signed…" },
  "body": "I am at the pharmacy now.",
  "attachment": null,
  "moderation_status": "approved",
  "sent_at": "2026-10-19T15:50:00Z",
  "read_at": null,
  "deleted_at": null
}
```

`attachment` is either `null` or `{ "url": "…signed…", "expires_at": "…", "moderation_status": "approved" }`. An approved, live message has text, an image or both. Pending images and their captions are visible only to the sender. A rejected or deleted message has an empty body and no attachment. The sender also receives `moderation_engine`.

`assignment_id` is the accepted application that owns the conversation, so a message always belongs to one assignment and can never be read through another (§14.2, R-08). `seq` orders sends. `updated_seq` advances for receipts, review decisions and deletion, preserving the original position (§3.10.1). `deleted_at` is set for a moderated message, whose `body` and `attachment` are erased.

### 14.2 E-39 — Read the chat history

`GET /api/v1/quests/{id}/chat/` — Quest Giver or the Adventurer of the current assignment, quest `accepted`, `in_progress`, `completed`, or `paid` — UC-014, FR-024, SD-014

**Conversation routing.** `/quests/{id}/chat/` resolves to **one** conversation by default: the one belonging to the current accepted assignment. The Quest Giver may instead pass `conversation_id` to read a closed conversation from an earlier assignment; the previous Adventurer receives no path to any conversation of that quest after reassignment (R-08). After a reassignment there is a new conversation, and the path without `conversation_id` resolves to the new one. Closed assignments are listed by E-67, which returns summaries without message content.

**Query parameters**

| Parameter | Type | Rules |
|---|---|---|
| `conversation_id` | uuid | Optional. Selects a specific conversation of this quest. Only the Quest Giver may use it, and only for a closed conversation. A current participant omitting it reads the current conversation. An Adventurer who is not the current assignment's Adventurer receives `404` |
| `assignment_id` | uuid | Optional for the current thread. A changed assignment fails with `403 CHAT_NOT_AVAILABLE`. |
| `cursor`, `limit` | string, integer | Signed continuation scoped to viewer, conversation, `after_seq` and `since`. Default 20, minimum 1, capped at 100. The initial page covers the newest messages, in ascending send order. Subsequent pages cover earlier messages. |
| `after_seq` | integer | The polling mechanism: return messages and updates with `seq > after_seq` or `updated_seq > after_seq`, plus `latest_seq` |
| `since` | ISO 8601 date-time | Compatibility only: inclusive (`sent_at >= since`). Clients must de-duplicate by `id`; `after_seq` is the documented mechanism |
| `mark_read` | boolean | `true` marks the messages returned by this response as read for the caller. Reading a page marks only the messages in that page, and only those sent by the other participant |

**Response `200 OK`**

```json
{
  "conversation": { "id": "5c9d…", "quest_id": "e77a…", "assignment_id": "b0f4…",
    "quest_title": "Pick up a prescription", "my_role": "quest_giver",
    "other_participant": { "id": "9f2c…", "full_name": "rani", "photo_url": null },
    "created_at": "2026-10-19T15:20:00Z", "closed_at": null, "is_read_only": false },
  "results": [ { "id": "7d3e…", "seq": 8814, "updated_seq": 8814, "body": "I am at the pharmacy now.", "sent_at": "2026-10-19T15:50:00Z", "deleted_at": null } ],
  "latest_seq": 8814,
  "next_cursor": null,
  "has_more": false
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `403` | `CHAT_NOT_AVAILABLE` | The current conversation's quest has not reached `accepted`, or has been cancelled or expired, or the caller is a participant of that quest but not of the selected conversation |
| `404` | `RESOURCE_NOT_FOUND` | No such quest, no conversation exists yet, or the caller has no relationship to this quest or conversation. An outsider never learns that a conversation exists (§3.6.3) |
| `400` | `POLL_CURSOR_TOO_OLD` | More than `POLL_BACKFILL_MAX_ROWS` (default 500) changes. Refresh the newest page. |
| `400` | `INVALID_CURSOR`, `CURSOR_FILTER_MISMATCH`, `VALIDATION_ERROR` | Expired or invalid cursor, different viewer or filters, or malformed parameters |

Each `results` entry is a §14.1 message, abbreviated above. `my_role` is
`quest_giver` or `adventurer`. Sending is allowed for current active participants
during `accepted` and `in_progress`. Closed archives, `completed` and `paid` quests,
and suspended callers have `is_read_only=true`.

With `mark_read=true`, approved, undeleted messages from the other participant on
this page receive their first `read_at`. The default is false. Receipts advance
`updated_seq` so the sender can see them through polling.

Poll every 3–5 seconds while focused. Start with the initial `latest_seq`. For each
poll, retain the original `after_seq` and follow `next_cursor` until `has_more` is
false, then save the returned `latest_seq`. Merge changes by message ID, keeping
the greatest `updated_seq` and displaying in `seq` order. Each poll is bounded
by its first page's snapshot. Later changes appear on the next poll.

### 14.3 E-40 — Send a message

`POST /api/v1/quests/{id}/chat/` — Quest Giver or the Adventurer of the current assignment, quest `accepted` or `in_progress` — UC-014, FR-024, FR-025, FR-026, SD-014

**Content type:** `application/json` for text, `multipart/form-data` when an image is attached.

| Field | Type | Required | Rules |
|---|---|---|---|
| `body` | string | Conditional | 1 to 1,000 characters after trimming, required without an image |
| `assignment_id` | UUID | No | Pins the intended current assignment so a stale draft cannot reach a replacement |
| `client_id` | UUID | No | Use the same value on retries of the same message. Within one conversation and sender the first stored message wins. The response is `201` with that message and no duplicate event. |
| `file` | binary | Conditional | JPEG/PNG/WebP, ≤ 5 MB; required unless `body` is present |

A request with neither field, or with both empty after trimming, returns `400 VALIDATION_ERROR`.

**Response `201 Created`** — the message object (§14.1) with `moderation_status: "approved"`.

With `CHAT_MODERATION_API_KEY` set, chat submits text and decoded images to
OpenAI moderation with a two-second timeout. When no decision is available,
text uses a local keyword check. If `IMAGE_MODERATION_SIMULATION=true` (default),
images are stored with `201` and `moderation_status: "pending"`. Only the sender
sees the signed URL and caption. The recipient sees a placeholder. With a key,
`manage.py sweep` retries up to 50 pending images per run. Approval releases the
message and sends the notification. Rejection clears the image and caption.

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Empty message, both fields absent, or `file` on a `completed`/`paid` quest |
| `403` | `CHAT_NOT_AVAILABLE` | Quest not `accepted`/`in_progress`, quest is `completed`/`paid`/`cancelled`/`expired`, caller is not a participant of the current assignment, or the assignment is closed |
| `413` | `FILE_TOO_LARGE` | Image above limit |
| `415` | `UNSUPPORTED_FILE_TYPE` | Image type not accepted, or not decodable |
| `422` | `CONTENT_PROHIBITED` | Moderation rejects the text or image (SD-014); nothing is stored |
| `403` | `ACCOUNT_SUSPENDED` | Suspended sender |
| `404` | `RESOURCE_NOT_FOUND` | Unknown quest |
| `429` | `RATE_LIMITED` | `DJANGO_THROTTLE_CHAT` defaults to 30 sends per minute per caller |
| `503` | `STORAGE_UNAVAILABLE`, `DEPENDENCY_UNAVAILABLE` | Upload failed or image review unavailable with simulation disabled |

**Side effects**

1. Text or image moderated **before** persistence (§3.13); on rejection no `MESSAGE` row exists, so a rejected message can never be replayed from history.
2. `MESSAGE` row with `moderation_status = approved` (or `pending` for a simulated image), `seq` assigned in the transaction, `updated_seq = seq`.
3. Approval emits `new_message` to the other participant with `quest_id`, `assignment_id`, `conversation_id`, `message_id` and `seq`. Mobile pins notification links to the original assignment to avoid acknowledging a replacement's messages. There is no presence signal. An open chat still receives an inbox event.
4. `read_at` starts `null` and, when the image is `pending`, the recipient's notification is sent only after approval.
5. No audit entry; chat is not an Admin or financial action, and Admin deletion is audited separately (E-46).

## 15. Reports

### 15.1 Report object

```json
{
  "id": "2f9a…",
  "reporter": { "id": "9f2c…", "full_name": "Rani Puspita" },
  "target_type": "message",
  "target_id": "7d3e…",
  "target_summary": {
    "message_excerpt": "…send me your bank details and I will transfer outside the app…",
    "quest_id": "e77a…",
    "quest_title": "Buy medicine at the pharmacy",
    "reported_user": { "id": "3a7c…", "full_name": "Bima Saputra" }
  },
  "category": "fraud",
  "reason": "Asked me to move the payment off the platform.",
  "status": "open",
  "resolution": null,
  "resolved_by": null,
  "resolved_at": null,
  "linked_moderation_actions": [],
  "created_at": "2026-10-19T20:30:00Z"
}
```

`target_summary` is a read-time projection so that an Admin does not have to open three resources to judge a report. It is populated differently per `target_type` and is present on Admin reads only.

`resolution`, `resolved_by`, and `resolved_at` are the fields that make the report lifecycle closeable. `resolution` is one of `quest_deleted`, `message_deleted`, `user_suspended`, `user_banned`, `no_violation`; a report reaches `resolved` or `rejected` only through an Admin decision that names it, and `linked_moderation_actions` lists those decisions so that a report and the action it produced can be read together (R-12).

### 15.2 E-41 — Create a report

`POST /api/reports` — authenticated (any status, not verified-only) — FR-028, SD-020

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `target_type` | enum | Yes | `quest`, `user`, `message` (`report_target_type`, §3.12) |
| `target_id` | UUID | Yes | Must exist and must be visible to the reporter |
| `category` | enum | Yes | `fraud`, `harassment`, `prohibited_content`, `spam`, `false_information`, `other` |
| `reason` | string | Yes | 10 to 1000 characters; moderated for abuse, not for content policy |

**Response `201 Created`**

```json
{
  "report": {
    "id": "2f9a…",
    "target_type": "message",
    "target_id": "7d3e…",
    "category": "fraud",
    "status": "open",
    "created_at": "2026-10-19T20:30:00Z"
  },
  "message": "Your report has been received and will be reviewed by an Admin."
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Missing field, reason too short, unknown category |
| `404` | `TARGET_NOT_FOUND` | `target_id` does not exist or is not visible to the reporter (SD-020: "target not found") |
| `409` | `DUPLICATE_REPORT` | The same reporter already has an `open` or `forwarded` report on the same target (SD-020, user story 48) |
| `403` | `SELF_REPORT_FORBIDDEN` | The reporter is the target |
| `429` | `RATE_LIMITED` | 10 per day |

**Side effects**

1. `REPORT` row with `status = open`, polymorphic `target_type` + `target_id` (ERD View 3).
2. The report enters the Admin queue read by E-42 (SD-020 closing note: "report with status Open enters the Admin queue").
3. No notification to the reported party — informing a suspect would defeat the purpose and expose the reporter.
4. `AUDIT_LOG` is not written at creation; the audit trail starts when an Admin acts (E-44, E-45).

**Target visibility rule** — a reporter may report only what they can already see: a message in their own conversation, a quest visible in the Guild or owned by them, and a user they have interacted with or whose profile they can open. This prevents the report form from being used to confirm whether an arbitrary UUID exists.

### 15.3 E-42 — Admin: list reports

`GET /api/admin/reports` — Admin only — UC-017, FR-039, SD-017, SD-018 first step

**Query parameters**

| Parameter | Type | Default | Rules |
|---|---|---|---|
| `status` | enum list | `open` | `open`, `forwarded`, `resolved`, `rejected` |
| `category` | enum list | all | Report categories of E-41 |
| `target_type` | enum list | all | `quest`, `user`, `message` |
| `created_from`, `created_to` | ISO 8601 date-time | — | Inclusive bounds |
| `sort` | enum | `created_at` | `created_at` (oldest first), `-created_at` |
| `page`, `page_size` | integer | 1, 50 | Page-number pagination |

**Response `200 OK`** — page-number envelope of report objects (§15.1) plus counts by status:

```json
{
  "count": 24,
  "page": 1,
  "page_size": 50,
  "total_pages": 1,
  "status_counts": { "open": 21, "forwarded": 2, "resolved": 1, "rejected": 0 },
  "results": [ { "id": "2f9a…", "target_type": "message", "category": "fraud", "status": "open", "created_at": "2026-10-19T20:30:00Z" } ]
}
```

`status_counts` is computed over the same filter set except `status` and `page`, so the dashboard tabs can show their own badges without extra calls (user story 66).

**Errors** — `401`, `403 FORBIDDEN_ROLE`.

### 15.4 E-43 — Admin: read one report

`GET /api/admin/reports/{id}` — Admin only — UC-017, SD-017 detail, SD-018 detail

**Response `200 OK`** — the full report object including `target_summary`, the reporter's identity and history (`reports_submitted`, `reports_upheld`), and the moderation actions already taken on it:

```json
{
  "…": "…",
  "reporter": { "id": "9f2c…", "full_name": "Rani Puspita", "account_status": "active", "verification_status": "verified", "reports_submitted": 2, "reports_upheld": 1 },
  "moderation_actions": [ { "id": "88ac…", "action": "user_suspended", "reason": "Repeated off-platform payment requests.", "admin_id": "a0c3…", "created_at": "2026-10-19T21:00:00Z" } ]
}
```

**Errors** — `401`, `403 FORBIDDEN_ROLE`, `404 RESOURCE_NOT_FOUND`.

### 15.5 E-44 — Admin: forward a report to a moderation flow

`POST /api/admin/reports/{id}/forward` — Admin only — UC-018, SD-018

SD-018 forwards quest reports to quest moderation (SD-015) and user reports to user moderation (SD-016).

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `destination` | enum | Yes | `quest_moderation` or `user_moderation` |
| `note` | string | No | Up to 500 characters; recorded on the action |

**Response `200 OK`**

```json
{
  "report": { "id": "2f9a…", "status": "forwarded", "forwarded_to": "quest_moderation" },
  "next_action": { "flow": "quest_moderation", "resource": "/api/admin/quests/e77a…", "required_report_id": "2f9a…" }
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Missing `destination` |
| `409` | `FORWARD_DESTINATION_MISMATCH` | `destination` does not match `target_type`: a `quest` target may only go to `quest_moderation`, a `user` target only to `user_moderation`. A `message` target is handled in place (E-46) and cannot be forwarded |
| `409` | `REPORT_ALREADY_HANDLED` | Status is `resolved` or `rejected` |
| `404` | `RESOURCE_NOT_FOUND` | No such report |

**Side effects**

1. `REPORT.status = forwarded`; `forwarded_to` and `forwarded_at` recorded.
2. `MODERATION_ACTION` row with `action = "report_forwarded"`, `report_id` set, the destination in the reason/metadata, and the Admin id.
3. `AUDIT_LOG` `action = "report_forwarded"`.
4. The report stays in the queue with status `forwarded` until the destination flow produces a decision.

**How a forwarded report is resolved.** `next_action.required_report_id` is not decoration: E-56, E-59, and E-60 accept `report_id` and write a `MODERATION_ACTION` row that carries it, and that write is what moves the report to `resolved`. Version 1.0 promised the destination decision would resolve the report while neither suspend nor ban accepted a report identifier, so a forwarded report could never reach a terminal state (R-12). The rule is:

- A forward creates a link. The link is satisfied by exactly one decision action that names the report.
- A decision without `report_id` is allowed (an Admin may act on their own observation) and resolves no report; `MODERATION_ACTION.report_id` is nullable for that case.
- A decision with `report_id` must target the same object as the report; a mismatch returns `409 REPORT_TARGET_MISMATCH` and changes nothing.
- When a user-level decision resolves one report, other open reports on the same user are **not** silently closed. They remain open, and E-43 shows the decision in `linked_moderation_actions` so that the next Admin can resolve them explicitly with a note. Automatic bulk closure would make it impossible to tell which report was actually judged.

### 15.6 E-45 — Admin: reject a report

`POST /api/admin/reports/{id}/reject` — Admin only — UC-018, SD-015, SD-016, user story 64

Used both for an unfounded report and as the "no violation" verdict after reviewing a quest or a user.

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `reason` | string | Yes | 10 to 500 characters |

**Response `200 OK`**

```json
{ "report": { "id": "2f9a…", "status": "rejected", "resolution": "no_violation", "resolved_by": "a0c3…", "resolved_at": "2026-10-19T21:10:00Z" } }
```

**Errors** — `400 VALIDATION_ERROR`, `403 FORBIDDEN_ROLE`, `404 RESOURCE_NOT_FOUND`, `409 REPORT_ALREADY_HANDLED`.

**Side effects** — report → `rejected` with `resolution = "no_violation"`, `resolved_by`, `resolved_at`; `MODERATION_ACTION` `action = "report_rejected"` with `report_id`; `AUDIT_LOG` entry. The reporter is **not** notified, because telling a reporter that a report was rejected invites retaliation or repeated filing; the report remains visible in the reporter's own history if such a screen is added later.

### 15.7 E-46 — Admin: delete a violating chat message

`DELETE /api/v1/admin/chat/{messageId}/` — Admin only — UC-018, SD-018 message branch

`messageId` identifies a single `MESSAGE`. The moderation permission does not grant access to the participants’ chat listing.

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `report_id` | UUID | No | Resolve a matching open report. Omit to remove the message independently. |
| `reason` | string | Yes | 10 to 500 characters |

**Response `200 OK`**

```json
{
  "message": { "id": "7d3e…", "deleted": true, "deleted_at": "2026-10-19T21:15:00Z", "seq": 8814, "updated_seq": 8840 },
  "report": { "id": "2f9a…", "status": "resolved", "resolution": "message_deleted", "resolved_by": "a0c3…", "resolved_at": "2026-10-19T21:15:00Z" }
}
```

**Errors** — `400 VALIDATION_ERROR`, `403 PERMISSION_DENIED`, `404 RESOURCE_NOT_FOUND`, `404 REPORT_NOT_FOUND`, `409 MESSAGE_ALREADY_DELETED`, `409 REPORT_TARGET_MISMATCH`, `409 REPORT_ALREADY_HANDLED`.

**Side effects**

1. `MESSAGE` soft-deleted: `body` and attachment are erased and the object is deleted from storage, while a tombstone row remains with its original `seq`, a new `updated_seq`, and `deleted_at`. Ordering and polling therefore do not break, and a poller that already has the message receives the tombstone as an update rather than a silent change (§3.10.1, R-16).
2. If `report_id` is present, `REPORT.status = resolved`, `resolution = "message_deleted"`, `resolved_by`, `resolved_at`. If it is absent, no report row changes and the `report` block is omitted from the response.
3. `MODERATION_ACTION` `action = "message_deleted"` with `report_id` when supplied, otherwise with `report_id: null`; `AUDIT_LOG` entry either way.
4. Both conversation participants are notified with type `message_removed`, carrying `quest_id`, `assignment_id`, `conversation_id`, `message_id`, `seq`, and `updated_seq` in the payload. The notification is the trigger for the client to re-poll from its stored watermark, which is how a moderation change reaches a client that is not currently reading the conversation (R-16). SD-018 does not draw this notification, so it is an API proposal, recorded in §24.2 rather than attributed to the diagram.

## 16. Notifications

### 16.1 Notification object

```json
{
  "id": "6e0b…",
  "type": "application_approved",
  "payload": {
    "quest_id": "e77a…",
    "quest_title": "Buy medicine at the pharmacy",
    "application_id": "b0f4…"
  },
  "read_at": null,
  "created_at": "2026-10-19T15:20:00Z"
}
```

`payload` is a small object of identifiers and display strings; it never contains money movement details beyond an amount, and never contains a KTP reference, a precise coordinate, or a chat body. The client uses `type` to choose a deep link and `payload` to fill it.

### 16.2 Notification production matrix

Notifications are produced by the backend as a side effect of the transitions that already exist; there is no endpoint that creates one.

| Type | Emitted by | Recipient | Payload keys | FR / user story |
|---|---|---|---|---|
| `new_application` | E-26 apply | Quest Giver | `quest_id`, `quest_title`, `application_id` | FR-036, story 69 |
| `application_approved` | E-28 approve | Adventurer | `quest_id`, `quest_title`, `application_id` | FR-037, story 70 |
| `application_rejected` | E-28 (auto-reject others), E-29 | Adventurer | `quest_id`, `quest_title`, `application_id` | FR-037, story 70 |
| `quest_cancelled` | E-25 cancellation, E-56 admin deletion, E-60 ban, T10 expiry worker, T14 deadline worker | Adventurer (every closed applicant) | `quest_id`, `quest_title`, `application_id`, `cancelled_by` (`quest_giver`, `admin`, or `system_expiry`) | FR-037, story 70, Spec §5.5 |
| `assignment_timed_out` | T13 assignment-timeout worker | Quest Giver | `quest_id`, `quest_title`, `application_id`, `reopened` | story 31, Spec §5.4 |
| `quest_reopened` | E-30 Adventurer cancels | Quest Giver | `quest_id`, `quest_title` | story 31 |
| `evidence_uploaded` | E-34 approved | Quest Giver | `quest_id`, `evidence_id` | FR-037, story 71 |
| `tip_received` | E-72 | Accepted Adventurer | `quest_id`, `amount`, optional `note` | §12.7 |
| `funds_released` | E-36 confirm, T9 | Adventurer | `quest_id`, `amount`, `adventurer_net` | FR-037, story 72 |
| `new_message` | E-40 send | Other participant | `quest_id`, `assignment_id`, `conversation_id`, `message_id`, `seq` | FR-038, story 73 |
| `verification_approved` | E-09 | The user | `verification_status`, `account_status` | story 74 |
| `verification_rejected` | E-10 | The user | `rejection_reason` | story 74 |
| `new_rating` | E-37 | Reviewee | `quest_id`, `rating_id`, `score` | SD-013 |
| `quest_expired` | T10 worker, T14 worker | Quest Giver | `quest_id`, `refunded_amount` | story 30 |
| `message_removed` | E-46 | Both participants | `quest_id`, `assignment_id`, `conversation_id`, `message_id`, `seq`, `updated_seq` | SD-018 |
| `withdrawal_settled` | E-66 reconciliation, E-62 payout callback | Withdrawal owner | `withdrawal_id`, `amount` | FR-011 |
| `withdrawal_failed` | E-62 payout callback, E-66 reconciliation | Withdrawal owner | `withdrawal_id`, `amount`, `failure_reason` | FR-011 |
| `sanction_lifted` | E-64, sanction-expiry worker | The user | `account_status`, `reason_code` | Spec §4.5 item 3 |

**Implementation note.** All five endpoints are live. The row is written in the
caller's transaction, so a rolled-back transition leaves no notification, and the
push is dispatched on `transaction.on_commit`, so a phone is never told about
something that did not happen. Push delivery itself is a `PUSH_DISPATCHER` seam:
the shipped implementation makes no network call because this build holds no Expo
credential, and a deployment supplies its own. E-40 and E-46 emit `new_message` and
`message_removed` respectively. One matrix cell is
deliberately unimplemented: a ban (E-60) reopens the quests the banned account was
assigned, and no type in this matrix describes that to the Quest Giver.

Delivery is a `NOTIFICATION` row plus a best-effort push through Expo Push to every `PUSH_DEVICE` of the recipient. A push failure never fails the originating request: the row is the durable record, the push is an optimisation (user stories 69 to 74 all survive one missed push because the in-app list is authoritative). Every notification carries a `seq` of its own, so the in-app list is pollable with `after_seq` and a client that reconnects after missing a push still learns about the change (§3.10.1).

`cancelled_by` on `quest_cancelled` takes `quest_giver`, `admin`, or `system_expiry`. It describes who ended the quest; it is not the application status. An expired quest closes applications with `application_status: expired` while the notification carries `cancelled_by: system_expiry`, so a client never mistakes an expiry for a rejection or a giver cancellation.

### 16.3 E-47 — List my notifications `[Implemented]`

`GET /api/notifications` — authenticated — FR-036 to FR-038

**Query parameters** — `unread_only` (boolean, default `false`), `type` (enum list), `after_seq` (integer, polling watermark), `cursor`, `limit` (cursor pagination, newest first by `seq`).

**Response `200 OK`**

```json
{
  "results": [ { "id": "6e0b…", "seq": 2210, "type": "application_approved", "payload": { "quest_id": "e77a…" }, "read_at": null, "created_at": "2026-10-19T15:20:00Z" } ],
  "next_cursor": null,
  "has_more": false,
  "latest_seq": 2210,
  "unread_count": 3
}
```

**Errors** — `400 VALIDATION_ERROR`, `400 INVALID_CURSOR`, `401`.

### 16.4 E-48 — Mark one notification as read `[Implemented]`

`POST /api/notifications/{id}/read` — authenticated owner — notification badge behaviour

**Response `200 OK`** — `{ "id": "6e0b…", "read_at": "2026-10-20T08:00:00Z", "unread_count": 2 }`.

**Errors** — `401`, `404 RESOURCE_NOT_FOUND` (another user's notification is indistinguishable from a missing one).

**Side effects** — `NOTIFICATION.read_at` set once; a second call returns `200` with the original timestamp rather than an error, because marking read is naturally idempotent.

### 16.5 E-49 — Mark all notifications as read `[Implemented]`

`POST /api/notifications/read-all` — authenticated owner — bulk badge clear

**Response `200 OK`** — `{ "marked_read": 3, "unread_count": 0 }`.

**Errors** — `401`.

### 16.6 E-50 — Register a push device `[Implemented]`

`POST /api/devices` — authenticated — ERD `PUSH_DEVICE`, FR-036 to FR-038

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `expo_push_token` | string | Yes | Must match Expo's token format; unique across the platform |
| `platform` | enum | Yes | `android`, `ios` |

**Response `201 Created`** — `{ "id": "…", "platform": "android", "last_seen_at": "2026-10-20T08:00:00Z" }`.

**Errors** — `400 VALIDATION_ERROR`, `401`.

**Side effects** — a new `PUSH_DEVICE` row, or, when the token already exists for another account, the row is **reassigned** to the caller (the device changed hands) and `last_seen_at` is refreshed. This is the only correct behaviour for a shared or second-hand phone and it prevents one user's notifications reaching another.

### 16.7 E-51 — Remove a push device `[Implemented]`

`DELETE /api/devices/{expo_push_token}` — authenticated owner — logout cleanup

**Response `204 No Content`**. **Errors** — `401`, `404 RESOURCE_NOT_FOUND`.

**Side effects** — the row is deleted. The client calls this on logout-with-device-forget; a plain logout keeps the device registered so the user still receives notifications on their own phone.

---

## 17. Gamification

### 17.1 E-52 — Read my gamification profile

`GET /api/gamification/me` — authenticated — FR-029 to FR-033

**Query parameters** — `xp_cursor`, `xp_limit` for the embedded XP history continuation, defaulting to the first page of 20 and a maximum of 100 (R-20).

**Response `200 OK`**

```json
{
  "xp": 80,
  "level": 3,
  "level_thresholds": { "current_level_min_xp": 80, "next_level_min_xp": 150 },
  "level_thresholds_configured": true,
  "trust_score": 96.40,
  "trust_score_components": {
    "rating_average": 4.70,
    "rating_percentage": 94.00,
    "rating_weight": 0.6,
    "completion_rate": 100.00,
    "completion_weight": 0.4,
    "formula": "round_half_up(rating_percentage * 0.6 + completion_rate * 0.4, 2)"
  },
  "completion_rate": 100.00,
  "completed_quests": 17,
  "cancelled_after_approval": 0,
  "badges": [ { "code": "first_quest", "name": "First Quest", "criteria": "Complete your first quest", "awarded_at": "2026-10-01T10:00:00Z" } ],
  "xp_history": { "results": [ { "quest_id": "e77a…", "amount": 10, "reason": "quest_paid", "created_at": "2026-10-19T18:10:00Z" } ], "next_cursor": null, "has_more": false },
  "recalculated_at": "2026-10-19T19:00:00Z"
}
```

**Every exposed score is reproducible from the exposed inputs and from stored events** (R-13). `trust_score_components` carries the exact inputs and the formula string, so a user or a test can recompute `96.40` from `94.00 × 0.6 + 100.00 × 0.4`. `completed_quests` is a count of paid quests, not a stored counter; `xp` is the sum of `XP_TRANSACTION` amounts; `completion_rate` is defined in §13.2.

Recompute triggers, stated exhaustively: a quest reaching `paid` (completion count and ratio change even if nobody ever rates), a rating being submitted, and an assignment ending in `withdrawn`, `timed_out`, or a T14 deadline expiry after acceptance. A nightly reconciliation job recomputes the aggregate for every user who has a paid or cancelled event in the last 24 hours and alerts on any disagreement with the stored aggregate, which is what makes `USER_GAMIFICATION` a cache that can be rebuilt rather than a second source of truth (R-13).

When `LEVEL_XP_THRESHOLDS` is configured, `level` is the highest threshold reached and `level_thresholds.next_level_min_xp` is the next configured threshold, or `null` at the top configured level. The MVP configuration is the table in Spec §10. A later threshold revision is a configuration change, not a schema change.

**Errors** — `401`, `400 INVALID_CURSOR`.

### 17.2 E-53 — Read the leaderboard

`GET /api/gamification/leaderboard` — authenticated — FR-032

**Query parameters**

| Parameter | Type | Default | Rules |
|---|---|---|---|
| `period` | enum | `weekly` | `weekly` or `monthly`. `weekly` = the current ISO week, Monday 00:00 to Sunday 23:59:59 in `LEADERBOARD_TIMEZONE` (default `Asia/Jakarta`); `monthly` = the current calendar month in the same zone. Both windows are inclusive of their first second and last second |
| `metric` | enum | `xp` | `xp` only in the MVP. The field exists so that a future metric does not break the shape |
| `limit` | integer | 20 | 1 to 100 |

**Response `200 OK`**

```json
{
  "period": "weekly",
  "window": { "from": "2026-10-19T00:00:00Z", "to": "2026-10-25T16:59:59Z", "timezone": "Asia/Jakarta", "label": "19 October 2026 to 25 October 2026" },
  "results": [
    { "rank": 1, "user": { "id": "9f2c…", "full_name": "rani", "photo_url": "https://…signed…", "level": 3, "trust_score": 96.40 }, "xp_earned": 40, "quests_completed": 4 }
  ],
  "me": { "rank": 12, "xp_earned": 10, "quests_completed": 1 }
}
```

The window is returned in **UTC with `Z`**, as §3.10 requires, and the local zone is reported in `timezone`; version 1.0 returned offset timestamps, which contradicted the global representation rule. `label` is a display string; clients must not parse it (R-20).

`me` is present even when the caller is outside the top `limit`, which is what user story 58 asks for. It is `null` for a caller with no paid quests in the window.

Ordering is `xp_earned` descending, then `quests_completed` descending, then `user.id` ascending, so equal scores have a stable rank. `rank` is the position in that total order; ties are broken rather than shared, which keeps a rank meaningful without a dense-ranking rule the specification does not define. The response is a complete top-`limit` with no continuation: `limit` is capped at 100, there is no `next_cursor` and no `has_more`, and `me` carries the caller's own position outside that window (§3.7 rule 7).

The leaderboard is computed from `XP_TRANSACTION` rows within the window; no denormalised leaderboard table is required (IMPL). It is explicitly decorative (Spec §10.4): nothing in the API gates access on leaderboard position.

**Errors** — `400 VALIDATION_ERROR` (bad `period` or `limit`), `401`.

### 17.3 Badges

Badges are awarded automatically by the `BADGE.criteria` evaluation run inside the same transaction as each `paid` transition (FR-033), so a badge cannot be awarded for a quest that never reached `paid` and cannot be missed because the job ran before the commit. There is no award endpoint and no manual grant; a badge that does not exist in the `BADGE` table cannot be produced by the API. `GET /api/gamification/me` (E-52) returns the caller's badges and `GET /api/users/{id}` (E-13) returns another user's, which is the whole badge API surface.

---

## 18. Admin Moderation

Every endpoint in this section requires an Admin token, writes a `MODERATION_ACTION` row where a decision is made, and writes an `AUDIT_LOG` row for every state change, satisfying FR-042.

Three boundaries apply to all of them:

- An Admin never receives a precise coordinate, on any path. Moderation needs to know where a quest is in the aggregate, not to stand at the door. The Admin quest view returns the fuzzy area and a distance band; the precise point is available to no one outside the two participants, and after a terminal transition to no one at all (§18.2, R-09).
- An Admin never receives a KTP image except through E-08, and only while holding the review claim.
- Every decision endpoint accepts an optional `report_id`. When it is present the decision resolves that report; when it is absent the decision resolves none. `MODERATION_ACTION.report_id` is nullable for that reason (§15.5, R-12).

### 18.1 E-54 — Admin: list reported quests

`GET /api/admin/quests/reported` — Admin only — UC-015, SD-015

**Query parameters**

| Parameter | Type | Default | Rules |
|---|---|---|---|
| `status` | enum list | `open`, `forwarded` | `open`, `forwarded`, `resolved`, `rejected` |
| `category` | enum list | all | `fraud`, `harassment`, `prohibited_content`, `spam`, `false_information`, `other` |
| `created_from`, `created_to` | ISO 8601 | — | Inclusive bounds on the newest report |
| `sort` | enum | `-report_count` | `report_count`, `-report_count`, `created_at`, `-created_at`; `id` ascending as the tie-break |
| `page`, `page_size` | integer | 1, 20 | Page-number pagination |

Every parameter is optional and every domain is closed: an unknown `status` or `category` value returns `400 VALIDATION_ERROR` naming the value, rather than being ignored. Version 1.0 left the status and category domains undefined on this endpoint while defining them on E-42 (R-20).

**Response `200 OK`** — page-number envelope:

```json
{
  "count": 5,
  "page": 1,
  "page_size": 20,
  "total_pages": 1,
  "results": [
    {
      "quest": { "id": "e77a…", "title": "Buy medicine at the pharmacy", "status": "open", "payment_amount": 50000, "created_at": "2026-10-19T14:00:00Z" },
      "report_count": 3,
      "latest_report": { "id": "2f9a…", "category": "prohibited_content", "created_at": "2026-10-19T20:30:00Z" },
      "quest_giver": { "id": "3a7c…", "full_name": "Bima Saputra", "account_status": "active" }
    }
  ]
}
```

**Errors** — `401`, `403 FORBIDDEN_ROLE`, `400 VALIDATION_ERROR`.

### 18.2 E-55 — Admin: read one quest for moderation

`GET /api/admin/quests/{id}` — Admin only — UC-015, SD-015 detail

**Response `200 OK`** — the quest object with moderation-relevant additions:

```json
{
  "quest": { "id": "e77a…", "title": "…", "description": "…", "status": "open", "payment_amount": 50000, "expires_at": "2026-10-21T14:00:00Z" },
  "quest_giver": { "id": "3a7c…", "full_name": "…", "account_status": "active", "verification_status": "verified", "trust_score": 92.10 },
  "adventurer": null,
  "location": { "precision": "fuzzy", "center": { "latitude": -7.771234, "longitude": 110.377890 }, "radius_m": 500, "label": "Depok, Sleman (approximate area)" },
  "location_precision_note": "Precise coordinates are available only to the Quest Giver and the current Adventurer, and are deleted once the quest is paid, cancelled, or expired.",
  "escrow": { "status": "held", "amount": 50000, "released_at": null },
  "reports": [ { "id": "2f9a…", "category": "prohibited_content", "status": "open", "created_at": "…" } ],
  "deletable": true,
  "deletion_effect": "full_refund"
}
```

`deletable` and `deletion_effect` exist so that the interface can tell the Admin, before they click, whether the deletion will refund escrow or be refused (SD-015's two outcomes).

**The Admin sees the fuzzy location only.** Version 1.0 returned `precise_location` here, including for an `open` quest, which contradicted both the ERD invariant and the participant-only rule, and was never declared as an approved exception. Version 1.1 removes it: `location` is the same fuzzy block any authenticated viewer receives, `precision` is never `precise` on an Admin path, and `deletion_effect` is computed from the escrow state rather than from the coordinates (R-09).

`deletion_effect` is one of `full_refund` (`ESCROW_HOLD.status = held`), `no_escrow_movement` (the hold is already `released` or `refunded`), or `refused` (status is `accepted`, `in_progress`, `completed`, or `paid`).

**Errors** — `401`, `403 FORBIDDEN_ROLE`, `404 RESOURCE_NOT_FOUND`.

### 18.3 E-56 — Admin: delete a violating quest

`DELETE /api/admin/quests/{id}` — Admin only — UC-015, FR-041, SD-015, transition **T12**

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `reason` | string | Yes | 10 to 500 characters |
| `report_id` | UUID | No | The report being resolved. When present, it must target this quest and be `open` or `forwarded`; the report becomes `resolved` with `resolution = "quest_deleted"` |

**Response `200 OK`**

```json
{
  "quest": { "id": "e77a…", "deleted": true, "deleted_at": "2026-10-19T21:30:00Z" },
  "escrow": { "status": "refunded", "amount": 50000, "ledger_transaction_id": "9c02…" },
  "refunded_to": { "user_id": "3a7c…", "amount": 50000 },
  "report": { "id": "2f9a…", "status": "resolved", "resolution": "quest_deleted" },
  "idempotent_replay": false
}
```

**Deletion allowlist.** Deletion is permitted only in these states:

| Status | Deletable | Escrow effect |
|---|---|---|
| `open` | Yes | Refund if the hold is `held` |
| `applied` | Yes | Refund if the hold is `held`; pending applications closed |
| `cancelled` | Yes | **No movement**; the hold is already `refunded` |
| `expired` | Yes | **No movement**; the hold is already `refunded` |
| `accepted`, `in_progress`, `completed`, `paid` | No | Refused |
| already deleted | Idempotent | No movement; the original result is returned with `idempotent_replay: true` |

Version 1.0's local error list omitted `cancelled` and `expired` from the refusal set while its side effects unconditionally refunded, so an implementation following E-56's table could refund an already refunded hold. Version 1.1 states the allowlist and, more importantly, makes the refund conditional on the hold's current status inside the transaction: the money movement is driven by `held → refunded`, never by the act of deletion (R-11).

**Errors**

| Status | Code | Condition |
|---|---|---|
| `403` | `FORBIDDEN_ROLE` | Not an Admin |
| `404` | `RESOURCE_NOT_FOUND` | No such quest |
| `409` | `QUEST_NOT_DELETABLE` | Quest status is `accepted`, `in_progress`, `completed`, or `paid` (SD-015: needs separate escrow handling) |
| `409` | `REPORT_TARGET_MISMATCH` | `report_id` does not target this quest |
| `409` | `REPORT_ALREADY_HANDLED` | `report_id` is already `resolved` or `rejected` |

A repeat call on an already deleted quest is **not** an error: it returns `200` with the original outcome and `idempotent_replay: true`, because an Admin who double-clicks a destructive button must not receive a confusing failure and must never cause a second refund.

**Side effects**

1. Soft delete: `QUEST.deleted_at`, `deleted_by`, `deletion_reason` set; the row is retained so that financial and audit history stays intact and `LEDGER_ENTRY.reference_id` references do not dangle.
2. `ESCROW_HOLD` is locked; if `status = held` it moves to `refunded` and one `escrow_refund` transaction is posted (debit `USER_ESCROW:<quest>`, credit `USER_AVAILABLE:<giver>`, amount `P`). If it is already `released` or `refunded`, no entry is posted and the response reports `escrow.status` as it stands.
3. Open applications → `cancelled_by_admin`; the affected Adventurers are notified with `quest_cancelled` and are not compensated, because nothing was performed.
4. Location rows and the precise point are deleted, as on every terminal transition (R-09).
5. `MODERATION_ACTION` `action = "quest_deleted"` with the reason and `report_id` when supplied.
6. `AUDIT_LOG` `action = "quest_deleted"`, plus `escrow_refunded` only when a movement occurred.
7. The quest disappears from the Guild and from non-participant reads (`404`).

**Why `accepted` and above is refused** — deleting a quest in progress would either destroy money owed for work performed or hand the Adventurer a loss with no adjudication path. Both outcomes belong to the excluded dispute flow, so the API refuses rather than improvising a policy. The refusal itself is audited (`quest_delete_refused`), which is what SD-015 shows.

### 18.4 E-57 — Admin: list reported users

`GET /api/admin/users/reported` — Admin only — UC-016, SD-016

**Query parameters**

| Parameter | Type | Default | Rules |
|---|---|---|---|
| `status` | enum list | `open`, `forwarded` | `open`, `forwarded`, `resolved`, `rejected` |
| `category` | enum list | all | The six report categories of E-41 |
| `account_status` | enum list | all | `active`, `suspended`, `banned` |
| `created_from`, `created_to` | ISO 8601 | — | Inclusive bounds on the newest report |
| `sort` | enum | `-report_count` | `report_count`, `-report_count`, `created_at`, `-created_at`, `id` |
| `page`, `page_size` | integer | 1, 20 | Page-number pagination |

**Response `200 OK`** — page-number envelope of `{ user, report_count, latest_report, account_status, verification_status }` items.

**Errors** — `401`, `403 FORBIDDEN_ROLE`, `400 VALIDATION_ERROR` (unknown enum value).

Version 1.0 documented no domains or defaults for this endpoint; the table above is the contract (R-20).

### 18.5 E-58 — Admin: read one user for moderation

`GET /api/admin/users/{id}` — Admin only — UC-016, SD-016 detail

**Response `200 OK`**

```json
{
  "user": { "id": "3a7c…", "full_name": "Bima Saputra", "email": "bima@example.com", "phone_number": "+628…", "account_status": "active", "verification_status": "verified", "created_at": "2026-10-01T09:00:00Z" },
  "gamification": { "level": 4, "xp": 150, "trust_score": 92.10, "completion_rate": 100.00, "completed_quests": 31, "cancelled_after_approval": 0 },
  "activity": { "quests_created": 4, "quests_completed_as_adventurer": 31, "reports_received": 3, "reports_submitted": 0, "moderation_actions": [ { "action": "user_suspended", "reason": "…", "created_at": "…" } ] },
  "reports": [ { "id": "2f9a…", "category": "fraud", "status": "open", "created_at": "…" } ],
  "wallet": { "available_balance": 120000, "held_balance": 0 },
  "recent_quests": [ { "id": "e77a…", "title": "…", "status": "paid", "created_at": "…" } ]
}
```

**Errors** — `401`, `403 FORBIDDEN_ROLE`, `404 RESOURCE_NOT_FOUND`.

**Note** — `email` and `phone_number` are visible to an Admin because moderation requires identifying a person, but neither is ever returned to another user (E-13), and the Admin interface must not make them searchable by value. The response carries no location, no ledger entries, and no verification document; `wallet` here is the two derived totals only, and it is present so that an Admin can see that a refund exists, not so that balances can be browsed. A `suspended` or `banned` account's `verification_status` is shown as it stands, never as `verified` by implication of the sanction (§3.5).

### 18.6 E-59 — Admin: suspend a user

`POST /api/admin/users/{id}/suspend` — Admin only — UC-016, FR-040, SD-016

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `reason` | string | Yes | 10 to 500 characters, shown to the user on their next request |
| `sanction_expires_at` | ISO 8601 date-time | No | When present, must be in the future. The scheduled worker restores `active` at that moment with `reason_code = sanction_period_completed`. When absent, the suspension lasts until an Admin lifts it |
| `report_id` | UUID | No | When present, the report must target this user and be `open` or `forwarded`; it becomes `resolved` with `resolution = "user_suspended"` |

**Response `200 OK`**

```json
{ "user": { "id": "3a7c…", "account_status": "suspended", "verification_status": "verified", "suspended_at": "2026-10-19T21:40:00Z" }, "report": { "id": "2f9a…", "status": "resolved", "resolution": "user_suspended" } }
```

**Errors** — `400 VALIDATION_ERROR`, `403 FORBIDDEN_ROLE`, `404 RESOURCE_NOT_FOUND`, `409 INVALID_STATE` (`banned` accounts cannot be suspended; suspending an already `suspended` account is idempotent and returns `200`), `409 REPORT_TARGET_MISMATCH`, `409 REPORT_ALREADY_HANDLED`.

**Side effects**

1. `USER.account_status = suspended`. `verification_status` is untouched.
2. `USER.sanctioned_by_id` is set to the acting Admin, and `USER.sanction_expires_at` is set when the field was supplied, otherwise `null`. These two values are what the expiry worker and the E-64 self-lift guard read.
3. Existing sessions are **not** revoked: a suspended account may still read its wallet and history (Spec §4.5 says "cannot transact", not "cannot log in"), and the write gate in §3.5 enforces the restriction on every mutation.
4. `MODERATION_ACTION` `action = "user_suspended"` with `report_id` when supplied; `AUDIT_LOG` entry recording `sanctioned_by_id` and `sanction_expires_at`.
5. Quests the user currently has in `open` or `applied` are **not** cancelled: a suspension is reversible and cancelling would refund escrow and erase the user's standing for a decision that may be reversed. The quests simply stop moving until the account is restored, and E-28 refuses to approve a suspended applicant.
6. Escrow held on their behalf is untouched.

### 18.7 E-60 — Admin: ban a user

`POST /api/admin/users/{id}/ban` — Admin only — UC-016, FR-040, SD-016

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `reason` | string | Yes | 10 to 500 characters |
| `report_id` | UUID | No | When present, the report must target this user and be `open` or `forwarded`; it becomes `resolved` with `resolution = "user_banned"` |

**Response `200 OK`**

```json
{ "user": { "id": "3a7c…", "account_status": "banned", "verification_status": "verified", "banned_at": "2026-10-19T21:45:00Z" }, "sessions_revoked": 3, "report": { "id": "2f9a…", "status": "resolved", "resolution": "user_banned" } }
```

**Errors** — `400 VALIDATION_ERROR`, `403 FORBIDDEN_ROLE`, `404 RESOURCE_NOT_FOUND`, `409 INVALID_STATE` (only an `active` or `suspended` account can be banned; banning a banned account is refused), `409 REPORT_TARGET_MISMATCH`, `409 REPORT_ALREADY_HANDLED`.

**Ban eligibility is every non-banned account**, at any `verification_status`, including `pending_review`. Version 1.0 restricted banning to `verified`, `unverified`, or `suspended` and thereby excluded `pending_review`, which is precisely the state in which a fraudulent applicant is most likely to be found while their document sits in the queue (R-05).

**The `session_policy` field is removed.** Version 1.0 offered `keep_current` and referred to an explanatory note that did not exist. A ban means the account cannot log in (Spec §4.5); leaving a working session alive would mean the banned account still reads and writes until its token expires, which contradicts the rule it claims to implement. Every session is revoked, there is no option, and the response reports how many were revoked (R-14).

**Side effects (one transaction per quest affected, plus the account write)**

1. `USER.account_status = banned`. `verification_status` is untouched, so the record of the identity check survives the sanction.
2. `USER.sanctioned_by_id` is set to the acting Admin and `USER.sanction_expires_at` is `null`. A ban never expires automatically; only E-64 ends it.
3. All sessions revoked (SD-016: "change status to banned and cancel the login session"): every refresh fails with `401 TOKEN_REVOKED` and every access token fails with `401 SESSION_TERMINATED`.
4. **Balances are not confiscated and withdrawals are blocked.** The derived available balance and every ledger entry remain; no journal entry is posted by the ban itself. Because a banned account cannot authenticate, no withdrawal can be requested.
5. **The user's `open` and `applied` quests are cancelled.** Each quest becomes `cancelled` with every pending application closed as `cancelled_by_admin`, one `escrow_refund` posted per quest (`held → refunded`), and `quest_cancelled` sent to each closed applicant with `cancelled_by: admin`.
6. **The user's `accepted` or `in_progress` assignments are released.** The application becomes `cancelled_by_admin`, chat and precise location are revoked, and the quest is resolved by the same rule as a timeout: it returns to `open` with the hold intact when `expires_at` is still in the future, or becomes `expired` with a full refund when it has passed. Trust Score is **not** reduced, because the Adventurer did not choose to leave.
7. **The user's pending applications on other users' quests are closed.** Every `QUEST_APPLICATION` the banned user submitted that is still `applied` becomes `cancelled_by_admin`, so the applicant never occupies a slot the Quest Giver can select and never blocks an approval with `APPLICANT_NOT_ELIGIBLE` (§11.4). The owning quest is otherwise untouched: it stays `applied` and the Quest Giver keeps the remaining applicants. No escrow movement occurs, because no assignment existed. The closed applications are recorded in the audit entry, and `quest_cancelled` is **not** sent to the banned user, because a banned account cannot receive or read it; the event is recorded for the Admin instead.
8. **The user's `completed` quests are untouched.** They remain confirmable by the counterparty and remain eligible for the 24-hour auto-release, so a ban cannot strand money that a completed quest already owes.
9. `MODERATION_ACTION` `action = "user_banned"` with `report_id` when supplied; `AUDIT_LOG` entry recording the cancelled quest ids, the closed application ids, and the refunded amounts.

### 18.8 E-61 — Admin: read the audit log

`GET /api/admin/audit-logs` — Admin only — FR-042

**Query parameters**

| Parameter | Type | Rules |
|---|---|---|
| `actor_id` | UUID | Filter by the Admin or system account that acted |
| `action` | enum list | Any `audit_action` (§3.12), which is the union of `moderation_action` and the financial and session actions |
| `object_type` | enum list | `quest`, `user`, `user_verification`, `report`, `payment_transaction`, `withdrawal`, `ledger_transaction`, `message` |
| `object_id` | UUID | One object's full history |
| `created_from`, `created_to` | ISO 8601 | Inclusive bounds |
| `page`, `page_size` | integer | Default 1, 50 |

Every action any endpoint writes must be a legal `action` value on this endpoint; the catalogue in §3.12 is the single list, and §20.7 lists the values that appear in more than one table. Version 1.0 wrote `report_forwarded` and `session.refresh_replay` from endpoints while omitting them from the filter catalogue, so an Admin could not query events that existed (R-17).

**Response `200 OK`** — page-number envelope:

```json
{
  "count": 412,
  "page": 1,
  "page_size": 50,
  "total_pages": 9,
  "results": [
    {
      "id": "88ac…",
      "actor": { "id": "a0c3…", "full_name": "Admin Sari" },
      "action": "escrow_released",
      "object_type": "quest",
      "object_id": "e77a…",
      "metadata": { "payment_amount": 50000, "platform_commission": 5000, "adventurer_net": 45000, "ledger_transaction_id": "9c02…" },
      "created_at": "2026-10-19T18:10:00Z"
    }
  ]
}
```

`AUDIT_LOG` is append-only: no endpoint can update or delete an entry, including Admin endpoints. This is the property that makes FR-042 meaningful, and it is why the withdrawal reconciliation and the sanction-lift actions write here rather than into a mutable status history.

**Errors** — `400 VALIDATION_ERROR` (unknown `action` or `object_type`), `401`, `403 FORBIDDEN_ROLE`.

## 19. State Transition Matrix

Every endpoint below is a trigger for exactly one transition, or for no transition at all. This table is the authoritative cross-check between Section 3.14 and the endpoint catalogue.

| Endpoint | Actor | Transition | Escrow journal | Notifications |
|---|---|---|---|---|
| E-01 register | Guest | — | none | — |
| E-02 login | Guest | — | none | — |
| E-05 submit verification | User | `verification_status → pending_review` | none | — |
| E-09 approve verification | Admin | `verification_status → verified` only | none | `verification_approved` |
| E-10 reject verification | Admin | `verification_status → rejected` only | none | `verification_rejected` |
| E-16 top-up request | User | payment → `pending` | none | — |
| E-20 webhook success | Provider | payment → `paid` | `top_up` | — |
| E-62 payout webhook | Provider | withdrawal → `settled` or `failed` | `withdrawal_settle` or `withdrawal_reversal` | `withdrawal_settled`, `withdrawal_failed` |
| E-18 withdrawal | User | withdrawal → `reserved`, `submitted`, `unknown` | `withdrawal_reserve` | — |
| E-22 create quest | Quest Giver | **T1** draft → `open` | `escrow_hold` | — |
| E-25 cancel quest | Quest Giver | **T11** `open`/`applied` → `cancelled` | `escrow_refund` | `quest_cancelled` (closed applicants) |
| E-26 apply | Adventurer | **T2** `open`/`applied` → `applied` | none | `new_application` |
| E-28 approve | Quest Giver | **T3** `applied` → `accepted` | none | `application_approved`, `application_rejected` (others) |
| E-29 reject | Quest Giver | **T4** `applied` → `applied`/`open` | none | `application_rejected` |
| E-30 adventurer cancels | Adventurer | **T6** `accepted`/`in_progress` → `open` or `expired` | held if reopened, `escrow_refund` if expired | `quest_reopened` (reopen branch only) |
| E-31 start work | Adventurer | **T5** `accepted` → `in_progress` | none | — |
| E-32 location update | Adventurer | — | none | — |
| E-34 upload proof | Adventurer | **T7** `in_progress` → `completed` when approved | none | `evidence_uploaded` |
| E-36 confirm | Quest Giver | **T8** `completed` → `paid` | `escrow_release` | `funds_released` |
| E-72 tip | Quest Giver | Unchanged (`completed` or `paid`) | `tip` | `tip_received` |
| E-37 rating | Participant | — (window opens on `paid`) | none | `new_rating` |
| E-40 send message | Participant | — | none | `new_message` |
| E-44 forward report | Admin | report → `forwarded` | none | — |
| E-45 reject report | Admin | report → `rejected` | none | — |
| E-46 delete message | Admin | report → `resolved`; message tombstoned | none | `message_removed` |
| E-56 admin delete quest | Admin | **T12** `open`/`applied`/`cancelled`/`expired` → deleted | `escrow_refund` only if still `held` | `quest_cancelled` (applications closed by Admin deletion) |
| E-59 suspend | Admin | account → `suspended`; `sanction_expires_at` and `sanctioned_by_id` written | none | — |
| E-60 ban | Admin | account → `banned`; sessions revoked; `sanctioned_by_id` written, `sanction_expires_at` null | `escrow_refund` for each cancelled `open`/`applied` quest owned by the user | `quest_cancelled` (applications closed by the ban) |
| E-63 claim verification | Admin | review claim created | none | — |
| E-64 lift sanction | Admin | account → `active` | none | `sanction_lifted` |
| E-65 list withdrawals | Admin | none | none | — |
| E-66 reconcile withdrawal | Admin | withdrawal → `settled` or `failed` or stays `unknown` | `withdrawal_settle` or `withdrawal_reversal` | `withdrawal_settled`, `withdrawal_failed` |
| T9 worker (auto-release) | System | `completed` → `paid` | `escrow_release` | `funds_released` |
| T14 worker | System | **T14** `accepted`/`in_progress` → `expired` | `escrow_refund` | `quest_expired` (giver), `quest_cancelled` (adventurer, `cancelled_by: system_expiry`, application status `expired`) |
| T10 worker | System | **T10** `open`/`applied` → `expired` | `escrow_refund` | `quest_expired` (giver), `quest_cancelled` (closed applicants, `cancelled_by: system_expiry`, application status `expired`) |
| T13 worker | System | **T13** `accepted` → `open` or `expired` | held on reopen, `escrow_refund` on expiry | `assignment_timed_out` (giver) |
| Sanction-expiry worker | System | `suspended` → `active` when `sanction_expires_at` passes | none | `sanction_lifted` (`reason_code: sanction_period_completed`) |

Endpoints not listed (E-03, E-04, E-06 to E-08, E-11 to E-15, E-17, E-19, E-21, E-23, E-24, E-27, E-33, E-35, E-38, E-39, E-41 to E-43, E-47 to E-55, E-57, E-58, E-61, E-67) are reads, session operations, or reviews that change no quest, escrow, or sanction state.

## 20. Error Code Catalogue

Codes are stable. A code is never reused for a different meaning, and a client may branch on any code below. `status` is the HTTP status that accompanies the code. Every code that appears in an endpoint table appears exactly once here, and every non-retired code here is reachable from at least one endpoint; retired codes are listed separately in §20.6 and are excluded from that claim. Section 20.8 states how the check is performed.

### 20.1 Authentication and authorization

| Code | Status | Meaning |
|---|---|---|
| `AUTHENTICATION_REQUIRED` | 401 | No `Authorization` header, or a malformed one |
| `TOKEN_EXPIRED` | 401 | Access or refresh token past `exp` |
| `TOKEN_REVOKED` | 401 | Token's `sid` no longer exists (logout, ban, rotation) |
| `REFRESH_REPLAY_DETECTED` | 401 | An already-rotated refresh token was presented; the session is revoked |
| `SESSION_TERMINATED` | 401 | Account is banned, so the session was force-closed |
| `INVALID_CREDENTIALS` | 401 | Unknown email or wrong password, deliberately indistinguishable |
| `EMAIL_NOT_VERIFIED` | 403 | Credentials match but `USER.is_email_verified` is false; a fresh OTP is sent when the cooldown allows |
| `OTP_INVALID` | 400 | Wrong or malformed OTP, unknown address, or the code was burned by 5 wrong guesses |
| `OTP_EXPIRED` | 400 | No OTP on file or the 10-minute TTL elapsed |
| `OTP_COOLDOWN` | 429 | Resend requested less than 60 seconds after the previous code |
| `FORBIDDEN_ROLE` | 403 | Authenticated but not an Admin on an Admin endpoint, an Admin token on a user endpoint, or a token presented at a path outside its role |
| `FORBIDDEN_RESOURCE` | 403 | Authenticated but not the owner or counterparty of a Guild-visible resource (§3.6.3) |
| `ACCOUNT_BANNED` | 403 | `account_status = banned`; login and every write are refused |
| `ACCOUNT_SUSPENDED` | 403 | `account_status = suspended`; every write is refused |
| `ACCOUNT_NOT_VERIFIED` | 403 | `verification_status` is not `verified` and the capability requires verification |
| `REVIEW_NOT_CLAIMED` | 403 | An Admin reads or decides a verification submission without holding its review claim (E-63) |
| `REVIEW_ALREADY_CLAIMED` | 409 | Another Admin holds an unexpired review claim on the submission |

### 20.2 Validation, uniqueness, and continuation

| Code | Status | Meaning |
|---|---|---|
| `VALIDATION_ERROR` | 400 | One or more fields fail; `details` enumerates every failure |
| `UNSUPPORTED_DOCUMENT_TYPE` | 400 | Verification document is not `ktp` |
| `ALREADY_VERIFIED` | 409 | `verification_status = verified`; no new submission is accepted |
| `VERIFICATION_ALREADY_PENDING` | 409 | A submission is already awaiting review; it is not replaced |
| `INVALID_STATE` | 409 | The target resource is in a state that forbids this operation |
| `FILE_TOO_LARGE` | 413 | Upload above the size ceiling |
| `UNSUPPORTED_FILE_TYPE` | 415 | Upload is not JPEG, PNG, or WebP, or cannot be decoded |
| `IDEMPOTENCY_KEY_REUSED` | 409 | `Idempotency-Key` repeated with a different request fingerprint |
| `IDEMPOTENCY_IN_PROGRESS` | 409 | `Idempotency-Key` repeated while the original request is still executing |
| `INVALID_CURSOR` | 400 | Cursor malformed, tampered, or past `CURSOR_TTL_HOURS` |
| `CURSOR_FILTER_MISMATCH` | 400 | Cursor presented with a different filter set |
| `POLL_CURSOR_TOO_OLD` | 400 | `after_seq` is further behind than `POLL_BACKFILL_MAX_ROWS` |
| `RATE_LIMITED` | 429 | Throttle exceeded; `Retry-After` is set |

### 20.3 Wallet, payment, escrow, and withdrawal

| Code | Status | Meaning |
|---|---|---|
| `INSUFFICIENT_BALANCE` | `402` (quest publish) / `400` (withdrawal or tip) | Derived available balance cannot cover the amount. SD-007 documents `402` for quest publication and SD-006 documents `400` for withdrawal; both are preserved, so clients branch on the code rather than on the status |
| `WITHDRAWAL_IN_PROGRESS` | 409 | Another withdrawal is `requested`, `reserved`, `submitted`, or `unknown` |
| `WITHDRAWAL_NOT_RECONCILABLE` | 409 | The withdrawal is already terminal (`settled` or `failed`) and needs no reconciliation |
| `RECONCILIATION_WINDOW_EXPIRED` | 409 | `still_unknown` was chosen after the reconciliation window closed or after 5 inconclusive attempts |
| `INVALID_SIGNATURE` | 400 | Webhook signature or timestamp invalid |
| `AMOUNT_MISMATCH` | 400 | Webhook amount differs from the stored amount |
| `CURRENCY_MISMATCH` | 400 | Webhook currency differs from the stored currency |
| `DEPENDENCY_UNAVAILABLE` | 503 | Gateway or moderation unreachable with no fallback |
| `ESCROW_ALREADY_RELEASED` | 409 | The escrow hold is already `released`; a second release would double-pay |

### 20.4 Quests, applications, and work

| Code | Status | Meaning |
|---|---|---|
| `TIP_ALREADY_SENT` | 409 | This quest already has a tip under another key |
| `QUEST_NOT_TIPPABLE` | 409 | Quest outside completed/paid or self-transfer |
| `QUEST_NOT_AVAILABLE` | 409 | Quest is not accepting applications (`accepted` or later), or is no longer `applied` for approval |
| `QUEST_EXPIRED` | 409 | Quest is `open` or `applied` but its `expires_at` has passed at commit time |
| `SELF_APPLICATION_FORBIDDEN` | 403 | Caller is the Quest Giver |
| `LEVEL_REQUIREMENT_NOT_MET` | 403 | Adventurer level below `minimum_level` |
| `APPLICATION_ALREADY_EXISTS` | 409 | Caller already has an `applied` or `accepted` application |
| `APPLICATION_NOT_DECIDABLE` | 409 | Application is not in `applied` |
| `APPLICANT_NOT_ELIGIBLE` | 409 | The chosen applicant is suspended, banned, or no longer verified |
| `QUEST_NOT_CANCELLABLE` | 409 | The Quest Giver cannot cancel after an Adventurer has been accepted |
| `QUEST_NOT_CANCELLABLE_BY_ADVENTURER` | 409 | The Adventurer can cancel while the quest is `accepted` or `in_progress`; `completed` and later states are refused |
| `QUEST_NOT_STARTABLE` | 409 | Quest is not `accepted` |
| `QUEST_NOT_IN_PROGRESS` | 409 | Evidence upload requires `in_progress` |
| `LOCATION_TRACKING_INACTIVE` | 409 or 403 | Location is not open for this quest and caller. `409` for the Adventurer writing, `403` for a participant reading outside the window |
| `EVIDENCE_ALREADY_SUBMITTED` | 409 | Evidence already accepted for this quest |
| `EVIDENCE_REJECTED` | 422 | Moderation rejected the evidence photo; nothing was stored |
| `QUEST_NOT_CONFIRMABLE` | 409 | Quest is not `completed` |
| `CONTENT_PROHIBITED` | 422 | Moderation rejected text content |

### 20.5 Ratings, chat, and reports

| Code | Status | Meaning |
|---|---|---|
| `RATING_NOT_OPEN` | 403 | Quest has not reached `paid` |
| `RATING_WINDOW_CLOSED` | 410 | More than `RATING_WINDOW_DAYS` after `paid` |
| `RATING_ALREADY_SUBMITTED` | 409 | The caller already rated this quest; ratings are immutable |
| `CHAT_NOT_AVAILABLE` | 403 | Quest has not reached `accepted`, has closed, the assignment is closed, or the caller is not a participant |
| `TARGET_NOT_FOUND` | 404 | Report target does not exist or is not visible to the reporter |
| `DUPLICATE_REPORT` | 409 | An `open` or `forwarded` report by the same reporter on the same target already exists |
| `SELF_REPORT_FORBIDDEN` | 403 | Reporter is the target |
| `FORWARD_DESTINATION_MISMATCH` | 409 | Forward destination does not match the report's target type |
| `REPORT_ALREADY_HANDLED` | 409 | Report is already `resolved` or `rejected` |
| `REPORT_TARGET_MISMATCH` | 409 | The `report_id` supplied does not target this resource |
| `MESSAGE_ALREADY_DELETED` | 409 | Message already moderated away |

### 20.6 Moderation and infrastructure

| Code | Status | Meaning |
|---|---|---|
| `QUEST_NOT_DELETABLE` | 409 | Quest is `accepted` or beyond; deletion refuses because escrow or work is in flight |
| `QUEST_DEADLINE_PASSED` | 409 | The action requires a live quest deadline, but `expires_at` has already passed |
| `ASSIGNMENT_START_TIMEOUT` | 409 | The Adventurer did not start before `start_by + ASSIGNMENT_START_GRACE_HOURS` |
| `SELF_LIFT_FORBIDDEN` | 403 | The Admin attempting to lift a sanction is the Admin who imposed it, and is not the only active Admin |
| `LIFT_REASON_NOT_APPLICABLE` | 422 | The `sanction_reason_code` cannot apply to this sanction type, for example `sanction_period_completed` on a ban |
| `RESOURCE_NOT_FOUND` | 404 | No such resource, or its existence must not be disclosed |
| `INTERNAL_ERROR` | 500 | Unhandled server fault; retryable with backoff |
| `DEPENDENCY_UNAVAILABLE` | 503 | See 20.3 |

**Retired codes.** `QUEST_ALREADY_DELETED` (409) is kept for clients written against version 1.0 but is never emitted by version 1.10: a repeated delete returns `200` with `idempotent_replay: true`. It is documented so an older client can still recognise it, and it is excluded from the reachability claim and from the check in §20.8.

### 20.7 Codes appearing more than once

`INSUFFICIENT_BALANCE` (402/400) and `LOCATION_TRACKING_INACTIVE` (409/403) are the only two codes mapped to more than one HTTP status. Both exist because the same business rule is reached from a write path and a read path with different HTTP semantics. Every other code has exactly one status, which is what makes `code` a safe primary branch key.

`REPORT_ALREADY_HANDLED`, `REPORT_TARGET_MISMATCH`, and `INVALID_STATE` appear in several endpoint tables with one status each; repetition of a code is not a repetition of meaning.

### 20.8 Catalogue completeness

The catalogue is checked mechanically as part of the document's test fixtures: every `` `CODE` `` token that appears in an endpoint error table exists in this section, every non-retired code in this section is referenced by at least one endpoint, and every `moderation_action` value is a legal E-61 filter value. The retired list in §20.6 is excluded from the second check, and the exclusion is explicit rather than silent. Version 1.0 contained codes written by endpoints but absent from the catalogue and enum values accepted by filters but never emitted; the check exists so that the two sets cannot drift again (R-17).

## 21. Configurable and Out-of-Scope Register

This section is the single place where the API acknowledges what it deliberately does **not** decide. It exists so that no reader can mistake an unconfigured behaviour for a committed product rule.

### 21.1 Auto-release: Locked and enabled

| Item | Value |
|---|---|
| Decision status | **Locked** (lecturer-approved MVP behavior) |
| Configuration keys | `AUTO_RELEASE_ENABLED=true`, `AUTO_RELEASE_HOURS=24` |
| HTTP trigger | **None.** Auto-release is an internal scheduled behavior; no public endpoint requests it |
| Behaviour | The scheduled worker applies T9 to quests in `completed` whose `completed_at + 24 hours` has passed, using the same atomic service and ledger path as E-36 |
| Idempotency | `escrow_release:quest:<quest_id>` prevents a second release |
| Effects | Quest becomes `paid`; 90 percent goes to the Adventurer, 10 percent to `PLATFORM_COMMISSION`; normal notification and gamification effects occur once |

### 21.2 Values that are configuration, not constants

| Key | Default | Status | Affects |
|---|---|---|---|
| `COMMISSION_RATE` | `0.10` | **Locked** at 10 percent (Spec §14 item 3) | E-36, E-20 release path, §9.1 |
| `SEARCH_RADIUS_KM` | `2` | **Locked** (Spec §14 item 1) | E-23 |
| `XP_PER_QUEST` | `10` | **Locked** (Spec §13.1) | E-36 |
| `RATING_WINDOW_DAYS` | `3` | **Locked** (Spec §13.1) | E-37, E-38 |
| `TRUST_RATING_WEIGHT` / `TRUST_COMPLETION_WEIGHT` | `0.6` / `0.4` | **Locked** (Spec §13.1) | E-30, E-37, E-52 |
| `LEVEL_XP_THRESHOLDS` | `{1: 0, 2: 30, 3: 80, 4: 150, 5: 250, 6: 400, 7: 600, 8: 850, 9: 1150, 10: 1500}` | **Locked MVP configuration** | E-52, quest minimum-level validation |
| `AUTO_RELEASE_ENABLED`, `AUTO_RELEASE_HOURS` | `true`, `24` | **Locked** | T9 |
| `KTP_RETENTION_POLICY`, `KTP_PENDING_MAX_AGE_HOURS`, `KTP_ORPHAN_MAX_AGE_HOURS` | `retain_after_decision`, `168`, `24` | **Locked** for MVP retention; a future purge schedule requires a separate decision | §5.7 |
| `JWT_ACCESS_TTL_MINUTES`, `JWT_REFRESH_TTL_DAYS` | `60`, `30` | Proposed | Section 4 |
| `EXPIRY_SWEEP_INTERVAL_MINUTES` | `5` | Proposed | T10 and T14 |
| `ASSIGNMENT_TIMEOUT_SWEEP_INTERVAL_MINUTES` | `5` | Proposed | T13 |
| `SANCTION_EXPIRY_SWEEP_INTERVAL_MINUTES` | `15` | Proposed | Sanction-expiry sweep |
| `ASSIGNMENT_START_GRACE_HOURS` | `2` | **Locked value** (lecturer-approved): two hours covers one class block plus travel, while bounding how long a Quest Giver is held without a start | T5 and the assignment-timeout worker (T13) |
| `MAX_QUEST_TITLE_LENGTH` | `100` | **Locked** (Spec §13.1) | E-22 |
| `IDEMPOTENCY_TTL_HOURS` | `24` | Proposed | §3.9 |
| `CURSOR_TTL_HOURS` | `24` | Proposed | §3.7 |
| `POLL_BACKFILL_MAX_ROWS` | `500` | Proposed | §3.10.1 |
| `MODERATION_RETRY_INTERVAL_MINUTES` | `5` | Proposed | §3.13, E-34 |
| `IMAGE_MODERATION_SIMULATION` | `true` | Proposed, MVP simulation (Spec §11.4) | §3.13 |
| `ORPHAN_OBJECT_MAX_AGE_HOURS` | `24` | Proposed | §3.11 |
| `WITHDRAWAL_SUBMIT_TIMEOUT_SECONDS` | `10` | Proposed | E-18 |
| `WITHDRAWAL_SANDBOX_SYNC` | `false` | Proposed, sandbox only | E-18 |
| `RECONCILIATION_MAX_AGE_HOURS` | `72` | Proposed | §8.2, E-66 |
| `REVIEW_CLAIM_TTL_MINUTES` | `30` | Proposed | E-63 |
| `LEADERBOARD_TIMEZONE` | `Asia/Jakarta` | Proposed | E-53 |
| `RATE_LIMIT_*` | see §3.15 | Proposed | §3.15 |

The "open" and "proposed" rows are the only places where the API depends on a value the project has not fixed. Each is isolated behind configuration so that fixing it later is a data change, not a contract change.

### 21.3 Out-of-scope capabilities and the absence of endpoints

For each excluded feature, this contract states the absence explicitly, because "no endpoint" is a weaker signal than "forbidden endpoint".

| Excluded feature | Status in the API |
|---|---|
| Dispute opening, dispute evidence, arbitration | No resource, no endpoint, no status value. The word `dispute` appears in no path |
| Force-release of escrow for accepted work by an Admin | Absent. `DELETE /api/admin/quests/{id}` refuses `accepted` and beyond, and no Admin endpoint moves escrow out of `USER_ESCROW` for an accepted quest. Version 1.0 claimed "no Admin endpoint moves escrow", which was false: a pre-acceptance deletion refunds escrow. The narrower statement is the accurate one (R-22) |
| Bidding or price offers | Absent. An application carries no price field |
| Multiple Adventurers per quest | Structurally impossible: one `accepted` application per quest, enforced by a partial unique index and by E-28's locking |
| Voice or video calls | Absent. Chat accepts text and images only |
| Subscription | Absent. Top-up is per-transaction |
| WebSocket, SSE, long polling for API state | Absent. All API real-time behaviour is short-interval polling on E-17, E-33, E-39, E-47. Expo Push delivery of notifications is permitted and separate (R-22) |
| e-KYC or OCR for KTP | Absent. Only E-09 and E-10 move a submission to a decision |
| KTM verification | Absent. `document_type` accepts `ktp` only |
| Quest editing after publication | Absent. There is no `PUT /api/quests/{id}`; changing terms after escrow is locked would let a Quest Giver alter the deal unilaterally |
| Deleting an account | Absent. There is no `DELETE /api/users/me`; account deletion interacts with escrow, ratings, and the audit trail and has no specified policy |
| Restoring a sanction | **Present** as E-64. Version 1.0 listed restoration as an open gap with no endpoint, which left a suspended account permanently unable to transact even after an Admin decided it should (R-05, R-14) |

### 21.4 Configuration-backed values

Where configuration-backed values remain changeable, the API keeps the field shape stable and documents the current value:

| Field | Current value | Future change |
|---|---|---|
| `confirmation_deadline.auto_release_at` | `null` before completion, then `completed_at + 24 hours` | No change; the value is produced by the enabled worker |
| `level_thresholds.next_level_min_xp`, `level_thresholds_configured` | A concrete integer, `true` | A revised threshold table, which is a configuration change and not a schema change |
| `retention.decision_status`, `retention.policy`, `retention.document_state` | `locked`, `retain_after_decision`, `retained` | A separately approved retention schedule may add a future deletion date and produce `purged` |
| `withdrawal.status` on an unresolved timeout | `unknown`, funds in `WITHDRAWAL_CLEARING` | `settled` or `failed` after callback or reconciliation |

## 22. Traceability Matrix

### 22.1 Functional requirements

| FR | Requirement | Endpoints |
|---|---|---|
| FR-001 | Registration with email, phone, password | E-01 |
| FR-002 | Email and phone uniqueness | E-01, E-12 |
| FR-003 | Login with email and password | E-02 |
| FR-004 | Logout revoking token and session | E-04 |
| FR-005 | Edit name, photo, phone number | E-11, E-12 |
| FR-006 | Payment gateway integration for top-up | E-16, E-17 |
| FR-007 | Receive gateway webhooks | E-20, E-62 |
| FR-008 | Lock escrow when a quest is published | E-22, E-25 |
| FR-009 | 10 percent commission and release on confirmation | E-36, §9.1 |
| FR-010 | Auto-release 24 hours after Completed | §21.1; scheduled worker, no public endpoint |
| FR-011 | Balance withdrawal through gateway | E-18, E-19, E-62, E-65, E-66 |
| FR-012 | Create quest with all fields | E-22 |
| FR-013 | Validate sufficient balance before publishing | E-22 |
| FR-014 | Display quests within 2 km | E-23 |
| FR-015 | Filter by distance, category, payment | E-23 |
| FR-016 | Validate Adventurer level before applying | E-26 |
| FR-017 | Quest Giver approves or rejects | E-28, E-29 |
| FR-018 | One quest, one Adventurer | E-26, E-28, §11.4 concurrency |
| FR-019 | Auto-expire and return escrow | §10.6 (T10) |
| FR-020 | Fuzzy location before acceptance | E-23, E-24, §10.1 |
| FR-021 | Precise location after acceptance | E-24, E-33 |
| FR-022 | Periodic location updates while in progress | E-31, E-32 |
| FR-023 | Stop location updates and delete coordinates on a terminal status | E-25, E-36, §10.6, E-56 |
| FR-024 | Chat only after accepted | E-39, E-40, E-67 |
| FR-025 | Chat supports text and images | E-40 |
| FR-026 | AI moderation for chat text and quest description | E-22, E-40, §3.13 |
| FR-027 | AI moderation for evidence photos | E-34, §3.13 |
| FR-028 | Report messages, quests, users | E-41 |
| FR-029 | +10 XP per paid quest | E-36 |
| FR-030 | Automatic level increase at threshold | E-36, E-52 |
| FR-031 | Trust Score formula | E-30, E-37, E-52, §13.2 |
| FR-032 | Weekly and monthly leaderboard | E-53 |
| FR-033 | Automatic badges by milestone | §17.3, E-52 |
| FR-034 | 1–5 rating with text review, two-way | E-37, E-38 |
| FR-035 | Rating closes after 3 days | E-37 |
| FR-036 | Push on new application | E-26, E-47 |
| FR-037 | Push on approval, evidence, release | E-09, E-10, E-28, E-29, E-34, E-36 |
| FR-038 | Push on new message | E-40 |
| FR-039 | Admin report dashboard | E-42, E-43 |
| FR-040 | Admin suspend and ban | E-59, E-60, E-64 |
| FR-041 | Admin delete violating quest | E-56 |
| FR-042 | Audit log for Admin actions and transactions | E-08, E-20, E-22, E-25, E-30, E-36, E-44, E-45, E-46, E-56, E-59, E-60, E-61, E-62, E-63, E-64, E-66 |

Unnumbered requirements from Spec §4.2 and §8.10 (identity verification) are covered by E-05 to E-10 and E-63, and traced in §22.3.

### 22.2 Use cases

| UC | Use case | Endpoints |
|---|---|---|
| UC-001 | Register | E-01 |
| UC-002 | Log in | E-02 |
| UC-003 | Log out | E-04 |
| UC-004 | Edit profile | E-11, E-12 |
| UC-005 | Top up | E-14, E-16, E-17, E-20 |
| UC-006 | Withdraw | E-14, E-18, E-19, E-62, E-65, E-66 |
| UC-007 | Create quest | E-22, E-25 |
| UC-008 | Search quests and filter | E-23, E-24 |
| UC-009 | Apply for quest | E-26 |
| UC-010 | Approve or reject applicant | E-27, E-28, E-29 |
| UC-011 | Upload evidence | E-31, E-34 |
| UC-012 | Confirm completion | E-35, E-36 |
| UC-013 | Rating and review | E-37, E-38 |
| UC-014 | In-app messages | E-39, E-40, E-67 |
| UC-015 | Moderate quests | E-54, E-55, E-56 |
| UC-016 | Moderate users | E-57, E-58, E-59, E-60, E-64 |
| UC-017 | View reports | E-42, E-43 |
| UC-018 | Handle reports | E-44, E-45, E-46 |
| (unnumbered) | Verify user identity | E-05, E-06, E-07, E-08, E-09, E-10, E-63 |
| (FR-028) | Report content | E-41 |

### 22.3 Entity coverage against the ERD

| ERD entity | Written by | Read by |
|---|---|---|
| `USER` | E-01, E-09, E-10, E-12, E-59, E-60, E-64 | E-02, E-11, E-13, E-58 |
| `QUEST` | E-22, E-26, E-28, E-29, E-30, E-31, E-34, E-36, E-25, §10.6, E-56 | E-23, E-24, E-54, E-55 |
| `QUEST_APPLICATION` | E-26, E-28, E-29, E-30, E-25 | E-27, E-24 (`my_application`) |
| `QUEST_EVIDENCE` | E-34 | E-35 |
| `QUEST_LOCATION` | E-22, E-25, E-36 delete | E-23, E-24, E-55 |
| `LOCATION_UPDATE` | E-32 | E-33 |
| `CONVERSATION` | E-28, E-30 closes | E-39, E-40, E-67 |
| `MESSAGE` | E-40, E-46 tombstones | E-39, E-43 (`target_summary`) |
| `WALLET` | E-01 | E-14, E-16, E-18, E-22, E-25, E-36 |
| `LEDGER_ACCOUNT` | E-01, E-22, E-36 (created for each quest escrow) | E-14, E-15, E-21 |
| `LEDGER_TRANSACTION` | E-20, E-22, E-25, E-36, E-18, E-56, E-62, E-66, E-72 | E-15, E-21, E-61 |
| `LEDGER_ENTRY` | all ledger-posting paths | E-15, E-14 (derived balances) |
| `PAYMENT_TRANSACTION` | E-16, E-20 | E-17 |
| `ESCROW_HOLD` | E-22, E-25, E-36, E-56, §10.6 | E-21, E-55 |
| `WITHDRAWAL` | E-18, E-62, E-66 | E-19, E-58, E-65 |
| `USER_VERIFICATION` | E-05, E-09, E-10, §5.7 retention | E-06, E-07, E-08 |
| `TIP` | E-72 | E-23, E-24, E-72 |
| `RATING` | E-37 | E-38 |
| `USER_GAMIFICATION` | E-01, E-30, E-36, E-37 | E-02, E-11, E-52 |
| `XP_TRANSACTION` | E-36 | E-52, E-53 |
| `BADGE`, `USER_BADGE` | seeded, awarded by T8 | E-11, E-13, E-52 |
| `REPORT` | E-41, E-44, E-45, E-46, E-56, E-59, E-60 | E-42, E-43, E-55, E-58 |
| `MODERATION_ACTION` | E-44, E-45, E-46, E-56, E-59, E-60, E-09, E-10, E-64 | E-43, E-58 |
| `NOTIFICATION` | all listed in §16.2 | E-47, E-48, E-49 |
| `PUSH_DEVICE` | E-50 | push dispatcher, E-51 |
| `AUDIT_LOG` | all listed in §3.12 and §18 | E-61 |
| `IDEMPOTENCY_RECORD` (new, §24.1 D-7) | §3.9 paths | internal |
| `WEBHOOK_EVENT` (new, §24.1 D-8) | E-20, E-62 | internal, E-61 |
| `REVIEW_CLAIM` (new, §24.1 D-9) | E-63, E-09, E-10 | E-07, E-08 |

Every ERD entity is reachable through at least one endpoint. `ESCROW_HOLD` has no user write path (Section 9) and `BADGE` has no administrative write path in the MVP. The three entities introduced by this version are persistence required by review findings and are listed as ERD amendments in §24.1; the ERD itself was not modified.

## 23. Values Proposed Where the Specification Is Silent

These are decisions this contract had to make in order to be implementable. None of them contradicts the specification; each would require the owner's confirmation before being treated as a product decision. They are listed here so that review can accept or change them one by one.

| Item | Proposed value | Why it is needed |
|---|---|---|
| Access token lifetime | 60 minutes | No value in the specification; long enough for a work session, short enough that a leaked token expires |
| Refresh token lifetime | 30 days | Supports user story 8 (session continues on another device) |
| Password policy | 8 to 72 UTF-8 bytes, letter and digit | Derived from the bcrypt 12-round NFR, whose input limit is byte-based; the boundary is rejected rather than truncated (§4.1, R-19) |
| `full_name` at registration | Required, 2 to 80 characters | FR-001 and SD-001 name only email, phone, and password; every participant-facing screen needs a display name, so the field is required and recorded here as an addition (R-19) |
| Quest description length | Optional, up to 2000 characters | Allows quick quest creation without forcing a long description while bounding payload size |
| Payment range | 10 000 to 5 000 000 rupiah | Guards the sandbox gateway and the escrow ledger against nonsense values |
| Expiry window | 1 hour to 14 days after publication | The spec requires an expiry but sets no bounds |
| Upload ceiling | 5 MB, JPEG/PNG/WebP | Not specified; keeps moderation latency and storage bounded |
| KTP minimum dimensions | 640 × 480 | A smaller image cannot be reviewed reliably |
| Fuzzy radius | 500 m, centre derived once per quest | The spec requires an area but not its size; deriving it once prevents multi-read triangulation (§10.1, R-09) |
| Signed URL lifetime | 10 minutes | Short enough that a leaked URL is useless, long enough for a review |
| Page and cursor limits | default 20, maximum 100 | Protects the 2-second Guild target |
| Cursor expiry and backfill | 24 hours, 500 rows | A continuation must expire for privacy and must not allow an unbounded replay |
| Idempotency window | 24 hours | Long enough for every documented retry, short enough to bound the record table |
| Rate limits | §3.15 | NFR requires rate limiting but sets no numbers |
| Review body text | 10 characters minimum on rejection and moderation reasons | An empty reason is not informative to the user, which the NFR forbids |
| Withdrawal minimum | 10 000 rupiah | Gateway fee floor; the spec sets no minimum |
| One withdrawal in flight per wallet | Enforced, including `unknown` | Prevents a second withdrawal while the first outcome is unresolved (§7.5) |
| Withdrawal submit timeout | 10 seconds, producing `unknown` | A timeout cannot be treated as a rejection without risking a double payout |
| Withdrawal reconciliation window | 72 hours before manual escalation | Bounds how long funds can sit in clearing without a decision |
| Evidence count | one accepted proof per quest | Follows SD-011's single upload step; the spec does not say "at most one", so this is a contract choice, not a rule it inherits (R-15) |
| Image moderation simulation | enabled in the MVP | Spec §11.4 permits simulated moderation; the simulation records `pending`, never `approved` (§3.13, R-15) |
| KTP pending age before escalation | 168 hours | A submission must not sit in the queue forever; escalation is queue hygiene and never deletes a document (§5.7) |
| Review claim lifetime | 30 minutes, renewable by re-claiming | Reviewer authorization must be explicit and must not be a permanent role-wide grant (R-10) |
| Trust Score normalisation | `rating_percentage = rating_average / 5 × 100` before weighting | Required to make the locked 0.6/0.4 weights produce a 0–100 score; see §13.2 and §24.4 item 6 (R-13) |
| `since` / `after_id` / `after_seq` polling | `after_seq` authoritative; the other two compatibility-only | IMPL requires polling; a timestamp cannot order two rows in one second (R-16) |

## 24. Deviations, Gaps, and Open Questions


### 24.1 Deviations from the ERD and how each was resolved

The rows below record how the logical model and this contract diverged. All of them are now applied in [`ERD.md`](ERD.md): D-1 to D-6 were carried from version 1.0, and D-7 to D-9 were added because the review findings require persistence the earlier logical model did not show (R-23). D-10 records the additions made for the fourth review.

| # | Deviation | Reason | Proposed resolution |
|---|---|---|---|
| D-1 | `QUEST` has many `CONVERSATION` rows instead of the ERD's exactly-one | ERD View 1 models one conversation per quest. A quest that returns to `open` after an accepted Adventurer cancels (T6) and is then accepted by a second Adventurer cannot reuse the first conversation without exposing the previous Adventurer's messages. One conversation per assignment is the only shape that satisfies Spec §5.4 item 2 | Applied in ERD View 1: one quest owns zero or many conversations, `CONVERSATION.assignment_id` is unique, and `closed_at` plus `assignment_outcome` make exactly one conversation active per assignment (§14.2, E-67) |
| D-2 | Additional lifecycle timestamps on `QUEST`: `accepted_at`, `started_at`, `completed_at`, `paid_at`, `cancelled_at`, `deleted_at`, `deleted_by`, `deletion_reason` | The logical ERD lists only `created_at` and `expires_at`, but the contract returns these times and the audit trail needs them; the ERD preamble states that physical columns are defined later | Applied in ERD View 1: `QUEST` lists the lifecycle timestamps |
| D-3 | `WALLET_TRANSACTION` is replaced by `LEDGER_ACCOUNT`, `LEDGER_TRANSACTION`, `LEDGER_ENTRY` | Spec §5.2.1 and ERD View 2 adopt double-entry accounting. The single-table mutation model cannot express a balanced transfer between two accounts, and it is the reason the version 1.0 invariant was false before any payout (R-01) | Already reflected in ERD View 2. This contract treats it as settled: `WALLET_TRANSACTION` and `withdrawal_reversal` as a *transaction type on a wallet row* no longer exist, and the reversal is a `ledger_event_type` value |
| D-4 | `CONVERSATION` and `MESSAGE` gain soft-delete fields (`deleted_at`, `deleted_by`, `updated_seq`) and `MESSAGE` gains `read_at` | SD-018 requires an Admin message deletion that must not destroy timeline integrity; unread badges and polling require per-message read state and a change watermark | Applied in ERD View 1 |
| D-5 | A `SESSION` table is required but absent from the ERD | SD-002 stores a login session and SD-003 revokes it; JWT alone cannot revoke a token | Applied in ERD View 3 as `SESSION` (id, user_id, refresh_jti, issued_at, revoked_at, device) |
| D-6 | `REPORT` gains `resolution`, `resolved_by`, `resolved_at`, `forwarded_to` | SD-018 distinguishes forwarded, resolved, and rejected; the ERD has only `status`, and the review requires the lifecycle to reach a terminal state through an Admin action (R-12) | Applied in ERD View 3 |
| D-7 | `IDEMPOTENCY_RECORD` (actor_id, operation, client_key, request_fingerprint, state, response_status, response_body, created_at, expires_at) with a unique constraint on `(actor_id, operation, client_key)` | Version 1.0 stored the client key on a ledger row that a pending top-up does not have, so a retryable operation without a ledger effect had no durable identity (R-04) | Applied in ERD View 2 |
| D-8 | `WEBHOOK_EVENT` (event_id unique, event_type, reference, payload, applied, applied_at, reconciliation_state) | Provider callbacks need an event identity that is separate from the payment reference, so a duplicate delivery, a late settlement, and an unknown reference are all recoverable and auditable (R-03) | Applied in ERD View 2 |
| D-9 | `REVIEW_CLAIM` (verification_id, admin_id, claimed_at, expires_at, released_at) plus `USER_VERIFICATION.document_state` (`retained`; `purged` reserved) and a nullable `purged_at` | Version 1.0's "the Admin currently reviewing" was a role check with no record of who that was, and KTP retention needs a per-object state to report (R-10) | Applied in ERD View 3 |
| D-10 | `SESSION`; `IDEMPOTENCY_RECORD`; `WEBHOOK_EVENT`; `REVIEW_CLAIM`; `QUEST` lifecycle timestamps; `CONVERSATION.assignment_id`, `closed_at`, `assignment_outcome`; `MESSAGE.seq`, `updated_seq`, `read_at`, `deleted_at`, `deleted_by`; `REPORT.resolution`, `resolved_by_id`, `resolved_at`, `forwarded_to`; `PAYMENT_TRANSACTION.settlement_state`, `event_seq`; `USER.sanctioned_at` | The fourth review found the contract depending on state the logical model did not carry: a revocable session, an idempotency identity for writes with no ledger effect, a callback record separate from the payment, a review claim, assignment-scoped conversations, polling watermarks, and a report lifecycle | Applied in [`ERD.md`](ERD.md) Views 1, 2, and 3 |

### 24.2 Notification types added by this contract

The ERD stores notifications as opaque rows, and FR-036 to FR-038 name only application, approval/evidence/release, and message events. The following types are defined here:

| Type | Source | Justification |
|---|---|---|
| `new_rating` | SD-013 | The diagram sends a "new rating" notification |
| `quest_reopened` | user story 31 | The Quest Giver must learn that their approved Adventurer cancelled |
| `quest_expired` | user story 30 | Implied by the refund story; the user should not have to discover expiry by refreshing |
| `message_removed` | API proposal, not SD-018 | Both participants must learn that a message was moderated away. Version 1.0 attributed this to SD-018, whose source does not draw it (R-18) |
| `withdrawal_settled`, `withdrawal_failed` | withdrawal state machine (§7.5) | An asynchronous payout has no other way to reach its owner |
| `sanction_lifted` | Spec §4.5 item 3 | Lifting a sanction is a separate Admin action and the user must learn that access was restored |

### 24.3 Gaps in the specification that this contract does not close

| # | Gap | Where the contract stands |
|---|---|---|
| G-1 | XP thresholds per level | Locked by lecturer decision: MVP configuration levels 1–10 are defined in Spec §10; E-52 returns the next configured threshold |
| G-2 | Trust Score recalculation triggers | Closed: recompute on `paid`, new rating, withdrawal or timeout after acceptance, T14 deadline expiry after acceptance, and nightly reconciliation |
| G-3 | Low Trust Score consequence | Locked by lecturer decision: sorting and Quest Giver filtering only; no automatic block. Serious violations use Admin sanctions |
| G-4 | Adventurer cancellation while `in_progress` | Closed by lecturer decision and E-30: cancellation is allowed, reopening before deadline or expiring with refund after deadline |
| G-5 | Sanction lift policy | Locked by lecturer decision: any Admin may lift except the Admin who imposed it, unless that Admin is the only active Admin (`self_lift = true`); lift reasons use a closed enum; suspension may expire automatically, a ban never does |
| G-6 | Funds on the wallet of a banned user, and active quests involving the banned user | Locked by lecturer decision: wallet balances remain in the ledger and withdrawal is blocked; open/applied quests owned by a banned Quest Giver are cancelled and refunded; active Adventurer assignments are closed and the quest reopens or expires according to its deadline; completed quests remain eligible for confirmation or auto-release |
| G-7 | No confirmation after Completed | Closed by lecturer decision: auto-release runs after 24 hours with the same ledger path as confirmation |
| G-8 | There is no specified handling of a quest whose deadline passes while applications are undecided | Closed by decision: the deadline belongs to the quest, so an `applied` quest also expires, with a full refund and its pending applications closed (§10.6, §24.4 item 5). **Resolved in this contract, subject to owner confirmation** (R-07) |
| G-9 | Star rating and Trust Score scale: `rating_average` is 1–5 while `completion_rate` is a percentage | Closed by normalising the rating to a percentage before weighting, which preserves the locked 0.6/0.4 weights and yields a 0–100 score (§13.2, §24.4 item 6). **Resolved in this contract, subject to owner confirmation** (R-13) |
| G-10 | No endpoint exists for a user to list their own submitted reports | Not required by any FR or user story; noted so that its absence is deliberate. **Deliberate omission** |
| G-11 | No endpoint exists for a Quest Giver to raise a problem with delivered work | Out of scope (Spec §11.6 excludes disputes). The available paths are: do not confirm (the quest stays `completed`), or report the quest and let an Admin act. **Deliberate omission** |

### 24.4 Ambiguities resolved in favour of the specification

Recorded so that a reader who notices the choice knows it was deliberate:

1. **`Accepted → In Progress` is explicit, not automatic** (E-31). SD-011 draws a start button and a start call; Spec §6.1 calls the transition automatic. The API requires the explicit call, because an automatic transition would remove the Adventurer's only cancellation opportunity at the moment a screen opens. This is the one place where the contract chooses the diagram over the specification's wording, and it does so because the wording would otherwise delete a documented user right (R-07, R-18).
2. **"Prohibited category" is prohibited content** (§3.13). The category enumeration contains only permitted values, so the refusal SD-007 shows is realised as a moderation decision on the title and description.
3. **A suspended account can log in; a banned account cannot** (§4.2). Suspension is read-only, including withdrawal: Spec §4.5 says "all transactions refused", and version 1.0's exception for withdrawing earned money contradicted it (R-14).
4. **`INSUFFICIENT_BALANCE` returns `402` when publishing a quest and `400` when withdrawing** (§20.3). SD-007 says `402`; SD-006 says `400`. Both are preserved as documented, and clients branch on the code.
5. **The quest deadline applies to `applied` quests too** (§10.6). Spec §6.1 lists `Open → Expired` only, but a quest with undecided applications cannot live forever, and leaving it `applied` would hold escrow with no path to expiry. The stricter reading is chosen and recorded as G-8 (R-07).
6. **Trust Score normalises the rating to a percentage** (§13.2). Spec §13.1 locks the weights and the 1–5 scale but does not reconcile their units; the raw product has a maximum of 43.00. Normalising preserves every locked parameter and makes the score 0–100. Recorded as G-9 (R-13).
7. **Cancelling an `applied` quest is permitted** (§10.5). Spec §5.5 item 1 and §6.1 say so explicitly; version 1.0's `open`-only rule contradicted its own citation (R-07).
8. **Chat is read-only from `completed` onward** (§14.2, §14.3). Both the stricter send rule and the truthful `is_read_only` flag follow from choosing one policy instead of describing two (R-08).
9. **`403` versus `404` is decided by resource class, not per endpoint** (§3.6.3). A client can predict the answer and a reviewer can audit the rule (R-17).
10. **No Admin read path carries a precise coordinate** (§3.4, §18.2). The ERD invariant admits no exception, and version 1.0's exception was undeclared (R-09).

### 24.5 Verification note

This version was written against `SPECIFICATION.md` version 2.9, `ERD.md`, and SD-001 to SD-020, and it answers the review at `docs/reviews/QUESTLY-API-CONTRACT-2026-001-review.md` (R-01 to R-23). Neither the specification, the ERD, nor the review was modified. Version 1.0 is preserved at `docs/archive/QUESTLY-API-CONTRACT-2026-001-v1.0.md`.

The document now defines 67 endpoints (E-01 to E-67); every endpoint that existed in version 1.0 still exists with the same identifier. The six added identifiers are E-62 (payout callback), E-63 (review claim), E-64 (sanction lift), E-65 and E-66 (withdrawal reconciliation), and E-67 (closed-conversation history). The endpoint inventory, the error-code catalogue, the enumeration catalogue, and the resolved-findings table in Section 27 are the four places to check after any later amendment.

---

## 25. Additional Endpoints Added in Version 1.1


Six endpoints are added because a review finding cannot be resolved without them. Five are collected here, E-63 to E-67; the sixth, E-62, sits with the webhook contract in §8.3 because it shares that signature scheme. They are grouped this way so that the earlier sections keep their structure and identifiers, and they are referenced from the sections that need them.

### 25.1 E-63 — Admin: claim a verification submission for review

`POST /api/admin/verifications/{id}/claim` — Admin only — establishes reviewer authorization (§5.4, R-10)

**Request body** — none.

**Response `200 OK`**

```json
{
  "claim": { "id": "d4b2…", "verification_id": "c1a7…", "admin_id": "a0c3…", "claimed_at": "2026-10-20T08:40:00Z", "expires_at": "2026-10-20T09:10:00Z" },
  "submission": { "id": "c1a7…", "status": "pending", "document_state": "retained" }
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `403` | `FORBIDDEN_ROLE` | Not an Admin |
| `404` | `RESOURCE_NOT_FOUND` | No such submission |
| `409` | `INVALID_STATE` | The submission is already `approved` or `rejected`; nothing remains to review |
| `409` | `REVIEW_ALREADY_CLAIMED` | Another Admin holds an unexpired claim. The claimant is not disclosed; the response says only that the submission is claimed |

**Side effects** — a `REVIEW_CLAIM` row with `expires_at = now + REVIEW_CLAIM_TTL_MINUTES` (30). The same Admin may renew by calling again. A claim is released when E-09 or E-10 decides, or when it expires and the submission returns to the unclaimed queue; there is no separate release call in version 1.1. `AUDIT_LOG` records `verification_review_claimed`. Claiming is not a decision and does not change `verification_status`.

### 25.2 E-64 — Admin: lift a suspension or a ban

`POST /api/admin/users/{id}/sanction/lift` — Admin only — restores operating access (§3.5, R-05, R-14)

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `reason` | string | Yes | 10 to 500 characters; recorded in the audit log and shown to the user |
| `sanction_reason_code` | enum | Yes | One of the five locked `sanction_reason_code` values (§3.12). `sanction_period_completed` is refused for a ban |
| `report_id` | UUID | No | Links the lift to the originating report when one exists |
| `confirm_verified` | boolean | Yes | Must be `true`. A lift restores `account_status` only; if the account's `verification_status` is not `verified`, it still cannot transact, and the Admin must confirm they understand that |

**Response `200 OK`**

```json
{
  "user": { "id": "3a7c…", "account_status": "active", "verification_status": "verified", "sanction_lifted_at": "2026-10-20T09:20:00Z" },
  "previous": { "account_status": "suspended", "sanctioned_at": "2026-10-19T21:40:00Z" },
  "sessions_restored": 0
}
```

**Errors** — `400 VALIDATION_ERROR`, `403 FORBIDDEN_ROLE`, `403 SELF_LIFT_FORBIDDEN` (the caller imposed this sanction and is not the only active Admin), `404 RESOURCE_NOT_FOUND`, `409 INVALID_STATE` (the account is already `active`), `422 LIFT_REASON_NOT_APPLICABLE` (`sanction_period_completed` used for a ban).

**Side effects**

1. `USER.account_status = active`, and `sanction_expires_at` is cleared. `verification_status` is not touched, which is the mirror image of E-09: neither field can write the other.
2. `self_lift` is recorded as `true` only when the caller is also `sanctioned_by_id` and the single-Admin exception applied.
3. No session is restored. A previously banned account must log in again, and `sessions_restored` is always `0`; the field exists so that the response is explicit rather than silent.
4. `MODERATION_ACTION` `action = "sanction_lifted"` with `reason_code`, `self_lift`, the reason and the previous state; `AUDIT_LOG` entry with the previous and new `account_status`.
5. Notification `sanction_lifted` to the user.
6. Quests that were stalled by the suspension resume moving; nothing about them is rewritten, because suspension never cancelled or refunded anything (§18.6).

Lifting is deliberately **not** a field on E-59 or E-60. An approval, a suspension, and a lift are three different decisions with three different reasons, and folding them into one request shape is what allowed version 1.0's approval endpoint to act as an un-ban.

### 25.3 E-65 — Admin: list withdrawals awaiting reconciliation

`GET /api/admin/withdrawals` — Admin only — the read surface for R-02

**Query parameters**

| Parameter | Type | Default | Rules |
|---|---|---|---|
| `status` | enum list | `unknown` | `requested`, `reserved`, `submitted`, `settled`, `failed`, `unknown` |
| `bank_code` | string | — | One configured bank code |
| `requested_from`, `requested_to` | ISO 8601 | — | Inclusive bounds |
| `sort` | enum | `requested_at` | `requested_at`, `-requested_at`; `id` ascending as the tie-break |
| `page`, `page_size` | integer | 1, 20 | Page-number pagination |

**Response `200 OK`**

```json
{
  "count": 2,
  "page": 1,
  "page_size": 20,
  "total_pages": 1,
  "results": [
    {
      "id": "d20f…",
      "amount": 45000,
      "status": "unknown",
      "provider_reference": "gw:PAYOUT-20261020-0007",
      "requested_at": "2026-10-20T07:30:00Z",
      "age_minutes": 190,
      "reconciliation": { "attempts": 2, "next_attempt_at": "2026-10-20T11:00:00Z", "window_expires_at": "2026-10-23T07:30:00Z" },
      "owner": { "id": "9f2c…", "full_name": "Rani Puspita" },
      "ledger_transaction_id": "7a11…"
    }
  ]
}
```

No destination account number is returned beyond the masked last four digits. The list exists so that `unknown` withdrawals are a work queue rather than an invisible state: an operator can see the age, the number of automatic attempts, and when the reconciliation window closes.

**Errors** — `401`, `403 FORBIDDEN_ROLE`, `400 VALIDATION_ERROR`.

### 25.4 E-66 — Admin: reconcile one withdrawal

`POST /api/admin/withdrawals/{id}/reconcile` — Admin only — resolves `unknown` with provider evidence (§7.5 rule 4, R-02)

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `outcome` | enum | Yes | `settled`, `failed`, or `still_unknown` |
| `provider_evidence_reference` | string | Required for `settled` and `failed` | The provider's transaction identifier or statement line the decision is based on. A decision without evidence is refused, because the whole point of the `unknown` state is that no local guess is good enough |
| `note` | string | Yes | 10 to 500 characters |

**Response `200 OK`**

```json
{
  "withdrawal": {
    "id": "d20f…",
    "status": "settled",
    "provider_reference": "gw:PAYOUT-20261020-0007",
    "settled_at": "2026-10-20T11:05:00Z",
    "ledger_transaction_id": "9d31…"
  },
  "reconciliation": { "outcome": "settled", "evidence_reference": "BCA-STMT-20261020-114", "by": "a0c3…" }
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Missing note, or a terminal outcome without an evidence reference |
| `403` | `FORBIDDEN_ROLE` | Not an Admin |
| `404` | `RESOURCE_NOT_FOUND` | No such withdrawal |
| `409` | `WITHDRAWAL_NOT_RECONCILABLE` | The withdrawal is already `settled` or `failed`; reconciliation never rewrites a terminal outcome |
| `409` | `RECONCILIATION_WINDOW_EXPIRED` | `still_unknown` was chosen after the 72-hour window closed, or after 5 inconclusive attempts. The next call must be terminal |

**Side effects**

1. `settled` → `LEDGER_TRANSACTION` `withdrawal_settle`: debit `WITHDRAWAL_CLEARING`, credit `EXTERNAL_GATEWAY`, amount W. Notification `withdrawal_settled`.
2. `failed` → `LEDGER_TRANSACTION` `withdrawal_reversal`: debit `WITHDRAWAL_CLEARING`, credit `USER_AVAILABLE:<owner>`, amount W. Notification `withdrawal_failed`.
3. `still_unknown` → no ledger entry, no balance change, `attempts` incremented, `next_attempt_at` advanced, notification not sent, `AUDIT_LOG` `withdrawal_reconciled` with the outcome.
4. Reconciliation is an operational decision, not a moderation action, so it writes `AUDIT_LOG` only, with `object_type = "withdrawal"` and the evidence reference; `MODERATION_ACTION` is not written.
5. The ledger key `withdrawal_settle:withdrawal:<id>` or `withdrawal_reversal:withdrawal:<id>` makes a repeated reconciliation a constraint violation rather than a second payout.

This endpoint is the only path that can return funds from `unknown`, and it requires provider evidence. Version 1.0 reversed the debit automatically on failure, which is exactly the failure mode that pays a user twice when the bank has already transferred the money (R-02).

### 25.5 E-67 — Read closed conversations of a quest

`GET /api/v1/quests/{id}/chat/history/` — Quest Giver only — read surface for the reassignment rule (§14.2, R-08)

**Response `200 OK`**

```json
{
  "results": [
    {
      "conversation_id": "8b11…",
      "assignment_id": "a0c1…",
      "adventurer": { "id": "7e02…", "full_name": "dewi", "photo_url": null },
      "closed_at": "2026-10-19T16:40:00Z",
      "assignment_outcome": "adventurer_cancelled",
      "message_count": 34,
      "read_only": true
    }
  ]
}
```

Results are ordered by most recent closure and include empty assignments.
`message_count` includes tombstones. `assignment_outcome` records the closing
application status, with `withdrawn` exposed as `adventurer_cancelled`.

Messages are read through `GET /api/v1/quests/{id}/chat/?conversation_id=…`, and only the Quest Giver may pass a `conversation_id` that is closed. The current Adventurer never sees a previous assignment's conversation, and a previous Adventurer sees none at all, which is the revocation Spec §5.4 item 2 requires.

**Errors** — `401`, `403 FORBIDDEN_RESOURCE` (not the Quest Giver), `404 RESOURCE_NOT_FOUND`.

---

### 25.6 Extensions added by the implementation (v1.12)

These routes exist, are tested, and are exercised by the Bruno collection. They
were not in the contract; they are recorded here so a client reading this document
and a client reading the server agree.

#### 25.6.1 Saved payout destinations

| Route | Methods | Who |
|---|---|---|
| `GET /api/v1/wallet/bank-accounts/` | `GET` | the owner |
| `POST /api/v1/wallet/bank-accounts/` | `POST` | the owner, verified |
| `DELETE /api/v1/wallet/bank-accounts/{id}/` | `DELETE` | the owner |
| `PATCH /api/v1/wallet/bank-accounts/{id}/default/` | `PATCH` | the owner |
| `GET /api/v1/wallet/banks/` | `GET` | any authenticated account |

A saved account carries `bank_code`, `account_number` and `account_holder_name`.
`account_number` stays masked; `account_number_full` carries the owner's full
number for the withdrawal screen's destination confirmation. Every response
carrying it is owner-scoped, and withdrawal history keeps only the masked copy.
**The holder name is checked against the verified legal name at save time**, and a
mismatch answers `403 BANK_ACCOUNT_HOLDER_MISMATCH`. A duplicate
`(user, bank_code, account_number)` answers `409 BANK_ACCOUNT_ALREADY_SAVED`.
`E-18` then names the account by `bank_account_id` instead of carrying a
destination inline — see §7.5.

**The default account.** Exactly one saved account per user may carry
`is_default`; a partial unique index holds that in the database, not only in the
service. The **first** account a user saves becomes the default automatically. A
`PATCH …/{id}/default/` with `{"is_default": true}` unsets the previous default in
the same transaction; `{"is_default": false}` clears the flag and leaves no
default. The flag is a **pre-selection** for the withdrawal screen only: `E-18`
still names `bank_account_id` explicitly, so a default never moves money by
itself.

**The bank directory.** `GET /api/v1/wallet/banks/` returns
`{bank_code, short_name, full_name}` for the conventional banks the save endpoint
accepts, from one server-side catalogue. There is no e-wallet or virtual account
in the set, and a client does not keep its own copy: a bank offered by a picker
must be one `POST` will accept.

**Why.** A payout that names its destination inline lets a caller move money to an
account nobody ever checked. Saving once and checking once is the difference
between "verified" and "verified per request, if at all". The withdrawal row
**copies** the destination, so deleting a saved account never rewrites the history
of money already sent; `DELETE` is a soft removal for exactly that reason.

#### 25.6.2 Development-only settlement

| Route | Methods | Who |
|---|---|---|
| `POST /api/v1/wallet/top-ups/{id}/simulate/` | `POST` | the owner |
| `POST /api/v1/wallet/withdrawals/{id}/simulate/` | `POST` | the owner |

**These are not production endpoints.** They settle a payment or a payout without
calling the gateway, so local development and the Bruno collection can move money
without credentials. They are gated by `SIMULATION_ENABLED`, off by default outside
development, and answer `403 SIMULATION_DISABLED` when off. A deployment must not
expose them.

#### 25.6.3 Probes

| Route | Methods | Body |
|---|---|---|
| `GET /api/v1/health/` | `GET` | `{"status": "ok"}` — liveness, no dependency touched |
| `GET /api/v1/health/ready/` | `GET` | `{"status": "ok", "checks": {"database": "ok", "cache": "ok"}}`, or `503` naming the failing dependency |

Both are unauthenticated by necessity — the load balancer has no token — and
neither uses the success envelope, so an uptime monitor needs no knowledge of this
API's contract. **Readiness never leaks:** on a failure the body names which
dependency is down and nothing else — no exception, host, port or traceback. The
exception is logged with its traceback instead.

#### 25.6.4 Account directory

| Route | Methods | Who |
|---|---|---|
| `GET /api/v1/users/` | `GET` | any authenticated account — **public shape only**, no email and no phone |
| `GET /api/v1/admin/users/` | `GET` | Admin — every account, filterable by `account_status` and `verification_status` |

`E-57` lists *reported* users. This is the full directory, which the admin console
needs to find an account nobody has reported yet.

#### 25.6.5 A payout detail read

`GET /api/v1/wallet/withdrawals/{id}/` — the owner. `E-19` defines the list; this
is one row of it. There is still **no** `GET /api/v1/admin/withdrawals/{id}/`,
because the contract defines none and none was invented: the admin queue carries
every field an operator needs.

## 26. Revision History


| Version | Date | Author | Changes |
|---|---|---|---|
| 1.22 | 25 December 2026 | Questly | E-39, E-40, E-46 and E-67 are live. Documents assignment pins, retry IDs, change pagination, read receipts, moderation and inbox delivery. |
| 1.21 | 24 December 2026 | Questly | E-72 adds a one-time tip, giver-only `tip_amount`, `tip` ledger posting, `tip_sent` audit action and `tip_received` notification. |
| 1.20 | 15 December 2026 | Gian Alharitz Ueldy Secondri | **Unverified duplicate registration recovery.** E-01 judges identifier duplicates against verified accounts only: re-registering on an unverified email updates that row's username, phone and password and resends the OTP (respecting the 60-second cooldown), and a username or phone held by a stale unverified row is cleared so a corrected registration succeeds. Verified email/username/phone remain refused with `VALIDATION_ERROR`. `purge_unverified_users` runs in the maintenance job to delete unverified accounts older than 24 hours. No route or response shape changed. |
| 1.19 | 15 December 2026 | Gian Alharitz Ueldy Secondri | **Email OTP verification.** E-01 now creates an unverified account, sends a six-digit code, and returns `{email, verification_required: true}` with no tokens. New E-70 (`POST /api/v1/auth/verify-otp/`) confirms the code, sets `USER.is_email_verified`, and issues JWTs; new E-71 (`POST /api/v1/auth/resend-otp/`) resends with a 60-second cooldown and a generic response. E-02 refuses an unverified login with `403 EMAIL_NOT_VERIFIED` and sends a fresh code when allowed. New codes: `EMAIL_NOT_VERIFIED`, `OTP_INVALID`, `OTP_EXPIRED`, `OTP_COOLDOWN`. |
| 1.18 | 15 December 2026 | Gian Alharitz Ueldy Secondri | §25.6.1 adds `account_number_full` to the owner-scoped saved-destination payload for the withdrawal screen's destination confirmation. `account_number` remains masked everywhere, and withdrawal history keeps the masked copy. No route changed. |
| 1.0 | 20 October 2026 | Gian Alharitz Ueldy Secondri | First complete API contract: 24 sections, 61 endpoints (E-01 to E-61), 42 FR traced, cross-cutting transport, authentication, authorization, error, pagination, idempotency, upload, moderation, state-machine, and rate-limit contracts |
| 1.1 | 20 October 2026 | Gian Alharitz Ueldy Secondri | Revised against specification 2.2 and the review of 20 October 2026. Money rewritten as a double-entry ledger with complete posting tables and derived balances; withdrawal state machine, payout callback, and reconciliation added; webhook rewritten around a provider boundary with event identity and late-settlement handling; idempotency persisted as an operation record; verification and sanction state separated; multiple applications, `applied` cancellation, deadline enforcement, reassignment isolation, precise-location authorization, KTP retention policy, idempotent Admin deletion, report resolution, reproducible gamification, a single account gate, per-class moderation, sequence-based polling, and corrected schemas, enums, ordering, and pagination. Endpoints E-62 to E-67 added; endpoints E-01 to E-61 retained unchanged in number. Sections 25 to 27 added. Previous version archived at `docs/archive/QUESTLY-API-CONTRACT-2026-001-v1.0.md` |
| 1.2 | 20 October 2026 | Gian Alharitz Ueldy Secondri | Corrected the contradictions found by the second review (N-01 to N-13) without changing the architecture. `application_status` split into `rejected`, `withdrawn`, `expired`, `cancelled_by_giver`, and `cancelled_by_admin`, with a matching `quest_cancelled` notification. Quest detail restricted to participants once a quest leaves `open`. `conversation_id` added to the chat history read, and the reassignment read path made usable. Location history readable by both participants while `completed` and never writable. Verification approval no longer refuses a sanctioned account. Admin single-user balance totals permitted and bounded. `report_id` optional on message deletion. Bounded pagination and retired-code claims made accurate. Endpoint count corrected to six added. Specification §5.5 item 3 and §8.4 item 5 synced; ERD nullability and enum case corrected |
| 1.3 | 21 October 2026 | Gian Alharitz Ueldy Secondri | Corrections from the third review (V3-01 to V3-04). The approved evidence example now reports `image_moderation`. The ERD withdrawal states are lowercase wire values. E-56 records the `quest_cancelled` notification in the state matrix. The `cancelled_by` payload field is defined as `quest_giver`, `admin`, or `system_expiry`, distinct from the application status |
| 1.4 | 21 October 2026 | Gian Alharitz Ueldy Secondri | Lecturer-approved decisions incorporated: auto-release enabled after 24 hours, KTP objects retained privately after verification, and per-quest `start_by` with configurable grace period and assignment-timeout handling |
| 1.5 | 21 October 2026 | Gian Alharitz Ueldy Secondri | Ban policy incorporated: balances remain in the ledger, banned users cannot transact or withdraw, open/applied Quest Giver quests are cancelled and refunded, active Adventurer assignments reopen or expire by deadline, and completed quests remain eligible for confirmation or auto-release |
| 1.6 | 21 October 2026 | Gian Alharitz Ueldy Secondri | Adventurer cancellation expanded to `in_progress`; before the quest deadline the assignment reopens the quest with escrow held, while after the deadline the quest expires and refunds escrow without commission |
| 1.7 | 21 October 2026 | Gian Alharitz Ueldy Secondri | MVP XP thresholds locked as configuration levels 1–10 with total XP minimums 0, 30, 80, 150, 250, 400, 600, 850, 1150, and 1500 |
| 1.8 | 21 October 2026 | Gian Alharitz Ueldy Secondri | Low Trust Score consequence locked: it affects applicant sorting and Quest Giver filtering but does not automatically block browsing, applying, or selection; serious violations use Admin sanctions |
| 1.11 | 25 October 2026 | Gian Alharitz Ueldy Secondri | Assignment start grace locked at 2 hours and transition **T14** added: a deadline sweep for `accepted` and `in_progress`, closing a path where a started quest whose Adventurer disappeared held escrow indefinitely. The ERD amendment register is closed with D-10 |
| 1.13 | 2 December 2026 | **§16 is implemented.** `E-47`…`E-51` are marked implemented, and §16.2 records the two implementation facts a client depends on: the row is written in the caller's transaction (a rollback leaves none) and the push waits for the commit. `seq` is assigned from a PostgreSQL sequence, so `after_seq` never skips a row created in the same second. `new_message` and `message_removed` remain declared-and-unproduced because chat is not built. |
| 1.17 | 14 December 2026 | Gian Alharitz Ueldy Secondri | **E-01's stated rules are now enforced.** `email` is stored lowercased and refused as a duplicate ignoring case; `phone_number` must already be `+62…` (a local `0812…` was accepted and stored, and the field is read-only after sign-up); `password` must be 8+ characters with a letter and a digit, and at most 72 **bytes** (the hash's ceiling, not 72 characters). `password` also stops being whitespace-trimmed on both `E-01` and `E-02`, so the credential stored is the credential typed. Each refusal is `400 VALIDATION_ERROR` naming its field. No route or success response changed. |
| 1.16 | 14 December 2026 | Gian Alharitz Ueldy Secondri | **E-01 duplicate username.** A registration reusing a display name, in any case, answered `500 IntegrityError`: the column is not unique, and the case-insensitive constraint behind it is invisible to DRF's field validators. It is now `400 VALIDATION_ERROR` with `details.username`, the shape the duplicate email and phone number already had. No route, field or success response changed; the mobile `/register` screen is what surfaced it, since the app previously had no sign-up form. |
| 1.15 | 14 December 2026 | Gian Alharitz Ueldy Secondri | **Profile editing.** §6 rewritten to the build: E-11 returns `username`, `bio`, `social_media`, derived `full_name` and signed `photo_url`; E-12 accepts only `username`/`bio`/`social_media` and refuses email, phone, legal name and photo as read-only (username unique case-insensitively, `409 USERNAME_TAKEN`); E-13 carries the public half (avatar, bio, social). New `E-68` (avatar upload/remove, its own private bucket, EXIF stripped) and `E-69` (`DELETE /users/me/` → `deactivated`, guarded by running quests and in-flight payouts). `SID`, investor profile and FTIN are **not** part of the model: they belong to securities accounts, and Questly is not a broker. Two codes that were documented but never raised are removed from §2 and §20.2: registration answers `400 VALIDATION_ERROR` with `details.email` / `details.phone_number`, and `PHONE_ALREADY_REGISTERED` lost its only writer when the phone number became read-only. |
| 1.14 | 14 December 2026 | Gian Alharitz Ueldy Secondri | §25.6.1 extended with the saved destination's `is_default` flag and the bank directory. The first account a user saves is the default; a partial unique index keeps exactly one per user; `PATCH …/{id}/default/` moves or clears it; the flag pre-selects the withdrawal's account and never replaces the explicit `bank_account_id`. `GET /wallet/banks/` serves the closed conventional-bank catalogue the save endpoint validates against. The duplicate error code is corrected to the one the server answers (`BANK_ACCOUNT_ALREADY_SAVED`, not `ACCOUNT_ALREADY_LINKED`). |
| 1.12 | 2 December 2026 | Gian Alharitz Ueldy Secondri | **Reconciled with the built system; the code is now the authority.** §2.3 reverses the "no version prefix" decision: every route is `/api/v1/…` with a trailing slash, and an unslashed `POST` answers `500` rather than redirecting. §12.4/§12.5 rewrite E-34/E-35 around what was built: multipart upload of up to 5 files (8 MB, 320×240, EXIF stripped, format decided from decoded bytes), synchronous moderation with `approved`/`flagged`/`removed` and no `pending`/retry, Admin removal with a required reason, and the separate `POST …/complete/` that refuses with `409 EVIDENCE_REQUIRED`. §25.6 records the routes the implementation added — saved payout destinations, dev-only `simulate`, the liveness/readiness probes, the account directory, and the payout detail read. E-21, E-32, E-33, E-39, E-40, E-46, E-47…E-51 and E-67 are tagged `[Post-MVP / Not Yet Implemented]` so no reader mistakes a tag for a route. The endpoint-by-endpoint map is `docs/IMPLEMENTATION-STATUS.md` |
| 1.10 | 21 October 2026 | Gian Alharitz Ueldy Secondri | Fourth review corrections: retention, auto-release and the assignment-timeout transition made explicit; `timed_out` application status and `assignment_timed_out` notification added; sanction persistence fields written by E-59 and E-60; XP examples aligned to the locked table; sanction reason vocabulary unified |
| 1.9 | 21 October 2026 | Gian Alharitz Ueldy Secondri | Sanction policy locked: suspension may carry `sanction_expires_at` with automatic expiry, ban never expires automatically, the imposing Admin cannot lift their own sanction unless they are the only active Admin, and lifts use a closed `sanction_reason_code` enum |

## 27. Resolved Findings

Every finding in `docs/reviews/QUESTLY-API-CONTRACT-2026-001-review.md` is answered below. "Resolved" means the contract now states the rule the review asked for; "Accepted with rationale" means the review raised an observation rather than a defect, and the contract either embeds the observation or records why the remaining item is an owner decision.

| ID | Severity | Subject | Status | Resolved in |
|---|---|---|---|---|
| R-01 | Critical | Ledger conservation invariant contradicted the hold entries | Resolved | §7 intro, §9.1 (posting table, derived balances, global conservation), E-22, E-36, §12.6 |
| R-02 | Critical | Withdrawal timeout and asynchronous settlement had no safe reconciliation contract | Resolved | §7.5 (state machine, `unknown`, no automatic refund), §8.3 (payout callback), E-65, E-66 |
| R-03 | Major | Top-up webhook acknowledged unresolved settlement and lacked a provider boundary | Resolved | §8.1 (adapter boundary, signed timestamp, currency), §8.2 (event identity, response semantics, late settlement, unknown reference) |
| R-04 | Major | Client idempotency had no persistence or security scope | Resolved | §3.9 (`IDEMPOTENCY_RECORD`, scope, fingerprint, replay, in-progress), E-16, E-18, E-22, §24.1 D-7 |
| R-05 | Major | Verification review could erase suspension or ban state | Resolved | §3.5 (two fields, precedence, ban eligibility, replacement rule), E-09, E-10, E-59, E-60, E-64 |
| R-06 | Major | Multiple-applicant behaviour was internally impossible | Resolved | §3.14 T2, §10.3 (applied excluded from the Guild), E-26 (apply while `applied`), E-28 (atomic selection) |
| R-07 | Major | Cancellation eligibility and deadline enforcement were underspecified | Resolved | §3.14 T10/T11, E-25 (`open` or `applied`), E-26 (`expires_at` checked at commit), §10.6 (deadline applies to `applied`), E-31 (explicit start) |
| R-08 | Major | Reassignment chat isolation contradicted the ERD and itself | Resolved | §14.1 (`assignment_id`, `seq`, `updated_seq`), §14.2 (routing, revocation, read-only policy), E-30, E-67, §24.1 D-1 |
| R-09 | Major | Precise-location access and deletion had unauthorized exceptions | Resolved | §3.4 (every read path, no inference), §10.1 (stable fuzzy area), §10.4 (deletion rule), §12.3, §18.2 (Admin sees fuzzy only), §18.3 |
| R-10 | Major | KTP retention absent and reviewer-only access undefined | Resolved | §5.4 (claim-scoped access), §5.7 (locked retention policy object), E-63, §24.1 D-9 |
| R-11 | Major | Admin quest deletion could refund an already refunded hold | Resolved | §18.3 (allowlist, idempotent repeat, refund conditional on `held`), §9.1 rule 4 |
| R-12 | Major | Forwarded reports could never reach a resolved state | Resolved | §15.1 (`resolution`, `resolved_by`), §15.5 (linkage rule), E-43, E-56, E-59, E-60, §24.1 D-6 |
| R-13 | Major | Gamification outputs were not reproducible | Resolved | §13.2 (inputs, normalisation, recompute triggers), §17.1 (`trust_score_components`, `level_thresholds_configured`), §17.2, §24.3 G-2/G-9 |
| R-14 | Major | No single usable Admin or suspended-user contract | Resolved | §3.3 (refresh exception, Admin principal), §3.5 (sanction overlay), E-02 (user and Admin variants), E-28 (counterparty eligibility), E-60 (`session_policy` removed), E-64 |
| R-15 | Major | Image moderation fallback and upload semantics were not implementable | Resolved | §3.11 (four content classes, upload order, orphan cleanup), §3.13 (per-class moderation, simulation never claims approval), E-34 (`202 pending`), E-40, E-35 |
| R-16 | Major | Polling could lose same-second messages and never propagated moderation | Resolved | §3.10 (`seq`), §3.10.1 (polling contract, updates, tombstones), §14.1, §14.2, E-46, §16.2 (`message_removed` payload) |
| R-17 | Minor | Shared schemas and validation rules contradicted each other | Resolved | §3.6.3 (403/404 by resource class), §3.10 (`ledger_range` on balances), §3.8 (case-insensitive enums), §3.12 (complete enums and audit actions), E-26 (error order), E-34 (duplicate precedence), E-61, §20.8 |
| R-18 | Minor | Sequence-diagram deviations were incomplete or misattributed | Resolved | §24.2 (`message_removed` is an API proposal), §24.4 items 1 and 5, §24.5, §21.3 |
| R-19 | Minor | Registration introduced an unregistered field and an unsafe password boundary | Resolved | E-01 (byte-based password limit, `full_name` proposal), §23 |
| R-20 | Minor | List and filter contracts left ordering and continuation undefined | Resolved | §3.7 (total order, cursor validation, bounded exceptions), §3.8 (ranges, scope-dependent defaults), E-23, E-27, E-52 (`xp_cursor`), E-53 (UTC window, tie-break), E-54, E-57 |
| R-21 | Observation | Deferred auto-release is correctly represented but its consequence is unresolved | Superseded by lecturer decision | Auto-release is now Locked and enabled at 24 hours (§21.1, §10.4, §24.3 G-7). The earlier deferred treatment no longer applies |
| R-22 | Observation | Excluded capabilities remain absent but scope claims need narrower language | Accepted with rationale | §2.2 (force-release limited to accepted work, server-push limited to API transport), §21.3. The narrower wording is adopted; no endpoint family was added |
| R-23 | Observation | ERD amendments are necessary but logical models need not enumerate every DTO field | Accepted with rationale | §24.1 (D-1 to D-9, each with a reason and a proposed resolution), §22.3. Computed DTO fields are documented as projections rather than as entities |

---

## 28. Resolved Findings from the Second Review

The second review (`docs/reviews/QUESTLY-API-CONTRACT-2026-001-review-v2.md`) raised thirteen internal contradictions, numbered N-01 to N-13, plus two product decisions that block behaviour. All are answered here. A partial verdict in that report meant the rule existed but a second passage contradicted it; the correction below removes the contradiction rather than restating the rule.

| ID | Severity | Subject | Resolution in version 1.2 |
|---|---|---|---|
| N-01 | Major | E-09 refused a decision on a sanctioned account and also said the approval stands | The `409 INVALID_STATE` row now covers only an already-decided submission. §5.5 side effects are unchanged: the approval stands and `account_status` is never written |
| N-02 | Major | E-58 returned derived totals that §3.3 rule 7 forbade | Rule 7 now permits the two derived totals on a single-user moderation view and continues to forbid any cross-user aggregation. E-58 is named as the only such endpoint |
| N-03 | Major | E-25 sent no notification while §16.2 and §19 said applicants were notified | `quest_cancelled` added to the enumeration; E-25 step 6, §16.2 and §19 now agree that every closed applicant is notified |
| N-04 | Major | An `applied` quest was unreadable although §10.3 said it remained reachable | One rule in §3.4: any authenticated account while `open`, participants only afterwards. §10.3 and E-24 now say the same thing |
| N-05 | Major | E-67 read messages through a `conversation_id` that E-39 did not define | `conversation_id` added to E-39 with its authorization rule; closed conversations are readable by the Quest Giver and the status gate applies to the current conversation only |
| N-06 | Minor | An unreachable code sat inside the completeness claim, and two endpoints answered `403` to outsiders | `QUEST_ALREADY_DELETED` moved to a retired-codes note excluded from the check; E-35 and E-39 answer `404` to a caller with no relationship |
| N-07 | Minor | T10 expired only `open` quests | T10 now reads `open` or `applied`, and undecided applications close as `expired` in the same transaction |
| N-08 | Minor | E-46 required `report_id` although §18 declares it optional | `report_id` is optional; without it the message is tombstoned, no report changes, and the `report` block is omitted |
| N-09 | Minor | Pagination shapes did not cover the verification history or the leaderboard | The bounded list now has five entries including E-06, and E-53 is declared as a complete top-`limit` with no continuation |
| N-10 | Minor | Six added endpoints were counted as five | §24.5 and §25 both say six, and §25 explains that E-62 sits in §8.3 |
| N-11 | Minor | E-63 referenced a claim-release path with no contract | The path is removed; a claim is released by decision or by expiry |
| N-12 | Minor | `moderation_engine` had no value for image moderation | `image_moderation` added to the closed enum, with the text and image primaries kept distinct |
| N-13 | Minor | Four broken cross-references and two ERD mismatches | Section references corrected in §1.2, §1.3, §1.4 and §3.4; ERD `object_key` marked nullable after purge and `event_type` values aligned to lowercase |

**Product decisions adopted.**

| ID | Decision | Effect |
|---|---|---|
| PD-1 | Application outcome vocabulary | `rejected` (declined), `withdrawn` (Adventurer left after acceptance), `cancelled_by_giver`, `cancelled_by_admin`, `expired`. Only `withdrawn` counts against the Trust Score; the other closers are neutral |
| PD-2 | Location access while `completed` | Both participants keep read-only access to the recorded history; tracking stays stopped and the rows are deleted at the next terminal transition. Spec §8.4 item 5 updated to say the same |

The remaining product decisions listed in the second review (PD-3 to PD-8) are values, not behaviours, and stay isolated behind configuration or neutral response fields: KTP retention, auto-release, banned-user balances, XP thresholds, `full_name`, and the payout reconciliation window.

## 29. Resolved Findings from the Third Review

The third review (`docs/reviews/QUESTLY-API-CONTRACT-2026-001-review-v3.md`) confirmed N-01 to N-11 and PD-1 and PD-2 as resolved end to end, and found no regression in the ledger or withdrawal model. Four corrections remained.

| ID | Severity | Issue | Resolution in version 1.3 |
|---|---|---|---|
| V3-01 | Major | The approved evidence example in E-34 reported the text engine | The example now reports `image_moderation`, which is the primary for non-identity images (§3.13). `openai_moderation` appears only in text examples |
| V3-02 | Major | ERD withdrawal states were title case while the wire enum is lowercase | The ERD note now lists `requested`, `reserved`, `submitted`, `settled`, `failed`, `unknown` and states that these are the wire values |
| V3-03 | Moderate | E-56 emitted `quest_cancelled` but its state-matrix row listed no notification | The E-56 row now records `quest_cancelled` for applications closed by Admin deletion |
| V3-04 | Minor | T10 labelled an expiry notification `cancelled_by: expired`, which reads like an application cancellation | `cancelled_by` is now defined as `quest_giver`, `admin`, or `system_expiry`; the application status for expiry is `expired`, and the two fields are documented as distinct |

After these edits the document is internally consistent at the level a document review can establish. No service, payment sandbox, or concurrency test has been executed, so behavioural verification remains the job of the implementation and its test seams.

## 30. Resolved Findings from the Fourth Review

The fourth review examined version 1.9 against specification 2.9, after nine lecturer-approved decisions were applied in one batch. It found one decision fully consistent (low Trust Score), eight partially implemented, and 23 new issues, of which two were Critical. Version 1.10 resolves all 23.

| ID | Severity | Issue | Resolution in version 1.10 |
|---|---|---|---|
| V4-01 | Critical | §5.7 still described retention as an open decision whose safe default was deletion at decision time, while the locked policy is retention | §5.7 now states the locked policy, defines the full retention object, and says explicitly that no purge runs on a decision. E-09 and E-10 report `document_state: retained` |
| V4-02 | Critical | E-34 returned `auto_release_enabled: false`, and §10.6 and §21.4 still described auto-release as deferred | The example returns `true` with `auto_release_at`; §10.6 and §21.4 describe the enabled 24-hour behaviour; ERD invariant 10 is rewritten |
| V4-03 | Major | The assignment-timeout transition existed in prose but had no row in the state table, no worker, no matrix row, and no notification | **T13** is added to §3.14, the sweep to §10.6, the row to §19, and `assignment_timed_out` to §16.2 |
| V4-04 | Major | The cancellation error said an Adventurer cannot cancel once `in_progress`, contradicting E-30 | The catalogue now says the Adventurer may cancel while `accepted` or `in_progress` and that only `completed` and later states are refused |
| V4-05 | Major | The §19 row for E-30 recorded only `accepted → open` | The row records `accepted`/`in_progress` to `open` or `expired`, with escrow held on reopen and refunded on expiry |
| V4-06 | Major | The escrow posting table attributed refunds to T10, T11, and T12 only, omitting the expired branch of T6 | The refund row and rule 3 include the expired branch of T6 and T13; rule 5 now covers the reopen branch separately |
| V4-07 | Major | E-60 contained two items numbered 4 and left the Adventurer case undefined | The side effects are now one ordered list covering balance retention, blocked withdrawal, cancelled Quest Giver quests, released assignments, and untouched `completed` quests |
| V4-08 | Major | Three XP examples used thresholds that contradict the locked table | E-52 reports 80 XP at level 3 with the next threshold at 150, E-36 reports level 2 at 30 XP, and E-58 reports 150 XP at level 4 |
| V4-09 | Major | §21.4 still showed `next_level_min_xp: null` and `level_thresholds_configured: false` | Both rows now show the configured state and describe a threshold revision as a configuration change |
| V4-10 | Major | E-59 and E-60 did not write `sanctioned_by_id` or `sanction_expires_at`, so the expiry worker and the self-lift guard had no data | E-59 writes both; E-60 writes `sanctioned_by_id` and sets `sanction_expires_at` to null |
| V4-11 | Major | Suspension expiry existed in prose with no worker, matrix row, or notification | The sanction-expiry sweep is added to §10.6, §19, and §16.2, emitting `sanction_lifted` with `reason_code: sanction_period_completed` |
| V4-12 | Major | The notification matrix listed `quest_cancelled` emitters incompletely and omitted the timeout notification | The emitter column now lists E-25, E-56, E-60, and the T10 worker, with the `cancelled_by` vocabulary; `assignment_timed_out` is a new row |
| V4-13 | Moderate | The completion-rate input was defined as `status = cancelled`, a value no application can hold | It is defined as `status in (withdrawn, timed_out)` and named identically in §13.2 and E-30 |
| V4-14 | Moderate | The lift request field was `lift_reason_code` while the vocabulary was `sanction_reason_code` | The request field and the error description both use `sanction_reason_code` |
| V4-15 | Moderate | `withdrawn` was described as a cancellation after approval without naming the states | It is described as a cancellation while `accepted` or `in_progress`, and `timed_out` is named as the timeout outcome |
| V4-16 | Moderate | Spec §5.5 rule 2 said the only post-acceptance exits were completion, auto-release, and sanction | The rule now enumerates all five exits: confirmation or auto-release, Adventurer cancellation, assignment timeout, deadline expiry, and Admin sanction |
| V4-17 | Moderate | The spec privacy NFR still called retention an open decision, and §10.5 and the reliability NFR were stale | Retention is stated as locked with no purge on decision, the gamification gaps are closed, and the reliability NFR describes the enabled worker |
| V4-18 | Moderate | The spec state diagram omitted `applied → expired` and the in-progress cancellation path | The diagram and §6.1 now show `applied → expired`, `accepted → expired`, and cancellation from `in_progress` |
| V4-19 | Minor | Auto-release appeared twice in the decision summary and the cancellation rule three times | The duplicate entries are rewritten as refinements of decisions 7 and 8 rather than restatements |
| V4-20 | Minor | The ERD lacked the retention fields, the sanction timestamp, and the confirmation deadline | `USER_VERIFICATION` gains `decision_status`, `policy`, and `document_state`; `USER` gains `sanctioned_at`; `QUEST` gains `completed_at` and `confirmation_deadline_at`; the purge annotation is removed |
| V4-21 | Minor | Undefined `outcome` field in E-28, a stray backtick, stale version labels, and a quotation of a superseded decision | The field is replaced by an audit reason, the backtick is fixed, the labels read 1.10, and the quotation is removed |
| V4-22 | Minor | Low Trust Score was said to affect Quest Giver filtering, but E-27 exposed only sorting | E-27 accepts `trust_score_min` and `trust_score_max` |
| V4-23 | Minor | Three implementation-reference passages still described superseded rules | The state list includes `accepted → expired`, the Trust Score triggers match §13.2, and the dependency paragraph records that every decision is locked |

Two limits remain, and neither is a document defect. First, `ASSIGNMENT_START_GRACE_HOURS` still has no numeric default, because it was deliberately left to deployment. Second, no endpoint, ledger posting, or concurrency path has been executed; consistency at the document level is what this revision establishes.

