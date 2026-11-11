# Questly API — Bruno collection

An [OpenCollection](https://docs.usebruno.com/opencollection-yaml/overview) YAML
collection (`opencollection.yml` + `<folder>/folder.yml` + one `.yml` per request).
Open it with **Bruno → Open Collection**, or run it headlessly:

```bash
# terminal 1 — the API
cd backend && direnv exec . .venv/bin/python manage.py runserver

# terminal 2 — the collection, from its own root
cd questly-api && bunx @usebruno/cli@latest run -r --env questly
```

`bru run` must be invoked from the collection root, and `-r` is required to walk
into the folders. Point it at a different server without editing the environment
file:

```bash
bunx @usebruno/cli@latest run -r --env questly --env-var baseUrl=http://127.0.0.1:8012
```

All 30 requests and 86 assertions pass against a clean database.

| Request | Endpoint | Auth | Success |
|---|---|---|---|
| `system/Health Check` | `GET /api/health/` | none | 200 `{"status": "ok"}` |
| `auth/Register` | `POST /api/auth/register/` | none | 201 user |
| `auth/Login` | `POST /api/auth/login/` | none | 200 user + token pair |
| `auth/Refresh Access Token` | `POST /api/auth/refresh/` | refresh token in body | 200 access token |
| `users/Read My Profile` | `GET /api/users/me/` | bearer | 200 own profile |
| `users/Update My Profile` | `PATCH /api/users/me/` | bearer | 200 own profile |
| `users/Register Second Account` | `POST /api/auth/register/` | none | 201 second user |
| `users/Login Second Account` | `POST /api/auth/login/` | none | 200 second token |
| `users/Read Public Profile` | `GET /api/users/{id}/` | bearer | 200 public profile |
| `users/List Users` | `GET /api/users/` | bearer | 200 paginated accounts |
| `quests/Login Verified Account` | `POST /api/auth/login/` | none | 200 verified token |
| `quests/Login Applicant One` | `POST /api/auth/login/` | none | 200 applicant token |
| `quests/Login Applicant Two` | `POST /api/auth/login/` | none | 200 applicant token |
| `quests/Publish Quest` | `POST /api/quests/` | bearer, verified | 201 quest |
| `quests/Read My Quests` | `GET /api/quests/?scope=mine` | bearer | 200 own quests |
| `quests/Read One Quest` | `GET /api/quests/{id}/` | bearer | 200 quest |
| `quests/Browse Guild` | `GET /api/quests/` | bearer | 200 nearby quests |
| `quests/Apply to Quest` | `POST /api/quests/{id}/apply/` | bearer, verified | 201 application |
| `quests/Apply as Second Applicant` | `POST /api/quests/{id}/apply/` | bearer, verified | 201 second application |
| `quests/List Applicants` | `GET /api/quests/{id}/applicants/` | bearer, quest giver | 200 applicants |
| `quests/Reject Applicant` | `POST /api/quests/{id}/reject/` | bearer, quest giver | 200 |
| `quests/Approve Applicant` | `POST /api/quests/{id}/approve/` | bearer, quest giver | 200 |
| `quests/Start Work` | `POST /api/quests/{id}/start/` | bearer, accepted adventurer | 200 |
| `quests/Complete Work` | `POST /api/quests/{id}/complete/` | bearer, accepted adventurer | 200 |
| `quests/Confirm Completion` | `POST /api/quests/{id}/confirm/` | bearer, quest giver | 200 |
| `quests/Publish Quest to Cancel` | `POST /api/quests/` | bearer, verified | 201 quest |
| `quests/Cancel Quest` | `POST /api/quests/{id}/cancel/` | bearer, quest giver | 200 |
| `wallet/Read My Wallet` | `GET /api/wallet/` | bearer | 200 balance |
| `wallet/Read My Statement` | `GET /api/wallet/transactions/` | bearer | 200 entries |
| `session/Logout` | `POST /api/auth/logout/` | bearer + refresh token in body | 200 |

## Prerequisites

Two things must be true before the collection will pass, because publishing a
quest now holds escrow:

```bash
cd backend
direnv exec . .venv/bin/python manage.py seed_verified_users
direnv exec . .venv/bin/python manage.py credit_wallet alex.verified@questly.app 1000000 --reference bruno-funding
```

**Each run spends money.** The confirmed quest's payment goes to the Adventurer
and the platform, so 50 000 leaves the Quest Giver per run and does not come
back. A collection run that answers **402** on `quests/Publish Quest to Cancel`
is out of funds, not broken — credit more with a fresh `--reference`.

The first seeds the verified roster the quest requests run as. The second funds
that account: `POST /api/quests/` answers **402** when the available balance does
not cover `payment_amount`, which is the correct refusal rather than a broken
request.

`--reference bruno-run` makes the credit idempotent, so re-running it does not
inflate the balance.

## Run order

The collection is stateful: tokens and ids are captured as it runs. The folder
`seq` values encode this order, so a plain `-r` run does the right thing.

1. `system/Health Check` — is the server up?
2. `auth/Register` — creates the caller, generates `email`/`phone`/`password`, captures `userId`
3. `auth/Login` — captures `accessToken` and `refreshToken`
4. `auth/Refresh Access Token` — replaces `accessToken`
5. `users/Read My Profile`
6. `users/Update My Profile`
7. `users/Register Second Account` — captures `otherUserId`
8. `users/Read Public Profile`
9. `users/List Users` — the paginated account list
10. `users/Login Second Account` — captures `secondAccessToken`
11. `quests/Login Verified Account` — captures `verifiedAccessToken` (needs `seed_verified_users`)
12. `quests/Publish Quest` — captures `questId`
13. `quests/Read My Quests`
14. `quests/Read One Quest`
15. `quests/Browse Guild` — runs as the second account, since the Guild excludes your own quests
16. `quests/Login Applicant One` — captures `applicantOneToken` (needs `seed_verified_users`)
17. `quests/Login Applicant Two` — captures `applicantTwoToken`
18. `quests/Apply to Quest` — moves the quest out of the Guild
19. `quests/Apply as Second Applicant` — so both decisions are exercisable
20. `quests/List Applicants` — captures the two application ids
21. `quests/Reject Applicant` — leaves the quest `applied`
22. `quests/Approve Applicant` — accepts the remaining candidate
23. `quests/Start Work` — `accepted` → `in_progress`
24. `quests/Complete Work` — `in_progress` → `completed`
25. `quests/Confirm Completion` — `completed` → `paid`
26. `quests/Publish Quest to Cancel` — a fresh quest, since the first is paid
27. `quests/Cancel Quest` — `open` → `cancelled`
28. `wallet/Read My Wallet` — a derived balance
29. `wallet/Read My Statement` — the entries behind it
30. `session/Logout` — **last**: it revokes both tokens

Logout lives in its own `session/` folder for exactly this reason. Inside `auth/`
it would have run before the `users/` folder and revoked the token those requests
need, which is a failure of the collection's ordering, not of the API.

Running `session/Logout` before the authenticated requests makes them answer 401
until `auth/Login` runs again. That is the endpoint working, not a broken request.

## Why step 7 registers a second account

`GET /api/users/{id}/` answers **404 for the caller's own id**, deliberately: the
public view is the only place another account's details can be read, and the
private view is the only place your own `email` and `phone_number` are readable.
Keeping one path to each means neither leaks through the other.

The consequence for a collection is that with a single account the public-profile
request has no id it can legally read:

| `otherUserId` | Response |
|---|---|
| the caller's own id | 404 |
| an id that does not exist (the all-zero default) | 404 |
| another account's id | 200 |

So `users/Register Second Account` is a **setup fixture**, not a product
endpoint: it calls the same `POST /api/auth/register/` as `auth/Register` and
captures the resulting id. It carries the `setup` tag, so it can be excluded:

```bash
# with the fixture: Read Public Profile asserts the 200 body
bunx @usebruno/cli@latest run -r --env questly

# without it: Read Public Profile asserts the documented 404 instead
bunx @usebruno/cli@latest run -r --env questly --exclude-tags=setup
```

Both runs pass. The public-profile request picks which of its two documented
outcomes to assert from a runtime flag the fixture sets, so excluding the fixture
never produces a false failure. Set `otherUserId` by hand instead and the fixture
becomes unnecessary — the request then returns 200 just the same.

## Expiry is a command, not an endpoint

A quest whose `expires_at` passes is closed by a management command, not by an
HTTP call:

```bash
cd backend
direnv exec . .venv/bin/python manage.py expire_quests --dry-run   # preview
direnv exec . .venv/bin/python manage.py expire_quests            # sweep
```

`open`, `applied`, `accepted` and `in_progress` quests expire; `completed` does
not, because the work is done and the Quest Giver still owes a confirmation.

Nothing schedules it. Until a cron entry or a worker exists, an overdue quest
stays visible in `scope=mine` at its old status and stays hidden from the Guild,
which is why the collection has no request for it.

## Base path and the trailing slash

Every route is mounted under `/api/` and **ends with a slash**. The slash is not
cosmetic: `APPEND_SLASH` can only redirect a `GET`, so a `POST` to
`/api/auth/login` (no slash) answers **500**, not a redirect. All requests here
include it.

## Response envelope

Success:

```json
{ "success": true, "message": "Login successful", "data": { } }
```

Validation or business failure:

```json
{ "success": false, "message": "Profile update failed", "errors": { "email": ["is read-only"] } }
```

`errors` is omitted when there is nothing field-specific to report, for example
`{"success": false, "message": "Invalid credentials"}`.

Authentication failures are the exception: they are raised by DRF's
authentication layer before any view runs, so they come back in DRF's own shape
and **not** in the envelope above.

```json
{ "detail": "Authentication credentials were not provided." }
```

That inconsistency is known and deliberate for now — a client must read `success`
on responses that have it and fall back to `detail` on 401s. Unifying them is a
cross-cutting change, tracked in `docs/` of the design set as the `{error: {code,
...}}` envelope.

## Environment variables

| Variable | Set by | Meaning |
|---|---|---|
| `baseUrl` | you | Server root, e.g. `http://127.0.0.1:8000` |
| `email`, `phone`, `password` | `auth/Register` | Generated per run; both identifiers are unique in the database |
| `userId` | `auth/Register`, `auth/Login` | The caller's own id |
| `accessToken`, `refreshToken` | `auth/Login`, `auth/Refresh` | Do not fill by hand |
| `otherUserId` | `users/Register Second Account` | A second account, for the public profile |
| `secondEmail`, `secondPhone` | `users/Register Second Account` | Generated per run |

## Where this differs from the design contract

The design set (`QUESTLY-API-CONTRACT-2026-001` v1.11, kept outside this
repository) is the authority for the intended product. This collection documents
what this build actually does, so the differences are listed rather than hidden:

| Area | Design contract | This build |
|---|---|---|
| Register response | 201 with user, wallet, and both tokens | 201 with the user only; call login next |
| Display name | `full_name` | `username` |
| Refresh | Rotates the pair; replay revokes the session | Returns `access` only; the refresh token is not rotated |
| Logout | `204`, no body, optional `all_devices` | `200`, requires the refresh token in the body |
| Session record | `Session` row + `sid` claim | No session table; revoked `jti`s in `RevokedToken` |
| Suspended account | Can log in and read, cannot write | Rejected at authentication |
| Error shape | `{"error": {code, message, details, request_id}}` with a closed code catalogue | `{success, message, errors}`; DRF `{detail}` on 401 |
| Password policy | 8–72 UTF-8 bytes, letter and digit, bcrypt 12 rounds | Minimum 8 characters, Django's default hasher |
| Profile photo | `photo` upload to S3, signed `photo_url` | Not implemented |
| Paths | No trailing slash | Trailing slash required |

## Not implemented, therefore not documented here

Rate limiting, identity verification (`E-05`…`E-10`), wallet and ledger, quests,
applications, work execution, chat, ratings, reports, notifications, gamification,
and every Admin endpoint. A request for any of them would answer 404.

## Verification

A newly registered account can browse and nothing else: publishing a quest and
applying to one both require `verification_status = verified`, and no HTTP path
set it before this. The review flow closes that gap.

```bash
cd backend
direnv exec . .venv/bin/python manage.py seed_admin
```

That creates `admin@questly.app` / `Password123!` with the `admin` role. There is
no HTTP path to becoming an admin — the first one comes from shell access, and
every later one from `manage.py set_role <email>`.

| Request | Who | What it does |
|---|---|---|
| `users/Submit Verification` | any account | opens a request; the account becomes `pending` |
| `users/Read My Verification` | that account | the latest request, identity number masked |
| `users/Verification Queue (forbidden)` | any account | **403** — proves the queue is closed |
| `users/Login Admin` | — | signs in as the seeded admin |
| `users/Verification Queue` | admin | the pending queue, oldest first, full identity number |
| `users/Approve Verification` | admin | the submission and the account both become verified |
| `users/Verification Approved` | that account | `verification_status` is now `verified` |

The account asks; only an admin decides. `verification_status` on `User` is a
projection of the newest submission rather than an independent field — two
sources of truth for "is this account verified" is how they disagree, and the
one that disagrees permissively is the one that lets an unverified account
publish.

Documents are out of scope: there is no object storage configured, and a base64
blob in a text column would be a worse answer than saying so.
