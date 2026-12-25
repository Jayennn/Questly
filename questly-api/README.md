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

All 123 requests and 393 tests pass against a clean database.

| Request | Endpoint | Auth | Success |
|---|---|---|---|
| `system/Health Check` | `GET /api/v1/health/` | none | 200 `{"status": "ok"}` |
| `system/Request ID Correlation` | `GET /api/v1/health/` | none, `X-Request-ID` sent | 200 with the id echoed |
| `system/Readiness Check` | `GET /api/v1/health/ready/` | none | 200 database + cache, or `503` naming the failing one |
| `auth/Register` | `POST /api/v1/auth/register/` | none | 201 `{email, verification_required: true}` |
| `auth/Register (duplicate username)` | `POST /api/v1/auth/register/` | none | 400 `VALIDATION_ERROR`, `details.username` |
| `auth/Register (invalid fields)` | `POST /api/v1/auth/register/` | none | 400 naming `phone_number` (local `0812…`) and `password` (no digit) |
| `auth/Login` | `POST /api/v1/auth/login/` | none | 200 user + token pair; 403 `EMAIL_NOT_VERIFIED` for an unverified account |
| `auth/Verify OTP` | `POST /api/v1/auth/verify-otp/` | none | 200 user + token pair (valid code), 400 `OTP_INVALID` / `OTP_EXPIRED` |
| `auth/Resend OTP` | `POST /api/v1/auth/resend-otp/` | none | 200 generic response, or 429 `OTP_COOLDOWN` |
| `auth/Refresh Access Token` | `POST /api/v1/auth/refresh/` | refresh token in body | 200 access token |
| `users/Read My Profile` | `GET /api/v1/users/me/` | bearer | 200 own profile |
| `users/Update My Profile` | `PATCH /api/v1/users/me/` | bearer | 200 own profile |
| `users/Upload Avatar` | `POST /api/v1/users/me/avatar/` | bearer, multipart | 200 profile with signed `photo_url` |
| `users/Remove Avatar` | `DELETE /api/v1/users/me/avatar/` | bearer | 200 profile with `photo_url: null` |
| `users/Deactivate Account (validation)` | `DELETE /api/v1/users/me/` | bearer | 400 without a password |
| `users/Register Second Account` | `POST /api/v1/auth/register/` | none | 201 second user |
| `users/Login Second Account` | `POST /api/v1/auth/login/` | none | 200 second token |
| `users/Read Public Profile` | `GET /api/v1/users/{id}/` | bearer | 200 public profile |
| `users/List Users` | `GET /api/v1/users/` | bearer | 200 paginated accounts |
| `users/Submit Verification` | `POST /api/v1/users/me/verification/` | bearer, multipart | 201 submission + document |
| `users/Read My Verification` | `GET /api/v1/users/me/verification/` | bearer | 200 submission |
| `users/Verification Queue (forbidden)` | `GET /api/v1/admin/verifications/` | bearer (user) | 403 |
| `users/Login Admin` | `POST /api/v1/auth/login/` | none | 200 admin token |
| `users/Verification Queue` | `GET /api/v1/admin/verifications/` | bearer (admin) | 200 queue |
| `users/Claim Verification` | `POST /api/v1/admin/verifications/{id}/claim/` | bearer (admin) | 200 lease |
| `users/Read Verification Detail` | `GET /api/v1/admin/verifications/{id}/` | bearer (admin + claim) | 200 full NIK |
| `users/Approve Verification` | `POST /api/v1/admin/verifications/{id}/approve/` | bearer (admin) | 200 approved |
| `users/Verification Approved` | `GET /api/v1/users/me/` | bearer | 200 verified profile |
| `users/Suspend User` | `POST /api/v1/admin/users/{id}/suspend/` | bearer (admin) | 200 suspended |
| `users/Suspended Login Is Refused` | `POST /api/v1/auth/login/` | none | 403 |
| `users/Lift Sanction` | `POST /api/v1/admin/users/{id}/sanction/lift/` | bearer (admin) | 200 active |
| `users/Audit Log` | `GET /api/v1/admin/audit-logs/` | bearer (admin) | 200 entries |
| `users/Admin List Users` | `GET /api/v1/admin/users/` | bearer (admin) | 200 paginated accounts with status |
| `users/Admin List Users (forbidden)` | `GET /api/v1/admin/users/` | bearer (user) | 403 |
| `reports/Publish Reportable Quest` | `POST /api/v1/quests/` | bearer, verified | 201 quest (setup) |
| `reports/Create Report` | `POST /api/v1/reports/` | bearer | 201 open report |
| `reports/Report a User` | `POST /api/v1/reports/` | bearer | 201 open report (setup) |
| `reports/Admin Report Queue` | `GET /api/v1/admin/reports/` | bearer (admin) | 200 queue + counts |
| `reports/Admin Report Detail` | `GET /api/v1/admin/reports/{id}/` | bearer (admin) | 200 report |
| `reports/Admin Forward Report` | `POST /api/v1/admin/reports/{id}/forward/` | bearer (admin) | 200 forwarded |
| `reports/Admin Reported Quests` | `GET /api/v1/admin/quests/reported/` | bearer (admin) | 200 grouped rows |
| `reports/Admin Quest Detail` | `GET /api/v1/admin/quests/{id}/` | bearer (admin) | 200 fuzzy location |
| `reports/Admin Delete Quest` | `DELETE /api/v1/admin/quests/{id}/` | bearer (admin) | 200 soft-deleted + refund |
| `reports/Admin Reported Users` | `GET /api/v1/admin/users/reported/` | bearer (admin) | 200 grouped rows |
| `reports/Admin User Moderation` | `GET /api/v1/admin/users/{id}/moderation/` | bearer (admin) | 200 account detail |
| `reports/Admin Reject Report` | `POST /api/v1/admin/reports/{id}/reject/` | bearer (admin) | 200 rejected |
| `quests/Login Verified Account` | `POST /api/v1/auth/login/` | none | 200 verified token |
| `quests/Login Applicant One` | `POST /api/v1/auth/login/` | none | 200 applicant token |
| `quests/Login Applicant Two` | `POST /api/v1/auth/login/` | none | 200 applicant token |
| `quests/Publish Quest` | `POST /api/v1/quests/` | bearer, verified | 201 quest |
| `quests/Read My Quests` | `GET /api/v1/quests/?scope=mine` | bearer | 200 own quests |
| `quests/Read Assigned Quests` | `GET /api/v1/quests/?scope=assigned` | bearer | 200 quests accepted for |
| `quests/Read One Quest` | `GET /api/v1/quests/{id}/` | bearer | 200 quest |
| `quests/Browse Guild` | `GET /api/v1/quests/` | bearer | 200 nearby quests |
| `quests/Apply to Quest` | `POST /api/v1/quests/{id}/apply/` | bearer, verified | 201 application |
| `quests/Apply as Second Applicant` | `POST /api/v1/quests/{id}/apply/` | bearer, verified | 201 second application |
| `quests/List Applicants` | `GET /api/v1/quests/{id}/applicants/` | bearer, quest giver | 200 applicants |
| `quests/Reject Applicant` | `POST /api/v1/quests/{id}/reject/` | bearer, quest giver | 200 |
| `quests/Approve Applicant` | `POST /api/v1/quests/{id}/approve/` | bearer, quest giver | 200 |
| `quests/Start Work` | `POST /api/v1/quests/{id}/start/` | bearer, accepted adventurer | 200 |
| `quests/Upload Evidence` | `POST /api/v1/quests/{id}/evidence/` | bearer, accepted adventurer, multipart | 201 evidence + signed URL |
| `quests/Read Evidence` | `GET /api/v1/quests/{id}/evidence/` | bearer, participant | 200 photos, each a signed URL |
| `quests/Read Evidence (forbidden)` | `GET /api/v1/quests/{id}/evidence/` | bearer (applicant, not assigned) | 403 |
| `quests/Complete Work` | `POST /api/v1/quests/{id}/complete/` | bearer, accepted adventurer | 200 |
| `quests/Confirm Completion` | `POST /api/v1/quests/{id}/confirm/` | bearer, quest giver | 200 |
| `quests/Leave a Tip` | `POST /api/v1/quests/{id}/tip/` | bearer, quest giver, `Idempotency-Key` | 200 receipt |
| `quests/Submit Rating` | `POST /api/v1/quests/{id}/rating/` | bearer, participant | 201 rating |
| `quests/Read Ratings` | `GET /api/v1/quests/{id}/ratings/` | bearer, participant | 200 bounded array |
| `quests/Publish Quest to Cancel` | `POST /api/v1/quests/` | bearer, verified | 201 quest |
| `quests/Publish Quest to Withdraw From` | `POST /api/v1/quests/` | bearer, verified | 201 quest (setup) |
| `quests/Apply to Withdraw Quest` | `POST /api/v1/quests/{id}/apply/` | bearer, verified | 201 application (setup) |
| `quests/Approve Applicant to Withdraw` | `POST /api/v1/quests/{id}/approve/` | bearer, quest giver | 200 (setup) |
| `quests/Send Chat Message` | `POST /api/v1/quests/{id}/chat/` | bearer, giver | 201 message and sequence |
| `quests/Read Chat Message` | `GET /api/v1/quests/{id}/chat/?mark_read=true` | bearer, assigned Adventurer | 200 page with a receipt |
| `quests/Poll Chat Receipts` | `GET /api/v1/quests/{id}/chat/?after_seq={seq}` | bearer, giver | 200 receipt update |
| `quests/Admin Remove Chat Message` | `DELETE /api/v1/admin/chat/{messageId}/` | bearer, admin | 200 tombstone |
| `quests/Withdraw Application` | `POST /api/v1/quests/{id}/application/cancel/` | bearer, assigned adventurer | 200 quest reopened |
| `quests/List Closed Chats` | `GET /api/v1/quests/{id}/chat/history/` | bearer, giver | 200 read-only history |
| `quests/Cancel the Reopened Quest` | `POST /api/v1/quests/{id}/cancel/` | bearer, quest giver | 200 cancelled |
| `quests/Cancel Quest` | `POST /api/v1/quests/{id}/cancel/` | bearer, quest giver | 200 |
| `quests/Admin Remove Evidence` | `POST /api/v1/quests/{id}/evidence/{evidence_id}/remove/` | bearer (admin) | 200 removed, object deleted |
| `wallet/Read My Wallet` | `GET /api/v1/wallet/` | bearer | 200 balance |
| `wallet/Read My Statement` | `GET /api/v1/wallet/transactions/` | bearer | 200 entries |
| `wallet/Create Top-Up` | `POST /api/v1/wallet/top-ups/` | bearer | 201 pending top-up |
| `wallet/Read Top-Up` | `GET /api/v1/wallet/top-ups/{id}/` | bearer | 200 top-up |
| `wallet/Create Bank Account` | `POST /api/v1/wallet/bank-accounts/` | bearer, verified | 201 saved account |
| `wallet/List Bank Accounts` | `GET /api/v1/wallet/bank-accounts/` | bearer | 200 saved accounts |
| `wallet/List Banks` | `GET /api/v1/wallet/banks/` | bearer | 200 conventional banks, no e-wallets |
| `wallet/Save Bank Account Again` | `POST /api/v1/wallet/bank-accounts/` | bearer, verified | 409 already saved |
| `wallet/Set Default Bank Account` | `PATCH /api/v1/wallet/bank-accounts/{id}/default/` | bearer | 200 flag on, idempotent |
| `wallet/Create Withdrawal` | `POST /api/v1/wallet/withdrawals/` | bearer, verified | 201 created |
| `wallet/Retry Withdrawal` | `POST /api/v1/wallet/withdrawals/` | bearer, verified | 200 same row, nothing new |
| `wallet/Read Withdrawal` | `GET /api/v1/wallet/withdrawals/{id}/` | bearer | 200 withdrawal |
| `wallet/Simulate Withdrawal` | `POST /api/v1/wallet/withdrawals/{id}/simulate/` | bearer | 200 succeeded |
| `wallet/Delete Bank Account` | `DELETE /api/v1/wallet/bank-accounts/{id}/` | bearer | 200 removed |
| `wallet/Bank Accounts After Delete` | `GET /api/v1/wallet/bank-accounts/` | bearer | 200 without it |
| `wallet/Clear Default Bank Account` | `PATCH /api/v1/wallet/bank-accounts/{id}/default/` | bearer | 200 flag off, account kept |
| `wallet/Withdrawal Inline Destination Refused` | `POST /api/v1/wallet/withdrawals/` | bearer | 400 |
| `wallet/List Withdrawals` | `GET /api/v1/wallet/withdrawals/` | bearer | 200 own payouts |
| `wallet/List Withdrawals (unauthenticated)` | `GET /api/v1/wallet/withdrawals/` | none | 401 |
| `wallet/Admin Withdrawals` | `GET /api/v1/admin/withdrawals/` | bearer (admin) | 200 queue |
| `wallet/Admin Withdrawals (processing)` | `GET /api/v1/admin/withdrawals/` | bearer (admin) | 200, every row `processing` with an age |
| `wallet/Admin Withdrawals (forbidden)` | `GET /api/v1/admin/withdrawals/` | bearer (user) | 403 |
| `wallet/Admin Reconcile (forbidden)` | `POST /api/v1/admin/withdrawals/{id}/reconcile/` | bearer (user) | 403 |
| `wallet/Create Bank Account for Reconcile` | `POST /api/v1/wallet/bank-accounts/` | bearer, verified | 201 saved account (setup) |
| `wallet/Create Reconcile Candidate` | `POST /api/v1/wallet/withdrawals/` | bearer, verified | 201 created (setup) |
| `wallet/Admin Reconcile Withdrawal` | `POST /api/v1/admin/withdrawals/{id}/reconcile/` | bearer (admin) | 200 resolved + refunded |
| `wallet/Admin Audit Log (reconciliation)` | `GET /api/v1/admin/audit-logs/?action=withdrawal_reconciled` | bearer (admin) | 200 the decision |
| `gamification/My Gamification` | `GET /api/v1/gamification/me/` | bearer | 200 xp, level, trust |
| `gamification/Leaderboard` | `GET /api/v1/gamification/leaderboard/` | bearer | 200 ranked rows |
| `session/Logout` | `POST /api/v1/auth/logout/` | bearer + refresh token in body | 200 |
| `notifications/Login Notification Owner` | `POST /api/v1/auth/login/` | none | 200 owner token (setup) |
| `notifications/Seed Quest` | `POST /api/v1/quests/` | bearer, verified | 201 quest (setup) |
| `notifications/Login Applicant` | `POST /api/v1/auth/login/` | none | 200 applicant token (setup) |
| `notifications/Seed Application` | `POST /api/v1/quests/{id}/apply/` | bearer, verified | 201 — emits `new_application` |
| `notifications/List My Notifications` | `GET /api/v1/notifications/` | bearer | 200 rows, `next_cursor`, `has_more`, `latest_seq`, `unread_count` |
| `notifications/List Unread Only` | `GET /api/v1/notifications/?unread_only=true` | bearer | 200 every row unread |
| `notifications/List By Type` | `GET /api/v1/notifications/?type=new_application` | bearer | 200 filtered |
| `notifications/List After Seq` | `GET /api/v1/notifications/?after_seq={seq}` | bearer | 200 only newer rows |
| `notifications/Mark One Read` | `POST /api/v1/notifications/{id}/read/` | bearer | 200 `read_at`, badge -1 |
| `notifications/Mark One Read Again` | `POST /api/v1/notifications/{id}/read/` | bearer | 200 same `read_at` |
| `notifications/Another User Cannot Mark It Read` | `POST /api/v1/notifications/{id}/read/` | bearer (other user) | 404 `RESOURCE_NOT_FOUND` |
| `notifications/Applicant Has No Self-Notification` | `GET /api/v1/notifications/` | bearer (applicant) | 200 no `new_application` for their own apply |
| `notifications/Register Device` | `POST /api/v1/devices/` | bearer | 201 device |
| `notifications/Register Device Again` | `POST /api/v1/devices/` | bearer | 201 same row |
| `notifications/Register Device With A Bad Token` | `POST /api/v1/devices/` | bearer | 400 `VALIDATION_ERROR` |
| `notifications/Register Device With A Bad Platform` | `POST /api/v1/devices/` | bearer | 400 `VALIDATION_ERROR` |
| `notifications/Another User Cannot Remove The Device` | `DELETE /api/v1/devices/{token}/` | bearer (other user) | 404 |
| `notifications/Remove Device` | `DELETE /api/v1/devices/{token}/` | bearer | 204 |
| `notifications/Remove Device Again` | `DELETE /api/v1/devices/{token}/` | bearer | 404 |
| `notifications/Mark All Read` | `POST /api/v1/notifications/read-all/` | bearer | 200 `marked_read`, badge 0 |
| `notifications/List After Mark All` | `GET /api/v1/notifications/` | bearer | 200 `unread_count` 0 |
| `notifications/List Notifications Unauthenticated` | `GET /api/v1/notifications/` | none | 401 |

## Prerequisites

Four things must be true before the collection will pass, because publishing a
quest holds escrow and completing one uploads a photo:

```bash
cd backend
direnv exec . .venv/bin/python manage.py migrate
direnv exec . .venv/bin/python manage.py seed_verified_users
direnv exec . .venv/bin/python manage.py seed_admin
direnv exec . .venv/bin/python manage.py credit_wallet alex.verified@questly.app 1000000 --reference bruno-funding
```

`migrate` is not only the schema: it creates the `questly_cache` table the
throttle counters live in. Without it every throttled request answers `500` on
the first write.

**Object storage must be reachable, with all three buckets.** `quests/Upload Evidence`
puts a real photo in `EVIDENCE_BUCKET_NAME`, `users/Upload Avatar` puts one in
`AVATAR_BUCKET_NAME`, and the admin verification requests read a document from
`KTP_BUCKET_NAME`; an absent bucket answers `503 STORAGE_UNAVAILABLE`. Locally
`docker compose up -d minio minio-init` creates all three (see `deploy/README.md`).

**Each run spends money.** The confirmed quest's payment goes to the Adventurer
and the platform, and the tip adds 5 000, so 55 000 leaves the Quest Giver per run and does not come
back. A collection run that answers **402** on `quests/Publish Quest to Cancel`
is out of funds, not broken — credit more with a fresh `--reference`.

The first seeds the verified roster the quest requests run as. The second funds
that account: `POST /api/v1/quests/` answers **402** when the available balance does
not cover `payment_amount`, which is the correct refusal rather than a broken
request.

`--reference bruno-run` makes the credit idempotent, so re-running it does not
inflate the balance.

## Run order

The collection is stateful: tokens and ids are captured as it runs. The folder
`seq` values encode this order, so a plain `-r` run does the right thing.

1. `system/Health Check` — is the server up? Then `system/Readiness Check` for its dependencies, and `system/Request ID Correlation` for the log id.
2. `auth/Register` — creates the caller, generates `email`/`phone`/`password`, captures `userId`. `auth/Register (duplicate username)` follows it: the same name in another case, a fresh email and phone, expecting `400` with `details.username` and no account. `auth/Register (invalid fields)` sends a local-format phone number and a password with no digit, expecting both fields named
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
24. `quests/Upload Evidence` — the photo E-34 requires, uploaded as the Adventurer
25. `quests/Read Evidence` — the listing, one short-lived signed URL per row
26. `quests/Read Evidence (forbidden)` — an applicant who is not the Adventurer gets `403`
27. `quests/Complete Work` — `in_progress` → `completed`; refused without evidence
28. `quests/Confirm Completion` — `completed` → `paid`, the escrow release
29. `quests/Submit Rating` — the Adventurer rates the Quest Giver on the paid quest
30. `quests/Read Ratings` — the bounded array, both directions
31. `gamification/My Gamification` — XP, level and the Trust Score components
32. `gamification/Leaderboard` — the current week
33. `quests/Publish Quest to Withdraw From` — a fresh quest (setup)
34. `quests/Apply to Withdraw Quest` — applicant one applies (setup)
35. `quests/Approve Applicant to Withdraw` — creates the live assignment (setup)
    - `quests/Send Chat Message` captures `chatConversationId`, `chatMessageId` and `chatSeq` on `withdrawQuestId`.
    - `quests/Read Chat Message` runs as applicant one, then `quests/Poll Chat Receipts` reads the update as the giver.
    - `quests/Admin Remove Chat Message` uses `adminAccessToken` from `users/Login Admin`.
36. `quests/Withdraw Application` — `accepted` → `open`, application `withdrawn`
    - `quests/List Closed Chats` checks that the giver's archive contains the same conversation.
37. `quests/Cancel the Reopened Quest` — proves the reopen is real, and refunds
38. `quests/Publish Quest to Cancel` — a fresh quest, since the first is paid
39. `quests/Cancel Quest` — `open` → `cancelled`
40. `quests/Read Assigned Quests` — the Adventurer's side of the history, after the payouts
41. `quests/Admin Remove Evidence` — the moderator path, on the paid quest's photo
    - `quests/Leave a Tip` — send Rp5.000 on the original paid quest and repeat to verify replay
42. `wallet/Read My Wallet` — a derived balance
43. `wallet/Read My Statement` — the entries behind it
44. `session/Logout` — **last**: it revokes both tokens

The notifications folder runs last. Its 22 requests log in their own tokens, so
it does not matter whether `session/Logout` has already revoked the tokens the
earlier folders used. It seeds one quest and one application so the read and
mark-read assertions always have a notification to work on, then walks the
contract: list (shape, ordering, counts), `unread_only`, `type`, `after_seq`, mark
one read and mark it again (idempotent), another account's `404`, the applicant
proving they were not notified about their own apply, device registration
(create, re-register, two validation refusals, a cross-account `404`, `204`, then
`404`), and finally mark-all plus a re-read that shows the badge stayed at zero.

The sanction requests run in the `users/` folder (steps 14-17 in that folder's
own ordering), against the second account. They must run after
`users/Login Admin` — the suspension is an admin action — and the lifted sanction
restores the account so the rest of the run is unaffected. `users/Suspended Login
Is Refused` sits between them and asserts the suspension actually bites.

The wallet folder's own ordering carries the payout chain, including the one
route there that moves money on an operator's decision: a withdrawal is created
and simulated (steps 8-11), the admin queue reads it (17-19), and steps 20-24
create a second payout the gateway never answers, refuse reconciliation to an
ordinary account, resolve it as `failed` with a provider reference and a reason,
and read the audit entry that recorded the decision. Steps 25-27 then exercise
the default flag both ways on the account step 21 created (clear, set again), so
the pair cannot disturb the payout chain, and read the bank directory the form's
picker uses.

The directory requests follow the audit log, at the end of that folder:
`users/Admin List Users` reads `GET /admin/users/` as the admin and checks that a
row carries the status the filter selects on, and `users/Admin List Users
(forbidden)` reads the same path as the ordinary account and expects `403`. The
filter assertion needs the verification flow to have run, which is why they sit
last — the caller is verified by then and the second account is not, so the two
make a filter that can be seen to include one and exclude the other.

Logout lives in its own `session/` folder for exactly this reason. Inside `auth/`
it would have run before the `users/` folder and revoked the token those requests
need, which is a failure of the collection's ordering, not of the API.

Running `session/Logout` before the authenticated requests makes them answer 401
until `auth/Login` runs again. That is the endpoint working, not a broken request.

## Why step 7 registers a second account

`GET /api/v1/users/{id}/` answers **404 for the caller's own id**, deliberately: the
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
endpoint: it calls the same `POST /api/v1/auth/register/` as `auth/Register` and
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

One exception, from the contract's T13-before-T14 ordering: an `accepted` quest
whose **start window** has also closed is skipped here and left to
`manage.py expire_assignments`, which records the application as `timed_out`
rather than `expired`. Both sweeps check it, so running either one alone — or
both in any order — gives the same outcome.

`manage.py sweep` runs this on a timer — see "Scheduling" below. Until the timer
is installed, an overdue quest stays visible in `scope=mine` at its old status and
stays hidden from the Guild, which is why the collection has no request for it.

## Sanctions and the audit log

`account_status` was enforced by authentication and by the apply gate from the
start, and **no HTTP path could set it** — a ban the product checked for and could
never reach. Three endpoints close that, and they are deliberately three rather
than one "set account_status", because each has different consequences for the
account's quests and escrow.

| Endpoint | Effect |
|---|---|
| `POST /api/v1/admin/users/{id}/suspend/` | `active` → `suspended`; quests and escrow untouched |
| `POST /api/v1/admin/users/{id}/ban/` | `active`/`suspended` → `banned`; the account's obligations are resolved |
| `POST /api/v1/admin/users/{id}/sanction/lift/` | → `active`; `verification_status` untouched |
| `manage.py expire_sanctions` | restores a suspension whose period ran out |

**A suspension touches no money.** It is reversible, so cancelling the user's open
quests would refund escrow and erase standing for a decision an Admin may reverse
tomorrow. The quests simply stop moving.

**A ban resolves everything other people are waiting on**, in one transaction:

- open and applied quests the user owns → `cancelled`, escrow refunded in full
- assignments the user holds as the Adventurer → `cancelled_by_admin`, and the
  quest reopens or expires by its deadline through the same transition a timeout
  uses
- pending applications elsewhere → `cancelled_by_admin`, so the applicant never
  occupies a slot a Quest Giver could accept

The Adventurer's completion rate is **not** reduced by a ban: `cancelled_by_admin`
is not `withdrawn` or `timed_out`, because the Adventurer did not choose to leave.

Balances are never confiscated. A banned account keeps its ledger and its money;
it cannot authenticate to move it.

**A lift is not a verification.** It restores `account_status` only, which is why
the request must carry `confirm_verified: true` — the Admin is asked to
acknowledge that an unverified account still cannot transact.

`GET /api/v1/admin/audit-logs/` is append-only and filterable by actor, action,
object type and object. Events with no human behind them — a sweep, a callback —
name `system` in the `actor` block.

The catalogue is the contract's `audit_action` **minus** the values whose writers
do not exist in this build (quest and message deletion, reports, KTP access, the
review claim, the withdrawal submit/reconcile pair). That subtraction is
deliberate: a filter value nothing writes returns an empty page, and an Admin
reads it as "this never happened" — the same lie as the contract's R-17 defect,
in the other direction. Every declared value has a writer and a test, and
`apps/audit/tests/test_audit.py::WritersTests` fails if one loses its writer.

What is audited today: escrow held, released and refunded; withdrawal reserved,
settled and failed; assignment cancelled (all three routes — Adventurer cancel,
timeout, ban); verification approved and rejected; and the three sanction
actions.

## Identity verification: the review process

`account_status` and `verification_status` are separate, and a verification
decision writes only the second. What the reviewer decides is now recorded:

| Endpoint | Who | What |
|---|---|---|
| `POST /api/v1/users/me/verification/` | account | submit a legal name + NIK (3/day) |
| `GET /api/v1/users/me/verification/` | account | latest submission, NIK masked, plus `retention` |
| `GET /api/v1/admin/verifications/` | admin | the queue — **no identity number**, no document |
| `POST /api/v1/admin/verifications/{id}/claim/` | admin | take an exclusive, expiring lease |
| `GET /api/v1/admin/verifications/{id}/` | admin **with the claim** | full NIK, `retention` |
| `POST …/approve/` | admin | `name_matches_document` required, must be `true` |
| `POST …/reject/` | admin | reason required; the name check may stay unanswered |

**The claim is the authorization.** The queue listing carries no national ID, so
it cannot be scraped in one request; the number is in the detail read, and that
read refuses an Admin who does not hold the claim. The claim is a *lease* —
`REVIEW_CLAIM_TTL_MINUTES` (30) — so an Admin who closes the tab cannot strand a
submission, and the same Admin calling again renews rather than duplicates.

**`name_matches_document` is required to approve, and required to be `true`.**
This build stores no document yet, so the flag is the reviewer's assertion that
the typed legal name is the name on the identity — and it is what the withdrawal's
name-match rule rests on. Approving with `false` answers `400` rather than storing
a check that failed. A *rejection* may leave it `null`: a blurred photograph means
nobody compared the names, and the flag must not claim they did.

**An undecided submission expires.** `manage.py sweep` expires a submission older
than twice `PENDING_MAX_AGE_HOURS` (so 14 days by default) and returns the account
to `unverified`. Without that the account sits at `pending_review` forever, and
`pending_review` can neither publish nor withdraw — a lock with no key.

### Retention, and why it is five years

`retention_until` is written at the decision: `KTP_RETENTION_YEARS` (5) from then.
A decision never deletes the document — that is the contract's
`retain_after_decision` — but the period is stated, and the deadline is stored so
a purge job is one cron entry away rather than a schema change.

The number is not arbitrary:

| Instrument | What it says |
|---|---|
| UU 8/2010 Pasal 21(2) | reporting parties keep identity records **at least 5 years** from the end of the business relationship |
| POJK 8/2023 Pasal 63(1)(a) | financial service providers keep customer documents **at least 5 years** |
| UU 27/2022 (PDP) Pasal 21 | the privacy notice must state the **retention period** |
| UU 27/2022 Pasal 43 | personal data **must be deleted** once no longer needed for its purpose |

Questly is not enumerated in UU 8/2010 Pasal 17, so the five-year floor does not
bind it directly — but it would if the platform is ever treated as a payment
service provider, and indefinite retention satisfies neither PDP obligation. Five
years is the shortest period that satisfies all three readings. The implementing
PP and the supervisory body are still not in place as of early 2026, so this is a
compliance-by-design choice rather than an enforced one.

### The document

`POST /api/v1/users/me/verification/` is now `multipart/form-data` and carries the
image. The procedure is the contract's §3.11, and the order is the guarantee:

1. **Validate the bytes** — format, size and dimensions **from the decoded
   image**, never from the declared content type. A client can claim `image/png`
   for anything, so `Pillow` opens it and the pixels decide. GIF and everything
   else outside JPEG/PNG/WebP is `415`.
2. **Re-encode to strip metadata.** A photograph of an identity card can carry
   GPS coordinates, and an identity document that says where its holder lives is
   worse than the one that was asked for. The stored bytes are a fresh encode of
   the pixels, not the upload.
3. **Write the object** under a server-generated key
   (`ktp/<user>/<submission>.jpg`), never a client filename.
4. **Commit the row.** If it fails, the object is deleted here *and* by the
   orphan sweep — the sweep is the safety net, not the plan.

The bucket is private, and nothing in the configuration can make it otherwise: no
ACL is set on upload, no custom domain, and every read is a presigned URL valid
for `PRESIGNED_URL_TTL_SECONDS` (600). Verified against a store that enforces it:
the signed URL answers `200 image/jpeg`, the same path without its query string
answers `403`, and a signature with one character changed answers `403`.

**The retention deadline is kept.** `retention_until` is set at the decision, and
`manage.py purge_expired_documents` deletes the image when it passes — the row
survives, `document_state` becomes `purged`, and `ktp_document_purged` is written. The URL is issued only to the Admin holding
the review claim, and every issuance writes `ktp_document_viewed` — the fact, never
the URL, because a signed URL is a bearer token for one identity document.

The submitter never receives the key or a URL: a submission response carries the
metadata and a masked number, nothing that reads the document.

**The fixture in the collection is synthetic** — a grey card with no number, no
name and no photograph — so no real identity document is committed to this
repository.

## Reports and moderation

A report is filed by anyone and decided by an Admin. Two rules shape the whole
surface:

**A target may only be reported by someone who could already see it.** A quest is
visible when it is `open`, or the caller owns it, or the caller applied. Anything
else answers `404`, not `403` — otherwise the report form is an existence oracle:
POST a UUID, learn from the status whether it is real.

**A decision resolves a report only when the decision names it.** An Admin may act
on their own observation, and that decision resolves no report. A decision naming
a report must target the same object, or `409`. Anything looser lets one Admin
close another's report by acting on something else (the contract's R-12).

| Endpoint | Who | What |
|---|---|---|
| `POST /api/v1/reports/` | any authenticated account | file a report |
| `GET /api/v1/admin/reports/` | admin | the queue, with per-status counts |
| `GET /api/v1/admin/reports/{id}/` | admin | one report, reporter history, decisions |
| `POST /api/v1/admin/reports/{id}/forward/` | admin | route it to the flow that can decide |
| `POST /api/v1/admin/reports/{id}/reject/` | admin | judge it unfounded |
| `GET /api/v1/admin/quests/reported/` | admin | quests with live reports, grouped |
| `GET /api/v1/admin/quests/{id}/` | admin | one quest, fuzzy location, deletable? |
| `DELETE /api/v1/admin/quests/{id}/` | admin | soft-delete, refund only if it still holds |
| `GET /api/v1/admin/users/reported/` | admin | accounts with live reports, grouped |
| `GET /api/v1/admin/users/{id}/moderation/` | admin | one account, for judging a report |

**Queues are grouped by target, not by report.** Three reports on one quest are
one row with `report_count: 3`; a queue listing each report separately makes an
Admin read the same quest three times.

**`status_counts` ignores the status filter.** The page is filtered, the counts
are not — that is what lets each dashboard tab show its own badge without four
more calls.

### Quest deletion

Deletable: `open`, `applied`, `cancelled`, `expired`. Refused: `accepted`,
`in_progress`, `completed`, `paid`.

**The refund is driven by the hold's status, never by the act of deletion.** A
`cancelled` or `expired` quest has already refunded; deleting it moves no money
and reports `refunded_to: null`. An earlier draft of the contract refunded
unconditionally, which would have created money (R-11). There is a test asserting
the balance is unchanged in exactly that case.

Deletion is **soft**: `deleted_at`, `deleted_by` and `deletion_reason` are set and
the row is kept, so ledger references do not dangle and the financial history
survives. Every read honours it through the model's default manager, which
excludes deleted rows; the moderation endpoints opt out with `all_objects`,
because a report outlives the quest it is about.

A repeat call is not an error: `200` with the original outcome and
`idempotent_replay: true`, because an Admin who double-clicks must not see a
failure and must never cause a second refund.

A refused deletion is audited as `quest_delete_refused` — **outside** the
transaction that refuses it, because an audit row written inside the block that
raised would be rolled back with it, leaving a refusal nobody can see.

### Two tables, two questions

Every decision writes both a `MODERATION_ACTION` and an `AUDIT_LOG` row, and they
are not redundant: the audit log answers "what happened, in order" and the
moderation action answers "what was decided about this report or account", which
is what E-43 and E-58 list beside the thing it is about. A test walks the source
tree and fails if a declared action or decision type loses its writer — the
contract records the opposite defect (events written but unfilterable, R-17), and
an unfilterable event and an unwritten filter are the same lie told two ways.

### What an Admin never receives

- **A precise coordinate.** The quest detail returns the fuzzy block any
  authenticated viewer gets, plus a note saying why. Moderation needs to know
  where a quest is in the aggregate, not to stand at the door.
- **A KTP image**, except through the review-claim path.
- **A ledger.** The user detail carries two derived totals so an Admin can see
  that a refund exists, not so balances can be browsed.

## Scheduling: the sweeps are commands, the timer is deployment

Every deadline in the product is enforced by a sweep, and a sweep nobody runs is a
deadline that is advisory. One command runs all of them, in the order the contract
requires:

```bash
cd backend
direnv exec . .venv/bin/python manage.py sweep --dry-run   # counts, changes nothing
direnv exec . .venv/bin/python manage.py sweep
```

| Step | Transition | Command it wraps |
|---|---|---|
| 1 | `accepted` → `open`/`expired` (T13) | `expire_assignments` |
| 2 | deadline → `expired` (T10, T14) | `expire_quests` |
| 3 | `completed` → `paid` (T9) | `auto_release` |
| 4 | `suspended` → `active` | `expire_sanctions` |

**The order is a rule, not a convenience.** T13 runs before T14 so a quest that
was accepted and never started records `timed_out` rather than `expired` — the two
mean different things to the Adventurer's completion rate. Both sweeps also guard
against each other, so either order gives the same answer; running them in the
documented order means the guards are a safety net rather than the mechanism.

Each step runs in its own try block. A stuck auto-release must not prevent a quest
from expiring and refunding its escrow, so a failure is logged and the sweep
continues.

**Gateway reconciliation is not in the sweep.** `reconcile_top_ups` and
`reconcile_withdrawals` make outbound calls, and a gateway outage must not be able
to delay a quest from expiring. They have their own unit and a slower cadence.

`deploy/` carries both schedules — systemd timers and a cron file — and
`SWEEP_INTERVAL_MINUTES` / `RECONCILE_INTERVAL_MINUTES` in the settings are the
source of truth the timers must match. A test asserts they do.

## Ending an assignment before it finishes

Two ways an accepted assignment ends without the work being done, and both answer
the same question — does the quest reopen, or expire?

| Trigger | Who | Application becomes |
|---|---|---|
| `POST /api/v1/quests/{id}/application/cancel/` (E-30) | the assigned Adventurer | `withdrawn` |
| `manage.py expire_assignments` (T13) | the clock, once `start_by + ASSIGNMENT_START_GRACE_HOURS` has passed | `timed_out` |

Both call one function, `_close_assignment`, because they differ only in who
decided. Reopening also clears `accepted_at` and `started_at`: those describe the
status the quest is in, and a client reading `accepted_at` on an `open` quest
would be told an assignment exists when it does not. The acceptance itself
survives on the application row's `decided_at`. The branch is the same for both: if `expires_at` is still ahead the
quest returns to `open` and the escrow hold stays `held` — the hold belongs to
the quest, so the next Adventurer inherits it and nobody is asked to fund the
same quest twice. If the deadline has passed the quest expires and the hold is
refunded in full with no commission.

The application status is what distinguishes them, and it matters: both count
against the Adventurer's completion rate, but `timed_out` says "never started"
while `withdrawn` says "walked away", and a support question about a low Trust
Score needs that difference.

**The two sweeps cannot disagree.** An `accepted` quest whose start window has
also closed is skipped by `expire_quests`, so T13 owns that row and records
`timed_out` rather than `expired`. Run them in either order, or only one of them,
and the outcome is the same — the collection proves the withdraw path, and the
tests prove the ordering.

`expire_assignments --dry-run` lists what it would do without moving anything.

The collection exercises the withdraw path end to end on its own quest
(`Withdraw Application`), then cancels the reopened quest (`Cancel the Reopened
Quest`) — which is both the proof that the reopen is genuine and the refund that
returns the escrow, so a full run costs nothing for that flow.

## Auto-release is a command too

A `completed` quest waits for the Quest Giver, and a payer who stops answering
must not leave the Adventurer's money in escrow forever. After
`AUTO_RELEASE_HOURS` (24 by default) the platform confirms on their behalf:

```bash
cd backend
direnv exec . .venv/bin/python manage.py auto_release --dry-run
direnv exec . .venv/bin/python manage.py auto_release
```

The deadline is written onto the quest when it is completed
(`confirmation_deadline_at`), not recomputed at sweep time, so changing the
configured window cannot move a promise already made. `POST /api/v1/quests/{id}/complete/`
returns that deadline as `confirmation_deadline`, which is why
`quests/Complete Work` asserts it: the block is the client's only way to know
when the platform will step in without hard-coding 24 hours.

`AUTO_RELEASE_ENABLED=false` turns the sweep off for a deployment where
confirmation must be strictly manual. The sweep then pays nothing, no deadline is
written, and `confirmation_deadline.auto_release_enabled` reports `false` — so the
API never promises a release the worker will not perform. A quest completed while
the sweep was off is never paid out retroactively.

The payout is the same one `POST /api/v1/quests/{id}/confirm/` makes — both call
`_release_and_pay` — so the Adventurer's net and the platform's commission come
out identical either way. A quest the giver confirmed first is already `paid` and
is skipped; re-running the sweep is a no-op. A quest that fails to release is
logged and left `completed` so the next run retries it, rather than stopping the
rest of the batch.

`manage.py sweep` runs this on a timer, when `AUTO_RELEASE_ENABLED` is on.

## Completion evidence (E-34 / E-35)

`POST /api/v1/quests/{id}/evidence/` stores a photo of the finished work, and
`GET` on the same path lists it. The photo is what `complete/` is allowed to act
on: a quest with no evidence answers `409 EVIDENCE_REQUIRED`, so the Quest Giver
is never asked to release escrow against the Adventurer's word alone. A `removed`
item does not count — removing the proof cannot leave a completable quest with
nothing to show.

| Rule | Value |
|---|---|
| Who may upload | the assigned Adventurer, while the quest is `in_progress` |
| Who may read | the Quest Giver, the assigned Adventurer, an Admin; anyone else gets `403 EVIDENCE_FORBIDDEN` |
| Formats | JPEG, PNG, WebP, decided from the decoded bytes |
| Max size | `EVIDENCE_MAX_BYTES`, 8 MB |
| Min dimensions | `EVIDENCE_MIN_WIDTH` x `EVIDENCE_MIN_HEIGHT`, 320x240 |
| Max items | `EVIDENCE_MAX_ITEMS`, 5 |

The format is read from what Pillow decodes, not from the declared
`Content-Type` or the filename, and the image is re-encoded on the way in. That is
what strips EXIF: a photo of a doorstep must not carry the coordinates of the
doorstep.

**Storage is a separate bucket.** `EvidenceStorage` reads
`EVIDENCE_BUCKET_NAME`, and the tests create it as its own bucket, not a prefix of
the KTP one. A prefix is a naming convention; a bucket is a policy, and an IAM
principal scoped to one cannot read the other.

**Moderation is a seam, and this build says so.** `EvidenceModerator` is the
interface, `LocalModerator` the shipped implementation — deterministic and
offline, it flags an image too coarse to show work and approves the rest. There is
no automated content classification. A flagged photo is still stored and still
shown to the participants, because a person is the judge.

**Removal is an Admin action with a reason.**
`POST /api/v1/quests/{id}/evidence/{evidence_id}/remove/` deletes the object as
well as marking the row, so it stops being reachable rather than merely being
hidden, and it is audited as `quest_evidence_removed` with the reason. The reason
is required (10–300 characters) because this is an action against a participant's
material. A removed item does not count toward completion, and the listing stops
serving it.

**Reads are signed URLs, never keys.** Each row carries a short-lived presigned
URL (`PRESIGNED_URL_TTL_SECONDS`, ten minutes) and its expiry. Re-reading issues a
new one, which is why the screen refetches rather than caching the link.

## Base path, the version, and the trailing slash

Every route is mounted under **`/api/v1/`** and **ends with a slash**. The slash
is not cosmetic: `APPEND_SLASH` can only redirect a `GET`, so a `POST` to
`/api/v1/auth/login` (no slash) answers **500**, not a redirect. All requests
here include it.

The version is in the path, not a header: it is visible in a log line, a Bruno
request and a `curl` command, where a header is not — and a client that forgets a
header silently receives v1 rather than an error.

**There is no unversioned route.** `/api/users/me/` answers `404`, not a
redirect and not a copy of the v1 response. A dual mount is how a version scheme
stops being one: if both prefixes work, nobody migrates, and the day v2 ships
there are two ways to say everything. A client that has not migrated should fail
loudly at its first request. `backend/apps/audit/tests/test_api_version.py`
enforces both halves — every route under `/api/` is under `/api/v1/`, and the
unversioned paths do not resolve.

The prefix is stated once, in `backend/config/urls.py` (`API_PREFIX`); the app
routers are version-agnostic, so a v2 is a second `include` of the same routers
rather than an edit in eight files. The mobile client mirrors it in one constant
(`API_PREFIX` in `mobile/src/lib/api.ts`).

## Response envelope

Success:

```json
{ "success": true, "message": "Login successful", "data": { } }
```

Failure — `API-STANDARD.md` §2:

```json
{
  "error": {
    "code": "BANK_ACCOUNT_HOLDER_MISMATCH",
    "message": "The account holder name must match your verified identity",
    "details": { "account_holder_name": ["must match Alex Pratama"] }
  }
}
```

A failure carries `error` and nothing else — no `success`, no `message` at the
top level. `details` is **always an object**, empty when there is nothing
field-specific to report, so a client reads it without a null check.

This shape is uniform. Authentication failures are raised by DRF before any view
runs, and `config/exceptions.py` translates them into the same envelope, so there
is no `{"detail": ...}` case to special-case.

### `code` is the only field a client may decide from

`message` is English prose written for a log. It is allowed to be reworded
without the API version changing, so a client that branches on it breaks
silently. `code` is stable, uppercase, and names a **business condition** — not a
message and not a category:

- Two refusals that mean the same thing share one code even when their sentences
  differ. "Verification request not found" and "Submission not found" are both
  `VERIFICATION_NOT_FOUND`.
- Two refusals that merely sound alike do not. `TOP_UP_BELOW_MINIMUM` and
  `WITHDRAWAL_BELOW_MINIMUM` are different operations with different limits.
- There is no `NOT_FOUND` or `INVALID_INPUT` category. A client that switches on
  a category would have to re-derive the condition from the message, which is
  what the field exists to avoid.
- A malformed request is the one place a generic code is right, because the field
  that failed is already in `details`: `VALIDATION_ERROR` for a body,
  `INVALID_QUERY_PARAMETERS` for the query string — an unknown `status`, an
  unknown `sort`, an unparseable date and a page that is not a positive integer
  are one condition to a client, so they are one code. `PAGE_OUT_OF_RANGE` is
  separate: the request was well formed and names a page that does not exist,
  which a client fixes by clamping rather than by correcting an input.

The catalogue is `ErrorCode` in `backend/config/errors.py`, and it is closed: a
refusal that invents a code is a client break waiting for a typo. A test asserts
every code in it has a writer and every writer uses one.

**Localisation happens on the client, keyed by `code`.** `mobile/src/lib/
errorMessages.ts` maps codes to Indonesian and never renders `message`.

### Status codes

Beyond `API-STANDARD.md` §4's list, this build uses:

| Status | When | Example code |
|---|---|---|
| `402` | The balance does not cover the operation | `INSUFFICIENT_BALANCE` |
| `410` | A window that existed has closed | `RATING_WINDOW_CLOSED` |
| `413` | An upload exceeds the size ceiling | `DOCUMENT_TOO_LARGE` |
| `415` | An upload is not an acceptable image | `DOCUMENT_FORMAT_UNSUPPORTED` |
| `422` | The request is well-formed but the code cannot describe this state | `SANCTION_PERIOD_COMPLETED_INVALID` |

A `404` whose code is `RESOURCE_NOT_FOUND` is a deliberate concealment: the route
exists but is not a capability here, and saying so would let a client discover a
money-moving endpoint by probing it.

## Environment variables

| Variable | Set by | Meaning |
|---|---|---|
| `baseUrl` | you | Server root, **without** the API prefix, e.g. `http://127.0.0.1:8000`. Every request here appends `/api/v1/` itself. |
| `email`, `phone`, `password` | `auth/Register` | Generated per run; both identifiers are unique in the database |
| `userId` | `auth/Register`, `auth/Login` | The caller's own id |
| `accessToken`, `refreshToken` | `auth/Login`, `auth/Refresh` | Do not fill by hand |
| `otherUserId` | `users/Register Second Account` | A second account, for the public profile |
| `secondEmail`, `secondPhone` | `users/Register Second Account` | Generated per run |

## Where this differs from the design contract

The design set ([`docs/API-CONTRACT.md`](../docs/API-CONTRACT.md) v1.12) is the
authority for the intended product. This collection documents what this build
actually does, so the differences are listed rather than hidden:

| Area | Design contract | This build |
|---|---|---|
| Register response | 201 with user, wallet, and both tokens | 201 with `{email, verification_required: true}`; confirm the emailed OTP at `verify-otp` to receive tokens |
| Display name | `full_name` | `username` |
| Refresh | Rotates the pair; replay revokes the session | Returns `access` only; the refresh token is not rotated |
| Logout | `204`, no body, optional `all_devices` | `200`, requires the refresh token in the body |
| Session record | `Session` row + `sid` claim | No session table; revoked `jti`s in `RevokedToken` |
| Suspended account | Can log in and read, cannot write | Rejected at authentication |
| Error shape | `{"error": {code, message, details, request_id}}` with a closed code catalogue | **Implemented.** The catalogue is closed and enforced by a test; `request_id` is the same value as the `X-Request-ID` response header and the one on every log line |
| Password policy | 8–72 UTF-8 bytes, letter and digit, bcrypt 12 rounds | Minimum 8 characters, Django's default hasher |
| Profile photo | `photo` upload to S3, signed `photo_url` | Not implemented |
| Paths | No trailing slash | Trailing slash required |
| Tips (E-72) | One tip after completion | Matches E-72. The client key is scoped to the giver and the journal key to the quest. |
| Rating by a non-participant | `403 FORBIDDEN_RESOURCE` (E-37) | `404`, per the contract's own §3.6.3: a private resource must not confirm it exists |
| Badges | `BADGE` catalogue with awarded codes | No catalogue; `badges` is an empty array rather than a placeholder award |
| XP history | Cursor (`xp_cursor`, `xp_limit`) | First 20 awards plus `has_more`; cursor pagination is not built |
| `GET /quests/{id}/ratings` on an unpaid quest | Not specified | `200` with an empty `results` and a `null` window; nothing can have been rated, and the endpoint's documented errors are only 401, 403 and 404 |
| Ban side effects | Also revokes every session (`sessions_revoked`) | `sessions_revoked: 0`, because there is no session table: authentication refuses a non-active account on every request, so a live token stops working immediately |
| Sanctioning yourself | Not specified | `409`; the self-lift guard exists because imposing and lifting are separate decisions, and one Admin must not be able to lock out the others |
| Withdrawal status | `requested`/`reserved`/`submitted`/`settled`/`failed`/`unknown` | `processing`/`succeeded`/`failed`/`reversed`. `processing` conflates reserved, submitted and unknown; `unknown` is not a value any row holds |
| Withdrawal read fields | `provider_reference`, `failure_reason`, `requested_at`, `state_history`, `reconciliation` | `provider_ref`, `failure_code`, `created_at`; no `state_history`. The queue row carries `refundable` and `reconciliation {reconciled_by, reconciled_at, provider_reference, reason}`, which are the two facts E-66 writes |
| Withdrawal listing pagination | Cursor (`cursor`, `limit`), `400 INVALID_CURSOR` | Page numbers (`page`, `page_size`); a page past the end is `404 PAGE_OUT_OF_RANGE` |
| Admin refusal | `403 FORBIDDEN_ROLE` | `403 PERMISSION_DENIED`, from the closed catalogue |
| Admin withdrawal detail | `E-66` is `POST …/{id}/reconcile` | The reconcile route exists; there is still no `GET /admin/withdrawals/{id}/`, because the contract defines none |
| Base path | Contract v1.11 §2.3: no version prefix | **`/api/v1/` on every route, trailing slash required.** An unslashed `POST` answers `500`, not a redirect, because `APPEND_SLASH` only redirects a `GET` |
| Evidence upload | `POST /api/quests/{id}/proof`, one file, 5 MB, upload completes the quest | `POST /api/v1/quests/{id}/evidence/`, **up to 5 files**, **8 MB**, upload does **not** complete; `POST …/complete/` does, and refuses `409 EVIDENCE_REQUIRED` without ≥1 item |
| Evidence moderation | `approved`/`pending`/`rejected` with a `202` and a 5-minute retry | `approved`/`flagged`/`removed`, **synchronous, no `pending`, no retry**; `flagged` is still stored and shown |
| Evidence removal | Not defined | `POST /api/v1/quests/{id}/evidence/{evidence_id}/remove/` — Admin, `reason` 10–300 chars, object deleted |
| KTP retention | Spec v2.11 §5.7: retained forever, no purge | **5 years** from the decision (`KTP_RETENTION_YEARS`), `retention_until` returned to clients, `manage.py purge_expired_documents` deletes the image; the row survives as `purged` |
| Withdrawal destination | Inline `bank_code`/`account_number`/`account_holder_name` | `bank_account_id` of a saved account, name-checked against the verified legal name at save time. `GET`/`POST /wallet/bank-accounts/`, `DELETE …/{id}/`; saved-account payloads keep `account_number` masked and add owner-scoped `account_number_full` for the withdrawal confirmation |
| Bank directory | Not defined | `GET /wallet/banks/` serves the closed set `POST` accepts |
| Default destination | Not defined (deliberately) | `is_default` per account, one per user; the first save is the default and the withdrawal pre-selects it. `PATCH …/{id}/default/` moves or clears it; the payout still names `bank_account_id` |
| Settlement without a gateway | Not defined | `POST /wallet/top-ups/{id}/simulate/`, `POST /wallet/withdrawals/{id}/simulate/` — **dev/staging only**, gated by `SIMULATION_ENABLED` |
| Account directory | `E-57` lists *reported* users only | `GET /api/v1/admin/users/` lists **every** account, filterable by account and verification status |
| Probes | `GET /api/health` implied | `GET /api/v1/health/` (liveness) and `GET /api/v1/health/ready/` (database + cache, `503` naming the failing dependency) |
| Payout detail | Not defined | `GET /api/v1/wallet/withdrawals/{id}/` — one row, owner-scoped |
| PostGIS | GeoDjango for the 2 km radius | Plain lat/lng decimals with a computed distance filter; no GIS dependency is installed |
| Payment gateway | Midtrans **or** Xendit | **Xendit** — QRIS in, Payouts out |
| Chat | E-39, E-40, E-46, E-67 | Live per assignment. Optional `assignment_id` prevents stale sends and `client_id` deduplicates retries. Receipts and deletions update `updated_seq`. Only the giver can read earlier assignments. |
| Notifications | E-47…E-51 | Inbox and devices are live. Chat emits `new_message` and `message_removed`. Device push requires configuration. |
| Location updates | E-32, E-33 | `[Post-MVP / Not Yet Implemented]` |

## Coverage

**Present:** identity verification (`E-05`, `E-06`, and the review queue and
decisions behind them), wallet and ledger (`E-14`…`E-19`), the withdrawal queue
(`E-65`) and its reconcile action (`E-66`), top-up and payout gateways with
reconciliation, quests and applications (`E-22`…`E-29`), start, complete and
confirm (`E-31`, `E-36`), tips (`E-72`), completion evidence (`E-34`, `E-35`), ratings (`E-37`,
`E-38`), and the gamification reads (`E-52`, `E-53`).

Adventurer cancel after approval (`E-30`) and the assignment timeout (T13) are
also present, with `manage.py expire_assignments` driving the timeout.

Sanctions (`E-59`, `E-60`, `E-64`) and the audit log (`E-61`) are present, with
`manage.py expire_sanctions` driving automatic suspension expiry.

Reports (`E-41`…`E-45`), quest moderation (`E-54`…`E-56`) and user moderation
(`E-57`, `E-58`) are present.

Identity documents now have real storage: `E-05` takes a `multipart/form-data`
upload, `E-08` returns a presigned URL to the claiming Admin, and `E-63` is the
claim. `manage.py purge_orphan_objects` cleans the residue.

Chat (`E-39`, `E-40`, `E-46`, `E-67`) and notifications (`E-47`…`E-51`) are live.
The chat examples use text, so no storage or moderation credentials are needed
for these requests. An image requires private evidence storage. Images stay
pending without a provider decision under the default configuration.

**69 of 72 endpoints are implemented.** The remaining deferred routes are
location updates (`E-32`, `E-33`) and escrow read (`E-21`). See the
[endpoint matrix](../docs/IMPLEMENTATION-STATUS.md).

Rate limiting **is** implemented, per scope, and overridable through
`DJANGO_THROTTLE_*`; the earlier entry here said otherwise.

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

The document itself is stored in a private S3-compatible bucket and read only
through a presigned URL, issued to the Admin who holds the claim — see
`## Identity verification: the review process` above and `deploy/README.md` for
the bucket setup.

## Gamification and ratings

XP, level and Trust Score are **derived from stored events**, never counters:

| Value | Source |
|---|---|
| `xp` | sum of `XP_TRANSACTION` amounts |
| `level` | highest configured threshold the XP total reaches (`LEVEL_XP_THRESHOLDS`, Spec §10.2) |
| `completed_quests` | paid quests where the account was the accepted Adventurer |
| `cancelled_after_approval` | applications in `withdrawn` or `timed_out` |
| `rating_average` | mean of ratings received |
| `completion_rate` | `completed / (completed + cancelled) x 100`, `0.00` when there is no history |
| `trust_score` | `round_half_up(rating_percentage x 0.6 + completion_rate x 0.4, 2)` |

The rating is normalised to a percentage before weighting. A raw 1-5 value times
0.6 added to a 0-100 rate caps the score at 43, which is not a number anyone can
read; both inputs on a 0-100 scale produce the 0-100 score the product documents.
`trust_score_components` in E-52 carries the inputs and the formula string, so
the score can be recomputed rather than trusted — the collection asserts exactly
that.

**Historical quests need one command.** XP only exists for quests paid after the
feature shipped, so an account with seven completed quests could sit at level 1
while a new one reached level 2 from three — and the level gates applying.
`manage.py backfill_xp` awards the missing XP and recomputes each affected
account; it is idempotent, and `--dry-run` lists what it would do.

**XP is awarded inside the payout path.** `_release_and_pay` awards it in the
same transaction that releases escrow, so a manual confirmation and the
auto-release sweep earn it identically. A unique constraint on
`(user, quest, reason)` makes a retried confirmation, or a sweep racing the Quest
Giver, unable to pay XP twice.

**Ratings are two-way, implied-reviewee, and immutable.** The body names no
reviewee: the caller's role decides it, so a client cannot rate a stranger. One
rating per reviewer per quest; a second submission answers `409` rather than
editing the first. The window closes `RATING_WINDOW_DAYS` (3) after `paid_at` and
answers `410`, not a deletion — "this participant never rated" stays observable.

One deliberate deviation from E-37's error table: a non-participant receives
`404`, not `403`. The contract's own §3.6.3 says a private resource answers
`404`, and the general rule wins, so a stranger cannot confirm that a quest
exists, who worked it, or that it was paid.

## Withdrawals

Moving money out of the system. Three ledger events:

- **`withdrawal_reserve`** — debits the user's available balance and credits the
  withdrawal clearing account (plus platform fee to commission). Taken *before*
  the gateway is called so funds cannot be double-spent.
- **`withdrawal_settle`** — debits clearing and credits the external gateway
  account once the bank confirms credit.
- **`withdrawal_reversal`** — debits clearing (or external, if already settled)
  and returns funds and fee in full to the user's available balance.

### The destination is a saved account

A withdrawal is **two fields**: `amount` and `bank_account_id`. The destination is
saved once and checked once, then chosen per payout.

That is a deliberate break with the earlier inline body (`bank_code`,
`account_number`, `account_holder_name` per request), and the old shape now
answers `400`. A shim accepting both would mean two ways to name a destination —
one whose holder name a reviewer's record covers, and one that arrived in a
request body and was checked by nothing.

| Saved-account field | Rules |
|---|---|
| `bank_code` | one of `BCA`, `BNI`, `BRI`, `MANDIRI`, `PERMATA`, `CIMB`, `BSI`, `DANAMON`, `BTN`, `OCBC`, `PANIN`, `MEGA`; stored uppercase |
| `account_number` | 6–20 digits, masked in every response |
| `account_holder_name` | **must match the verified legal name** on the approved identity, compared ignoring case and repeated spaces |
| `name_checked_by` | `identity` — see below |

`name_checked_by` is the honest part of the response. `identity` means the typed
holder name matched the `legal_name` on a KTP a reviewer approved: a string
comparison against a document. It does **not** mean the bank confirmed who owns
that account number. `provider` is the value that would say that, and nothing
writes it, because no account-inquiry call exists — recording it for a string
comparison would be the platform claiming a check it never performed.

### The name is checked twice

Once when the account is saved, so a user learns immediately that the name will
not be accepted while they can still fix it. And again when a withdrawal is made,
because re-verification can replace the legal name afterwards — a saved row must
not keep routing money to the name that was superseded.

### Why a saved account is safe to delete

The destination is **copied** onto the withdrawal at creation. `bank_account_id`
on the withdrawal is provenance and becomes `null` when the saved account is
deleted; the copied `bank_code`, `account_number` and `account_holder_name` are
the record and never change. So a user tidying up their accounts cannot rewrite
where money already went, and a payout stays readable after its account is gone.

There is no default account and no way to mark one. A default is a silent
destination, and the failure mode of a silent destination is money sent to the
wrong place by someone in a hurry.

| Field | Rules |
|---|---|
| `amount` | whole rupiah, 10 000 – 10 000 000 |
| `bank_account_id` | one of the caller's saved accounts; someone else's answers `404` |
| `fee` | Rp 2.500, charged on top and refunded when the payout does not happen |

The response carries `simulatable`, which is true only in test mode: that is
where the sandbox has no domestic payout channel, so
`POST /api/v1/wallet/withdrawals/{id}/simulate/` (body `{"outcome": "succeed"}` or
`"fail"`) completes the row through the same settle and reversal a callback
uses.

### A retry does not create a second payout

The request is identified by caller, amount and destination, and only one
withdrawal with that identity may be in flight at a time. A repeat answers
**200** with the existing row; the first answers **201**. Different amounts or
destinations proceed independently, so a solvent account may legitimately have
two in flight.

This is enforced by a conditional unique constraint
(`withdrawal_one_in_flight_per_request`, `WHERE status = 'processing'`), not by a
read-then-insert — that pattern races, and two concurrent retries would both see
nothing and both insert. The gateway mints a payout per call and our idempotency
key is the withdrawal's own id, so two rows for the same money are two real
payouts. `wallet/Retry Withdrawal` exercises this end to end.

### An unknown gateway outcome is not a failure

If the gateway cannot be reached, answers 5xx, or answers 409 `DUPLICATE_ERROR`,
a payout may exist that we never learned the id of. Reversing then would credit
the user *and* pay the bank — unrecoverable — so instead:

- the reserve is **kept** and the row stays `processing`;
- `failure_code` is `GATEWAY_UNCONFIRMED`, and `provider_ref` still holds the
  reference id, standing in for the payout id we never received;
- the call answers 2xx, and the client polls the same endpoint it would poll
  after a confirmed success.

`reconcile_withdrawals` then replays the original request under the same
`reference_id`, which is also the provider idempotency key — the gateway answers
with the payout it already made instead of sending a second one. A dry run never
replays, because on an unconfirmed row the replay *is* the request that would
create the payout.

Only a definite 4xx refusal (other than a duplicate key) reverses the reserve and
answers **502** with nothing deducted. `409` is classified by its body, not its
status: payouts use it for `DUPLICATE_ERROR`, while payment requests also use it
for `ACCOUNT_ALREADY_LINKED`, which is not a duplicate at all.

### Reading them: E-19 and E-65

Three endpoints, two of them read-only. Neither read calls the gateway, posts to
the ledger, or touches a balance.

| Endpoint | Contract | Who |
|---|---|---|
| `GET /api/v1/wallet/withdrawals/` | `E-19` | the owner |
| `GET /api/v1/admin/withdrawals/` | `E-65` | Admin |
| `POST /api/v1/admin/withdrawals/{id}/reconcile/` | `E-66` | Admin |

#### E-66 — resolving a payout the gateway never answered

The one route here that moves money on a human's decision, so the request must
carry the evidence that justifies it:

| Field | Rule |
|---|---|
| `outcome` | `succeeded` \| `failed` |
| `provider_reference` | 1–128 chars; the gateway id the decision was read from |
| `reason` | 10–500 chars; the operator's justification |

`outcome: succeeded` posts `withdrawal_settle:{id}`; `failed` reverses the reserve
under `withdrawal_reversal:{id}`. Both are the *same* postings the callback path
uses, so the ledger's idempotency refuses a second application of the same event
even if a late callback and an operator decide at the same moment. The row is
locked first and the owner's available account second — the order
`request_withdrawal` takes — so a concurrent withdrawal serializes behind it.

Only a `processing` row can be resolved: a terminal row answers `409
WITHDRAWAL_ALREADY_RESOLVED`, because resolving it again is either a double
refund or a settlement of money already returned. A `reversed` row is terminal in
the same way: the bank credited and pulled the money back, and that is already
recorded.

The decision is audited as `withdrawal_reconciled`, naming the operator, the
previous and new status, the reference and the reason — never the account number.
The queue row then carries `refundable` (what a refund would return) and
`reconciliation {reconciled_by, reconciled_at, provider_reference, reason}`.

`manage.py reconcile_withdrawals` still reads the gateway and is still the routine
path; this endpoint is for the rows the gateway will not answer. There is also no
`GET /api/v1/admin/withdrawals/{id}/`: the contract defines no such endpoint, so
none was invented.

#### E-19 — the caller's own

| Param | Values |
|---|---|
| `status` | `processing` \| `succeeded` \| `failed` \| `reversed`, comma-separated; absent means all |
| `page` | 1-based, default 1 |
| `page_size` | default 20, capped at 100 |

Rows are the shape `GET /api/v1/wallet/withdrawals/{id}/` returns. Newest first,
ordered by `created_at` descending with `id` as the tie-break, so paging cannot
repeat or skip a row.

The ownership filter is on the **queryset**, not in the serializer. That is not
cosmetic: a page built from every row and filtered afterwards would still have
counted the others, and `count` would disclose how many payouts other people have.
Removing the filter makes the isolation test fail with `2 != 1`.

Reading is **not** rate limited. The `withdrawal` scope (10/hour) covers `POST`
only — a client polling this list would otherwise spend the payout budget and be
locked out of seeing its own money.

#### E-65 — the reconciliation queue

| Param | Default | Values |
|---|---|---|
| `status` | `processing` | any model status, comma-separated; **empty** (`?status=`) means every status |
| `bank_code` | — | one of the supported bank codes |
| `requested_from`, `requested_to` | — | inclusive ISO 8601 bounds on `created_at` |
| `sort` | `requested_at` | `requested_at` (oldest first) or `-requested_at`; `id` ascending tie-break |
| `page`, `page_size` | 1, 20 | page-number, capped at 100 |

Each row: `id`, `amount`, `status`, `provider_ref`, `external_id`, `bank_code`,
`account_number` (masked to the last four), `account_holder_name`,
`failure_code`, `created_at`, `settled_at`, `age_minutes`,
`ledger_transaction_id`, `owner { id, username }`. The allowlist is asserted by a
test, so a field added later has to be a decision.

**`processing` is not the contract's `unknown`.** It covers reserved, submitted,
and outcome-never-learned, and this schema does not record which of the three a
row is in. Defaulting to it puts the unresolved rows first, which is the queue's
purpose, without claiming the three are one state.

**`external_id == provider_ref` means no payout id was ever learned** — the create
call timed out or answered ambiguously, so the row keeps its own reference as the
sentinel. That is the fact an operator needs before replaying: on such a row the
replay is the request that would *create* the payout. `failure_code:
"GATEWAY_UNCONFIRMED"` says the same thing, and `reconcile_withdrawals --dry-run`
refuses to replay either.

Deliberately absent: the full account number, any raw gateway payload, signature
or credential. The queue says what the gateway decided; it never carries the
material that decided it. `fee` and `total_debited` are also absent — the bank
paid `amount`, and the fee is the platform's own commission.

#### What the contract asks for, and what this build can answer

| Field | State |
|---|---|
| `id`, `amount`, `status`, `account_number` (masked), `settled_at` | **implemented** |
| `provider_ref` (contract: `provider_reference`) | **implemented**, under this build's name |
| `created_at` (contract: `requested_at`) | **implemented**, under this build's name |
| `failure_code` (contract: `failure_reason`) | **implemented** as a free string, not the contract's closed enum |
| `age_minutes` (E-65) | **implemented**, derived from `created_at`, clamped at 0 |
| `ledger_transaction_id` (E-65) | **implemented**, resolved in one query through `withdrawal_reserve:<id>` |
| `owner.id` (E-65) | **implemented** |
| `owner.full_name` (E-65) | **derivable, not implemented** — there is no display-name column; the legal name lives on the verification submission, not on the account |
| `state_history` | **cannot be represented** — no transition table. The audit log carries reserved/settled/failed but no `submitted`, and its actor is a `User`, not the contract's `user`/`gateway`/`admin`/`system` |
| `reconciliation.{attempts, next_attempt_at, open_since}` | **cannot be represented** — no columns; `reconcile_withdrawals` is stateless |
| `reconciliation.window_expires_at` | **cannot be represented** — no `RECONCILIATION_MAX_AGE_HOURS` setting |
| cursor pagination (`cursor`, `limit`, `INVALID_CURSOR`) | Notifications (E-47) and chat (E-39) support signed, filter-scoped cursors and `after_seq`. |

A synthesised `state_history` would be worse than its absence: it would claim to
know when the gateway answered, and nothing stored can support that claim.
