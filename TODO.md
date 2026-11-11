# TODO

Open decisions, not commitments. Nothing here is implemented.

## Admin — partly built

**Verification review exists.** `POST /api/users/me/verification/` opens a
request, `GET /api/admin/verifications/` is the queue, and
`POST /api/admin/verifications/{id}/approve|reject/` decides it. The `admin` role
is a field on `User`, read from the row on every request, so a demotion takes
effect immediately rather than when the token expires.

The first admin comes from `manage.py seed_admin`; every later one from
`manage.py set_role <email>`. There is no HTTP path to becoming an admin, and
there should not be.

Still missing below. Today the only way to change `account_status`
or `verification_status` is the database or Django admin, and `/admin/` logs in
against Django's own `auth.User`, not this project's `User` — so the accounts
the API creates cannot reach it.

### What blocks admin work

| Fact | Where |
|---|---|
| `User` has no `role`, `is_staff`, or `is_superuser` field | `apps/users/models.py` |
| `AUTH_USER_MODEL` is unset, so `auth.User` is the only admin principal | `config/settings.py` |
| `admin.site.register(User)` exposes the table, but `/admin/` login uses `auth.User` | `apps/users/admin.py` |
| ~~`GET /api/users/` returns email and phone to any authenticated account~~ — **fixed**: the list now serialises the public shape only | `apps/users/views.py` |
| `verification_status` exists with no submission, document, reviewer, or queue behind it | `apps/users/enums.py` |
| `account_status` exists with no endpoint that sets it | `apps/users/views.py` |
| No admin client in this repo (only `backend/`, `mobile/`, `questly-api/`) | repository root |

### Decisions to settle first

0. ~~**Verification has no way in.**~~ **Done.** The paragraph below is kept
   because it names the edge that made this the first thing worth building.
   `POST /api/quests/` and
   `POST /api/quests/{id}/apply/` both require `verification_status = verified`,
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

4. **Should `GET /api/users/` become admin-only?** The PII leak is fixed — the
   list returns only the public shape. What remains is that the `verification_status`
   and `account_status` filters let a caller infer moderation state from which
   accounts appear. Closing that needs an admin principal, not a serializer
   change, so it stays open until decision 1 is settled.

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

- ~~**No ledger.**~~ Done.
- ~~**`paid` moves no money.**~~ Done: confirming releases the escrow account
  into the Adventurer's net and the platform's commission.
- ~~**No balance check at publish.**~~ Done: publishing answers `402` when the
  available balance does not cover the amount.
- **No withdrawals.** Earned money can be spent on another quest but cannot leave
  the system.
- ~~**No gateway.**~~ Done: Xendit QRIS payment requests drawn in the app, a
  verified callback, and `manage.py reconcile_top_ups` for a payment whose
  webhook never arrived.
- **No auto-release.** A `completed` quest waits for the Quest Giver; the 24-hour
  worker does not exist.

### Decisions to settle before building it

1. ~~**Ledger shape.**~~ Settled: double-entry, balances derived. A `balance`
  column cannot express a hold and hides an imbalance.
2. **Where the commission goes.** A `PLATFORM_COMMISSION` account is specified.
  Whether it is one account or one per period matters for reporting, not for the
  MVP.
3. ~~**Top-up before gateway.**~~ Done: `manage.py credit_wallet` funds a wallet
   with no external dependency, and the webhook will reuse the same posting.
4. **Rounding.** Whole rupiah only; the 10 percent commission on an odd amount
  (say 25 001) must round in a stated direction, and the remainder must go
   somewhere rather than vanishing.

### Deliberately not in scope yet

- ~~Gateway integration, webhooks, reconciliation.~~ Done for money in (Xendit).
  Still missing: the disbursement side for withdrawals.
- Withdrawal.
- Escrow release on the 24-hour auto-release deadline — the worker does not
  exist, so `completed` quests wait for the Quest Giver.
