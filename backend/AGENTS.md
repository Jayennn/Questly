# AGENTS.md — backend

> **Read [`../AGENTS.md`](../AGENTS.md) first.** It names the canonical documents
> that must be read before coding — [`../docs/IMPLEMENTATION-STATUS.md`](../docs/IMPLEMENTATION-STATUS.md),
> [`../docs/API-CONTRACT.md`](../docs/API-CONTRACT.md) v1.12,
> [`../docs/SPECIFICATION.md`](../docs/SPECIFICATION.md) v2.12,
> [`../docs/IMPLEMENTATION.md`](../docs/IMPLEMENTATION.md) and
> [`../docs/ERD.md`](../docs/ERD.md) — sets the precedence rule (the code wins
> over any older plan), and requires those documents to be updated in the same
> task as any endpoint, model, status or retention change. This file only covers
> backend conventions.

## Technology Stack

- Python
- Django
- Django REST Framework
- Django ORM
- Ruff (linting and formatting)
- Pyright (type checking)
- Xendit integration
- Bruno API testing

Inspect `pyproject.toml`, Django settings, and CI configuration before assuming tool versions or commands. The repository's configuration is authoritative over this list.

## Architecture

Use domain-oriented Django apps.

The apps in this repository:

- `users` — accounts, authentication, verification, sanctions
- `quests` — publishing, applications, the lifecycle transitions
- `wallet` — ledger, balances, top-ups, withdrawals, bank accounts
- `gamification` — XP, levels, Trust Score, leaderboard
- `ratings` — reviews after a quest is paid
- `moderation` — reports and their handling
- `audit` — the audit catalogue and its writers
- `notifications` — inbox, device registration and push dispatch
- `chat` — conversations per assignment, messages, read receipts and moderation

Keep changes in the app that owns the domain.

### Recommended App Structure

```text
apps/wallet/
├── migrations/
├── models/
│   ├── __init__.py
│   ├── wallet.py
│   ├── transaction.py
│   ├── withdrawal.py
│   └── bank_account.py
├── serializers/
├── views/
├── services/
├── selectors/
├── tests/
├── urls.py
└── ...
```

This is a recommendation, not a requirement to create empty directories.

Split modules when it improves navigation and separation of responsibilities.

When using a `models/` package, export models through `models/__init__.py` so Django can discover them.

## Layer Responsibilities

### Models

Responsible for:

- Database schema.
- Relationships.
- Database constraints.
- Entity-level behavior.

Avoid placing entire business workflows inside models.

### Serializers

Responsible for:

- Request validation.
- Input normalization.
- Response representation.
- Basic field and object validation.

Do not use serializers as the primary location for multi-step business workflows.

### Views / ViewSets

Responsible for:

- HTTP request and response handling.
- Authentication and permissions integration.
- Serializer orchestration.
- Calling services and selectors.
- Appropriate HTTP status codes.

Keep views thin.

### Services

Contain business operations, especially operations that mutate state.

Examples:

- `create_withdrawal()`
- `approve_verification()`
- `suspend_user()`
- `cancel_quest()`
- `release_escrow()`

Prefer explicit keyword-only arguments.

```python
def create_withdrawal(
    *,
    user: User,
    bank_account_id: UUID,
    amount: Decimal,
) -> Withdrawal:
    ...
```

### Selectors

Contain reusable or complex read/query logic.

Examples:

- `get_user_bank_accounts()`
- `get_available_quests()`
- `get_pending_verifications()`

Do not create selectors for every trivial ORM query.

### Permissions

Authorization must be enforced on the backend.

Always verify resource ownership and required permissions.

## Python Standards

- Use `snake_case` for functions, variables, and modules.
- Use `PascalCase` for classes.
- Use `UPPER_SNAKE_CASE` for constants.
- Use type hints where they improve clarity.
- Prefer explicit return types.
- Avoid unnecessary `Any`.
- Use descriptive names.
- Raise specific exceptions.
- Never silently swallow exceptions.

Follow the repository's configured formatter, linter, and type checker.

## Database Integrity

Enforce critical invariants at the database level where possible.

Use:

- `CheckConstraint`
- `UniqueConstraint`
- Foreign key constraints
- Appropriate indexes

Serializer validation alone is insufficient for critical integrity rules.

### Transactions

Use `transaction.atomic()` for multi-model operations that must succeed or fail together.

Use `select_for_update()` when concurrent operations could cause race conditions.

Do not assume `transaction.atomic()` alone prevents concurrency issues.

### External Requests

Never hold long-running database transactions while waiting for external HTTP requests.

Handle:

- Timeouts.
- Provider failures.
- Duplicate requests.
- Retries.
- Idempotency.
- Reconciliation.

### Migrations

- Never edit already-applied migrations.
- Create new migrations for schema changes.
- Inspect generated migrations.
- Preserve existing data.
- Avoid unnecessary destructive migrations.
- Check migration consistency.

## Questly Business Rules

### Users and Verification

- A user can act as both QG and Adventurer.
- Backend permissions are authoritative.
- Sensitive identity data must not appear in ordinary API responses.
- Full identity data requires an authorized workflow.
- Human verification decisions must remain explicit.
- Respect retention and purge policies.
- Use synthetic or redacted identity documents in tests.

Never log a full NIK (Indonesian national identity number) or document contents.

### Sanctions

- Preserve authentication restrictions for suspended and banned users.
- Self-sanctioning remains prohibited.
- Preserve ban side effects and escrow rules.
- Lifting a sanction must not bypass verification requirements.
- Required audit events must be written.

### Wallet and Financial Operations

Treat all wallet operations as financial operations.

- Use `Decimal`, never `float`.
- Prevent duplicate financial operations.
- Validate ownership.
- Validate sufficient balance.
- Use database locking where required.
- Preserve transaction history.
- Never silently modify historical financial records.

Every balance mutation must have a corresponding traceable financial record.

### Escrow

- Prevent duplicate releases.
- Prevent duplicate refunds.
- Check current escrow state before transitions.
- Preserve wallet and transaction consistency.
- Maintain existing cancellation and expiry semantics.

### Bank Accounts and Withdrawals

- Users may save multiple bank accounts.
- No default account exists in the current design.
- Every withdrawal explicitly selects `bank_account_id`.
- Verify that the account belongs to the authenticated user.
- Validate the holder name against the approved legal identity.
- In holder-name validation results, `identity` means a match against the user's identity record, not a bank ownership inquiry.
- Report `provider` as a validation source only when an actual provider inquiry is implemented.

Withdrawal records must preserve snapshots of:

- `bank_code`
- `account_number`
- `account_holder_name`

Historical snapshots are the source of truth.

A `BankAccount` foreign key may be retained for provenance, but deleting or editing a saved account must not rewrite historical withdrawal destinations.

### Moderation and Audit

- Preserve report visibility rules.
- Moderation actions that trigger refunds must follow the Escrow rules above.
- Respect soft deletion semantics.
- Keep the audit catalogue and writers consistent.
- Never modify historical audit records.
- Avoid sensitive information in audit metadata.
- Decide explicitly whether each audit event must roll back with its operation or persist after a failure, and test that behavior.

### Notifications

`apps/notifications/` holds the inbox (`NOTIFICATION`) and the delivery address
(`PUSH_DEVICE`). Two rules are not optional:

1. **Emit from the domain service, never from a view.** `notify(recipient=…,
   type=…, payload=…)` is called inside the transition that produced the event,
   after the state change it describes. A notification written from a view would
   be a notification the sweeps and the management commands never send.
2. **A notification never breaks its caller.** `notify` catches every failure and
   returns `None`; the row is written in the caller's transaction, so a rollback
   leaves none behind, and the push is scheduled with `transaction.on_commit`, so
   a phone is never told about something that did not happen. Never open a
   transaction in an emitter.

Payloads carry identifiers and display strings only — never a KTP reference, a
precise coordinate, a bank account number, or a chat body. The type vocabulary is
fixed by `docs/API-CONTRACT.md` §3.12. Chat emits `new_message` to the other
participant once a message is approved. E-46 sends `message_removed` to both
participants after writing the tombstone and audit action.

Push delivery is a seam, not a provider: `PUSH_DISPATCHER` resolves a
`PushDispatcher`, and the shipped `LocalDispatcher` makes no network call. A test
must never dial out — the same rule as `EVIDENCE_MODERATOR`.

## Xendit Integration

Keep provider-specific code inside the integration boundary.

- Verify webhook authenticity.
- Process webhooks idempotently.
- Do not trust client-submitted payment status.
- Reconcile provider state with local records.
- Separate sandbox and live credentials.
- Never commit API secrets.
- Do not claim unsupported provider capabilities.

## API Standards

- Version the API in the path: every route lives under `/api/v1/`. There is no
  unversioned mount to fall back on.
- Use consistent endpoint naming.
- Use appropriate HTTP methods and status codes.
- Validate request payloads.
- Enforce ownership and permissions.
- Apply pagination to large collections.
- Where the API contract requires `404`, return it instead of `403` so the existence of a resource is not leaked.
- Keep response structures predictable.
- Errors carry a stable `code` from `config/errors.py`. Before adding one, review
  it semantically against the existing codes: a second name for a condition that
  already has one splits a client's branch, and one name for two conditions hides
  the difference. The procedure is in that module's docstring.
- Every error envelope also carries `request_id`, the same value as the
  `X-Request-ID` response header (`config/middleware.py`). Log through a module
  logger — `logging.getLogger(__name__)` — and never pass a token, a password, a
  presigned URL or an identity number to it; `config/log_config.py` redacts what
  slips through, but the redaction is a net, not the policy.

When changing an endpoint, update the implementation, serializers, tests, API documentation, and Bruno requests.

## Testing

Cover:

- Happy paths.
- Invalid inputs.
- Permission failures.
- Ownership violations.
- State transitions.
- Duplicate requests.
- Transaction rollback.
- Concurrency where relevant.
- Provider failures.
- Audit side effects.

For financial operations, verify that failed operations do not corrupt balances or create inconsistent records.

Do not weaken tests just to make CI pass.

## Required Verification

Use the commands configured in the repository.

Where applicable, verify:

- Django tests.
- Ruff lint.
- Ruff format check (or the repository's configured formatter).
- Pyright.
- `makemigrations --check`.
- Bruno live-server collection.

Report only commands actually executed and their actual results.

## Final Rule

Financial correctness, authorization, data integrity, and historical consistency take priority over implementation convenience.
