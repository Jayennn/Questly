# Questly backend

The Questly API: a Django and Django REST Framework service that owns every
rule the product enforces. It is API only. There is no server-rendered
interface and `django.contrib.admin` is deliberately not installed, so the
React Admin application and the mobile application both talk to this service
over the same HTTP contract as an ordinary account.

For prerequisites, monorepo layout, and local setup of the database, the Admin
application, and the mobile application, read the repository root
[`README.md`](../README.md). This file covers what lives in `backend/`.

## Layout

```
backend/
  apps/          ten bounded modules, one per domain area
  config/        settings, the URL root, and the shared infrastructure
  tests/         the test tree, its shared helpers, and captured fixtures
  manage.py      Django entrypoint; defaults to config.settings.base
  Makefile       the quality gates, host and container variants
```

`config/` holds the project-level pieces an endpoint never re-implements: the
exception handler that renders the one JSON error envelope, the error-code
catalogue, the JSON-only content negotiation, request-id middleware, the page
and cursor paginators, query-parameter parsing, the monotonic sequence
allocator, and the canonical UTC timestamp formatter.

## The apps

Each module under `apps/` owns one area of the domain. They are honest about
their current depth:

- **`accounts`** — the user and its two independent status fields, sessions,
  JWT issuance and rotation, the client idempotency record, identity
  verification submissions, and the Admin review flow. Implemented.
- **`wallet`** — the wallet identity row, the double-entry ledger, top-up
  payments and their polling reads, the withdrawal state machine, and the
  provider-authenticated callbacks. Implemented.
- **`escrow`** — the one-per-quest escrow hold and the hold, release, and
  refund services. Implemented as a service layer; it exposes no HTTP routes of
  its own.
- **`audit`** — the append-only audit log and its closed action and object
  vocabularies. Implemented.
- **`quests`** — the quest, its location row, its location updates, and
  applications, with their schema constraints and field validators. The schema
  exists; the HTTP endpoints and the central state machine that will drive
  status changes do not yet.
- **`chat`**, **`gamification`**, **`ratings`**, **`reports`**,
  **`notifications`** — registered applications whose models module is still a
  placeholder. Their behaviour arrives with their own work; do not describe
  them as implemented.

## Rules that govern every change

These hold across the whole backend. Each exists because the alternative has
been tried and rejected.

1. **Money is conserved.** Every journal has equal debits and credits, so no
   operation can create or destroy value. A journal that does not balance is
   refused before anything is written.
2. **Balances are derived, never stored.** No table has a balance column.
   Every figure is the sum of ledger entries through one shared sign rule, so
   two readers cannot disagree.
3. **Account status outranks verification status.** A suspended or banned
   account cannot transact even when its identity is verified. Sanction state
   and identity state are separate columns that never write each other.
4. **A quest status changes only through a named transition.** No code assigns
   a status directly; the transition owns its escrow effect, so the money and
   the status cannot move apart.
5. **Identity documents are KTP only, and they are retained.** No decision
   erases a document, and no other document type is accepted.
6. **A locked value changes in the decisions document first.** Changing a
   locked product value in code or in another document first is a defect.
7. **Mutating endpoints carry an idempotency key.** A retried top-up,
   withdrawal, or publish must not double-post.
8. **No secrets in the repository.** The example environment file carries
   placeholders only, and the payment adapter refuses to start with an empty
   secret key.
9. **Repository-facing prose is English and contains no emoji.**
10. **Every function, method, and class carries a self-contained docstring**
    that explains its purpose and the invariant it enforces, in plain
    language, without forcing the reader to look up external numbering.

## Running it locally

Configuration is read from `backend/.env` at settings import. Copy the tracked
example file and edit the placeholders; `.env` is ignored by Git.

The variables that matter most:

| Variable | Purpose |
| --- | --- |
| `DJANGO_SECRET_KEY` | Required; has no default, so the settings refuse to load without it |
| `DJANGO_DEBUG` | Local debug switch (default off) |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated hosts |
| `DATABASE_URL` | PostGIS connection URL, `postgis://<user>:<password>@<host>:<port>/<database>`; defaults to the local Compose database |
| `TEST_DATABASE_NAME` | The fixed database pytest creates and drops (default `questly_test`) |
| `CACHE_URL` / `REDIS_URL` | Shared cache for login lockout and throttling; an in-process cache when neither is set |
| `AWS_*` | Object storage endpoint, keys, bucket, region, and presigned-URL switch |
| `XENDIT_SECRET_KEY`, `XENDIT_WEBHOOK_TOKEN`, `XENDIT_MODE` | Payment adapter authentication and the mode switch |
| `XENDIT_REQUEST_TIMEOUT_SECONDS`, `WITHDRAWAL_SUBMIT_TIMEOUT_SECONDS` | Gateway call timeouts |
| `GATEWAY_BANK_CODES` | Bank codes a payout destination may name |

The example environment file also carries the locked product values — the
search radius, the maximum quest title length, the assignment start grace, the
auto-release switch and window, the KTP policy and age bounds, the review-claim
lifetime, and the idempotency and cursor lifetimes. They mirror the decisions
document; change a declared value there before changing its default. See
[`../README.md`](../README.md) for the annotated list with its current values.

The database comes from the repository's Compose file: PostgreSQL with PostGIS
on `127.0.0.1:5432`. Presigned object storage is not yet wired into any
endpoint.

`manage.py` defaults to `config.settings.base`. With the virtual environment
active and the database running, the usual management commands work:
`python manage.py migrate`, `python manage.py showmigrations`, and
`python manage.py runserver`. Do not run `makemigrations` as a substitute for
reading the migration it produces.

### The first Admin

There is no HTTP route that creates an Admin. Register an account normally,
then promote that existing account:

```bash
python manage.py seed_admin admin@example.com
```

The command refuses a missing, suspended, or banned account, is idempotent, and
changes only the role. It does not grant Django permissions, create a wallet,
change verification or sanction state, or print credentials. An Admin is a
separate principal with no wallet and authenticates through the same login
endpoint as everyone else.

### No Django admin site

`django.contrib.admin` is not an installed application, so `/admin/` answers
with the API's JSON not-found envelope rather than a login page. Data
inspection happens through the Admin API and the audit log.

### API documentation (Swagger & OpenAPI)

Interactive Swagger UI documentation is served at `/api/docs` and the machine-readable
OpenAPI 3.0 schema at `/api/schema`.

To authenticate in Swagger UI:
1. Log in via `POST /api/auth/login` to obtain an `access_token`.
2. Click the **Authorize** button at the top of Swagger UI.
3. Enter the access token into the `jwtAuth` Bearer field (either `<token>` or `Bearer <token>`).
4. Execute authenticated requests directly from the browser.

The schema is generated via `drf-spectacular` and includes explicit operation IDs,
request and response payloads, pagination query parameters, required idempotency headers,
and standard error response envelopes. The design document [`../docs/api-contract.md`](../docs/api-contract.md)
remains the authoritative specification.

## Quality gates

All gates run from `backend/`. The container variants are the supported path,
because the backend imports `django.contrib.gis`, which needs the GDAL and GEOS
shared libraries that a Fedora host does not ship by default.

```bash
make container-image      # build the test image; needed once, and after a dependency change
make container-test       # pytest
make container-lint       # ruff check
make container-typecheck  # mypy over apps, config, and tests
```

The container image is built from `Containerfile.test`. It runs the code on a
newer interpreter than the language floor while the gates keep proving the code
stays valid on that floor. The container targets mount the whole repository
rather than only `backend/`, because some tests read the API contract document
to prove the error catalogue and pagination have not drifted from it; mounting
only `backend/` would make those tests skip instead of run.

The `container-*` targets expect PostgreSQL with PostGIS on
`127.0.0.1:55432` with the database, user, and password `questly`. The tests
create and drop the test database themselves, so the connection user needs
database-creation privileges.

The host-only equivalents work only when the machine has GDAL and GEOS
installed and its own PostgreSQL running:

```bash
make format        # rewrite formatting and apply safe ruff fixes
make format-check  # check formatting without rewriting
make lint
make typecheck
make test
make test-api
```

`ruff` runs at a line length of 100 and excludes `migrations/`; `mypy` runs in
strict mode, is configured against the test settings module, and also excludes
`migrations/`.

## Tests

The suite lives in `tests/` and is grouped by what it exercises: `tests/api/`
for HTTP behaviour, `tests/escrow/` for the ledger and escrow services,
`tests/models/` for schema constraints and validators, `tests/accounts/` for
the Admin-promotion command, plus top-level checks for the health endpoint and
the framework foundation. `tests/conftest.py` selects `config.settings.test`,
which keeps the PostGIS stack and uses its own disposable signing key and
gateway secret.

Two seams are tested, and no third:

- **The HTTP API.** The primary seam. Most behaviour is proven through public
  endpoints.
- **The escrow service layer.** Tested directly, because a `200` response
  cannot prove the ledger balanced — a response can look correct while the
  underlying postings do not.

Shared helpers keep the suites from drifting:

- `tests/factories.py` — the canonical builders (`make_user`, `make_admin`,
  `make_verified_user`, `make_quest`, `fund`, `auth_headers`). Nothing here
  asserts; a builder that also checks hides the assertion it replaced.
- `tests/assertions.py` — the two refusal shapes: a schema rule raises a
  database integrity error, a boundary rule raises a validation error.
- `tests/urlconf.py` — flattens the live URL map so a test can assert on routes
  themselves, catching a route mounted but never gated, mounted twice, or
  mounted outside the shared prefix.
- `tests/escrow/ledger_assertions.py` — the conservation check that total
  credits equal total debits across the whole ledger.

`tests/fixtures/xendit/` holds callback bodies captured verbatim from the
payment gateway's test environment, with the provenance of each recorded beside
it. A fixture captured from the gateway is used instead of a hand-written body
because a hand-written body only proves the adapter agrees with whoever wrote
the body; a captured one gives a field the adapter invents, misspells, or
starts requiring somewhere to fail.

Run one test process at a time. The test database name is fixed, so two
concurrent runs would create and drop the same database and interfere with each
other; the test runner does not give each run its own name.

## Money

Money moves only through the ledger in `apps/wallet/ledger.py`, and that module
is the one place the three core invariants are enforced: a journal must balance,
a balance is derived by summing signed entries, and a journal posts once under a
unique idempotency key. Callers do not build entries by hand; the escrow and
withdrawal modules compose each operation as one named journal with a
deterministic key.

Two facts follow that shape every balance an endpoint reports:

- **A top-up request moves nothing.** The wallet is credited only when the
  gateway confirms settlement, which is what makes "the balance rises after
  payment succeeds" and "not twice" both true.
- **A withdrawal reserves before it calls the gateway.** The reserve is a
  journal that debits the caller's available account and credits a clearing
  account, so a timeout is a real financial position rather than a failure.
  That is why a timeout becomes `unknown` — money in clearing while a human
  looks — instead of a failure that would refund a payout the bank may already
  have made.

The escrow hold resolves exactly once. A release pays the Adventurer's net and
the platform commission from the hold in one journal; a refund returns the full
amount to the giver with no commission. Balances are never stored, and neither
an escrow hold nor a withdrawal carries a balance column that could disagree
with the ledger.

The authoritative rules are the design documents, not this summary:
[`../docs/lifecycle.md`](../docs/lifecycle.md) owns the state machine and each
transition's escrow effect, and
[`../docs/domain-model.md`](../docs/domain-model.md) owns the invariants.

The payment gateway sits behind an adapter package,
`apps/wallet/providers/`. Only the adapter knows a provider's wire format; the
handlers see normalised events. The adapter has two modes chosen by
configuration alone: a sandbox mode that issues deterministic instructions
locally without opening a socket, and a live mode that calls the gateway.
Callbacks are authenticated before they are parsed, verifying the raw bytes
rather than a parsed body.

## Where the truth lives

`docs/` is the single home of each fact and is read-only. Start at
[`../docs/README.md`](../docs/README.md), which maps each concern to its file.
The pointers you will reach for most:

| Question | Read |
| --- | --- |
| The HTTP contract — paths, payloads, errors | [`../docs/api-contract.md`](../docs/api-contract.md) |
| Entities and their invariants | [`../docs/domain-model.md`](../docs/domain-model.md) |
| States and the transitions between them | [`../docs/lifecycle.md`](../docs/lifecycle.md) |
| Decisions that must not be changed | [`../docs/decisions.md`](../docs/decisions.md) |
| How the code is organised and where to test | [`../docs/implementation.md`](../docs/implementation.md) |
| What is built, and in what order | [`../docs/plan.md`](../docs/plan.md) |
| What a term means | [`../docs/glossary.md`](../docs/glossary.md) |

Do not copy a rule out of `docs/` into code or another document; link to it.
