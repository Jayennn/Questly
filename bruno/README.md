# Questly API — Bruno collection

An [OpenCollection](https://docs.usebruno.com/opencollection-yaml/overview) YAML
collection (`opencollection.yml` + `<folder>/folder.yml` + one `.yml` per request),
not the older `.bru` format. Open it with **Bruno → Open Collection**, or run it
headlessly with the CLI.

It documents **the endpoints that exist**: Phase 0–3 of `docs/plan.md`. Everything
else in `docs/api-contract.md` (chat, notifications,
moderation, Admin) is spec-only and would answer 404, so it is deliberately not
here.

| Request | Endpoint | Auth |
|---|---|---|
| `system/Health Check` | `GET /api/health` | none |
| `auth/Register` | `POST /api/auth/register` (E-01) | none |
| `auth/Log In` | `POST /api/auth/login` (E-02) | none |
| `auth/Log In (Verified)` | `POST /api/auth/login` (pre-seeded verified user) | none |
| `auth/Log In (Unverified)` | `POST /api/auth/login` (pre-seeded unverified user) | none |
| `auth/Refresh Tokens` | `POST /api/auth/refresh` (E-03) | refresh token in body |
| `users/Read My Profile` | `GET /api/users/me` (E-11) | bearer |
| `users/Read Public Profile` | `GET /api/users/{id}` (E-13) | bearer |
| `users/Read My Verification Status` | `GET /api/users/me/verification` (E-06) | bearer |
| `wallet/Read My Wallet` | `GET /api/wallet` (E-14) | bearer |
| `wallet/Read My Wallet Ledger` | `GET /api/wallet/transactions` (E-15) | bearer |
| `wallet/Request Top-up` | `POST /api/wallet/topup` (E-16) | bearer + `Idempotency-Key` |
| `wallet/Read Top-up Payment` | `GET /api/wallet/topup/{id}` (E-17) | bearer |
| `wallet/Request Withdrawal` | `POST /api/wallet/withdraw` (E-18) | bearer + `Idempotency-Key` |
| `wallet/Read My Withdrawals` | `GET /api/wallet/withdrawals` (E-19) | bearer |
| `payments/Top-up Callback` | `POST /api/payments/webhook` (E-20) | HMAC signature |
| `payments/Payout Callback` | `POST /api/payments/payout-webhook` (E-62) | HMAC signature |
| `quests/Publish Quest` | `POST /api/quests` (E-24) | bearer + `Idempotency-Key` |
| `quests/Browse Guild` | `GET /api/quests?scope=guild` (E-21) | bearer |
| `quests/Filter My Quests (Giver)` | `GET /api/quests?scope=mine` (E-22) | bearer |
| `quests/Filter My Quests (Adventurer)` | `GET /api/quests?scope=assigned` (E-23) | bearer |
| `quests/Read Quest Details` | `GET /api/quests/{id}` (E-25) | bearer |
| `quests/Read Quest Escrow` | `GET /api/quests/{id}/escrow` (E-36) | bearer |
| `quests/Apply to Quest` | `POST /api/quests/{id}/apply` (E-27) | bearer + `Idempotency-Key` |
| `quests/List Applicants` | `GET /api/quests/{id}/applicants` (E-28) | bearer |
| `quests/Approve Applicant` | `POST /api/quests/{id}/approve` (E-29) | bearer + `Idempotency-Key` |
| `quests/Reject Applicant` | `POST /api/quests/{id}/reject` (E-30) | bearer + `Idempotency-Key` |
| `quests/Cancel Assignment` | `POST /api/quests/{id}/application/cancel` (E-31) | bearer + `Idempotency-Key` |
| `quests/Start Work` | `POST /api/quests/{id}/start` (E-32) | bearer + `Idempotency-Key` |
| `quests/Send Location Update` | `POST /api/quests/{id}/location` (E-33) | bearer |
| `quests/Read Location` | `GET /api/quests/{id}/location` (E-33) | bearer |
| `quests/Confirm Completion` | `POST /api/quests/{id}/confirm` (E-34) | bearer + `Idempotency-Key` |
| `quests/Cancel Quest` | `POST /api/quests/{id}/cancel` (E-26) | bearer + `Idempotency-Key` |
| `session/Log Out` | `POST /api/auth/logout` (E-04) | bearer |

## Running it

Start the backend first:

```bash
cd backend
podman run -d --name questly-dev --userns=keep-id --security-opt label=disable \
  --network host -v "$(pwd)/..:/repo" -w /repo/backend -e HOME=/tmp \
  -e DJANGO_SECRET_KEY=dev-only-secret \
  -e DATABASE_URL=postgis://questly:<password>@127.0.0.1:55432/questly \
  -e XENDIT_SECRET_KEY=bruno-demo-webhook-secret \
  questly-backend-test python manage.py runserver 0.0.0.0:8000 --noreload
```

Then, from this directory:

```bash
npm i -g @usebruno/cli     # once
bru run --env local
```

`XENDIT_SECRET_KEY` **must** equal the environment's `webhookSecret`, or the two
callback requests answer `400 INVALID_SIGNATURE`. That is the endpoint working as
documented, not a broken request.

### Run order matters

A full `bru run` executes folders by `seq`: `system` (1) → `auth` (2) →
`users` (3) → `wallet` (4) → `payments` (5) → `quests` (6) → `session` (9). Folder `seq` starts
at 1: Bruno treats `seq: 0` as unset and runs that folder last. `session/Log Out` is last on purpose — it revokes
the token every authenticated request before it uses.

Individual requests can be run from the app in any order once `auth/Register` has
populated `accessToken`.

## The variables that are not obvious

| Variable | Why it matters |
|---|---|
| `webhookSecret` | Signs the two callbacks. Must match `XENDIT_SECRET_KEY`. |
| `gatewayReference` | Default is a **well-formed reference that matches nothing** — that is what produces the documented `202 unknown_reference` row. An empty value is rejected as a malformed callback (400) before the unknown-reference logic is reached. |
| `providerReference` | Same reasoning for the payout callback. |
| `otherUserId` | `users/Read Public Profile` answers `404` while this is empty, which **is** §6.3: it returns 404 for the caller's own id too. Set it to a second account's id to see the 200 body. |

`auth/Register` generates `email`, `phone` and `password` per run, because email
and phone are unique identifiers — a fixed literal would make the collection pass
exactly once and then answer `409` forever.

## Reviewing an identity submission by hand

The Admin review endpoints exist — `GET /api/admin/verifications` (E-07), and the
claim, approve, and reject posts under `/api/admin/verifications/{id}/` (E-63,
E-09, E-10) — but they are not requests in this collection. A review needs a
submission row, and submitting a document over HTTP needs private object storage
that is not built yet. Seed both an Admin and a submission, then drive the flow
with any HTTP client:

```bash
podman exec -w /repo/backend -e PYTHONPATH=/repo/backend questly-dev \
  python manage.py seed_admin admin@example.com

podman exec -w /repo/backend -e PYTHONPATH=/repo/backend questly-dev \
  python manage.py shell -c "
from apps.accounts.models import User, UserVerification
u = User.objects.get(email='<the email Register used>')
v = UserVerification.objects.create(user=u, object_key='ktp/manual-demo.jpg')
print('submission', v.id)"
```

Log in as the Admin to get an Admin token, then:

```bash
curl -s -H "Authorization: Bearer $ADMIN" \
  http://127.0.0.1:8000/api/admin/verifications?status=pending
curl -s -X POST -H "Authorization: Bearer $ADMIN" \
  http://127.0.0.1:8000/api/admin/verifications/<submission>/claim
curl -s -X POST -H "Authorization: Bearer $ADMIN" \
  http://127.0.0.1:8000/api/admin/verifications/<submission>/approve
```

Approving writes `verification_status = verified` and nothing else on the
account, after which `wallet/Request Top-up` answers `201` instead of
`403 ACCOUNT_NOT_VERIFIED`. A decision without a claim answers
`403 REVIEW_NOT_CLAIMED`, and a second decision on the same submission answers
`409 INVALID_STATE`.

## Seeing the `applied` paths

For an immediate end-to-end test in Bruno GUI without manual seeding, select the
`local.private` environment (or ensure `webhookSecret` in `local` matches `XENDIT_SECRET_KEY`):

1. **`auth/Log In (Verified)`** — logs in as `verified@questly.local` and stores its `accessToken`.
2. **`wallet/Request Top-up`** — returns `201 Created` with a live checkout URL and captures `gatewayReference`.
3. **`payments/Top-up Callback`** — signs the callback with `webhookSecret`, posts to `/api/payments/webhook`, and answers `200 {"status":"applied","settlement":"settled"}`.
4. **`wallet/Read My Wallet`** — confirms the wallet balance has been credited.

To test the refusal path instead, execute **`auth/Log In (Unverified)`** first, after which `wallet/Request Top-up` immediately returns `403 ACCOUNT_NOT_VERIFIED`.

Both callbacks default to the reconciliation rows because neither has a reference
to match. To see a credit you need a pending payment. `wallet/Request Top-up`
creates one and stores its `gatewayReference`, but only for a **verified**
account — a freshly registered one gets `403 ACCOUNT_NOT_VERIFIED`. For a quick
demo without the verification flow, seed one in the Django shell:

```bash
podman exec -w /repo/backend -e PYTHONPATH=/repo/backend questly-dev \
  python manage.py shell -c "
from django.contrib.auth import get_user_model
from apps.wallet.providers.xendit import XenditProvider
from apps.wallet.services import request_top_up
u = get_user_model().objects.get(email='<the email Register used>')
t = request_top_up(user=u, amount=50000, payment_method='qris',
                   provider=XenditProvider(secret='bruno-demo-webhook-secret'))
print(t.payment.gateway_reference)"
```

Then override the variable for one run:

```bash
bru run payments/ --env local --env-var gatewayReference=gw:<the printed uuid>
```

The callback then answers `200 {"status":"applied","settlement":"settled"}` and the
wallet is credited. Running it again answers `duplicate`, which is §8.2 rule 1 and
is why the request's tests accept both 200 bodies.

## Two things about signing that are easy to get wrong

Both were settled by running the CLI, not by reading documentation.

1. **`require("crypto")` does not work.** Bruno 4.3.0's sandbox answers
   `Cannot find module crypto`, and the `crypto` global has neither `createHmac`
   nor `subtle`. Use `require("crypto-js")`, which is bundled.
2. **`req.getBody()` cannot be signed.** It returns the body as a *parsed object
   before variables are substituted* (`[object Object]` for a JSON body), so a MAC
   over it never matches the bytes sent. The callbacks therefore build their body
   with `bru.interpolate(...)`, send it with `req.setBody(...)`, and sign that same
   string — signing exactly what goes on the wire.

Also: `bru.getVar()` does not read environment variables. Settings come from
`bru.getEnvVar()`; `bru.setVar()` is for runtime values captured during a run.
