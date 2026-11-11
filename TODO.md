# TODO

Open decisions, not commitments. Nothing here is implemented.

## Admin — to discuss

Nothing in this list exists yet. Today the only way to change `account_status`
or `verification_status` is the database or Django admin, and `/admin/` logs in
against Django's own `auth.User`, not this project's `User` — so the accounts
the API creates cannot reach it.

### What blocks admin work

| Fact | Where |
|---|---|
| `User` has no `role`, `is_staff`, or `is_superuser` field | `apps/users/models.py` |
| `AUTH_USER_MODEL` is unset, so `auth.User` is the only admin principal | `config/settings.py` |
| `admin.site.register(User)` exposes the table, but `/admin/` login uses `auth.User` | `apps/users/admin.py` |
| `GET /api/users/` returns email and phone to **any** authenticated account | `apps/users/views.py` |
| `verification_status` exists with no submission, document, reviewer, or queue behind it | `apps/users/enums.py` |
| `account_status` exists with no endpoint that sets it | `apps/users/views.py` |
| No admin client in this repo (only `backend/`, `mobile/`, `questly-api/`) | repository root |

### Decisions to settle first

0. **Verification has no way in.** `POST /api/quests/` and
   `POST /api/quests/{id}/apply/` both require `verification_status = verified`,
   and no HTTP path sets it — so every account registered through the API is
   permanently unable to publish or apply. The workaround is
   `manage.py seed_verified_users`, which seeds five verified accounts; the
   Bruno collection depends on it. This is the sharpest edge in the product: a
   freshly registered user can browse the Guild and nothing else, and only an
   Admin verification decision could change that. It is the first thing admin
   work should unblock.

1. **Who is an admin?**
   - (a) a `role` field on `User` — one table, one login, `role: "admin"` in the token
   - (b) Django's `is_staff` on `auth.User` — free `/admin/`, but a second account table
   - (c) a separate `Admin` model — clean separation, another login path
   Deciding this settles 2, 4 and 5 below.

2. **How does an admin authenticate?** Same `POST /api/auth/login/` with a role in
   the token, or a separate path? The design contract uses the same endpoint and
   a distinct response variant.

3. **What is in scope for the first cut?** Candidates, cheapest first:
   - list and search accounts (exists, ungated)
   - set `account_status` to suspended/banned, and lift it
   - review a verification submission: approve / reject
   - delete a quest with refund
   Verification review is the one the product needs first; suspension is a single
   field write.

4. **Should `GET /api/users/` become admin-only?** It currently returns every
   account's email and phone to any logged-in user. Making it admin-only is a
   breaking change for any client already calling it — including the mobile app
   if it starts using it.

5. **Django admin or a separate SPA?** The design contract specifies a React +
   Vite SPA for the demo. Django admin would cover the same operations in
   minutes and is already enabled. Worth deciding before building either.

### Not decided, recorded so they are not forgotten

- Whether a suspended account may still read its own profile and wallet (the
  contract says yes, read-only; this build currently refuses authentication).
- Whether admin actions need an audit trail from day one, or can be added later.
- Whether `verification_status` should be derived from a submission row instead
  of being written directly, which is what makes approve/reject auditable.

## Money — next, now that the triggers exist

Escrow needed three triggers and all three now exist:

| Trigger | Where |
|---|---|
| Release on confirmation | `POST /api/quests/{id}/confirm/` — `completed` → `paid` |
| Refund on cancellation | `POST /api/quests/{id}/cancel/` — `open`/`applied` → `cancelled` |
| Refund on expiry | `manage.py expire_quests` — overdue → `expired` |

What is missing is everything between the trigger and the money:

- ~~**No ledger.**~~ Done: `apps/wallet` has double-entry accounts, transactions
  and entries, with a derived balance and a statement. Credits exist
  (`manage.py credit_wallet`); **debits do not** — nothing posts an escrow hold,
  a release or a refund yet.
- **`paid` moves no money.** It records that the Quest Giver accepted the work.
  The 10 percent commission and the Adventurer's credit attach to this
  transition now that the ledger exists; they change what it does, not where it
  is.
- **No balance check at publish.** `POST /api/quests/` accepts any amount in
  bounds because there is no balance to check it against, so the contract's
  `402 INSUFFICIENT_BALANCE` has no path.

### Decisions to settle before building it

1. **Ledger shape.** The design set specifies double-entry: `LEDGER_ACCOUNT`,
  `LEDGER_TRANSACTION`, `LEDGER_ENTRY`, with balances derived by aggregation
  rather than stored. A single `balance` column is simpler and wrong — it cannot
  express a hold, and an imbalance becomes invisible.
2. **Where the commission goes.** A `PLATFORM_COMMISSION` account is specified.
  Whether it is one account or one per period matters for reporting, not for the
  MVP.
3. **Top-up before gateway.** Crediting a wallet by an admin or seed action gets
   the whole flow testable without an external dependency. Worth doing first
   even though a gateway is planned.
4. **Rounding.** Whole rupiah only; the 10 percent commission on an odd amount
  (say 25 001) must round in a stated direction, and the remainder must go
   somewhere rather than vanishing.

### Deliberately not in scope yet

- Gateway integration (Midtrans/Xendit), webhooks, reconciliation.
- Withdrawal.
- Escrow release on the 24-hour auto-release deadline — the worker does not
  exist, so `completed` quests wait for the Quest Giver.
