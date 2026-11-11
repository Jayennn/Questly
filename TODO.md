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
