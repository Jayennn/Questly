# Questly API Contract

**Document Number:** QUESTLY-API-CONTRACT-2026-001
**Version:** 1.0
**Date:** 20 October 2026
**Status:** Draft for review
**Document Owner:** Gian Alharitz Ueldy Secondri (NIM 11241033)
**Protocol:** HTTP/JSON (REST), Django REST Framework
**Audience:** Backend (Django/DRF), mobile client (React Native/Expo), admin SPA (React + Vite + TypeScript)

---

## 1. Document Control

### 1.1 Purpose

This document defines the HTTP API surface of the Questly MVP: the endpoint set, the actors allowed to call each endpoint, the request and response payloads, the validation rules, the error contract, and the state transitions each call produces. It is the contract between the Django backend and both clients (mobile and admin).

### 1.2 Authority and precedence

When two sources disagree, the higher source in this list wins:

1. `docs/QUESTLY-SPEC-2026-001.md` version 2.1 — single source of truth for all product decisions.
2. `docs/QUESTLY-ERD-DESIGN.md` — logical entity model, cardinalities, and cross-view invariants.
3. `diagram/sequence-diagram/SD-001` to `SD-020` — endpoint naming and call ordering as already documented.
4. `docs/QUESTLY-IMPL-2026-001.md` — implementation decisions and technical constraints.
5. This document — the binding HTTP contract. It resolves ambiguities and fills gaps, but it may never contradict sources 1 to 3.

Every case where this document must fill a gap left by the specification is recorded explicitly in Section 23 (proposed constants) and Section 24 (deviations, gaps, and open questions), so that nothing invented here is mistaken for an approved product decision.

### 1.3 Related documents

| Reference | Role |
|---|---|
| QUESTLY-SPEC-2026-001 | Product scope, business rules, state machine, FR/NFR |
| QUESTLY-ERD-DESIGN | Entities, relations, cross-view invariants |
| QUESTLY-IMPL-2026-001 | Module boundaries, testing seams, technical decisions |
| SD-001 to SD-020 | Per use-case call sequences and documented HTTP outcomes |

### 1.4 Conventions used in this document

- `E-nn` is a stable endpoint identifier used by the traceability matrix in Section 22.
- Request and response examples are illustrative; field names, types, and constraints are normative.
- "Actor" means the authenticated role in the sense of Spec §2.4. A single account may act as both Quest Giver and Adventurer; the actor of a call is determined by the account's relation to the specific resource, not by a registration-time role.
- In prose, statuses are written in capitals (for example `IN_PROGRESS`) to match the specification's wording and the diagrams. In JSON payloads the same states are lowercase `snake_case` (§3.12). The mapping is one-to-one and never ambiguous.

---

## 2. Scope

### 2.1 In scope

Authentication, identity verification, profile, wallet (top-up, withdrawal, ledger), payment gateway webhooks, escrow effects, quests (create, browse, cancel), applications (apply, approve, reject, cancel after approval), work execution (start, location updates, evidence, confirmation), ratings, chat, reports, notifications, gamification (XP, level, Trust Score, leaderboard, badges), and Admin moderation (verification review, quest moderation, user moderation, report handling, audit log).

### 2.2 Explicitly out of scope

Per Spec §11.6 and §14, the API must not expose any of the following. No endpoint in this contract creates them, and no client may depend on them:

- Dispute UI or any dispute resource.
- Force-release of escrow by an Admin.
- Bidding, price negotiation, or offers.
- Multiple Adventurers on one quest.
- Voice or video calls.
- Subscription or recurring payment.
- WebSocket or server-push transport; real-time behaviour is polling only.
- Automatic e-KYC or OCR verification; review is manual.
- KTM as a verification document; only KTP is accepted.
- An automatic release endpoint. Auto-release, when enabled, is a scheduled internal behaviour controlled by configuration (Section 21).

### 2.3 Base path

All paths in this document are relative to the deployment host and use the `/api` prefix exactly as already written in SD-001 to SD-020 (for example `POST /api/quests/{id}/apply`).

An explicit version prefix (`/api/v1`) is deliberately not introduced. The MVP has one client generation under active development and no third-party integrators, so a version segment would add a compatibility surface nobody needs yet. Introducing one later is additive and can be negotiated with the clients; introducing it now and then changing its meaning would not be.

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
| `Authorization: Bearer <access_token>` | On every authenticated endpoint | JWT access token |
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
4. Tokens are never accepted from query parameters, cookies, or request bodies.
5. `role: admin` is a separate entity from a normal account (Spec §2.4). An Admin token has no wallet, cannot create quests, and cannot call non-Admin user endpoints except for read-only moderation lookups.

### 3.4 Authorization model

Three independent checks apply to every request, in this order. A failure at any step short-circuits the call.

1. **Authentication** — is the caller identified and is the token valid? Failure: `401`.
2. **Account status gate** — may this account perform this class of action? Failure: `403`. See §3.5 for the matrix.
3. **Resource authorization** — is this caller the owner or the counterparty of this resource, or an Admin? Failure: `403` when the caller is a legitimate user acting outside their rights, `404` when revealing the resource's existence would itself leak information (see §3.6.3).

Resource authorization rules used throughout:

| Resource | Allowed principals |
|---|---|
| Quest draft/create | Any `VERIFIED` account (becomes its Quest Giver) |
| Quest detail | Any authenticated user; field-level filtering applies (§3.10) |
| Quest precise location | Only the Quest Giver of that quest and the accepted Adventurer, and only while the quest is `ACCEPTED` or `IN_PROGRESS` |
| Application list | Only the Quest Giver of that quest |
| Approval, rejection, confirmation | Only the Quest Giver of that quest |
| Start work, location updates, evidence upload | Only the accepted Adventurer of that quest |
| Chat history and messages | Only the Quest Giver and the accepted Adventurer, and only from `ACCEPTED` onward |
| Rating | Only the two participants of a `PAID` quest, one rating per direction |
| Wallet, ledger, withdrawal | Only the wallet owner |
| Report | Any authenticated account (reports are a safety feature and are not gated on verification) |
| Verification submission | Only the owner (submit, view); only an Admin (review) |
| Admin endpoints | Admin token only |

### 3.5 Account status gate

Spec §4.5 defines five account states. This table is the normative gate; a request that fails the gate returns `403` with the code shown.

| Account status | Read Guild | Manage own profile | Submit verification | Wallet read | Top up / withdraw | Create quest | Apply | Chat / evidence / rating | Report | Receive notifications |
|---|---|---|---|---|---|---|---|---|---|---|
| `UNVERIFIED` | Yes | Yes | Yes | Yes | `ACCOUNT_NOT_VERIFIED` | `ACCOUNT_NOT_VERIFIED` | `ACCOUNT_NOT_VERIFIED` | `ACCOUNT_NOT_VERIFIED` | Yes | Yes |
| `PENDING_REVIEW` | Yes | Yes | Yes (replace prior submission) | Yes | `ACCOUNT_NOT_VERIFIED` | `ACCOUNT_NOT_VERIFIED` | `ACCOUNT_NOT_VERIFIED` | `ACCOUNT_NOT_VERIFIED` | Yes | Yes |
| `VERIFIED` | Yes | Yes | No (`409 ALREADY_VERIFIED`) | Yes | Yes | Yes | Yes | Yes | Yes | Yes |
| `SUSPENDED` | Yes | Yes | `ACCOUNT_SUSPENDED` | Yes | `ACCOUNT_SUSPENDED` | `ACCOUNT_SUSPENDED` | `ACCOUNT_SUSPENDED` | `ACCOUNT_SUSPENDED` | Yes | Yes |
| `BANNED` | No | No | No | No | No | No | No | No | No | No |

Notes:

- `BANNED` accounts cannot authenticate at all: login returns `403 ACCOUNT_BANNED`, and any outstanding access token is rejected with `401 SESSION_TERMINATED`.
- `SUSPENDED` accounts may still read their wallet and their own history so that money already earned is not lost, but they cannot transact.
- Rejection of a verification submission returns the account to `UNVERIFIED`; it is never deleted (Spec §4.5).
- The gate is implemented once, centrally (IMPL: "One centralized permission check"), not repeated per endpoint.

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
- `409` versus `422`. `409` means "the state or a uniqueness rule conflicts with this request"; `422` means "the content itself is unacceptable" and is always the outcome of AI moderation.

#### 3.6.4 Idempotent error publication

Error responses are themselves idempotent: repeating a request that produced `409` or `422` produces the same code until the underlying state changes. Clients must not retry `402`, `403`, `409`, `410`, `413`, `415`, or `422` blindly; only `429` (after `Retry-After`) and `5xx` are retryable.

### 3.7 Pagination

All list endpoints are paginated. Two shapes exist and each endpoint states which it uses.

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

Query parameters: `page` (1-based, default 1), `page_size` (default 20, maximum 100). Out-of-range `page` returns `200` with an empty `results` array and the correct `count`. `page_size` above the maximum is clamped, not rejected.

**Cursor pagination**, for feeds whose content changes while the user scrolls (Guild list, chat history, notifications, ledger). Parameters: `cursor` (opaque string from `next_cursor`), `limit` (default 20, maximum 100). Response:

```json
{
  "results": [],
  "next_cursor": "cD0yMDI2LTEwLTIwVDA3OjE1OjAwWnx1dWlk",
  "has_more": true
}
```

`next_cursor` is `null` when the listing is exhausted. Cursors are opaque: clients must not parse, construct, or persist them across sessions.

### 3.8 Filtering, sorting, and search conventions

- Every filter is an explicit query parameter with a documented type; unknown query parameters are ignored rather than rejected, so that adding a filter later is not a breaking change.
- Ranges use `<field>_min` and `<field>_max`, inclusive on both ends.
- Enumerated filters accept a comma-separated list (`status=OPEN,APPLIED`) and are ANDed with all other filters.
- Sorting uses `sort=<field>` and `sort=-<field>` for descending. Each endpoint lists its accepted sort fields; anything else returns `400 VALIDATION_ERROR` on `sort`, because sorting on an unauthorised field can leak ordering information.
- No endpoint exposes full-text search in the MVP.

### 3.9 Idempotency

Two independent mechanisms, both grounded in the ERD:

1. **`Idempotency-Key` on retryable mutations.** `POST /api/wallet/topup`, `POST /api/wallet/withdraw`, and `POST /api/quests` accept the header. The key is stored on the resulting `WALLET_TRANSACTION` (`idempotency_key`, unique per ERD) or on the created quest. A repeat with the same key and the same body returns the original response with `200` and the header `Idempotent-Replay: true`. A repeat with the same key but a different body returns `409 IDEMPOTENCY_KEY_REUSED`.
2. **Gateway reference uniqueness on webhooks.** `PAYMENT_TRANSACTION.gateway_reference` is unique. A repeated callback for a known reference is acknowledged without any balance change (Section 8.5). This is what satisfies user story 15 ("balance must not increase twice").

### 3.10 Data representation

| Concept | Representation | Rule |
|---|---|---|
| Identifiers | UUID v4 string | Always a string; never an integer surrogate key |
| Timestamps | ISO 8601 with `Z`, second precision | `"2026-10-20T07:15:00Z"`; all stored and returned in UTC; clients localise |
| Money | Integer, whole Indonesian rupiah, field `amount` or `payment_amount` plus `"currency": "IDR"` | No decimals and no thousand separators; a fractional value is rejected with `400 VALIDATION_ERROR` |
| Percentages and scores | Decimal with two places, as a JSON number | `trust_score: 87.40`, `completion_rate: 100.00` |
| Coordinates | `latitude`, `longitude` as JSON numbers, WGS 84 | Six decimal places |
| Distances | Kilometres as a JSON number with one decimal | `"distance_km": 1.4` |
| Booleans | `true` / `false` | Never `0` / `1` or `"yes"` |
| Nulls | Explicit `null` | A field is omitted only where the endpoint says "absent"; otherwise it is present and may be null |
| Enumerations | Lowercase `snake_case` strings | Values listed in §3.12 |

### 3.11 File uploads

- Two objects are user-uploadable: the KTP photo and quest evidence photos.
- Uploads use `multipart/form-data` with a single `file` part per object. The backend validates the type and size, then writes the object to the S3-compatible store under a server-generated key.
- Accepted types: `image/jpeg`, `image/png`, `image/webp`. Maximum size: 5 MB. Minimum dimensions: 640 × 480 for KTP and 320 × 240 for evidence. These bounds are proposals recorded in Section 23.
- Objects are never public. Reads happen only through `GET` endpoints that return a signed URL valid for 10 minutes (`EXIF` stripped, `Content-Disposition: inline`).
- The response never returns a bare storage URL, an object key, or a bucket name to a non-Admin caller.

### 3.12 Enumeration catalogue

Values are lowercase `snake_case` in JSON. The specification's capitalised names map one-to-one.

**`account_status`** — `unverified`, `pending_review`, `verified`, `suspended`, `banned` (Spec §4.5).

**`verification_status`** (status of the latest `USER_VERIFICATION` row, exposed alongside `account_status`) — `none`, `pending`, `approved`, `rejected`. `none` means the account has never submitted. `account_status` and `verification_status` are related but not identical: an account can be `suspended` while its last verification was `approved`; a `pending` submission makes `account_status` equal `pending_review`; a `rejected` submission leaves `account_status` at `unverified`. This reconciles the two fields shown on `USER` in ERD View 3.

**`quest_status`** — `open`, `applied`, `accepted`, `in_progress`, `completed`, `paid`, `cancelled`, `expired`. `draft` exists as a concept in the state machine but is **not persisted**: it is the client-side form-filling phase, and `POST /api/quests` performs the `Draft → Open` transition atomically (see §10.1). Therefore no API response ever contains `draft`.

**`application_status`** — `applied`, `accepted`, `rejected`, `cancelled`. `rejected` is set automatically for the applicants who lose when another applicant is approved (SD-010), and by an explicit rejection. `cancelled` is set when the accepted Adventurer cancels after approval (Spec §5.4).

**`quest_category`** — `deliver_or_collect`, `buy_on_behalf`, `light_physical_assistance`, `queue_or_wait`, `tutoring`, `cleaning`, `light_technical_assistance` (Spec §3.4). Prohibited activity is not a category value; it is detected by moderation (§3.13).

**`wallet_transaction_type`** — `top_up`, `escrow_hold`, `escrow_release`, `commission`, `refund`, `withdrawal` (ERD View 2 design notes).

**`wallet_direction`** — `credit`, `debit`, always stated from the point of view of the wallet that owns the ledger row.

**`payment_status`** — `pending`, `paid`, `failed`, `expired`.

**`escrow_status`** — `held`, `released`, `refunded`.

**`withdrawal_status`** — `pending`, `processing`, `succeeded`, `failed`.

**`evidence_moderation_status`** — `pending`, `approved`, `rejected`.

**`message_moderation_status`** — `pending`, `approved`, `rejected`.

**`report_target_type`** — `quest`, `user`, `message` (ERD View 3: polymorphic target).

**`report_status`** — `open`, `forwarded`, `resolved`, `rejected` (SD-017/SD-018/SD-020 use "open"; SD-018 forwards or resolves; rejection is available).

**`notification_type`** — `new_application`, `application_approved`, `application_rejected`, `evidence_uploaded`, `funds_released`, `new_message`, `verification_approved`, `verification_rejected`, `quest_reopened`, `new_rating`, `quest_expired`, `message_removed`. The first eight map directly onto FR-036 to FR-038 and SD-019. `quest_reopened` covers user story 31; `new_rating` is required by SD-013, `quest_expired` by user story 30, and `message_removed` by SD-018's message branch. The four extensions are listed again in §24.2 with their justification.

**`moderation_action`** — `quest_deleted`, `user_suspended`, `user_banned`, `report_rejected`, `message_deleted`, `verification_approved`, `verification_rejected`, `quest_delete_refused`.

**`badge_code`** — defined by the `BADGE.criteria` data rows, not by the API. The API returns whatever codes the badge catalogue contains.

### 3.13 Content moderation contract

- Moderation runs **before** persistence, never after (IMPL, "Content moderation").
- Two content classes are moderated: text (quest title, quest description, chat message body) and images (evidence photos). KTP photos are **not** sent to AI moderation; they contain personal data and are reviewed only by an Admin.
- The moderation engine is `OPENAI_MODERATION` (or `GOOGLE_PERSPECTIVE`) with a `KEYWORD_FALLBACK` that activates when the primary service has not answered within 2 seconds (IMPL). The active engine is reported in responses only as `moderation_engine` on Admin reads.
- A moderation rejection is always `422` with `details[0].field` naming the offending field and `details[0].issue` naming the category, never the matched keyword, so that the filter cannot be probed.
- Quest publication also checks the category against the prohibited-activity policy in Spec §3.4. Because the category enumeration contains only permitted values, a "prohibited category" (as written in SD-007) is realised as prohibited content in the title or description: the response is `422 CONTENT_PROHIBITED` naming `title` or `description`. This closes the wording gap between SD-007 and Spec §3.4.

### 3.14 Quest state machine reference

Every state change in this document is one of the transitions below. No endpoint sets a quest status directly (IMPL: "Quest state machine as the single source of transitions").

| # | From | To | Trigger | Preconditions | Escrow effect |
|---|---|---|---|---|---|
| T1 | (draft) | `OPEN` | `POST /api/quests` | Account `VERIFIED`, validation passes, available balance ≥ payment, category permitted, moderation passes | Hold created: available → held |
| T2 | `OPEN` | `APPLIED` | `POST /api/quests/{id}/apply` | Account `VERIFIED`, level ≥ `minimum_level`, quest `OPEN`, not own quest | None |
| T3 | `APPLIED` | `ACCEPTED` | `POST /api/quests/{id}/approve` | Quest Giver only, quest `APPLIED`, exactly one applicant selected | None |
| T4 | `APPLIED` | `OPEN` | `POST /api/quests/{id}/reject` | Quest Giver only, quest `APPLIED`, other applications may remain | None |
| T5 | `ACCEPTED` | `IN_PROGRESS` | `POST /api/quests/{id}/start` | Accepted Adventurer only | None |
| T6 | `ACCEPTED` | `OPEN` | `POST /api/quests/{id}/application/cancel` | Accepted Adventurer only, quest `ACCEPTED` | None; hold stays |
| T7 | `IN_PROGRESS` | `COMPLETED` | `POST /api/quests/{id}/proof` | Accepted Adventurer only, moderation approves the photo | None |
| T8 | `COMPLETED` | `PAID` | `POST /api/quests/{id}/confirm` | Quest Giver only | Release: 90 % to Adventurer, 10 % commission |
| T9 | `COMPLETED` | `PAID` | Scheduled auto-release | **Deferred and disabled by default** (Section 21) | Same as T8 |
| T10 | `OPEN` | `EXPIRED` | Scheduled expiry worker | No accepted application, `expires_at` passed | Full refund to the Quest Giver |
| T11 | `OPEN` | `CANCELLED` | `POST /api/quests/{id}/cancel` | Quest Giver only, status `OPEN` | Full refund to the Quest Giver |
| T12 | `OPEN` or `APPLIED` | (deleted) | `DELETE /api/admin/quests/{id}` | Admin only | Full refund to the Quest Giver |

T4 deserves emphasis: rejecting one applicant does not cancel the quest. SD-010 shows the quest returning to `OPEN`; with several applications the next decision moves `APPLIED → ACCEPTED` or `APPLIED → OPEN` again, and the quest becomes `OPEN` for browsing whenever no undecided application remains. Section 11.4 states the exact rule.

### 3.15 Rate limiting

Limits are per authenticated account (per IP for unauthenticated calls). Exceeding a limit returns `429 RATE_LIMITED` with `Retry-After` in seconds. Values are configuration, listed in Section 23.

| Endpoint group | Limit |
|---|---|
| `POST /api/auth/login`, `POST /api/auth/register` | 10 per 15 minutes per IP + account identifier |
| `POST /api/quests` | 10 per hour |
| `POST /api/quests/{id}/apply` | 30 per hour |
| `POST /api/quests/{id}/chat` | 30 per minute |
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
| `email` | string | Yes | Valid RFC 5322 address, normalised to lowercase, maximum 254 characters, unique |
| `phone_number` | string | Yes | E.164 format, Indonesian numbers written `+62…`, 10 to 15 digits, unique |
| `password` | string | Yes | 8 to 72 characters; must contain at least one letter and one digit; stored as bcrypt with 12 rounds (NFR) |
| `full_name` | string | Yes | 2 to 80 characters, trimmed, must not be only whitespace. Stored as the initial display name; editable afterwards through E-11 |

There is no role field. Registration never distinguishes Quest Giver from Adventurer (Spec §2.4).

**Response `201 Created`**

```json
{
  "user": {
    "id": "9f2c7a10-3d51-4d8e-9a51-6a0c1f2b7d13",
    "email": "adventurer@example.com",
    "phone_number": "+6281234567890",
    "full_name": "Rani Puspita",
    "photo_url": null,
    "account_status": "unverified",
    "verification_status": "none",
    "level": 1,
    "xp": 0,
    "trust_score": 0.00,
    "created_at": "2026-10-20T07:15:00Z"
  },
  "wallet": {
    "id": "4b8f1c92-77de-4a2b-b0c1-2e5d9f3a6c48",
    "available_balance": 0,
    "held_balance": 0,
    "currency": "IDR"
  },
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9…",
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9…",
  "token_type": "Bearer",
  "expires_in": 3600
}
```

**Validation and errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Any field fails its rules; `details` lists every failure |
| `409` | `EMAIL_ALREADY_REGISTERED` | Email exists (case-insensitive) |
| `409` | `PHONE_ALREADY_REGISTERED` | Phone number exists after E.164 normalisation |
| `429` | `RATE_LIMITED` | Registration throttling |

The response deliberately does not say which of two conflicting fields is more sensitive than the other; both `409` codes are equally specific because both fields are user-supplied and neither is secret.

**Side effects (atomic, single transaction)**

1. `USER` row created with `account_status = unverified`, `level = 1`, `xp = 0`, `trust_score = 0.00`.
2. `WALLET` row created with both balances at `0` (SD-001: "create a new wallet for the user"). This is the only place a wallet is created; there is no separate wallet-creation endpoint.
3. `USER_GAMIFICATION` row created with `level = 1`, `xp = 0`, `trust_score = 0.00`, `completion_rate = 0.00`.
4. A `Session` row and both tokens are issued, so the client does not have to call login immediately after register.
5. No `USER_VERIFICATION` row exists yet; `verification_status` is `none`.

### 4.2 E-02 — Log in

`POST /api/auth/login` — public — UC-002, FR-003, SD-002

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `email` | string | Yes | Case-insensitive match |
| `password` | string | Yes | Compared against the bcrypt hash |

**Response `200 OK`** — identical shape to E-01's response, minus the wallet block, plus `wallet_available_balance` for convenience:

```json
{
  "user": { "id": "…", "email": "…", "account_status": "verified", "verification_status": "approved", "level": 3, "xp": 20, "trust_score": 87.40 },
  "access_token": "…",
  "refresh_token": "…",
  "token_type": "Bearer",
  "expires_in": 3600,
  "wallet_available_balance": 45000
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Missing or malformed field |
| `401` | `INVALID_CREDENTIALS` | Email unknown **or** password wrong — deliberately the same code for both (SD-002), so accounts cannot be enumerated |
| `403` | `ACCOUNT_BANNED` | `account_status = banned` (SD-002 "blocked or suspended"; a ban blocks login entirely) |
| `403` | `ACCOUNT_SUSPENDED` | `account_status = suspended`. Login is permitted for suspended accounts only to read the wallet; see the note below |
| `429` | `RATE_LIMITED` | Throttling |

Suspended-account decision: Spec §4.5 says a suspended account "cannot transact", not that it cannot log in; a ban says "cannot log in". The API therefore lets a suspended account log in and applies the transaction gate per §3.5, which still honours SD-002's outcome for the genuinely blocked case (`banned`) while letting a suspended user withdraw money already earned.

**Side effects**

1. New `Session` row; failure counter reset for the identifier.
2. Successful login is not written to `AUDIT_LOG` (which records Admin actions and transactions per FR-042); it goes to the authentication log.
3. Five consecutive `INVALID_CREDENTIALS` for one identifier within 15 minutes produce `429` for that identifier even with the correct password. This is the credential-stuffing defence that lets user story 8 (login with email and password) stay a simple form without becoming a guessing oracle.

### 4.3 E-03 — Refresh tokens

`POST /api/auth/refresh` — public (requires the refresh token) — supports the long-lived session implied by user story 8; listed in the IMPL core endpoint table

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `refresh_token` | string | Yes | A valid, unrevoked, unrotated refresh token |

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
| `403` | `ACCOUNT_BANNED` | Account banned since the token was issued |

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

## 5. Identity Verification

Actor overview: the account submits and reads its own submission; only an Admin reviews. Spec §4.2 and §4.5; SD-019. KTP is the only accepted document (Spec §14 item 7). SD-019 still mentions KTM and must be read with that prohibition applied.

### 5.1 E-05 — Submit a verification document

`POST /api/users/me/verification` — authenticated account owner — FR (identity verification, unnumbered), SD-019

**Content type:** `multipart/form-data`

| Part | Type | Required | Rules |
|---|---|---|---|
| `document_type` | string | Yes | Must be exactly `ktp`; any other value is `400 UNSUPPORTED_DOCUMENT_TYPE` |
| `file` | binary | Yes | JPEG/PNG/WebP, ≤ 5 MB, ≥ 640 × 480 (Section 3.11) |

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
    "reviewed_by": null
  },
  "account_status": "pending_review"
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Missing part |
| `400` | `UNSUPPORTED_DOCUMENT_TYPE` | `document_type` not `ktp` |
| `403` | `ACCOUNT_SUSPENDED` | Suspended accounts cannot submit (they are not transacting) |
| `409` | `ALREADY_VERIFIED` | `account_status = verified` |
| `409` | `VERIFICATION_ALREADY_PENDING` | A `pending` submission exists. A `rejected` submission does **not** block resubmission (Spec §4.5) |
| `413` | `FILE_TOO_LARGE` | File above the size ceiling |
| `415` | `UNSUPPORTED_FILE_TYPE` | Type not accepted |
| `429` | `RATE_LIMITED` | 3 submissions per 24 hours per account |

**Side effects**

1. `USER_VERIFICATION` row with `status = pending`, `object_key` pointing at the private object, `submitted_at` set.
2. `USER.account_status` becomes `pending_review` and write access to the application stays at the `PENDING_REVIEW` row of §3.5.
3. Notification `verification_pending` is **not** sent to the user; the submission response already tells them. No Admin push is sent either — Admins poll the queue (E-06).

**Privacy rules applied here**

- The object is written with no public ACL.
- The object key is never returned to the submitter; only the submission metadata is.
- The file is not passed to AI moderation (§3.13).

### 5.2 E-06 — Read my verification status

`GET /api/users/me/verification` — authenticated account owner — SD-019, user stories 5 and 6

**Response `200 OK`**

```json
{
  "verification_status": "rejected",
  "account_status": "unverified",
  "can_resubmit": true,
  "latest": {
    "id": "c1a7e5d2-4f63-4a90-8d21-3f7b9c6a2e14",
    "document_type": "ktp",
    "status": "rejected",
    "submitted_at": "2026-10-20T07:20:00Z",
    "reviewed_at": "2026-10-20T09:02:00Z",
    "rejection_reason": "The photograph is blurred and the identity number is unreadable."
  },
  "history": [
    { "id": "…", "status": "rejected", "submitted_at": "2026-10-20T07:20:00Z", "reviewed_at": "2026-10-20T09:02:00Z" }
  ]
}
```

`latest` is `null` when nothing was ever submitted. `history` is ordered newest first and is capped at 10 entries. `rejection_reason` is present only for `rejected`. This endpoint is what makes user story 6 ("see why I was rejected") deliverable without exposing the stored document.

**Errors** — `401 AUTHENTICATION_REQUIRED`.

### 5.3 E-07 — Admin: verification review queue

`GET /api/admin/verifications` — Admin only — SD-019, user story 60

**Query parameters**

| Parameter | Type | Default | Rules |
|---|---|---|---|
| `status` | enum | `pending` | `pending`, `approved`, `rejected`, or a comma-separated list |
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
      "user": {
        "id": "9f2c7a10-3d51-4d8e-9a51-6a0c1f2b7d13",
        "full_name": "Rani Puspita",
        "email": "adventurer@example.com",
        "account_status": "pending_review",
        "previous_submissions": 0
      }
    }
  ]
}
```

The queue never contains the document image. That requires E-08, which returns a short-lived signed URL; this separation means a queue listing cannot be scraped for identity documents.

**Errors** — `401 AUTHENTICATION_REQUIRED`, `403 FORBIDDEN_ROLE`.

**Audit** — no audit entry; reads are not moderation actions.

### 5.4 E-08 — Admin: read one verification submission

`GET /api/admin/verifications/{id}` — Admin only — SD-019

**Response `200 OK`**

```json
{
  "id": "c1a7e5d2-4f63-4a90-8d21-3f7b9c6a2e14",
  "status": "pending",
  "document_type": "ktp",
  "submitted_at": "2026-10-20T07:20:00Z",
  "reviewed_at": null,
  "rejection_reason": null,
  "document_url": "https://storage.example.com/ktp/9f2c…/c1a7….jpg?X-Amz-Signature=…",
  "document_url_expires_at": "2026-10-20T10:10:00Z",
  "user": {
    "id": "9f2c7a10-3d51-4d8e-9a51-6a0c1f2b7d13",
    "full_name": "Rani Puspita",
    "email": "adventurer@example.com",
    "phone_number": "+6281234567890",
    "account_status": "pending_review",
    "registered_at": "2026-10-18T11:02:00Z",
    "completed_quests": 0
  }
}
```

`document_url` is a signed URL valid for 10 minutes and is the **only** route to a KTP image in the whole API. It is generated only for a caller holding an Admin token and only for the submission being reviewed (IMPL: "KTP photos can only be accessed by the Admin currently reviewing the submission").

**Errors** — `401`, `403 FORBIDDEN_ROLE`, `404 RESOURCE_NOT_FOUND`.

**Audit** — every issuance of a KTP signed URL writes `AUDIT_LOG` with `action = "ktp_document_viewed"`, `object_type = "user_verification"`, `object_id`. This is required by FR-042 and by the privacy NFR.

### 5.5 E-09 — Admin: approve a submission

`POST /api/admin/verifications/{id}/approve` — Admin only — SD-019, user story 61

**Request body** — none.

**Response `200 OK`**

```json
{
  "verification": { "id": "c1a7…", "status": "approved", "reviewed_at": "2026-10-20T09:02:00Z", "reviewed_by": "a0c3…" },
  "user": { "id": "9f2c…", "account_status": "verified", "verification_status": "approved" }
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `403` | `FORBIDDEN_ROLE` | Not an Admin |
| `404` | `RESOURCE_NOT_FOUND` | No such submission |
| `409` | `INVALID_STATE` | Submission already `approved` or `rejected` (decisions are final; a new submission starts a new row) |

**Side effects (single transaction)**

1. `USER_VERIFICATION.status = approved`, `reviewed_by`, `reviewed_at`.
2. `USER.account_status = verified`; `verification_status` becomes `approved`.
3. `AUDIT_LOG`: `action = "verification_approved"`, `object_type = "user_verification"`.
4. Notification `verification_approved` to the user (user story 74, SD-019 "transaction access opened").

### 5.6 E-10 — Admin: reject a submission

`POST /api/admin/verifications/{id}/reject` — Admin only — SD-019, user story 61

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `rejection_reason` | string | Yes | 10 to 500 characters, plain text, shown verbatim to the user |

**Response `200 OK`**

```json
{
  "verification": { "id": "c1a7…", "status": "rejected", "rejection_reason": "The photograph is blurred and the identity number is unreadable.", "reviewed_at": "2026-10-20T09:02:00Z" },
  "user": { "id": "9f2c…", "account_status": "unverified", "verification_status": "rejected", "can_resubmit": true }
}
```

**Errors** — `400 VALIDATION_ERROR` (reason absent or too short), `403 FORBIDDEN_ROLE`, `404 RESOURCE_NOT_FOUND`, `409 INVALID_STATE`.

**Side effects**

1. `USER_VERIFICATION.status = rejected` plus the reason, reviewer, and timestamp.
2. `USER.account_status` returns to `unverified`; the account is not deleted and keeps its history (Spec §4.5, user story 7).
3. `AUDIT_LOG`: `action = "verification_rejected"`.
4. Notification `verification_rejected` carrying the reason (SD-019, user story 74).

---

## 6. Profile

Actor: the account owner. Public reads are limited to what another participant legitimately needs in order to decide on an application.

### 6.1 E-11 — Read my profile

`GET /api/users/me` — authenticated — UC-004, FR-005

**Response `200 OK`**

```json
{
  "id": "9f2c7a10-3d51-4d8e-9a51-6a0c1f2b7d13",
  "email": "adventurer@example.com",
  "phone_number": "+6281234567890",
  "full_name": "Rani Puspita",
  "photo_url": "https://storage.example.com/avatar/9f2c….jpg?X-Amz-Signature=…",
  "account_status": "verified",
  "verification_status": "approved",
  "level": 3,
  "xp": 20,
  "xp_to_next_level": 30,
  "trust_score": 87.40,
  "completion_rate": 94.00,
  "completed_quests": 17,
  "cancelled_after_approval": 1,
  "badges": [ { "code": "first_quest", "name": "First Quest", "awarded_at": "2026-10-01T10:00:00Z" } ],
  "created_at": "2026-10-18T11:02:00Z"
}
```

`photo_url` is null until a photo is uploaded; when present it is a signed URL valid for 10 minutes and is reissued on every read. `xp_to_next_level` comes from the level threshold table, which is still an open gamification gap (Spec §10.5) — see Section 23.

### 6.2 E-12 — Update my profile

`PUT /api/users/me` — authenticated (any status except `banned`) — UC-004, FR-005, SD-004

**Content type:** `multipart/form-data` when a photo is included, `application/json` otherwise.

| Field | Type | Required | Rules |
|---|---|---|---|
| `full_name` | string | No | 2 to 80 characters. Omitting it leaves the value unchanged |
| `phone_number` | string | No | E.164; must be unique among accounts |
| `photo` | binary | No | JPEG/PNG/WebP, ≤ 5 MB, ≥ 200 × 200. Replaces the previous photo; the previous object is deleted after the new one is committed |

`email` is **not** updatable: FR-005 lists only name, photo, and phone number, and email is the login identifier. Sending `email` returns `400 VALIDATION_ERROR` with `field: "email"` and `issue: "is read-only"`, rather than silently ignoring it.

**Response `200 OK`** — the same body as E-11.

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Any field fails; includes an attempt to change `email` |
| `409` | `PHONE_ALREADY_REGISTERED` | Phone belongs to another account (SD-004 duplicate check) |
| `413` | `FILE_TOO_LARGE` | Photo above limit |
| `415` | `UNSUPPORTED_FILE_TYPE` | Unsupported image type |

**Side effects** — `USER` row updated; on photo replacement the old object is queued for deletion only after the database commit succeeds, so a failed upload leaves the previous photo intact (SD-004 order: upload, then persist).

### 6.3 E-13 — Read another user's public profile

`GET /api/users/{id}` — authenticated — read-only view used by the applicant list (SD-010) and by the report form (SD-020)

**Response `200 OK`**

```json
{
  "id": "9f2c…",
  "full_name": "Rani Puspita",
  "photo_url": "https://…signed…",
  "level": 3,
  "trust_score": 87.40,
  "completion_rate": 94.00,
  "completed_quests": 17,
  "badges": [ { "code": "first_quest", "name": "First Quest", "awarded_at": "2026-10-01T10:00:00Z" } ],
  "member_since": "2026-10-18T11:02:00Z"
}
```

Deliberately absent: `email`, `phone_number`, `account_status`, `verification_status`, wallet figures, and any location. This is the minimum a Quest Giver needs in order to choose between applicants (user story 23) and the minimum a reporter needs to identify a target.

**Errors** — `401`, `404 RESOURCE_NOT_FOUND` (including when `{id}` is the caller's own id — use E-11 instead).

---

## 7. Wallet

Actor: the wallet owner. All amounts are whole rupiah. The balance is derived from the append-only ledger, not from a mutable column (IMPL, "Mutation-based ledger, not a balance column"), so every response that shows a balance also shows the ledger range it was aggregated from.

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
  "held_breakdown": [
    { "quest_id": "e77a…", "quest_title": "Buy medicine at the pharmacy", "amount": 50000, "held_at": "2026-10-19T14:00:00Z" }
  ],
  "updated_at": "2026-10-20T07:15:00Z"
}
```

`available_balance` is money that can be spent or withdrawn. `held_balance` is escrow on published quests and cannot be used for another quest (Spec §5.2 Stage 2). `total_balance` is the sum and is provided so the client does not have to add two values and risk a display inconsistency (user story 17: "understand why my remaining balance is smaller than I expected").

**Errors** — `401 AUTHENTICATION_REQUIRED`; `403 ACCOUNT_SUSPENDED` does **not** apply to this read (§3.5).

### 7.2 E-15 — Read my wallet ledger

`GET /api/wallet/transactions` — authenticated — user story 16, ERD `WALLET_TRANSACTION`

**Query parameters**

| Parameter | Type | Default | Rules |
|---|---|---|---|
| `type` | enum list | all | `top_up`, `escrow_hold`, `escrow_release`, `commission`, `refund`, `withdrawal` |
| `direction` | enum | all | `credit`, `debit` |
| `quest_id` | UUID | — | Only rows referencing that quest |
| `created_from`, `created_to` | ISO 8601 date-time | — | Inclusive bounds |
| `cursor`, `limit` | — | — | Cursor pagination, newest first |

**Response `200 OK`**

```json
{
  "results": [
    {
      "id": "5e1b…",
      "transaction_type": "escrow_release",
      "direction": "credit",
      "amount": 45000,
      "currency": "IDR",
      "balance_after": 45000,
      "quest_id": "e77a…",
      "description": "Payment released for quest “Buy medicine at the pharmacy” (90% of IDR 50,000)",
      "created_at": "2026-10-20T07:15:00Z"
    }
  ],
  "next_cursor": null,
  "has_more": false
}
```

`balance_after` is the available-balance running total after that mutation, computed from the ledger. `description` is a server-rendered English sentence; clients must not parse it.

**Errors** — `400 VALIDATION_ERROR` (bad enum or malformed UUID), `401`.

### 7.3 E-16 — Request a top-up

`POST /api/wallet/topup` — authenticated, `VERIFIED` — UC-005, FR-006, SD-005

**Headers** — `Idempotency-Key` recommended.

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
    "gateway_reference": "QRIS-9f2c7a10-20261020-0001",
    "expires_at": "2026-10-20T08:15:00Z",
    "created_at": "2026-10-20T07:15:00Z"
  },
  "payment_instructions": {
    "type": "qris",
    "qr_string": "00020101021226670016COM.NOBUBANK.WWW…",
    "deep_link": null,
    "display_text": "Scan the QR code with any Indonesian banking or e-wallet application."
  }
}
```

The wallet balance is **not** changed by this call. Money moves only when the gateway confirms (Section 8), which is what makes user story 14 ("balance increases automatically after payment succeeds") and user story 15 ("not twice") both true.

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Amount out of range, not whole rupiah, or unknown method |
| `403` | `ACCOUNT_NOT_VERIFIED` | Not verified |
| `403` | `ACCOUNT_SUSPENDED` | Suspended |
| `409` | `IDEMPOTENCY_KEY_REUSED` | Same key with a different body |
| `429` | `RATE_LIMITED` | 5 per hour |
| `503` | `DEPENDENCY_UNAVAILABLE` | Gateway did not return payment instructions |

**Side effects**

1. `PAYMENT_TRANSACTION` row with `status = pending` and a generated unique `gateway_reference`.
2. No ledger row and no balance change.
3. If the `Idempotency-Key` matches an existing top-up, the original response is replayed with `200` and `Idempotent-Replay: true`.

### 7.4 E-17 — Read one top-up payment

`GET /api/wallet/topup/{id}` — authenticated owner — supports the polling that replaces push in the MVP (IMPL: "Polling, not WebSocket")

**Response `200 OK`** — the `payment` object of E-16, plus `paid_at` and, when `status = paid`, `balance_after`.

**Errors** — `401`, `404 RESOURCE_NOT_FOUND` (another user's payment is indistinguishable from a missing one).

**Polling guidance** — clients poll every 3 to 5 seconds while the payment screen is open and stop on `paid`, `failed`, or `expired`.

### 7.5 E-18 — Request a withdrawal

`POST /api/wallet/withdraw` — authenticated, `VERIFIED` — UC-006, FR-011, SD-006

**Headers** — `Idempotency-Key` recommended.

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `amount` | integer | Yes | ≥ 10 000 and ≤ `available_balance`; whole rupiah |
| `bank_code` | string | Yes | One of the configured gateway bank codes, e.g. `BCA`, `BNI`, `BRI`, `MANDIRI` |
| `account_number` | string | Yes | 6 to 20 digits |
| `account_holder_name` | string | Yes | 2 to 80 characters, must match the destination account |

**Response `202 Accepted`**

```json
{
  "withdrawal": {
    "id": "d20f…",
    "amount": 45000,
    "currency": "IDR",
    "status": "processing",
    "destination": { "bank_code": "BCA", "account_number": "••••••1234", "account_holder_name": "Rani Puspita" },
    "requested_at": "2026-10-20T07:30:00Z"
  },
  "wallet": { "available_balance": 0, "held_balance": 0 }
}
```

`account_number` is masked to the last four digits in every response and in the audit log.

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Malformed field, or amount below the minimum |
| `400` | `INSUFFICIENT_BALANCE` | `amount > available_balance` (SD-006 returns `400 Bad Request` for this case; contrast SD-007's `402` when publishing a quest) |
| `403` | `ACCOUNT_NOT_VERIFIED` | Not verified |
| `403` | `ACCOUNT_SUSPENDED` | Suspended |
| `409` | `WITHDRAWAL_IN_PROGRESS` | A withdrawal is already `pending` or `processing`; one at a time per wallet |
| `503` | `DEPENDENCY_UNAVAILABLE` | Gateway rejected the request at submission; the withdrawal is left `failed` and the balance is untouched |

**Side effects**

1. `WITHDRAWAL` row with `status = processing`, and a `WALLET_TRANSACTION` of type `withdrawal`, direction `debit`, for the full amount, written **before** the gateway call and inside the same transaction as the balance check with `select_for_update()` on the wallet row (IMPL: escrow atomicity pattern extended to withdrawals).
2. Available balance decreases immediately, so the funds cannot be spent while in flight.
3. On gateway success the withdrawal becomes `succeeded`. On gateway failure the debit is reversed by a compensating `credit` row of type `withdrawal_reversal` and the withdrawal becomes `failed`; the compensating row is the only exception to the six transaction types in the ERD and is noted in Section 24.
4. `AUDIT_LOG` entry `action = "withdrawal_succeeded"` or `"withdrawal_failed"` with the masked destination.

### 7.6 E-19 — Read my withdrawals

`GET /api/wallet/withdrawals` — authenticated — SD-006 history

**Query parameters** — `status` (enum list), `cursor`, `limit` (page cursor pagination, newest first).

**Response `200 OK`** — cursor envelope whose `results` items have the shape of E-18's `withdrawal` object plus `completed_at`.

**Errors** — `400 VALIDATION_ERROR`, `401`.

---

## 8. Payment Gateway Webhook

### 8.1 E-20 — Receive a gateway callback

`POST /api/payments/webhook` — **no user authentication** — FR-007, SD-005, ERD `PAYMENT_TRANSACTION`

The path is not named in the sequence diagrams; SD-005 only says "callback webhook with the payment result". The path above is fixed here so that the gateway configuration, the backend route, and the tests share one value.

**Headers**

| Header | Required | Meaning |
|---|---|---|
| `X-Callback-Signature` | Yes | HMAC-SHA512 of the raw request body, hex encoded, keyed with `PAYMENT_GATEWAY_SERVER_KEY` |
| `X-Callback-Timestamp` | Yes | Unix seconds; a timestamp more than 5 minutes from server time is rejected (replay defence) |
| `Content-Type` | Yes | `application/json` |

**Request body** (gateway-shaped, not user-shaped)

```json
{
  "gateway_reference": "QRIS-9f2c7a10-20261020-0001",
  "transaction_status": "settlement",
  "amount": 50000,
  "currency": "IDR",
  "paid_at": "2026-10-20T07:18:41Z",
  "payment_method": "qris",
  "signature_key": "…"
}
```

| Field | Type | Required | Rules |
|---|---|---|---|
| `gateway_reference` | string | Yes | Must match an existing pending `PAYMENT_TRANSACTION` |
| `transaction_status` | enum | Yes | `settlement`, `capture` → success; `deny`, `cancel`, `expire`, `failure` → failure |
| `amount` | integer | Yes | Must equal the stored `amount`; a mismatch is a failure, never a partial credit |
| `paid_at` | ISO 8601 | Yes on success | Stored as `received_at` |

**Responses**

| Status | Body | Condition |
|---|---|---|
| `200` | `{"status": "acknowledged"}` | Applied, or a duplicate of an already-applied callback |
| `200` | `{"status": "acknowledged", "applied": false, "reason": "unknown_reference"}` | Reference unknown; logged, not credited |
| `400` | `{"error": {"code": "INVALID_SIGNATURE", …}}` | Signature or timestamp invalid |
| `400` | `{"error": {"code": "AMOUNT_MISMATCH", …}}` | Amount differs from the stored payment |
| `500` | `{"error": {"code": "INTERNAL_ERROR", …}}` | Processing failed; the gateway will retry |

**Idempotency contract (normative)**

1. `gateway_reference` is unique in `PAYMENT_TRANSACTION` (ERD View 2).
2. On receipt, the handler locks the payment row with `select_for_update()` and checks `status`.
3. If `status` is already `paid` or `failed`, the handler returns `200 {"status":"acknowledged"}` and changes nothing. This is the mechanism behind user story 15 and the IMPL requirement "repeat callbacks with the same identity do not add the balance a second time".
4. A success callback on a `pending` payment performs, in one transaction: mark payment `paid`; insert `WALLET_TRANSACTION` of type `top_up`, direction `credit`, with the same `gateway_reference` as `idempotency_key`; update nothing else. `balance_after` is therefore derived, not stored twice.
5. A failure callback marks the payment `failed` and writes no ledger row.
6. Callbacks arriving after the payment has `expired` are acknowledged and ignored; money must not enter the wallet for an expired instruction because the gateway may still settle a late QRIS scan.

**Privacy and safety** — the endpoint echoes no wallet balance, no user identifier, and no ledger id. It answers with a status word only, so a leaked webhook URL cannot be used to read account data.

**Audit** — every applied callback writes `AUDIT_LOG` with `action = "payment_top_up_applied"`, `object_type = "payment_transaction"`, and the amount, because FR-042 requires an audit trail for transactions.

---

## 9. Escrow

Escrow has no user-driven release endpoint. It is a set of effects produced inside the quest transitions T1, T8, T9, T10, T11, and T12. This section states the accounting rules once, and exposes a read-only view so that a Quest Giver can see what is held and why.

### 9.1 Ledger rules (normative)

Let `P` be `QUEST.payment_amount`, `c` the commission rate (`COMMISSION_RATE = 0.10`, configurable but locked at 10 percent by Spec §14 item 3), and `n` the Adventurer's net.

1. **Hold at publication (T1).** `commission = round_half_up(P × c)`; `net = P − commission`. The Quest Giver's `available_balance` decreases by `P` and `held_balance` increases by `P`. Ledger row: `escrow_hold`, direction `debit`, amount `P`, `quest_id` set. A `ESCROW_HOLD` row is created with `amount = P`, `status = held`, `held_at = now`.
2. **Release on confirmation (T8).** In one transaction with row locks on both wallets and the quest: `ESCROW_HOLD.status = released`, `released_at = now`; the Quest Giver's `held_balance` decreases by `P`; the Adventurer's `available_balance` increases by `net` (ledger `escrow_release`, `credit`, `net`, `quest_id` set); the platform commission account is credited `commission` (ledger `commission`, `credit`, `commission`, `quest_id` set). The Quest Giver is charged nothing at this step because the whole amount was taken at T1 (Spec §5.2 Stage 3).
3. **Refund on expiry, cancellation, or Admin deletion (T10, T11, T12).** `ESCROW_HOLD.status = refunded`, `released_at = now`; the Quest Giver's `held_balance` decreases by `P` and `available_balance` increases by `P`; ledger `refund`, `credit`, `P`, `quest_id` set. No commission row is written: a quest that ends without completion earns the platform nothing (Spec §5.5).
4. **No other transitions may move escrow.** Specifically, `Accepted → Open` (T6) leaves the hold untouched, because the quest may still be completed by someone else (Spec §5.4 item 4).
5. **Invariant enforced in code and in tests.** For every wallet, `Σ credits − Σ debits` equals `available_balance + held_balance` at all times, and each quest has exactly one `ESCROW_HOLD` whose `amount` equals its `payment_amount` (ERD cross-view invariant 4).

**Rounding example** (from Spec §5.2): `P = 50 000` → `commission = 5 000`, `net = 45 000`. `P = 33 333` → `commission = round_half_up(3 333.3) = 3 333`, `net = 30 000`. Net is always `P − commission` so the parts always add to `P`; this is the "odd values" case in the IMPL test list.

### 9.2 E-21 — Read the escrow of a quest

`GET /api/quests/{id}/escrow` — Quest Giver of that quest, or the accepted Adventurer (read-only) — derived from `ESCROW_HOLD` in ERD View 2

**Response `200 OK`**

```json
{
  "quest_id": "e77a…",
  "status": "held",
  "amount": 50000,
  "currency": "IDR",
  "commission_rate": 0.10,
  "projected_split": { "platform_commission": 5000, "adventurer_net": 45000 },
  "held_at": "2026-10-19T14:00:00Z",
  "released_at": null,
  "commission_charged": 0
}
```

`projected_split` is present only while `status = held`; after release the actual figures are `commission_charged` and the Adventurer's ledger row.

**Errors** — `401 AUTHENTICATION_REQUIRED`; `404 RESOURCE_NOT_FOUND` for a caller who is neither the Quest Giver nor the accepted Adventurer. No state condition can refuse this read: a participant may inspect the escrow in every status, because that is the only way to understand why their money is where it is.

**Admin note** — an Admin reads the same object through `GET /api/admin/quests/{id}` (E-55), which includes an `escrow` block, so the moderation screen can tell whether a deletion will refund or whether a quest is past the point of safe deletion.

---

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
  "expires_at": "2026-10-21T14:00:00Z",
  "created_at": "2026-10-19T14:00:00Z",
  "my_application": null,
  "my_role": "viewer"
}
```

- `location.precision` is `fuzzy` for every viewer except the Quest Giver and the accepted Adventurer, for whom it becomes `precise` while the quest is `accepted` or `in_progress` (FR-020, FR-021). For `fuzzy`, `center` is the area centre and `radius_m` is the uncertainty; the true coordinate is inside the area but is **not** returned (IMPL: "a shifted point with reduced precision").
- `application_count` is present only to the Quest Giver; other viewers get `null` so that a quest's popularity is not publicly broadcast.
- `my_application` is present only for the caller's own application: `{ "id": "...", "status": "applied", "applied_at": "..." }`, otherwise `null`.
- `my_role` is one of `quest_giver`, `accepted_adventurer`, `applicant`, `viewer`.
- `distance_km` is present only when the request supplied the caller's coordinates.

### 10.2 E-22 — Create and publish a quest

`POST /api/quests` — authenticated, `VERIFIED` — UC-007, FR-012, FR-013, FR-008, SD-007

Performs transition **T1 (draft → open)**: validation, moderation, balance check, escrow hold, and quest creation happen in one database transaction. `draft` is never persisted, which is how the state machine's `Draft` state and SD-007's single "publish" call are reconciled.

**Headers** — `Idempotency-Key` recommended.

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `title` | string | Yes | 5 to 100 characters (100 is the locked maximum in Spec §13.1); trimmed; moderated |
| `description` | string | Yes | 20 to 2000 characters; moderated |
| `category` | enum | Yes | One of the seven `quest_category` values |
| `location.latitude` | number | Yes | −90 to 90, six decimals |
| `location.longitude` | number | Yes | −180 to 180, six decimals |
| `location.label` | string | No | Up to 120 characters, human-readable area name shown with the fuzzy location |
| `payment_amount` | integer | Yes | 10 000 to 5 000 000 rupiah, whole rupiah; must be ≤ the Quest Giver's `available_balance` |
| `minimum_level` | integer | Yes | 1 to 50; the caller's own level is irrelevant because a Quest Giver does not work their own quest |
| `expires_at` | ISO 8601 date-time | Yes | At least 1 hour and at most 14 days in the future |

**Response `201 Created`** — the full quest object (§10.1) with `status: "open"`, plus an `escrow` block:

```json
{
  "quest": { "id": "e77a…", "status": "open", "…": "…" },
  "escrow": { "status": "held", "amount": 50000, "commission_rate": 0.10, "projected_split": { "platform_commission": 5000, "adventurer_net": 45000 } },
  "wallet": { "available_balance": 10000, "held_balance": 50000 }
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Any field fails its rules |
| `403` | `ACCOUNT_NOT_VERIFIED` | Unverified or pending review (SD-007) |
| `403` | `ACCOUNT_SUSPENDED` | Suspended |
| `402` | `INSUFFICIENT_BALANCE` | `payment_amount > available_balance` (SD-007, "insufficient balance") |
| `422` | `CONTENT_PROHIBITED` | Moderation rejects `title` or `description` (§3.13) |
| `409` | `IDEMPOTENCY_KEY_REUSED` | Same key, different body |
| `503` | `DEPENDENCY_UNAVAILABLE` | Moderation and keyword fallback both unavailable |

**Side effects (one transaction, `select_for_update()` on the wallet row)**

1. Ledger `escrow_hold` debit of `payment_amount`; `available_balance` -= P; `held_balance` += P.
2. `ESCROW_HOLD` row, `status = held`.
3. `QUEST` row with `status = open`, `quest_giver_id` = caller.
4. `QUEST_LOCATION` row holding both `precise_point` (exact) and `fuzzy_area` (derived area) — one row, per ERD View 1.
5. `AUDIT_LOG` entry `action = "escrow_held"` with amount and quest id (FR-042: transactions are audited).
6. No notification; the Quest Giver is the actor.

**Design note — why the hold cannot be a separate call.** If publication and holding were two requests, a failure between them would leave a published quest without escrow, violating ERD invariant 3 and the ACID requirement in NFR "Reliability". This is the reason the endpoint is a single atomic operation rather than a two-step draft/publish API.

### 10.3 E-23 — Browse the Guild

`GET /api/quests` — authenticated (any status, including `UNVERIFIED`) — UC-008, FR-014, FR-015, SD-008

**Query parameters**

| Parameter | Type | Required | Default | Rules |
|---|---|---|---|---|
| `scope` | enum | No | `guild` | `guild` (quests visible around the caller), `mine` (quests the caller created), `assigned` (quests where the caller is or was the accepted Adventurer) |
| `latitude`, `longitude` | number | Yes for `scope=guild` | — | Caller position; the radius is measured from here |
| `radius_km` | number | No | `2` | **Must equal 2** when supplied. Any other value returns `400 VALIDATION_ERROR` on `radius_km`, because Spec §14 item 1 forbids changing the radius. The parameter exists only so that clients cannot silently drift |
| `category` | enum list | No | all | One or more `quest_category` values |
| `payment_min`, `payment_max` | integer | No | — | Inclusive bounds in rupiah |
| `distance_max_km` | number | No | — | 0 to 2; a value above 2 is rejected for the same reason as `radius_km` |
| `minimum_level_max` | integer | No | — | Only quests whose `minimum_level` is ≤ this value, so an Adventurer can hide work they cannot take |
| `status` | enum list | No | `open` for `guild` | For `mine` and `assigned`, any subset of the quest statuses |
| `sort` | enum | No | `distance` | `distance`, `-distance`, `payment_amount`, `-payment_amount`, `expires_at`, `-expires_at`, `created_at`, `-created_at` |
| `cursor`, `limit` | — | No | — | Cursor pagination |

For `scope=guild` the server filters to `status = open`, excludes the caller's own quests, and applies the 2 km radius with a PostGIS distance predicate. Past-deadline quests are excluded even if the expiry worker has not yet run, so a user never sees a quest they cannot apply for.

**Response `200 OK`** — cursor envelope of quest objects (§10.1, Guild view) plus applied filters echoed for client-side display:

```json
{
  "results": [ { "id": "e77a…", "title": "…", "distance_km": 0.8, "payment_amount": 50000, "location": { "precision": "fuzzy" } } ],
  "next_cursor": "…",
  "has_more": true,
  "applied_filters": { "radius_km": 2, "category": ["buy_on_behalf"], "sort": "distance" }
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Missing coordinates for `guild`, `radius_km ≠ 2`, `distance_max_km > 2`, unknown `sort` |
| `401` | `AUTHENTICATION_REQUIRED` | No token. The Guild is not public: the MVP has no guest browsing (Spec §2.4 lists browse under Registered User) |

**Side effects** — none. This endpoint is read-only and must stay under the 2-second response target in the NFR; the PostGIS index on `QUEST_LOCATION.precise_point` is the mechanism.

### 10.4 E-24 — Read one quest

`GET /api/quests/{id}` — authenticated — UC-008, SD-008 detail step

**Response `200 OK`** — the quest object with the viewer-specific fields of §10.1. For the Quest Giver and the accepted Adventurer while `accepted` or `in_progress`, `location` becomes:

```json
"location": { "precision": "precise", "point": { "latitude": -7.770981, "longitude": 110.378112 }, "label": "Jalan Kaliurang KM 5, Sleman" }
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `401` | `AUTHENTICATION_REQUIRED` | No token |
| `404` | `RESOURCE_NOT_FOUND` | No such quest, or the quest belongs to someone else and is not `open` (a closed quest is invisible to non-participants) |

**Privacy rule** — after the quest reaches `paid`, `cancelled`, or `expired`, the precise coordinate is no longer returned to anyone, including the participants, and the stored coordinates are deleted by the transition handler (FR-023 and the NFR "Delete location data after the quest is completed"). The quest record itself remains readable for history and ratings.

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
  "wallet": { "available_balance": 60000, "held_balance": 0 }
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `403` | `FORBIDDEN_RESOURCE` | Not the Quest Giver |
| `404` | `RESOURCE_NOT_FOUND` | No such quest |
| `409` | `QUEST_NOT_CANCELLABLE` | Status is not `open`. Once an Adventurer is accepted the Quest Giver can no longer cancel unilaterally, because a cancellation would need a decision about work already performed — precisely the dispute territory that Spec §11.6 excludes |

**Side effects (one transaction)**

1. `QUEST.status = cancelled`; applications that were still `applied` become `rejected`.
2. `ESCROW_HOLD.status = refunded`, `released_at = now`.
3. Ledger `refund` credit of `payment_amount`; `held_balance` -= P; `available_balance` += P.
4. Location rows deleted; chat becomes read-only (no new messages: the endpoints gate on `accepted`/`in_progress`).
5. `AUDIT_LOG` `action = "escrow_refunded"` with reason `quest_cancelled`.
6. Notification `quest_reopened` is **not** sent; no Adventurer was assigned.

### 10.6 Scheduled transitions (no endpoint)

Two transitions have no HTTP trigger and must be implemented by the scheduled worker named in the IMPL component list:

| Transition | Schedule | Behaviour |
|---|---|---|
| **T10** `open → expired` | Every 5 minutes (`EXPIRY_SWEEP_INTERVAL_MINUTES`) | Quests with `status = open` and `expires_at < now()` become `expired`; escrow refunded in full; location deleted; Quest Giver notified (user story 30) |
| **T9** `completed → paid` (auto-release) | Every 5 minutes, **only when `AUTO_RELEASE_ENABLED = true`** | Deferred behaviour. See Section 21 for the exact configuration contract and the prohibition on shipping it enabled |

The worker holds no privileges beyond the same service functions the endpoints call, so an escrow operation can never exist only in the worker.

---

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

`POST /api/quests/{id}/apply` — authenticated, `VERIFIED`, not the Quest Giver — UC-009, FR-016, FR-018, SD-009, transition **T2**

**Request body** (optional, and both fields optional)

| Field | Type | Required | Rules |
|---|---|---|---|
| `message` | string | No | Up to 300 characters, shown to the Quest Giver with the application; moderated |

**Response `201 Created`**

```json
{
  "application": { "id": "b0f4…", "status": "applied", "applied_at": "2026-10-19T15:02:00Z" },
  "quest": { "id": "e77a…", "status": "applied", "my_role": "applicant" }
}
```

**Errors** (in the order SD-009 checks them)

| Status | Code | Condition |
|---|---|---|
| `403` | `ACCOUNT_NOT_VERIFIED` | Unverified or pending review (SD-009) |
| `403` | `ACCOUNT_SUSPENDED` | Suspended |
| `403` | `SELF_APPLICATION_FORBIDDEN` | The caller is the Quest Giver (SD-009, user story 37) |
| `403` | `LEVEL_REQUIREMENT_NOT_MET` | `caller.level < quest.minimum_level` (SD-009, FR-016, user story 36) |
| `409` | `QUEST_NOT_AVAILABLE` | Quest is not `open` (SD-009) |
| `409` | `APPLICATION_ALREADY_EXISTS` | The caller already has an `applied` or `accepted` application for this quest |
| `404` | `RESOURCE_NOT_FOUND` | No such quest |
| `429` | `RATE_LIMITED` | 30 per hour |

**Side effects**

1. `QUEST_APPLICATION` row with `status = applied`, `applied_at = now`.
2. `QUEST.status = applied` **only if** it was `open`. A second application leaves it at `applied`.
3. Notification `new_application` to the Quest Giver (FR-036, user story 69).
4. No escrow effect: the hold from T1 continues to cover the quest.
5. No chat access and no precise location are granted at this point (FR-020, FR-024).

### 11.3 E-27 — List the applicants of my quest

`GET /api/quests/{id}/applicants` — Quest Giver of that quest — UC-010, SD-010

**Query parameters** — `status` (enum list, default all except `rejected`), `sort` (`applied_at`, `-applied_at`, `-trust_score`, `-level`), `cursor`, `limit`.

**Response `200 OK`**

```json
{
  "results": [ { "id": "b0f4…", "adventurer": { "…": "…" }, "status": "applied", "applied_at": "2026-10-19T15:02:00Z" } ],
  "next_cursor": null,
  "has_more": false,
  "pending_decision": 1
}
```

`pending_decision` counts applications in `applied`, so the client can show "1 applicant waiting for your decision".

**Errors** — `401`, `403 FORBIDDEN_RESOURCE` (not the Quest Giver), `404 RESOURCE_NOT_FOUND`.

### 11.4 E-28 — Approve an applicant

`POST /api/quests/{id}/approve` — Quest Giver of that quest — UC-010, FR-017, FR-018, SD-010, transition **T3**

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `application_id` | UUID | Yes | Must belong to this quest and be in `applied` |

**Response `200 OK`**

```json
{
  "quest": { "id": "e77a…", "status": "accepted", "accepted_at": "2026-10-19T15:20:00Z" },
  "application": { "id": "b0f4…", "status": "accepted", "decided_at": "2026-10-19T15:20:00Z" },
  "rejected_application_count": 2,
  "conversation": { "id": "5c9d…", "available": true }
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `403` | `FORBIDDEN_RESOURCE` | Not the Quest Giver |
| `404` | `RESOURCE_NOT_FOUND` | Quest or application not found, or the application belongs to another quest |
| `409` | `QUEST_NOT_AVAILABLE` | Quest is no longer `applied` (for example it was already accepted) — this is the one-Adventurer rule of FR-018 |
| `409` | `APPLICATION_NOT_DECIDABLE` | Application is not in `applied` |

**Side effects (one transaction)**

1. Chosen application → `accepted`.
2. Every other `applied` application → `rejected` automatically (SD-010: "automatically reject the other applicants"), with `decided_at = now`.
3. `QUEST.status = accepted`. Only one application can be `accepted`, enforced by a partial unique index on `(quest_id) WHERE status = 'accepted'` (ERD View 1 note: "only one application may become accepted").
4. `CONVERSATION` row created for the quest (ERD View 1: one conversation per quest). Created lazily here, so a conversation never exists for a quest that never reached `accepted` (FR-024).
5. Precise location becomes visible to both participants (FR-021).
6. Notification `application_approved` to the Adventurer (FR-037, user story 70).
7. `AUDIT_LOG` is **not** written: approval is a user action, not an Admin action, and it moves no money.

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
  "quest": { "id": "e77a…", "status": "open", "reopened": true },
  "application": { "id": "b0f4…", "status": "rejected", "decided_at": "2026-10-19T15:22:00Z" },
  "remaining_applications": 0
}
```

**Errors** — as E-28, except that `409 APPLICATION_NOT_DECIDABLE` fires when the application is not `applied`.

**Side effects**

1. Application → `rejected`.
2. **Quest status rule.** If at least one other application is still `applied`, the quest stays `applied` and `reopened` is `false`. If no undecided application remains, the quest returns to `open` and `reopened` is `true`, matching SD-010's `Applied → Open`. The quest stays inside `open`/`applied` and never becomes `expired` early.
3. No escrow change; the hold remains so another Adventurer can still take the quest.
4. Notification `application_rejected` to the Adventurer (FR-037).
5. The rejected Adventurer never receives precise location or chat access.

### 11.6 E-30 — Cancel after approval (Adventurer)

`POST /api/quests/{id}/application/cancel` — accepted Adventurer only — Spec §5.4, transition **T6**, user stories 41 and 42

This endpoint exists because the specification makes the consequence explicit (Trust Score decreases, quest reopens, escrow stays held) and the IMPL endpoint table lists "cancel by Adventurer". No sequence diagram covers it; SD-011 begins at "start work", so the gap is closed here and noted in Section 24.

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `reason` | string | No | Up to 300 characters; stored for support |

**Response `200 OK`**

```json
{
  "quest": { "id": "e77a…", "status": "open", "reopened": true },
  "application": { "id": "b0f4…", "status": "cancelled", "decided_at": "2026-10-19T16:40:00Z" },
  "gamification": { "trust_score": 82.10, "completion_rate": 88.24, "level": 3, "xp": 20 },
  "escrow": { "status": "held", "amount": 50000 }
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `403` | `FORBIDDEN_RESOURCE` | Not the accepted Adventurer |
| `409` | `QUEST_NOT_CANCELLABLE_BY_ADVENTURER` | Quest is not `accepted`. Once work has started (`in_progress`) the Adventurer cannot unilaterally release themselves, because that would strand escrow with no decision path outside the excluded dispute flow; the correct action is to finish and upload evidence, and the Quest Giver decides confirmation |
| `404` | `RESOURCE_NOT_FOUND` | No such quest |

**Side effects (one transaction)**

1. Application → `cancelled`; `QUEST.status = open`; `accepted_at` cleared.
2. Chat for the previous Adventurer is closed (messages become read-only; new sends return `403 CHAT_NOT_AVAILABLE`) and precise location access is revoked (FR-023, Spec §5.4 item 2).
3. `CONVERSATION` row is retained for audit but is not reopened for the next Adventurer — a new conversation is created at the next approval, so one quest can accumulate several conversations, one per assignment. This is the only reading consistent with "a conversation belongs to one quest" and with the requirement that the previous Adventurer's chat access ends.
4. **Escrow stays `held`** (Spec §5.4 item 4).
5. Trust Score decreases: `completion_rate` is recalculated as `completed / (completed + cancelled_after_approval)` and `trust_score = rating_average × 0.6 + completion_rate × 0.4` is recomputed immediately (Spec §10.3, FR-031). Level and XP are untouched, because a level never decreases (Spec §10.2).
6. Notification `quest_reopened` to the Quest Giver (user story 31).
7. `AUDIT_LOG` entry `action = "assignment_cancelled"` recording the trust-score delta, because the change is a consequence of a rule rather than a user-entered value and must be explainable.

**No XP penalty** — XP is awarded only on `paid` (FR-029), so a cancellation cannot remove XP that was never granted. The punishment is confined to Trust Score, which is exactly the division of roles in Spec §10.2 and §10.3.

---

## 12. Work Execution: Start, Location, Evidence, Confirmation

### 12.1 E-31 — Start work

`POST /api/quests/{id}/start` — accepted Adventurer — FR-022, SD-011, transition **T5**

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
| `403` | `FORBIDDEN_RESOURCE` | Not the accepted Adventurer |
| `409` | `QUEST_NOT_STARTABLE` | Quest is not `accepted` (already `in_progress`, or not yet approved) |

**Side effects** — `QUEST.status = in_progress`; the location-update window opens; no escrow change. SD-011 notes that `Accepted → In Progress` "occurs automatically after accepted", but the same diagram has an explicit "start work" button and a `POST …/start` call, so the API requires the explicit call and treats the automatic reading as the client-side default: the app calls `start` immediately when the Adventurer opens the accepted quest screen. A quest left in `accepted` for longer than `ACCEPTED_START_TIMEOUT_HOURS` (24, configurable) is not auto-transitioned, because no such rule exists in the specification; it stays visible to the Quest Giver as overdue.

### 12.2 E-32 — Send a location update

`POST /api/quests/{id}/location` — accepted Adventurer — FR-022, ERD `LOCATION_UPDATE`

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `latitude` | number | Yes | −90 to 90 |
| `longitude` | number | Yes | −180 to 180 |
| `accuracy_m` | number | No | 0 to 5000; stored for quality assessment, never returned to the Quest Giver |
| `recorded_at` | ISO 8601 | No | Device timestamp; if more than 2 minutes from server time, server time is used instead |

**Response `202 Accepted`**

```json
{ "accepted": true, "recorded_at": "2026-10-19T15:45:10Z", "next_allowed_at": "2026-10-19T15:45:13Z" }
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `403` | `FORBIDDEN_RESOURCE` | Not the accepted Adventurer |
| `409` | `LOCATION_TRACKING_INACTIVE` | Quest is not `in_progress` (FR-023: updates stop when the quest is `paid` or `cancelled`) |
| `429` | `RATE_LIMITED` | Faster than one update per 3 seconds |

**Side effects** — one `LOCATION_UPDATE` row (history, ERD View 1). The latest row is what E-33 returns. Rows are deleted when the quest leaves `in_progress` for a terminal state (FR-023, privacy NFR).

### 12.3 E-33 — Read the latest location

`GET /api/quests/{id}/location` — Quest Giver or accepted Adventurer — FR-021, FR-022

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

`is_stale` is `true` when no update arrived for more than 60 seconds, so the Quest Giver's map can show "last seen" instead of a live dot — the honest representation of polling rather than streaming. `point` is `null` and `precision` is `"none"` when no update exists yet.

**Errors** — `401`, `403 LOCATION_TRACKING_INACTIVE` when the quest is not `accepted`/`in_progress`, `404 RESOURCE_NOT_FOUND` for a non-participant.

### 12.4 E-34 — Upload completion evidence

`POST /api/quests/{id}/proof` — accepted Adventurer — UC-011, FR-027, SD-011, transition **T7**

**Content type:** `multipart/form-data`

| Part | Type | Required | Rules |
|---|---|---|---|
| `file` | binary | Yes | JPEG/PNG/WebP, ≤ 5 MB, ≥ 320 × 240 |
| `note` | string | No | Up to 300 characters, stored with the evidence |

**Response `201 Created`**

```json
{
  "evidence": {
    "id": "a83c…",
    "moderation_status": "approved",
    "uploaded_at": "2026-10-19T17:02:00Z",
    "moderation_engine": "openai_moderation"
  },
  "quest": { "id": "e77a…", "status": "completed", "completed_at": "2026-10-19T17:02:00Z" },
  "confirmation_deadline": { "auto_release_enabled": false, "auto_release_at": null }
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `403` | `FORBIDDEN_RESOURCE` | Not the accepted Adventurer |
| `409` | `QUEST_NOT_IN_PROGRESS` | Quest is not `in_progress` |
| `409` | `EVIDENCE_ALREADY_SUBMITTED` | Evidence already accepted for this quest |
| `413` | `FILE_TOO_LARGE` | Above limit |
| `415` | `UNSUPPORTED_FILE_TYPE` | Type not accepted |
| `422` | `EVIDENCE_REJECTED` | Moderation rejects the photo (SD-011); nothing is stored and the Adventurer may retry |
| `503` | `DEPENDENCY_UNAVAILABLE` | Moderation and fallback both unavailable; nothing is stored |

**Side effects**

1. Image moderated **before** storage (§3.13). On rejection no object is written and no row is created, which is why the error is `422` and not a stored-but-rejected record.
2. On approval: object written to private storage, `QUEST_EVIDENCE` row with `moderation_status = approved`.
3. `QUEST.status = completed`; **no escrow movement** — completion only opens the confirmation step.
4. `confirmation_deadline.auto_release_enabled` reflects the deployment configuration. With auto-release deferred and disabled (the default, Section 21), `auto_release_at` is `null` and the field is present so that clients do not need a release to change shape later.
5. Notification `evidence_uploaded` to the Quest Giver (FR-037, user story 71).
6. Additional evidence after the first accepted upload returns `409`, matching FR-018's one-Adventurer, one-delivery logic and SD-011's single proof step.

### 12.5 E-35 — Read the evidence of a quest

`GET /api/quests/{id}/evidence` — Quest Giver or accepted Adventurer — user story 27, SD-012 step "open the completed quest and view the proof"

**Response `200 OK`**

```json
{
  "results": [
    {
      "id": "a83c…",
      "url": "https://storage.example.com/evidence/…?X-Amz-Signature=…",
      "url_expires_at": "2026-10-19T17:12:00Z",
      "moderation_status": "approved",
      "note": "Two boxes, receipt attached.",
      "uploaded_at": "2026-10-19T17:02:00Z",
      "uploaded_by": { "id": "9f2c…", "full_name": "Rani Puspita" }
    }
  ]
}
```

**Errors** — `401`, `403 FORBIDDEN_RESOURCE`, `404 RESOURCE_NOT_FOUND`.

**Retention** — evidence objects are retained while the quest is readable, because they are the record of delivered work; they are private and only ever served through this endpoint's signed URLs.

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
    "escrow_status": "released"
  },
  "gamification": { "xp_awarded": 10, "adventurer_xp": 30, "adventurer_level": 3, "level_up": false },
  "rating_window": { "opens_at": "2026-10-19T18:10:00Z", "closes_at": "2026-10-22T18:10:00Z" }
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `403` | `FORBIDDEN_RESOURCE` | Not the Quest Giver |
| `409` | `QUEST_NOT_CONFIRMABLE` | Quest is not `completed` (SD-012: "quest not yet confirmable") |
| `409` | `ESCROW_ALREADY_RELEASED` | The hold is already `released` (defensive guard for the ERD invariant "a quest cannot become Paid unless its escrow is released exactly once") |

**Side effects (one transaction, `select_for_update()` on the quest, the hold, and both wallets)**

1. `ESCROW_HOLD.status = released`; split per §9.1 rule 2: `net` credited to the Adventurer, `commission` recorded as platform revenue.
2. `QUEST.status = paid`, `paid_at = now`.
3. `XP_TRANSACTION` of `+10` for the Adventurer with `quest_id` and `reason = "quest_paid"`; `USER_GAMIFICATION.xp += 10`; level recomputed against the threshold table (FR-029, FR-030). Level never decreases.
4. Location tracking stops and all `LOCATION_UPDATE` rows and the precise point are deleted (FR-023, privacy NFR).
5. Rating window opens for 3 days (FR-034, FR-035).
6. `AUDIT_LOG` `action = "escrow_released"` with `payment_amount`, `platform_commission`, `adventurer_net` (FR-042).
7. Notification `funds_released` to the Adventurer (FR-037, user story 72).
8. The Quest Giver's `held_balance` decreases by `P`; no further debit occurs, because the money was taken at T1.

---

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

The reviewee is implied: if the caller is the Quest Giver the reviewee is the accepted Adventurer, and vice versa. The client cannot choose a reviewee, which prevents rating a third party.

**Response `201 Created`**

```json
{
  "rating": { "id": "f41a…", "score": 5, "review": "…", "created_at": "2026-10-19T19:00:00Z" },
  "reviewee": { "id": "9f2c…", "trust_score_before": 87.40, "trust_score_after": 88.10, "rating_average": 4.70 },
  "window": { "closes_at": "2026-10-22T18:10:00Z", "rating_submitted": true }
}
```

**Errors** (SD-013 order)

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | `score` out of range or not an integer; review too long |
| `403` | `FORBIDDEN_RESOURCE` | Caller is not a participant of this quest |
| `403` | `RATING_NOT_OPEN` | Quest is not `paid` (SD-013: "rating not yet opened") |
| `410` | `RATING_WINDOW_CLOSED` | More than 3 days after `paid_at` (FR-035) |
| `409` | `RATING_ALREADY_SUBMITTED` | The caller already rated this quest; ratings are immutable (user story 51) |
| `422` | `CONTENT_PROHIBITED` | Review text rejected by moderation |
| `404` | `RESOURCE_NOT_FOUND` | No such quest |

**Side effects**

1. `RATING` row with `reviewer_id` and `reviewee_id` resolved by role.
2. Trust Score recomputed for the reviewee, in the same transaction (FR-031): `trust_score = (average_score × 0.6) + (completion_rate × 0.4)`, where `completion_rate` is a percentage at two decimals. `USER_GAMIFICATION.recalculated_at = now`.
3. Notification `new_rating` to the reviewee, which is the "new rating" notification drawn in SD-013 and one of the four types added to the enumeration in §24.2.
4. `AUDIT_LOG` is not written: a rating is a user action, not a financial or moderation one.
5. No XP change; XP is granted at `paid`, not at rating.
6. A `410` is returned for a closed window rather than deleting anything, so the record of "window missed" stays observable.

### 13.3 E-38 — Read the ratings of a quest

`GET /api/quests/{id}/ratings` — participants of the quest — SD-013 display, user stories 49 and 50

**Response `200 OK`**

```json
{
  "results": [
    { "id": "f41a…", "reviewer": { "id": "3a7c…", "full_name": "Bima Saputra" }, "score": 5, "review": "…", "created_at": "2026-10-19T19:00:00Z" },
    { "id": "c02b…", "reviewer": { "id": "9f2c…", "full_name": "Rani Puspita" }, "score": 4, "review": "…", "created_at": "2026-10-19T20:15:00Z" }
  ],
  "window": { "opens_at": "2026-10-19T18:10:00Z", "closes_at": "2026-10-22T18:10:00Z", "is_open": true, "my_rating_submitted": true }
}
```

`reviewer` never includes the reviewer's `email` or phone number. A rating becomes readable to both participants as soon as it is submitted; there is no double-blind delay, because the specification does not define one.

**Errors** — `401`, `403 FORBIDDEN_RESOURCE`, `404 RESOURCE_NOT_FOUND`.

---

## 14. Chat

### 14.1 Message object

```json
{
  "id": "7d3e…",
  "conversation_id": "5c9d…",
  "sender": { "id": "9f2c…", "full_name": "Rani Puspita", "photo_url": "https://…signed…" },
  "body": "I am at the pharmacy now.",
  "attachment": null,
  "moderation_status": "approved",
  "sent_at": "2026-10-19T15:50:00Z",
  "read_at": null
}
```

`attachment` is either `null` or `{ "url": "…signed…", "expires_at": "…" }`. Image messages and text messages share one row; `body` may be empty only when `attachment` is present, and vice versa.

### 14.2 E-39 — Read the chat history

`GET /api/quests/{id}/chat` — Quest Giver or accepted Adventurer, quest `accepted`, `in_progress`, `completed`, or `paid` — UC-014, FR-024, SD-014

**Query parameters** — `cursor`, `limit` (cursor pagination, oldest first by default, newest first when `cursor` is supplied by the client from the top). Polling uses `since`:

| Parameter | Type | Rules |
|---|---|---|
| `since` | ISO 8601 date-time | Return only messages with `sent_at` strictly greater than this value; the polling mechanism of the MVP |
| `after_id` | UUID | Alternative to `since`: return messages created after that message id; preferred because it is immune to clock skew |

**Response `200 OK`**

```json
{
  "conversation": { "id": "5c9d…", "quest_id": "e77a…", "created_at": "2026-10-19T15:20:00Z", "is_read_only": false },
  "results": [ { "id": "7d3e…", "body": "I am at the pharmacy now.", "sent_at": "2026-10-19T15:50:00Z" } ],
  "next_cursor": "…",
  "has_more": false
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `403` | `CHAT_NOT_AVAILABLE` | Quest has not reached `accepted` (SD-014), or the caller is not a participant |
| `404` | `RESOURCE_NOT_FOUND` | No such quest, or no conversation exists yet |

**Side effects** — none, except that reading marks the other party's messages as `read_at` when `mark_read=true` is supplied; read state is per message, not per conversation, so a poller cannot clear unread state for a message it never rendered.

**Polling guidance** — 3 to 5 seconds while the chat screen is open (IMPL). `is_read_only` becomes `true` when the quest leaves `accepted`/`in_progress` for `completed`/`paid` only in the sense that new messages are still allowed until `paid`; after `paid` the conversation is closed for new messages but remains readable.

### 14.3 E-40 — Send a message

`POST /api/quests/{id}/chat` — Quest Giver or accepted Adventurer, quest `accepted` or `in_progress` — UC-014, FR-024, FR-025, FR-026, SD-014

**Content type:** `application/json` for text, `multipart/form-data` when an image is attached.

| Field | Type | Required | Rules |
|---|---|---|---|
| `body` | string | Conditional | 1 to 1000 characters; required unless `file` is present; moderated |
| `file` | binary | Conditional | JPEG/PNG/WebP, ≤ 5 MB; required unless `body` is present |

A request with neither field, or with both empty after trimming, returns `400 VALIDATION_ERROR`.

**Response `201 Created`** — the message object (§14.1) with `moderation_status: "approved"`.

**Errors**

| Status | Code | Condition |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Empty message, or both fields absent |
| `403` | `CHAT_NOT_AVAILABLE` | Quest not `accepted`/`in_progress`, quest is `paid`/`cancelled`/`expired`, or caller is not a participant |
| `413` | `FILE_TOO_LARGE` | Image above limit |
| `415` | `UNSUPPORTED_FILE_TYPE` | Image type not accepted |
| `422` | `CONTENT_PROHIBITED` | Moderation rejects the text or image (SD-014); nothing is stored |
| `429` | `RATE_LIMITED` | 30 per minute |

**Side effects**

1. Text or image moderated **before** persistence (§3.13); on rejection no `MESSAGE` row exists, so a rejected message can never be replayed from history.
2. `MESSAGE` row with `moderation_status = approved`.
3. Notification `new_message` to the other participant (FR-038, user story 73), suppressed if the recipient's client reported the conversation as currently open.
4. `read_at` starts `null`.
5. No audit entry; chat is not an Admin or financial action, and Admin deletion is audited separately (E-46).

---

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
  "created_at": "2026-10-19T20:30:00Z",
  "resolved_at": null,
  "resolution": null
}
```

`target_summary` is a read-time projection so that an Admin does not have to open three resources to judge a report. It is populated differently per `target_type` and is present on Admin reads only.

### 15.2 E-41 — Create a report

`POST /api/reports` — authenticated (any status, not verified-only) — FR-028, SD-020

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `target_type` | enum | Yes | `quest`, `user`, `message` |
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
  "reporter": { "id": "9f2c…", "full_name": "Rani Puspita", "account_status": "verified", "reports_submitted": 2, "reports_upheld": 1 },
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
  "next_action": { "flow": "quest_moderation", "resource": "/api/admin/quests/e77a…" }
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

1. `REPORT.status = forwarded`.
2. `MODERATION_ACTION` row with `action = "report_forwarded"`, the destination in `reason`/`metadata`, and the Admin id.
3. `AUDIT_LOG` `action = "report_forwarded"`.
4. The report stays in the queue with status `forwarded` until the destination flow produces a decision; the decision writes its own action row and sets the report to `resolved`.

### 15.6 E-45 — Admin: reject a report

`POST /api/admin/reports/{id}/reject` — Admin only — UC-018, SD-015, SD-016, user story 64

Used both for an unfounded report and as the "no violation" verdict after reviewing a quest or a user.

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `reason` | string | Yes | 10 to 500 characters |

**Response `200 OK`**

```json
{ "report": { "id": "2f9a…", "status": "rejected", "resolved_at": "2026-10-19T21:10:00Z" } }
```

**Errors** — `400 VALIDATION_ERROR`, `403 FORBIDDEN_ROLE`, `404 RESOURCE_NOT_FOUND`, `409 REPORT_ALREADY_HANDLED`.

**Side effects** — report → `rejected`; `MODERATION_ACTION` `action = "report_rejected"`; `AUDIT_LOG` entry. The reporter is **not** notified, because telling a reporter that a report was rejected invites retaliation or repeated filing; the report remains visible in the reporter's own history if such a screen is added later.

### 15.7 E-46 — Admin: delete a violating chat message

`DELETE /api/admin/chat/{messageId}` — Admin only — UC-018, SD-018 message branch

The path uses `chat` rather than `messages` because SD-018 already writes `DELETE /api/admin/chat/{pesanId}`; the identifier is the `MESSAGE.id`.

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `report_id` | UUID | Yes | The report that triggered the deletion; the action is recorded against it |
| `reason` | string | Yes | 10 to 500 characters |

**Response `200 OK`**

```json
{
  "message": { "id": "7d3e…", "deleted": true, "deleted_at": "2026-10-19T21:15:00Z" },
  "report": { "id": "2f9a…", "status": "resolved" }
}
```

**Errors** — `400 VALIDATION_ERROR`, `403 FORBIDDEN_ROLE`, `404 RESOURCE_NOT_FOUND`, `409 MESSAGE_ALREADY_DELETED`, `409 REPORT_TARGET_MISMATCH`.

**Side effects**

1. `MESSAGE` soft-deleted: `body` and attachment are erased, a tombstone row remains so that ordering and `after_id` polling do not break and so the audit trail keeps a reference. The client renders a placeholder ("message removed by moderation").
2. `REPORT.status = resolved`, `resolved_at`, `resolution = "message_deleted"`.
3. `MODERATION_ACTION` `action = "message_deleted"`; `AUDIT_LOG` entry.
4. Both conversation participants are notified with type `message_removed` — see Section 24, extension required by SD-018.

---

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

| Type | Emitted by | Recipient | FR / user story |
|---|---|---|---|
| `new_application` | E-26 apply | Quest Giver | FR-036, story 69 |
| `application_approved` | E-28 approve | Adventurer | FR-037, story 70 |
| `application_rejected` | E-28 (auto-reject others), E-29 | Adventurer | FR-037, story 70 |
| `quest_reopened` | E-30 Adventurer cancels | Quest Giver | story 31 |
| `evidence_uploaded` | E-34 proof accepted | Quest Giver | FR-037, story 71 |
| `funds_released` | E-36 confirm, T9 auto-release | Adventurer | FR-037, story 72 |
| `new_message` | E-40 send | Other participant | FR-038, story 73 |
| `verification_approved` | E-09 | The user | story 74 |
| `verification_rejected` | E-10 | The user | story 74 |
| `new_rating` | E-37 | Reviewee | SD-013 |
| `quest_expired` | T10 worker | Quest Giver | story 30 |
| `message_removed` | E-46 | Both participants | SD-018 |

Delivery is a `NOTIFICATION` row plus a best-effort push through Expo Push to every `PUSH_DEVICE` of the recipient. A push failure never fails the originating request: the row is the durable record, the push is an optimisation (user stories 69 to 74 all survive one missed push because the in-app list is authoritative).

### 16.3 E-47 — List my notifications

`GET /api/notifications` — authenticated — FR-036 to FR-038

**Query parameters** — `unread_only` (boolean, default `false`), `type` (enum list), `cursor`, `limit` (cursor pagination, newest first).

**Response `200 OK`**

```json
{
  "results": [ { "id": "6e0b…", "type": "application_approved", "payload": { "quest_id": "e77a…" }, "read_at": null, "created_at": "2026-10-19T15:20:00Z" } ],
  "next_cursor": null,
  "has_more": false,
  "unread_count": 3
}
```

**Errors** — `400 VALIDATION_ERROR`, `401`.

### 16.4 E-48 — Mark one notification as read

`POST /api/notifications/{id}/read` — authenticated owner — notification badge behaviour

**Response `200 OK`** — `{ "id": "6e0b…", "read_at": "2026-10-20T08:00:00Z", "unread_count": 2 }`.

**Errors** — `401`, `404 RESOURCE_NOT_FOUND` (another user's notification is indistinguishable from a missing one).

**Side effects** — `NOTIFICATION.read_at` set once; a second call returns `200` with the original timestamp rather than an error, because marking read is naturally idempotent.

### 16.5 E-49 — Mark all notifications as read

`POST /api/notifications/read-all` — authenticated owner — bulk badge clear

**Response `200 OK`** — `{ "marked_read": 3, "unread_count": 0 }`.

**Errors** — `401`.

### 16.6 E-50 — Register a push device

`POST /api/devices` — authenticated — ERD `PUSH_DEVICE`, FR-036 to FR-038

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `expo_push_token` | string | Yes | Must match Expo's token format; unique across the platform |
| `platform` | enum | Yes | `android`, `ios` |

**Response `201 Created`** — `{ "id": "…", "platform": "android", "last_seen_at": "2026-10-20T08:00:00Z" }`.

**Errors** — `400 VALIDATION_ERROR`, `401`.

**Side effects** — a new `PUSH_DEVICE` row, or, when the token already exists for another account, the row is **reassigned** to the caller (the device changed hands) and `last_seen_at` is refreshed. This is the only correct behaviour for a shared or second-hand phone and it prevents one user's notifications reaching another.

### 16.7 E-51 — Remove a push device

`DELETE /api/devices/{expo_push_token}` — authenticated owner — logout cleanup

**Response `204 No Content`**. **Errors** — `401`, `404 RESOURCE_NOT_FOUND`.

**Side effects** — the row is deleted. The client calls this on logout-with-device-forget; a plain logout keeps the device registered so the user still receives notifications on their own phone.

---

## 17. Gamification

### 17.1 E-52 — Read my gamification profile

`GET /api/gamification/me` — authenticated — FR-029 to FR-033

**Response `200 OK`**

```json
{
  "xp": 30,
  "level": 3,
  "level_thresholds": { "current_level_min_xp": 30, "next_level_min_xp": 60 },
  "trust_score": 87.40,
  "trust_score_components": { "rating_average": 4.70, "rating_weight": 0.6, "completion_rate": 94.00, "completion_weight": 0.4 },
  "completion_rate": 94.00,
  "completed_quests": 17,
  "cancelled_after_approval": 1,
  "badges": [ { "code": "first_quest", "name": "First Quest", "criteria": "Complete your first quest", "awarded_at": "2026-10-01T10:00:00Z" } ],
  "xp_history": { "results": [ { "quest_id": "e77a…", "amount": 10, "reason": "quest_paid", "created_at": "2026-10-19T18:10:00Z" } ], "next_cursor": null, "has_more": false },
  "recalculated_at": "2026-10-19T19:00:00Z"
}
```

`trust_score_components` exposes the two factors and their weights, which is what makes Spec §10.3 auditable by the user rather than a number that appears from nowhere. The formula is `trust_score = (rating_average × 0.6) + (completion_rate × 0.4)`; `rating_average` is 0 and the score is therefore driven only by completion rate until the first rating arrives.

**Errors** — `401`.

### 17.2 E-53 — Read the leaderboard

`GET /api/gamification/leaderboard` — authenticated — FR-032

**Query parameters**

| Parameter | Type | Default | Rules |
|---|---|---|---|
| `period` | enum | `weekly` | `weekly` or `monthly`. Weekly = the last ISO week (Monday 00:00 to Sunday 23:59, Asia/Jakarta); monthly = the current calendar month. Both windows are configurable as `LEADERBOARD_TIMEZONE` |
| `metric` | enum | `xp` | `xp` only in the MVP. The field exists so that a future metric does not break the shape |
| `limit` | integer | 20 | 1 to 100 |

**Response `200 OK`**

```json
{
  "period": "weekly",
  "window": { "from": "2026-10-19T00:00:00+07:00", "to": "2026-10-25T23:59:59+07:00" },
  "results": [
    { "rank": 1, "user": { "id": "9f2c…", "full_name": "Rani Puspita", "photo_url": "https://…signed…", "level": 3, "trust_score": 87.40 }, "xp_earned": 40, "quests_completed": 4 }
  ],
  "me": { "rank": 12, "xp_earned": 10, "quests_completed": 1 }
}
```

`me` is present even when the caller is outside the top `limit`, which is what user story 58 asks for ("see my position"). It is `null` for a caller with no paid quests in the window.

The leaderboard is computed from `XP_TRANSACTION` rows within the window; no denormalised leaderboard table is required (IMPL: "Leaderboard and badge are only aggregate queries plus a periodic cron job"). It is explicitly decorative (Spec §10.4): nothing in the API gates access on leaderboard position.

**Errors** — `400 VALIDATION_ERROR` (bad `period` or `limit`), `401`.

### 17.3 Badges

Badges are awarded automatically by the `BADGE.criteria` evaluation run after each `paid` transition (FR-033). There is no award endpoint and no manual grant; a badge that does not exist in the `BADGE` table cannot be produced by the API. `GET /api/gamification/me` (E-52) returns the caller's badges and `GET /api/users/{id}` (E-13) returns another user's, which is the whole badge API surface.

---

## 18. Admin Moderation

Every endpoint in this section requires an Admin token, writes a `MODERATION_ACTION` row where a decision is made, and writes an `AUDIT_LOG` row for every state change, satisfying FR-042. Admin endpoints never expose a wallet balance of a third party beyond what moderation requires, and never expose a KTP image except through E-08.

### 18.1 E-54 — Admin: list reported quests

`GET /api/admin/quests/reported` — Admin only — UC-015, SD-015

**Query parameters** — `status` (report status list, default `open` and `forwarded`), `category`, `page`, `page_size` (default 20), `sort` (`created_at`, `-created_at`, `-report_count`).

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
      "quest_giver": { "id": "3a7c…", "full_name": "Bima Saputra", "account_status": "verified" }
    }
  ]
}
```

**Errors** — `401`, `403 FORBIDDEN_ROLE`.

### 18.2 E-55 — Admin: read one quest for moderation

`GET /api/admin/quests/{id}` — Admin only — UC-015, SD-015 detail

**Response `200 OK`** — the quest object with moderation-relevant additions:

```json
{
  "quest": { "id": "e77a…", "title": "…", "description": "…", "status": "open", "payment_amount": 50000, "expires_at": "2026-10-21T14:00:00Z" },
  "quest_giver": { "id": "3a7c…", "full_name": "…", "account_status": "verified", "trust_score": 92.10 },
  "adventurer": null,
  "precise_location": { "latitude": -7.770981, "longitude": 110.378112 },
  "location_precision_note": "Removed automatically once the quest reaches paid, cancelled, or expired.",
  "escrow": { "status": "held", "amount": 50000, "released_at": null },
  "reports": [ { "id": "2f9a…", "category": "prohibited_content", "status": "open", "created_at": "…" } ],
  "deletable": true,
  "deletion_effect": "full_refund"
}
```

`deletable` and `deletion_effect` exist so that the interface can tell the Admin, before they click, whether the deletion will refund escrow or be refused (SD-015's two outcomes). `precise_location` is visible to an Admin only here and only for moderation, and it follows the same deletion rule as every other read.

**Errors** — `401`, `403 FORBIDDEN_ROLE`, `404 RESOURCE_NOT_FOUND`.

### 18.3 E-56 — Admin: delete a violating quest

`DELETE /api/admin/quests/{id}` — Admin only — UC-015, FR-041, SD-015, transition **T12**

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `reason` | string | Yes | 10 to 500 characters |
| `report_id` | UUID | No | The report being resolved; when present the report becomes `resolved` |

**Response `200 OK`**

```json
{
  "quest": { "id": "e77a…", "deleted": true, "deleted_at": "2026-10-19T21:30:00Z" },
  "escrow": { "status": "refunded", "amount": 50000 },
  "refunded_to": { "user_id": "3a7c…", "amount": 50000 },
  "report": { "id": "2f9a…", "status": "resolved" }
}
```

**Errors**

| Status | Code | Condition |
|---|---|---|
| `403` | `FORBIDDEN_ROLE` | Not an Admin |
| `404` | `RESOURCE_NOT_FOUND` | No such quest |
| `409` | `QUEST_NOT_DELETABLE` | Quest status is `accepted`, `in_progress`, `completed`, or `paid` (SD-015: "needs separate escrow handling (pending lecturer decision)") |
| `409` | `QUEST_ALREADY_DELETED` | Already soft-deleted |

**Side effects**

1. Soft delete: `QUEST.deleted_at`, `deleted_by`, `deletion_reason` set; the row is retained so that financial and audit history stays intact and `WALLET_TRANSACTION.quest_id` references do not dangle.
2. `ESCROW_HOLD.status = refunded`, full refund to the Quest Giver per §9.1 rule 3 — a violation that was not the Quest Giver's fault must not cost them money (user story 63).
3. Open applications → `rejected`; the affected Adventurers are not compensated, because nothing was performed.
4. `MODERATION_ACTION` `action = "quest_deleted"` with the reason.
5. `AUDIT_LOG` `action = "quest_deleted"` plus `escrow_refunded`.
6. The quest disappears from the Guild and from non-participant reads (`404`).

**Why `accepted` and above is refused** — deleting a quest in progress would either destroy money owed for work performed or hand the Adventurer a loss with no adjudication path. Both outcomes belong to the excluded dispute flow, so the API refuses rather than improvising a policy. The refusal itself is audited (`quest_delete_refused`), which is what SD-015 shows.

### 18.4 E-57 — Admin: list reported users

`GET /api/admin/users/reported` — Admin only — UC-016, SD-016

**Query parameters** — `status`, `category`, `page`, `page_size`, `sort` (`-report_count`, `-created_at`).

**Response `200 OK`** — page-number envelope of `{ user, report_count, latest_report, account_status }` items.

**Errors** — `401`, `403 FORBIDDEN_ROLE`.

### 18.5 E-58 — Admin: read one user for moderation

`GET /api/admin/users/{id}` — Admin only — UC-016, SD-016 detail

**Response `200 OK`**

```json
{
  "user": { "id": "3a7c…", "full_name": "Bima Saputra", "email": "bima@example.com", "phone_number": "+628…", "account_status": "verified", "verification_status": "approved", "created_at": "2026-10-01T09:00:00Z" },
  "gamification": { "level": 4, "xp": 80, "trust_score": 92.10, "completion_rate": 100.00, "completed_quests": 31, "cancelled_after_approval": 0 },
  "activity": { "quests_created": 4, "quests_completed_as_adventurer": 31, "reports_received": 3, "reports_submitted": 0, "moderation_actions": [ { "action": "user_suspended", "reason": "…", "created_at": "…" } ] },
  "reports": [ { "id": "2f9a…", "category": "fraud", "status": "open", "created_at": "…" } ],
  "wallet": { "available_balance": 120000, "held_balance": 0 },
  "recent_quests": [ { "id": "e77a…", "title": "…", "status": "paid", "created_at": "…" } ]
}
```

**Errors** — `401`, `403 FORBIDDEN_ROLE`, `404 RESOURCE_NOT_FOUND`.

**Note** — `email` and `phone_number` are visible to an Admin because moderation requires identifying a person, but neither is ever returned to another user (E-13), and the Admin interface must not make them searchable by value.

### 18.6 E-59 — Admin: suspend a user

`POST /api/admin/users/{id}/suspend` — Admin only — UC-016, FR-040, SD-016

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `reason` | string | Yes | 10 to 500 characters, shown to the user on their next request |

**Response `200 OK`**

```json
{ "user": { "id": "3a7c…", "account_status": "suspended", "suspended_at": "2026-10-19T21:40:00Z" } }
```

**Errors** — `400 VALIDATION_ERROR`, `403 FORBIDDEN_ROLE`, `404 RESOURCE_NOT_FOUND`, `409 INVALID_STATE` (`banned` accounts cannot be suspended).

**Side effects**

1. `USER.account_status = suspended`.
2. Existing sessions are **not** revoked: a suspended account may still read its wallet and history (Spec §4.5 says "cannot transact", not "cannot log in"), and the transaction gate in §3.5 enforces the restriction on every write.
3. `MODERATION_ACTION` `action = "user_suspended"`; `AUDIT_LOG` entry.
4. Quests the user currently has in `open` or `applied` are **not** cancelled: a suspension is reversible and cancelling would refund escrow and erase the user's standing for a decision that may be reversed. The quests simply stop moving until the account is restored.
5. Escrow held on their behalf is untouched.

### 18.7 E-60 — Admin: ban a user

`POST /api/admin/users/{id}/ban` — Admin only — UC-016, FR-040, SD-016

**Request body**

| Field | Type | Required | Rules |
|---|---|---|---|
| `reason` | string | Yes | 10 to 500 characters |
| `session_policy` | enum | No, default `revoke_all` | `revoke_all` or `keep_current`. See the note below |

**Response `200 OK`**

```json
{ "user": { "id": "3a7c…", "account_status": "banned", "banned_at": "2026-10-19T21:45:00Z" }, "sessions_revoked": 3 }
```

**Errors** — `400 VALIDATION_ERROR`, `403 FORBIDDEN_ROLE`, `404 RESOURCE_NOT_FOUND`, `409 INVALID_STATE` (only a `verified`, `unverified`, or `suspended` account can be banned; banning a banned account is refused).

**Side effects**

1. `USER.account_status = banned`.
2. All sessions revoked by default (SD-016: "change status to banned and cancel the login session"), which makes every refresh fail with `401 TOKEN_REVOKED` and every access token fail with `401 SESSION_TERMINATED`.
3. `MODERATION_ACTION` `action = "user_banned"`; `AUDIT_LOG` entry.
4. **Funds are not confiscated.** Any available balance remains on the wallet and any escrow held on their quests remains held. Confiscation or forced settlement is a policy decision the specification does not make, so the API leaves the money where the ledger put it and this open question is recorded in Section 24.
5. Quests in `open` or `applied` are left as they are for the same reason as suspension: a refund decision on a banned user's quest has no specified owner.

### 18.8 E-61 — Admin: read the audit log

`GET /api/admin/audit-logs` — Admin only — FR-042

**Query parameters**

| Parameter | Type | Rules |
|---|---|---|
| `actor_id` | UUID | Filter by the Admin or system account that acted |
| `action` | enum list | Any `moderation_action`, plus `escrow_held`, `escrow_released`, `escrow_refunded`, `payment_top_up_applied`, `withdrawal_succeeded`, `withdrawal_failed`, `assignment_cancelled`, `ktp_document_viewed` |
| `object_type` | enum list | `quest`, `user`, `user_verification`, `report`, `payment_transaction`, `wallet_transaction`, `message` |
| `object_id` | UUID | One object's full history |
| `created_from`, `created_to` | ISO 8601 | Inclusive bounds |
| `page`, `page_size` | integer | Default 1, 50 |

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
      "metadata": { "payment_amount": 50000, "platform_commission": 5000, "adventurer_net": 45000 },
      "created_at": "2026-10-19T18:10:00Z"
    }
  ]
}
```

`AUDIT_LOG` is append-only: no endpoint can update or delete an entry, including Admin endpoints. This is the property that makes FR-042 meaningful.

**Errors** — `400 VALIDATION_ERROR` (unknown `action` or `object_type`), `401`, `403 FORBIDDEN_ROLE`.

---

## 19. State Transition Matrix

Every endpoint below is a trigger for exactly one transition, or for no transition at all. This table is the authoritative cross-check between Section 3.14 and the endpoint catalogue.

| Endpoint | Actor | Transition | Escrow | Notifications |
|---|---|---|---|---|
| E-01 register | Guest | — | none | — |
| E-02 login | Guest | — | none | — |
| E-05 submit verification | User | account → `pending_review` | none | — |
| E-09 approve verification | Admin | account → `verified` | none | `verification_approved` |
| E-10 reject verification | Admin | account → `unverified` | none | `verification_rejected` |
| E-16 top-up request | User | payment → `pending` | none | — |
| E-20 webhook success | Gateway | payment → `paid`, wallet credit | none | — |
| E-18 withdrawal | User | withdrawal → `processing` | none | — |
| E-22 create quest | Quest Giver | **T1** draft → `open` | hold | — |
| E-25 cancel quest | Quest Giver | **T11** `open` → `cancelled` | refund | — |
| E-26 apply | Adventurer | **T2** `open` → `applied` | none | `new_application` |
| E-28 approve | Quest Giver | **T3** `applied` → `accepted` | none | `application_approved`, `application_rejected` (others) |
| E-29 reject | Quest Giver | **T4** `applied` → `open` | none | `application_rejected` |
| E-30 adventurer cancels | Adventurer | **T6** `accepted` → `open` | held | `quest_reopened` |
| E-31 start work | Adventurer | **T5** `accepted` → `in_progress` | none | — |
| E-32 location update | Adventurer | — | none | — |
| E-34 upload proof | Adventurer | **T7** `in_progress` → `completed` | none | `evidence_uploaded` |
| E-36 confirm | Quest Giver | **T8** `completed` → `paid` | release | `funds_released` |
| E-37 rating | Participant | — (opens on `paid`) | none | `new_rating` |
| E-40 send message | Participant | — | none | `new_message` |
| E-56 admin delete quest | Admin | **T12** `open`/`applied` → deleted | refund | — |
| E-59 suspend | Admin | account → `suspended` | none | — |
| E-60 ban | Admin | account → `banned` | none | — |
| T9 worker (deferred) | System | `completed` → `paid` | release | `funds_released` |
| T10 worker | System | **T10** `open` → `expired` | refund | `quest_expired` |

---

## 20. Error Code Catalogue

Codes are stable. A code is never reused for a different meaning, and a client may branch on any code below. `status` is the HTTP status that accompanies the code.

### 20.1 Authentication and authorization

| Code | Status | Meaning |
|---|---|---|
| `AUTHENTICATION_REQUIRED` | 401 | No `Authorization` header, or a malformed one |
| `TOKEN_EXPIRED` | 401 | Access or refresh token past `exp` |
| `TOKEN_REVOKED` | 401 | Token's `sid` no longer exists (logout, ban, rotation) |
| `REFRESH_REPLAY_DETECTED` | 401 | An already-rotated refresh token was presented; the session is revoked |
| `SESSION_TERMINATED` | 401 | Account is banned, so the session was force-closed |
| `INVALID_CREDENTIALS` | 401 | Unknown email or wrong password, deliberately indistinguishable |
| `FORBIDDEN_ROLE` | 403 | Authenticated but not an Admin on an Admin endpoint, or an Admin token on a user endpoint |
| `FORBIDDEN_RESOURCE` | 403 | Authenticated but not the owner or counterparty of this resource |
| `ACCOUNT_BANNED` | 403 | `account_status = banned`; login and writes are refused |
| `ACCOUNT_SUSPENDED` | 403 | `account_status = suspended`; writes are refused |
| `ACCOUNT_NOT_VERIFIED` | 403 | `account_status` is `unverified` or `pending_review` and the action involves money |

### 20.2 Validation and uniqueness

| Code | Status | Meaning |
|---|---|---|
| `VALIDATION_ERROR` | 400 | One or more fields fail; `details` enumerates every failure |
| `EMAIL_ALREADY_REGISTERED` | 409 | Email already in use |
| `PHONE_ALREADY_REGISTERED` | 409 | Phone number already in use |
| `UNSUPPORTED_DOCUMENT_TYPE` | 400 | Verification document is not `ktp` |
| `ALREADY_VERIFIED` | 409 | Account is already verified; no new submission is accepted |
| `VERIFICATION_ALREADY_PENDING` | 409 | A submission is already awaiting review |
| `INVALID_STATE` | 409 | The target resource is in a state that forbids this operation |
| `FILE_TOO_LARGE` | 413 | Upload above the size ceiling |
| `UNSUPPORTED_FILE_TYPE` | 415 | Upload is not JPEG, PNG, or WebP |
| `IDEMPOTENCY_KEY_REUSED` | 409 | `Idempotency-Key` repeated with a different body |
| `RATE_LIMITED` | 429 | Throttle exceeded; `Retry-After` is set |

### 20.3 Wallet, payment, and escrow

| Code | Status | Meaning |
|---|---|---|
| `INSUFFICIENT_BALANCE` | `402` (quest publish) / `400` (withdrawal) | Available balance cannot cover the amount. SD-007 documents `402 Payment Required` for quest publication; SD-006 documents `400 Bad Request` for withdrawal. Both are preserved exactly as the diagrams show them, so clients must branch on the code rather than on the status |
| `WITHDRAWAL_IN_PROGRESS` | 409 | Another withdrawal is `pending` or `processing` |
| `INVALID_SIGNATURE` | 400 | Webhook signature or timestamp invalid |
| `AMOUNT_MISMATCH` | 400 | Webhook amount differs from the stored payment |
| `DEPENDENCY_UNAVAILABLE` | 503 | Gateway or moderation service unreachable with no fallback |
| `ESCROW_ALREADY_RELEASED` | 409 | Escrow was already released for this quest |

### 20.4 Quests, applications, and work

| Code | Status | Meaning |
|---|---|---|
| `QUEST_NOT_AVAILABLE` | 409 | Quest is not `open` for applying, or no longer `applied` for approval |
| `SELF_APPLICATION_FORBIDDEN` | 403 | Caller is the Quest Giver |
| `LEVEL_REQUIREMENT_NOT_MET` | 403 | Adventurer level below `minimum_level` |
| `APPLICATION_ALREADY_EXISTS` | 409 | Caller already applied and the application is `applied` or `accepted` |
| `APPLICATION_NOT_DECIDABLE` | 409 | Application is not in `applied` |
| `QUEST_NOT_CANCELLABLE` | 409 | Quest Giver cannot cancel in this status (only `open` is cancellable) |
| `QUEST_NOT_CANCELLABLE_BY_ADVENTURER` | 409 | Adventurer can cancel only while `accepted`, not once `in_progress` |
| `QUEST_NOT_STARTABLE` | 409 | Quest is not `accepted` |
| `QUEST_NOT_IN_PROGRESS` | 409 | Evidence upload requires `in_progress` |
| `LOCATION_TRACKING_INACTIVE` | 409 or 403 | Location updates are not open for this quest and caller. `409` for the Adventurer writing, `403` for a participant reading outside the window |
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
| `CHAT_NOT_AVAILABLE` | 403 | Quest has not reached `accepted`, has closed, or the caller is not a participant |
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
| `QUEST_ALREADY_DELETED` | 409 | Quest already soft-deleted |
| `RESOURCE_NOT_FOUND` | 404 | No such resource, or its existence must not be disclosed |
| `INTERNAL_ERROR` | 500 | Unhandled server fault; retryable with backoff |
| `DEPENDENCY_UNAVAILABLE` | 503 | See 20.3 |

### 20.7 Codes appearing more than once

`INSUFFICIENT_BALANCE` (402/400) and `LOCATION_TRACKING_INACTIVE` (409/403) are the only two codes mapped to more than one status. Both cases exist because the same business rule is reached from a write path and a read path with different HTTP semantics. Every other code has exactly one status, which is what makes `code` a safe primary branch key.

---

## 21. Deferred, Configurable, and Out-of-Scope Register

This section is the single place where the API acknowledges what it deliberately does **not** decide. It exists so that no reader can mistake an unconfigured behaviour for a committed product rule.

### 21.1 Auto-release: Deferred

| Item | Value |
|---|---|
| Decision status | **Deferred** (Spec §5.1, §5.6, §13; IMPL "Out of Scope") |
| Configuration keys | `AUTO_RELEASE_ENABLED` (boolean, default `false`), `AUTO_RELEASE_HOURS` (integer, default `48`, described in the specification only as an initial proposal of 2×24 hours) |
| HTTP trigger | **None.** No endpoint may release escrow automatically on behalf of the Quest Giver |
| Behaviour when `false` | The scheduled worker skips T9 entirely. `confirmation_deadline.auto_release_enabled` is `false` and `auto_release_at` is `null` (E-34) |
| Behaviour when `true` | The worker applies T9 to quests in `completed` whose `completed_at + AUTO_RELEASE_HOURS` has passed, using exactly the same release path as E-36 so that the ledger split is identical |
| Contract obligation | The API never states auto-release as an applicable provision, never defaults it on, and never lets a client request it. The only trace of the feature in the contract is the read-only `confirmation_deadline` block, which is present in both configurations so that no client needs a code change if the decision is reversed |
| What would change if approved | One configuration flip and one scheduled job already written; no endpoint, DTO, or migration changes |

**Prohibition restated.** Spec §14 item 6 forbids stating auto-release as an applicable provision while it is Deferred. This contract therefore documents it as inactive, and the only imperative language about it is "must remain disabled by default".

### 21.2 Values that are configuration, not constants

| Key | Default | Status | Affects |
|---|---|---|---|
| `COMMISSION_RATE` | `0.10` | **Locked** at 10 percent (Spec §14 item 3) | E-36, E-20 release path, §9.1 |
| `SEARCH_RADIUS_KM` | `2` | **Locked** (Spec §14 item 1) | E-23 |
| `XP_PER_QUEST` | `10` | **Locked** (Spec §13.1) | E-36 |
| `RATING_WINDOW_DAYS` | `3` | **Locked** (Spec §13.1) | E-37, E-38 |
| `TRUST_RATING_WEIGHT` / `TRUST_COMPLETION_WEIGHT` | `0.6` / `0.4` | **Locked** (Spec §13.1) | E-30, E-37 |
| `LEVEL_XP_THRESHOLDS` | not specified | **Open** (Spec §10.5 gap 1) | E-36, E-52 |
| `AUTO_RELEASE_ENABLED`, `AUTO_RELEASE_HOURS` | `false`, `48` | **Deferred** | T9 |
| `JWT_ACCESS_TTL_MINUTES`, `JWT_REFRESH_TTL_DAYS` | `60`, `30` | Proposed | Section 4 |
| `EXPIRY_SWEEP_INTERVAL_MINUTES` | `5` | Proposed | T10 |
| `ACCEPTED_START_TIMEOUT_HOURS` | `24` | Proposed, monitoring only | E-31 |
| `MAX_QUEST_TITLE_LENGTH` | `100` | **Locked** (Spec §13.1) | E-22 |
| `RATE_LIMIT_*` | see §3.15 | Proposed | §3.15 |

The two "open" and "proposed" rows are the only places where the API depends on a value the project has not fixed. Both are isolated behind configuration so that fixing them later is a data change, not a contract change.

### 21.3 Out-of-scope capabilities and the absence of endpoints

For each excluded feature, this contract states the absence explicitly, because "no endpoint" is a weaker signal than "forbidden endpoint".

| Excluded feature | Status in the API |
|---|---|
| Dispute opening, dispute evidence, arbitration | No resource, no endpoint, no status value. The word `dispute` appears in no path |
| Force-release by an Admin | Absent. `DELETE /api/admin/quests/{id}` refuses `accepted` and beyond; there is no Admin endpoint that moves escrow |
| Bidding or price offers | Absent. An application carries no price field |
| Multiple Adventurers per quest | Structurally impossible: one `accepted` application per quest, enforced by a partial unique index and by E-28's locking |
| Voice or video calls | Absent. Chat accepts text and images only |
| Subscription | Absent. Top-up is per-transaction |
| WebSocket, SSE, long polling | Absent. All real-time behaviour is short-interval polling on E-17, E-33, E-39 |
| e-KYC or OCR for KTP | Absent. Only E-09 and E-10 move a submission to a decision |
| KTM verification | Absent. `document_type` accepts `ktp` only |
| Quest editing after publication | Absent. There is no `PUT /api/quests/{id}`; changing terms after escrow is locked would let a Quest Giver alter the deal unilaterally |
| Deleting an account | Absent. There is no `DELETE /api/users/me`; account deletion interacts with escrow, ratings, and the audit trail and has no specified policy |

### 21.4 Deferred read of the specification

Where the specification itself defers a decision, the API keeps the relevant field shape stable and returns the neutral value rather than guessing:

| Field | Neutral value while undecided | Would become |
|---|---|---|
| `confirmation_deadline.auto_release_at` | `null` | A timestamp `completed_at + AUTO_RELEASE_HOURS` |
| `level_thresholds.next_level_min_xp` | the configured threshold, or `null` if `LEVEL_XP_THRESHOLDS` is unset | A concrete integer |
| `withdrawal.status` on gateway failure | `failed`, with a compensating credit | unchanged |

---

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
| FR-007 | Receive gateway webhooks | E-20 |
| FR-008 | Lock escrow when a quest is published | E-22, E-25 |
| FR-009 | 10 percent commission and release on confirmation | E-36, §9.1 |
| FR-010 | Auto-release (**Deferred**) | §21.1 only; no endpoint |
| FR-011 | Balance withdrawal through gateway | E-18, E-19 |
| FR-012 | Create quest with all fields | E-22 |
| FR-013 | Validate sufficient balance before publishing | E-22 |
| FR-014 | Display quests within 2 km | E-23 |
| FR-015 | Filter by distance, category, payment | E-23 |
| FR-016 | Validate Adventurer level before applying | E-26 |
| FR-017 | Quest Giver approves or rejects | E-28, E-29 |
| FR-018 | One quest, one Adventurer | E-26, E-28, §11.4 concurrency |
| FR-019 | Auto-expire and return escrow | T10 in §10.6 |
| FR-020 | Fuzzy location before acceptance | E-23, E-24 |
| FR-021 | Precise location after acceptance | E-24, E-33 |
| FR-022 | Periodic location updates while in progress | E-31, E-32 |
| FR-023 | Stop location updates on paid or cancelled | E-36, E-25, E-32 errors |
| FR-024 | Chat only after accepted | E-39, E-40 |
| FR-025 | Chat supports text and images | E-40 |
| FR-026 | AI moderation for chat text and quest description | E-22, E-40, §3.13 |
| FR-027 | AI moderation for evidence photos | E-34 |
| FR-028 | Report messages, quests, users | E-41 |
| FR-029 | +10 XP per paid quest | E-36 |
| FR-030 | Automatic level increase at threshold | E-36, E-52 |
| FR-031 | Trust Score formula | E-30, E-37, E-52 |
| FR-032 | Weekly and monthly leaderboard | E-53 |
| FR-033 | Automatic badges by milestone | §17.3, E-52 |
| FR-034 | 1–5 rating with text review, two-way | E-37, E-38 |
| FR-035 | Rating closes after 3 days | E-37 |
| FR-036 | Push on new application | E-26, E-47 |
| FR-037 | Push on approval, evidence, release | E-09, E-10, E-28, E-29, E-34, E-36 |
| FR-038 | Push on new message | E-40 |
| FR-039 | Admin report dashboard | E-42, E-43 |
| FR-040 | Admin suspend and ban | E-59, E-60 |
| FR-041 | Admin delete violating quest | E-56 |
| FR-042 | Audit log for Admin actions and transactions | E-08, E-20, E-22, E-25, E-30, E-36, E-44, E-45, E-46, E-56, E-59, E-60, E-61 |

Unnumbered requirements from Spec §4.2 and §8.10 (identity verification) are covered by E-05 to E-10 and traced in §22.3.

### 22.2 Use cases

| UC | Use case | Endpoints |
|---|---|---|
| UC-001 | Register | E-01 |
| UC-002 | Log in | E-02 |
| UC-003 | Log out | E-04 |
| UC-004 | Edit profile | E-11, E-12 |
| UC-005 | Top up | E-14, E-16, E-17 |
| UC-006 | Withdraw | E-14, E-18, E-19 |
| UC-007 | Create quest | E-22, E-25 |
| UC-008 | Search quests and filter | E-23, E-24 |
| UC-009 | Apply for quest | E-26 |
| UC-010 | Approve or reject applicant | E-27, E-28, E-29 |
| UC-011 | Upload evidence | E-31, E-34 |
| UC-012 | Confirm completion | E-35, E-36 |
| UC-013 | Rating and review | E-37, E-38 |
| UC-014 | In-app messages | E-39, E-40 |
| UC-015 | Moderate quests | E-54, E-55, E-56 |
| UC-016 | Moderate users | E-57, E-58, E-59, E-60 |
| UC-017 | View reports | E-42, E-43 |
| UC-018 | Handle reports | E-44, E-45, E-46 |
| (unnumbered) | Verify user identity | E-05, E-06, E-07, E-08, E-09, E-10 |
| (FR-028) | Report content | E-41 |

### 22.3 Entity coverage against the ERD

| ERD entity | Written by | Read by |
|---|---|---|
| `USER` | E-01, E-09, E-10, E-12, E-59, E-60 | E-02, E-11, E-13, E-58 |
| `QUEST` | E-22, E-26, E-28, E-29, E-30, E-31, E-34, E-36, E-25, T10, E-56 | E-23, E-24, E-54, E-55 |
| `QUEST_APPLICATION` | E-26, E-28, E-29, E-30 | E-27, E-24 (`my_application`) |
| `QUEST_EVIDENCE` | E-34 | E-35 |
| `QUEST_LOCATION` | E-22, E-36 deletes | E-23, E-24, E-55 |
| `LOCATION_UPDATE` | E-32 | E-33 |
| `CONVERSATION` | E-28 | E-39, E-40 |
| `MESSAGE` | E-40, E-46 deletes | E-39, E-43 (`target_summary`) |
| `WALLET` | E-01 | E-14, E-16, E-18, E-22, E-25, E-36 |
| `WALLET_TRANSACTION` | E-20, E-22, E-25, E-36, E-18, E-56 | E-15 |
| `PAYMENT_TRANSACTION` | E-16, E-20 | E-17 |
| `ESCROW_HOLD` | E-22, E-25, E-36, E-56, T10 | E-21, E-55 |
| `WITHDRAWAL` | E-18 | E-19 |
| `USER_VERIFICATION` | E-05, E-09, E-10 | E-06, E-07, E-08 |
| `RATING` | E-37 | E-38 |
| `USER_GAMIFICATION` | E-01, E-30, E-36, E-37 | E-02, E-11, E-52 |
| `XP_TRANSACTION` | E-36 | E-52, E-53 |
| `BADGE`, `USER_BADGE` | seeded, awarded by T8 | E-11, E-13, E-52 |
| `REPORT` | E-41, E-44, E-45, E-46, E-56 | E-42, E-43, E-55, E-58 |
| `MODERATION_ACTION` | E-44, E-45, E-46, E-56, E-59, E-60 | E-43, E-58 |
| `NOTIFICATION` | all listed in §16.2 | E-47, E-48, E-49 |
| `PUSH_DEVICE` | E-50 | push dispatcher, E-51 |
| `AUDIT_LOG` | all listed in §20 and §18 | E-61 |

Every ERD entity is reachable through at least one endpoint, with one deliberate exception: `ESCROW_HOLD` has no user write path (Section 9) and `BADGE` has no administrative write path in the MVP.

---

## 23. Values Proposed Where the Specification Is Silent

These are decisions this contract had to make in order to be implementable. None of them contradicts the specification; each would require the owner's confirmation before being treated as a product decision. They are listed here so that review can accept or change them one by one.

| Item | Proposed value | Why it is needed |
|---|---|---|
| Access token lifetime | 60 minutes | No value in the specification; long enough for a work session, short enough that a leaked token expires |
| Refresh token lifetime | 30 days | Supports user story 8 ("session continues on another device") |
| Password policy | 8–72 characters, letter and digit | Derived from the bcrypt 12-round NFR; no explicit policy in the spec |
| Quest description length | 20–2000 characters | Prevents an empty or unbounded description |
| Payment range | 10 000–5 000 000 rupiah | Guards the sandbox gateway and the escrow ledger against nonsense values |
| Expiry window | 1 hour to 14 days after publication | The spec requires an expiry but sets no bounds |
| Upload ceiling | 5 MB, JPEG/PNG/WebP | Not specified; keeps moderation latency and storage bounded |
| KTP minimum dimensions | 640 × 480 | A smaller image cannot be reviewed reliably |
| Fuzzy radius | 500 m, centre displaced within the radius | The spec requires an area but not its size |
| Signed URL lifetime | 10 minutes | Short enough that a leaked URL is useless, long enough for a review |
| Page and cursor limits | default 20, maximum 100 | Protects the 2-second Guild target |
| Rate limits | §3.15 | NFR requires rate limiting but sets no numbers |
| Review body text | 10 characters minimum on rejection and moderation reasons | An empty reason is not informative to the user, which the NFR forbids |
| Withdrawal minimum | 10 000 rupiah | Gateway fee floor; the spec sets no minimum |
| One withdrawal in flight per wallet | Enforced | Prevents a double spend across two concurrent requests |
| Evidence count | one accepted proof per quest | Follows SD-011's single upload step; the spec does not say "at most one", and this is the most defensible reading of FR-018 |
| `since` / `after_id` polling parameters | both supported | IMPL requires polling; the mechanism is not specified |

---

## 24. Deviations, Gaps, and Open Questions

### 24.1 Deviations from the ERD that require an ERD amendment

| # | Deviation | Reason | Proposed resolution |
|---|---|---|---|
| D-1 | `QUEST` has many `CONVERSATION` rows instead of the ERD's exactly-one | ERD View 1 models one conversation per quest. If a quest returns to `open` after an accepted Adventurer cancels (T6) and a second Adventurer is approved, reusing the first conversation would expose the previous Adventurer's messages to the new one. A new conversation per assignment is the only way to satisfy Spec §5.4 item 2 ("chat access for the previous Adventurer is closed") without leaking history | Amend ERD View 1 so that a quest may own zero or many conversations, and add `CONVERSATION.assignment_id` (or a `closed_at` field) so that exactly one conversation is active per assignment |
| D-2 | Additional lifecycle timestamps on `QUEST`: `accepted_at`, `started_at`, `completed_at`, `paid_at`, `cancelled_at`, `deleted_at`, `deleted_by`, `deletion_reason` | The logical ERD lists only `created_at` and `expires_at`, but the contract returns these times and the audit trail needs them; the ERD preamble already says physical columns are defined later | Add them in the physical schema note |
| D-3 | `WALLET_TRANSACTION.transaction_type` gains `withdrawal_reversal` | The six ERD types have no compensating entry, so a failed gateway withdrawal would leave a permanent debit. ERD invariant 4 requires every escrow movement to have ledger entries, and the same principle applies to withdrawals | Amend the enumeration in ERD View 2 |
| D-4 | `CONVERSATION` and `MESSAGE` gain soft-delete fields (`deleted_at`, `deleted_by`) and `MESSAGE` gains `read_at` | SD-018 requires an Admin message deletion that must not destroy timeline integrity; unread badges require per-message read state | Add to ERD View 1 |
| D-5 | A `SESSION` table is required but absent from the ERD | SD-002 stores a login session and SD-003 revokes it; JWT alone cannot revoke a token | Add `SESSION` (id, user_id, refresh_jti, issued_at, revoked_at, device) to ERD View 3 |
| D-6 | `REPORT` gains `resolution` and `resolved_at` | SD-018 distinguishes forwarded, resolved, and rejected; the ERD has only `status` | Add to ERD View 3 |

### 24.2 Notification types added by this contract

The ERD stores notifications as opaque rows, and FR-036 to FR-038 name only application, approval/evidence/release, and message events. Four types are required by the sequence diagrams and user stories and are therefore defined here:

| Type | Source | Justification |
|---|---|---|
| `new_rating` | SD-013 | The diagram sends a "new rating" notification |
| `quest_reopened` | user story 31 | The Quest Giver must learn that their approved Adventurer cancelled |
| `quest_expired` | user story 30 | Implied by the refund story; the user should not have to discover expiry by refreshing |
| `message_removed` | SD-018 | Both participants must learn that a message was moderated away, otherwise history silently changes |

### 24.3 Gaps in the specification that this contract does not close

| # | Gap | Where the contract stands |
|---|---|---|
| G-1 | XP thresholds per level are undefined (Spec §10.5 gap 1) | `LEVEL_XP_THRESHOLDS` is configuration; `level_thresholds` may return `null` for the next level until the table exists. **Open** |
| G-2 | The trigger for recalculating Trust Score is only partly defined (Spec §10.5 gap 2) | This contract recalculates on a new rating (E-37) and on cancellation after approval (E-30), per IMPL. No periodic recalculation. **Proposed, needs confirmation** |
| G-3 | The concrete consequence of a low Trust Score is undefined (Spec §10.5 gap 3) | Trust Score is displayed to the Quest Giver and used in applicant sorting; it blocks nothing. **Open** |
| G-4 | The Adventurer has no specified way to cancel while `in_progress` | E-30 refuses it with `409`. The behaviour needs a decision, and it must not become a back door to the excluded dispute flow. **Open** |
| G-5 | An Admin has no specified way to lift a suspension or a ban | No endpoint exists. Restoration of `suspended → verified` and `banned → verified` is unspecified. **Open** |
| G-6 | Funds on the wallet of a banned user, and escrow held on their quests, have no specified disposition | Left in place (§18.7 item 4). **Open** |
| G-7 | There is no specified behaviour when a Quest Giver never confirms and auto-release stays disabled | The quest remains `completed` indefinitely; the escrow remains `held`. This is the direct cost of leaving auto-release Deferred and must be acknowledged in the owner's consultation. **Open, depends on the Deferred decision** |
| G-8 | There is no specified handling of a quest whose `open` deadline passes while applications are undecided | This contract expires only `open` quests (T10); a quest in `applied` does not expire. **Proposed** |
| G-9 | Star rating and Trust Score scale: `rating_average` is 1–5 while `completion_rate` is a percentage | Implemented as specified, which means the score's maximum is 5 × 0.6 + 100 × 0.4 = 43, not 100. This is what Spec §13.1 literally states and is flagged rather than "fixed", because changing it would contradict a Locked parameter. **Open, needs owner attention** |
| G-10 | No endpoint exists for a user to list their own submitted reports | Not required by any FR or user story; noted so that its absence is deliberate. **Deliberate omission** |

### 24.4 Ambiguities resolved in favour of the specification

Recorded so that a reader who notices the choice knows it was deliberate:

1. **`Accepted → In Progress` is explicit, not automatic** (E-31). SD-011 describes it as automatic yet documents a start call. The API requires the call and the client makes it immediately, which satisfies both readings.
2. **"Prohibited category" is prohibited content** (§3.13). The category enumeration contains only permitted values, so the refusal SD-007 shows is realised as a moderation decision on the title and description.
3. **A suspended account can log in; a banned account cannot** (§4.2). The specification draws that distinction explicitly; SD-002's single "blocked or suspended" branch is read as the ban case for authentication and the transaction case for suspension.
4. **`insufficient balance` returns `402` when publishing a quest and `400` when withdrawing** (§20.3). SD-007 says `402 Payment Required`; SD-006 says `400 Bad Request`. Both are preserved as documented, and clients branch on `INSUFFICIENT_BALANCE`.
5. **Rejecting one applicant does not cancel the quest** (E-29). SD-010 returns the quest to `open`; with several applicants the quest stays `applied` until no undecided application remains, which is the only reading compatible with the one-Adventurer rule and with "reject without closing the quest" (user story 25).

### 24.5 Verification note

This contract was written against `QUESTLY-SPEC-2026-001.md` v2.1, `QUESTLY-ERD-DESIGN.md`, and SD-001 to SD-020. Neither the specification nor the ERD was modified. The endpoint inventory is complete for the happy path and for every Admin flow named in UC-015 to UC-018, and no endpoint in this document creates a capability listed as out of scope in Section 21.3.

---

*End of document.*





