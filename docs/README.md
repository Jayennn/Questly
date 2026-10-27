# Questly Documentation

Questly is a paid, hyperlocal quest board for a campus MVP: a Quest Giver publishes a task with the money already held in escrow, an Adventurer performs it, and the funds are released on confirmation.

This folder is the whole design. Each fact has exactly one home. When a document needs a rule that belongs elsewhere, it links instead of copying.

## Where a fact lives

| Question | Read |
|---|---|
| What is this product, what stack, what is in the MVP? | [architecture.md](architecture.md) |
| What entities exist, what are the invariants? | [domain-model.md](domain-model.md) |
| What states exist, what moves a quest between them? | [lifecycle.md](lifecycle.md) |
| What must the product do? Which use cases and requirements? | [requirements.md](requirements.md) |
| What has been decided, and what must not be changed? | [decisions.md](decisions.md) |
| What is the HTTP contract — paths, payloads, errors? | [api-contract.md](api-contract.md) |
| How is the code organised, and where do we test? | [implementation.md](implementation.md) |
| What do we build, in what order? | [plan.md](plan.md) |
| What does a term mean? | [glossary.md](glossary.md) |
| How did the documents get here? | [history.md](history.md) |

## Reading order

For a new contributor, or an agent starting work:

1. `architecture.md` — the shape of the system.
2. `domain-model.md` — the nouns.
3. `lifecycle.md` — the verbs. This is the file that prevents the most bugs.
4. `requirements.md` and `decisions.md` — what must hold, and what is frozen.
5. `api-contract.md` — the wire format, consulted per endpoint.
6. `implementation.md` then `plan.md` — to start building.

## Section numbering

The API contract cites specification sections by number in 159 places. That is why the split documents keep the original section numbers rather than restarting at 1, and why a file such as `architecture.md` may own chapters 1, 2, 3, 9, 11, and 12 instead of a tidy sequence.

Two files explain their own numbering in a header note: `domain-model.md` and `lifecycle.md`. Read that note before assuming a gap in numbering means missing content.

## Status

| Document | State |
|---|---|
| `architecture.md` | current |
| `domain-model.md` | current |
| `lifecycle.md` | current, and the single home of the state machine |
| `requirements.md` | current |
| `decisions.md` | current, nothing open |
| `api-contract.md` | current, version 1.11 |
| `implementation.md` | current |
| `plan.md` | current, 24 tasks (Tasks 1–9 implemented; Tasks 10–24 pending) |
| `glossary.md` | current |
| `history.md` | archival, safe to skip |

Tasks 1 to 9 of `plan.md` (Phase 0 repository baseline, Phase 1 Django foundation, auth, error/pagination/idempotency, identity/audit models, and Phase 2 double-entry ledger, escrow/withdrawal services, and Xendit webhook adapters) are implemented and covered by the test suite in `backend/tests/`. Tasks 10 to 24 remain design specifications awaiting implementation.