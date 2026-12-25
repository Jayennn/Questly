# Questly — Entity Relationship Design

**File:** `docs/ERD.md`
**Version:** 1.0
**Status:** Logical model, annotated with implementation alignment (2 December 2026)

This document contains the logical ERD in Mermaid format. The model is split into three views to keep each diagram readable.

The diagrams are logical models, not physical PostgreSQL schemas. SQL data types, indexes, constraints, and Django migrations will be defined later. One-to-one constraints such as `Wallet.user_id`, `EscrowHold.quest_id`, and `UserGamification.user_id` are shown by cardinality and must become unique constraints in the physical schema.

> **Implementation alignment (2 December 2026).** The MVP has been built, and the
> diagrams below remain the *logical* model — including entities that were never
> built. §"Implementation alignment" at the end of this document marks every table
> as live or unbuilt, and lists the schema deviations. The authoritative
> endpoint-by-endpoint map is [`IMPLEMENTATION-STATUS.md`](IMPLEMENTATION-STATUS.md).

## View 1 — Quest Execution

```mermaid
erDiagram
    USER ||--o{ QUEST : creates
    USER ||--o{ QUEST_APPLICATION : submits
    QUEST ||--o{ QUEST_APPLICATION : receives
    QUEST ||--o{ QUEST_EVIDENCE : has
    QUEST ||--o| TIP : receives
    USER ||--o{ TIP : sends
    USER ||--o{ TIP : earns
    USER ||--o{ QUEST_EVIDENCE : uploads
    QUEST ||--|| QUEST_LOCATION : uses
    QUEST ||--o{ LOCATION_UPDATE : records
    USER ||--o{ LOCATION_UPDATE : sends
    QUEST_APPLICATION ||--o| CONVERSATION : opens
    CONVERSATION ||--o{ MESSAGE : contains
    USER ||--o{ MESSAGE : sends

    USER {
        uuid id PK
        string username "unique, case-insensitive"
        string email UK
        string phone_number UK
        string password_hash
        string avatar_key "object key in the avatar bucket; empty when none"
        string bio "max 160"
        string social_media "one handle or URL, max 100"
        string account_status "active | suspended | banned | deactivated"
        string verification_status
        boolean is_email_verified
        uuid sanctioned_by_id FK
        datetime sanctioned_at
        datetime sanction_expires_at "nullable for a ban"
        int level
        int xp
        decimal trust_score
        datetime created_at
        datetime updated_at
    }

    QUEST {
        uuid id PK
        uuid quest_giver_id FK
        string title
        text description
        string category
        decimal payment_amount
        int minimum_level
        string status
        datetime expires_at
        datetime start_by
        datetime accepted_at
        datetime started_at
        datetime completed_at
        datetime confirmation_deadline_at "completed_at plus 24 hours"
        datetime paid_at
        datetime cancelled_at
        datetime deleted_at
        uuid deleted_by FK
        string deletion_reason
        datetime created_at
    }

    QUEST_APPLICATION {
        uuid id PK
        uuid quest_id FK
        uuid adventurer_id FK
        string status
        datetime applied_at
        datetime decided_at
    }

    TIP {
        uuid quest_id PK, FK
        uuid giver_id FK
        uuid runner_id FK
        string idempotency_key
        bigint amount
        string note
        datetime created_at
    }

    QUEST_EVIDENCE {
        uuid id PK
        uuid quest_id FK
        uuid uploaded_by_id FK
        string object_key
        string moderation_status
        datetime uploaded_at
    }

    QUEST_LOCATION {
        uuid id PK
        uuid quest_id FK
        geography precise_point
        geography fuzzy_area
        datetime updated_at
    }

    LOCATION_UPDATE {
        uuid id PK
        uuid quest_id FK
        uuid user_id FK
        geography point
        datetime recorded_at
    }

    CONVERSATION {
        uuid id PK
        uuid assignment_id FK "unique, quest via application"
        bigint latest_seq
        string assignment_outcome
        datetime closed_at
        datetime created_at
    }

    MESSAGE {
        uuid id PK
        uuid conversation_id FK
        uuid sender_id FK
        uuid client_id "optional retry ID per sender and conversation"
        bigint seq "immutable per conversation"
        bigint updated_seq
        string body "up to 1000 characters"
        string object_key "private image"
        string moderation_status
        string moderation_engine
        datetime read_at
        datetime deleted_at
        uuid deleted_by_id FK
        datetime created_at "sent_at on the wire"
    }
```

### View 1 design notes

- `USER` is both a Quest Giver and an Adventurer depending on the quest context.
- One quest may receive many applications but only one application may become accepted.
- One quest has one logical location record, which contains both precise and fuzzy representations.
- Location updates are historical records and are used only during `In Progress`.
- A quest owns zero or many conversations, one per assignment. `CONVERSATION.assignment_id` is unique, so a quest that returns to `open` and is accepted again opens a second conversation and never reopens the first, which would expose the previous Adventurer's messages.
- `CONVERSATION.latest_seq` advances under a row lock. `MESSAGE.seq` fixes the original position and `updated_seq` advances on a read receipt, review or deletion. Each is unique within the conversation. A tombstone retains its position.
- Quest lifecycle timestamps (`accepted_at`, `started_at`, `completed_at`, `paid_at`, `cancelled_at`, `deleted_at`, `deleted_by`, `deletion_reason`) exist so that the API can report them and the audit trail can reconstruct the transition history.

## View 2 — Wallet and Escrow

```mermaid
erDiagram
    USER ||--|| WALLET : owns
    USER ||--o{ LEDGER_ACCOUNT : holds
    LEDGER_TRANSACTION ||--o{ LEDGER_ENTRY : contains
    LEDGER_ACCOUNT ||--o{ LEDGER_ENTRY : posts
    USER ||--o{ WITHDRAWAL : requests
    QUEST ||--|| ESCROW_HOLD : reserves
    QUEST ||--o{ LEDGER_TRANSACTION : references
    PAYMENT_TRANSACTION }o--|| LEDGER_TRANSACTION : produces
    WITHDRAWAL }o--|| LEDGER_TRANSACTION : produces
    USER ||--o{ IDEMPOTENCY_RECORD : issues
    PAYMENT_TRANSACTION ||--o{ WEBHOOK_EVENT : receives

    USER {
        uuid id PK
        string email UK
        string account_status
    }

    WALLET {
        uuid id PK
        uuid user_id FK
        datetime created_at
    }

    LEDGER_ACCOUNT {
        uuid id PK
        string code UK
        string account_type
        uuid user_id FK
        uuid quest_id FK
        datetime created_at
    }

    LEDGER_TRANSACTION {
        uuid id PK
        string event_type
        string reference_type
        uuid reference_id
        string idempotency_key UK
        datetime created_at
    }

    LEDGER_ENTRY {
        uuid id PK
        uuid transaction_id FK
        uuid account_id FK
        string direction
        decimal amount
        datetime created_at
    }

    PAYMENT_TRANSACTION {
        uuid id PK
        uuid wallet_id FK
        uuid ledger_transaction_id FK
        string gateway
        string gateway_reference UK
        decimal amount
        string status
        string settlement_state "unsettled, settled, late_settled, reconciling"
        int event_seq "polling watermark"
        datetime received_at
    }

    ESCROW_HOLD {
        uuid id PK
        uuid quest_id FK
        uuid ledger_account_id FK
        decimal amount
        string status
        datetime held_at
        datetime released_at
    }

    WITHDRAWAL {
        uuid id PK
        uuid wallet_id FK
        uuid ledger_transaction_id FK
        decimal amount
        string destination_account
        string status
        string provider_reference UK
        string idempotency_key UK
        string failure_reason
        datetime requested_at
        datetime settled_at
    }

    IDEMPOTENCY_RECORD {
        uuid id PK
        uuid actor_id FK
        string operation
        string client_key
        string request_fingerprint
        string state
        int response_status
        json response_body
        datetime created_at
        datetime expires_at
    }

    WEBHOOK_EVENT {
        uuid id PK
        uuid payment_transaction_id FK
        string event_id UK
        string event_type
        string reference
        json payload
        boolean applied
        string reconciliation_state
        datetime applied_at
        datetime created_at
    }

    QUEST {
        uuid id PK
        uuid quest_giver_id FK
        decimal payment_amount
        string status
    }
```

### View 2 design notes

- `WALLET` is an identity record only. It holds no balance column. Every balance is derived by summing `LEDGER_ENTRY` rows for the matching `LEDGER_ACCOUNT`.
- `LEDGER_ACCOUNT.code` identifies the account, for example `USER_AVAILABLE:<uuid>`, `USER_ESCROW:<quest_uuid>`, `PLATFORM_COMMISSION`, `WITHDRAWAL_CLEARING`, and `EXTERNAL_GATEWAY`.
- `LEDGER_TRANSACTION` is the journal header: one business event, one idempotency key.
- `LEDGER_ENTRY` is a single line. `direction` is `debit` or `credit`, and the debits and credits of every transaction must be equal.
- `event_type` values are `top_up`, `escrow_hold`, `escrow_release`, `commission`, `escrow_refund`, `withdrawal_reserve`, `withdrawal_settle`, and `withdrawal_reversal`, lowercase to match the wire values in the API contract.
- `gateway_reference` on `PAYMENT_TRANSACTION` must be unique so repeated payment webhooks cannot credit the ledger twice.
- `ESCROW_HOLD` is one-to-one with `QUEST` and points to the escrow account that holds the funds.
- A completed quest posts Rp45.000 to the Adventurer's available account and Rp5.000 to `PLATFORM_COMMISSION` for every Rp50.000 released.
- An expired or cancelled quest posts a full refund to the Quest Giver's available account with no commission line.
- `WITHDRAWAL.status` values are `requested`, `reserved`, `submitted`, `settled`, `failed`, and `unknown`, lowercase to match the wire values in the API contract. Funds remain in `WITHDRAWAL_CLEARING` while the status is `reserved`, `submitted`, or `unknown`.
- `WITHDRAWAL.idempotency_key` is reused on every retry, and `provider_reference` is the gateway's own identifier used for reconciliation.
- `IDEMPOTENCY_RECORD` gives every retryable write a durable identity, including operations that produce no ledger entry. `(actor_id, operation, client_key)` is unique in the physical schema.
- `WEBHOOK_EVENT` stores provider callbacks independently of the payment row, so a duplicate delivery, a late settlement, and an unknown reference are all recoverable. `event_id` is unique, which is what makes webhook handling idempotent.
- `PAYMENT_TRANSACTION.settlement_state` separates acknowledgement from settlement, and `event_seq` is the polling watermark for the top-up screen.

## View 3 — Identity, Reputation, and Platform Operations

```mermaid
erDiagram
    USER ||--o{ USER_VERIFICATION : submits
    USER ||--o{ RATING : receives
    USER ||--o{ RATING : gives
    QUEST ||--o{ RATING : enables
    USER ||--|| USER_GAMIFICATION : has
    USER ||--o{ XP_TRANSACTION : earns
    QUEST ||--o{ XP_TRANSACTION : generates
    USER ||--o{ USER_BADGE : earns
    BADGE ||--o{ USER_BADGE : defines
    USER ||--o{ REPORT : submits
    REPORT ||--o{ MODERATION_ACTION : receives
    USER ||--o{ MODERATION_ACTION : performs
    USER ||--o{ NOTIFICATION : receives
    USER ||--o{ PUSH_DEVICE : registers
    USER ||--o{ AUDIT_LOG : performs
    USER ||--o{ SESSION : holds
    USER_VERIFICATION ||--o{ REVIEW_CLAIM : claims

    USER {
        uuid id PK
        string email UK
        string account_status
        string verification_status
        boolean is_email_verified
    }

    USER_VERIFICATION {
        uuid id PK
        uuid user_id FK
        string document_type
        string object_key "retained after decision"
        string status
        string decision_status "locked"
        string policy "retain_after_decision"
        string document_state "retained; purged reserved"
        string rejection_reason
        uuid reviewed_by_id FK
        datetime submitted_at
        datetime reviewed_at
    }

    RATING {
        uuid id PK
        uuid quest_id FK
        uuid reviewer_id FK
        uuid reviewee_id FK
        int score
        text review
        datetime created_at
    }

    USER_GAMIFICATION {
        uuid id PK
        uuid user_id FK
        int xp
        int level
        decimal trust_score
        decimal completion_rate
        datetime recalculated_at
    }

    XP_TRANSACTION {
        uuid id PK
        uuid user_id FK
        uuid quest_id FK
        int amount
        string reason
        datetime created_at
    }

    BADGE {
        uuid id PK
        string code UK
        string name
        string criteria
    }

    USER_BADGE {
        uuid id PK
        uuid user_id FK
        uuid badge_id FK
        datetime awarded_at
    }

    REPORT {
        uuid id PK
        uuid reporter_id FK
        string target_type
        uuid target_id
        string category
        string status
        string resolution
        uuid resolved_by_id FK
        datetime resolved_at
        string forwarded_to
        datetime created_at
    }

    MODERATION_ACTION {
        uuid id PK
        uuid report_id FK
        uuid admin_id FK
        string action
        string reason_code
        boolean self_lift
        text reason
        datetime created_at
    }

    NOTIFICATION {
        uuid id PK
        uuid user_id FK
        string type
        string payload
        datetime read_at
        datetime created_at
    }

    PUSH_DEVICE {
        uuid id PK
        uuid user_id FK
        string expo_push_token UK
        string platform
        datetime last_seen_at
    }

    SESSION {
        uuid id PK
        uuid user_id FK
        string refresh_jti UK
        string device
        datetime issued_at
        datetime revoked_at
    }

    REVIEW_CLAIM {
        uuid id PK
        uuid verification_id FK
        uuid admin_id FK
        datetime claimed_at
        datetime expires_at
        datetime released_at
    }

    AUDIT_LOG {
        uuid id PK
        uuid actor_id FK
        string action
        string object_type
        uuid object_id
        json metadata
        datetime created_at
    }
```

### View 3 design notes

- `USER_VERIFICATION` accepts only KTP for the MVP.
- `RATING` supports two-way ratings: Quest Giver to Adventurer and Adventurer to Quest Giver.
- `USER_GAMIFICATION` stores the current aggregate values; `XP_TRANSACTION` preserves XP history.
- A `REPORT` uses a polymorphic target represented by `target_type` and `target_id` because reports may target a quest, message, or user.
- `MODERATION_ACTION` records the Admin decision taken for a report. `reason_code` carries the closed `sanction_reason_code` vocabulary and `self_lift` records the single-Admin exception.
- `SESSION` exists because JWT revocation needs a server-side record: a refresh token is only revocable while its `refresh_jti` is stored and can be marked `revoked_at`.
- `REVIEW_CLAIM` records which Admin is currently reviewing a verification submission. Without it, "the Admin currently reviewing" is a role check with no record of who holds the claim, and two Admins could decide the same submission.
- `REPORT` carries its own resolution lifecycle (`resolution`, `resolved_by_id`, `resolved_at`, `forwarded_to`) because a report must reach a terminal state through an explicit Admin action.
- `AUDIT_LOG` records Admin actions and financial operations for accountability.
- KTP object keys and evidence object keys refer to private S3-compatible storage objects, not public URLs.

## Cross-view invariants

1. A user must have verification_status `Verified` and account_status `Active` before creating a quest, applying to a quest, or performing other money-related actions.
2. A quest has exactly one Quest Giver and may have at most one accepted Adventurer. Several applications may exist at the same time, but selecting one is atomic and rejects the rest.
3. A quest cannot become `Paid` unless its escrow is released exactly once.
4. Every balance movement must be expressed as a balanced `LEDGER_TRANSACTION` whose debit and credit lines are equal.
5. A wallet balance is never stored; it is derived from `LEDGER_ENTRY`.
6. A payment gateway callback must be idempotent by its unique gateway reference.
7. A withdrawal keeps funds in `WITHDRAWAL_CLEARING` until it is `settled` or `failed`; the `unknown` state never returns funds automatically.
8. Rating is available only after the quest becomes `Paid` and only within the configured rating window.
9. Precise location is available only after approval, only to the authorized Quest Giver and accepted Adventurer, and is deleted after a terminal status.
10. Auto-release is enabled at 24 hours in the MVP. `QUEST.confirmation_deadline_at` holds the deadline, and the release posted by the worker is the same balanced transaction as a manual confirmation.
11. Exactly one application per quest may hold `status = accepted`, enforced by a partial unique index. Several applications may exist at the same time, but selecting one rejects the rest atomically.
12. A quest in `accepted` or `in_progress` always reaches a terminal state: confirmation, auto-release, Adventurer cancellation, assignment timeout, deadline expiry, or an Admin sanction. No path leaves a live assignment without an escrow outcome.
13. `CONVERSATION.assignment_id` is unique, so a message can never be read through a conversation that belongs to a different assignment.

---

## Implementation alignment (2 December 2026)

The diagrams above are the logical model. This section records what exists in the
database, what does not, and where the physical schema differs. Table names are
the real Django table names.

### Live tables

| Logical entity | Physical table | Notes |
|---|---|---|
| `USER` | `users_user` | Includes `role`, `account_status`, `verification_status`, cached `level`/`experience`/`trust_score` |
| `USER_VERIFICATION` | `users_verification_submission` | Plus `claim` fields, `retention_until`, `document_state` |
| — | `users_revoked_token` | Replaces the planned `SESSION` table: there is no session row, only revoked `jti`s |
| `QUEST` | `quests_quest` | Plus `completed_at`, `paid_at`, `confirmation_deadline_at`, soft-delete columns |
| `QUEST_APPLICATION` | `quests_quest_application` | Partial unique index on `(quest, status='accepted')` — invariant 11 holds in the database |
| — | `quests_quest_evidence` | **Added by the implementation**: completion photos (E-34/E-35) |
| `CONVERSATION` | `chat_conversation` | One per accepted assignment, including closed archives. Invariant 13 is enforced. |
| `MESSAGE` | `chat_message` | Unique sequence and update positions, optional retry UUID, receipts and deletion tombstones |
| `LEDGER_ACCOUNT` | `wallet_ledger_account` | |
| `TIP` | `quests_tip` | One per quest, unique (giver, idempotency_key), distinct users, positive IDR, optional 200-character note |
| `LEDGER_TRANSACTION` | `wallet_ledger_transaction` | Unique idempotency key. A `tip` references the quest and has two available-account entries. |
| `LEDGER_ENTRY` | `wallet_ledger_entry` | |
| `ESCROW_HOLD` | `wallet_escrow_hold` | One per quest |
| `TOP_UP` | `wallet_top_up` | |
| `WITHDRAWAL` | `wallet_withdrawal` | See the deviations below |
| — | `wallet_bank_account` | **Added by the implementation**: saved payout destinations; `is_default` with a partial unique index per user, so one destination at most is the default the withdrawal screen starts from |
| `RATING` | `ratings_rating` | Unique `(quest, reviewer)`; check constraint on 1–5 |
| `XP_TRANSACTION` | `gamification_xp_transaction` | |
| `REPORT` | `moderation_report` | |
| — | `moderation_action` | **Added**: the recorded moderation decision |
| `AUDIT_LOG` | `audit_audit_log` | Includes `tip_sent` and `message_deleted`. Append-only |
| `NOTIFICATION` | `notifications_notification` | Includes `tip_received`, `new_message` and `message_removed`. Plus `seq`, a `bigint` drawn from `notifications_notification_seq` — the polling watermark and cursor key |
| `PUSH_DEVICE` | `notifications_push_device` | `expo_push_token` unique across the platform, not per user: a device that changes hands is one row reassigned |
| — | `questly_cache` | The database cache backend; created by `migrate`, not by a model |

### Tables in the diagram that were not built

| Entity | Status |
|---|---|
| `LOCATION_UPDATE` | `[Post-MVP / Not Yet Implemented]` — location is a static per-quest point |
| `BADGE` | `[Post-MVP / Not Yet Implemented]` — no catalogue exists; `badges: []` |
| `USER_BADGE` | `[Post-MVP / Not Yet Implemented]` |
| `USER_GAMIFICATION` | **Not built.** Level, `experience` and `trust_score` are columns on `USER`; XP history is `gamification_xp_transaction`. There is no aggregate row to keep in step, so no recompute job and no `recalculated_at`. `completion_rate` is computed on read from the caller's quests |
| `QUEST_LOCATION` (as a separate table) | Not built as a table — `QUEST.latitude`/`longitude` plus serializer-side fuzziness |

### Schema deviations

| Logical model | Physical schema | Why |
|---|---|---|
| `WITHDRAWAL.destination_account` (inline string) | `bank_account_id` → `wallet_bank_account`, with the destination **copied** onto the withdrawal row | A saved, name-checked destination cannot be swapped at request time; the copy means deleting a saved account never rewrites history |
| `WITHDRAWAL.status` = `unsettled`/`settled`/`late_settled`/`reconciling` | `processing`/`succeeded`/`failed`/`reversed` | `processing` conflates reserved, submitted and unknown; `reversed` is reachable only through a gateway callback that says the bank pulled the money back |
| `WITHDRAWAL.reconciliation_state` | `reconciled_at`, `reconciled_by`, `reconciliation_reference`, `reconciliation_note` | E-66 records a person's decision and the evidence they read, not a state machine |
| PostGIS geometry columns | Plain `Decimal` latitude/longitude | Fixed 2 km radius over one campus; no GIS dependency is installed |
| `USER.photo` | — | `[Post-MVP / Not Yet Implemented]` |

### Invariants — what holds in the database today

Invariants 1–8 and 10–12 are enforced in the schema or the service layer.
Invariant 9 holds in its *first* half (precise location is gated on acceptance and
hidden at terminal status) but **not its second**: coordinates are hidden, not
deleted. Invariant 13 concerns an entity that does not exist.
