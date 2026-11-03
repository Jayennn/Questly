# Questly

Questly is a paid, hyperlocal campus quest board. This repository implements **Phase 0 and Phase 1 of `docs/plan.md`**: the repository baseline, backend quality gates, the Django foundation with its ten bounded modules, and the authentication, contract-infrastructure, identity, ledger, and escrow tasks. The Admin and mobile applications are buildable shells; their feature work is Phase 6.

The approved design starts at [`docs/README.md`](docs/README.md).

## Current limitations

`docs/plan.md` is the authoritative task list. Tasks 1 to 9 are implemented. Tasks 10 onward — quest lifecycle, spatial behaviour, evidence, chat, gamification, moderation, notifications, scheduled jobs, both client applications, and the acceptance suites — are not.

Consequences of the current boundary:

- The quest, escrow, chat, rating, report, notification, and gamification modules are registered applications whose domain behaviour arrives with their own tasks.
- `wallet` holds the identity record, the double-entry ledger, the withdrawal state machine, and the signed payment/payout webhook handlers (`POST /api/payments/webhook` and `POST /api/payments/payout-webhook`); user-facing top-up and withdrawal request endpoints (`E-15` to `E-19`) arrive with the HTTP API endpoints for wallet.
- The Admin and mobile entrypoints are buildable placeholders, not product interfaces.

## Prerequisites

- Python 3.12 or newer (validated with 3.14.8)
- [uv](https://docs.astral.sh/uv/)
- Node.js 22.12 or newer and npm (validated with Node 22.23.1 and npm 10.9.8)
- Docker or Podman with a Compose implementation (local database, object storage, and the backend test image)

## Local setup

Start PostgreSQL/PostGIS and private MinIO object storage from the repository root:

```bash
docker compose up -d
docker compose ps
```

PostgreSQL listens on `127.0.0.1:5432`. MinIO's S3 API listens on `127.0.0.1:9000`, and its console is at <http://127.0.0.1:9001>. The Compose defaults are local-only development credentials, not production secrets. Create the private bucket `questly-private` through the MinIO console before Phase 1 storage integration; do not enable public access.

Stop services with `docker compose down`. Add `--volumes` only when intentionally deleting local database and object data.

### Backend

```bash
cd backend
cp .env.example .env
uv sync --locked
source .venv/bin/activate
python -m pytest -q
```

Interactive API documentation (Swagger UI) is available at `/api/docs` and the OpenAPI schema at `/api/schema` once the backend development server is running (`python manage.py runserver`). `docs/api-contract.md` remains the authoritative specification.

`backend/.env` is ignored. Replace the placeholder Django secret for any non-disposable environment and never commit real credentials.

### Admin

```bash
cd admin
npm ci
npm run dev
```

The Vite development server prints its local URL. Build output goes to `admin/dist/`.

### Mobile

```bash
cd mobile
bun install
bun start
```

Use Expo's displayed options to open an emulator or development device. `bun run build` exports the Android and iOS bundles to `mobile/dist/`; it is not a store submission or native binary build.

## Quality checks

The backend imports `django.contrib.gis`, which needs the GDAL and GEOS shared
libraries on the machine running the tests. Fedora does not ship them by
default, so the suite runs in a container built from `backend/Containerfile.test`.
The container mounts the whole repository at `/repo` rather than only `backend/`,
because one test reads `docs/api-contract.md` to prove the error catalogue has
not drifted from the document; mounting only `backend/` would make that test
skip instead of run.

Backend (from `backend/`):

```bash
make container-image   # Build the test image; needed once and after a dependency change
make container-test    # pytest, with no test skipped
make container-lint    # ruff
make container-typecheck  # mypy

make format            # Rewrite Python formatting and apply safe Ruff fixes
make format-check      # Check formatting without rewriting
```

The `container-*` targets expect PostgreSQL/PostGIS on `127.0.0.1:55432` and the
database, user, and password `questly`. Either point `docker-compose.yml` at that
port or start an equivalent PostGIS instance; the tests create and drop
`questly_test` themselves.

The host-only targets (`make test`, `make lint`, `make typecheck`) work when the
development machine has GDAL and GEOS installed and its own PostgreSQL running.

Admin (from `admin/`):

```bash
npm run lint
npm run typecheck
npm run build
```

Mobile (from `mobile/`):

```bash
npm run lint
npm run typecheck
npm run build
npx expo-doctor
```

The dependency lockfiles (`backend/uv.lock`, `admin/package-lock.json`, and `mobile/package-lock.json`) make installations reproducible. Generated virtual environments, `node_modules`, build output, and caches are ignored.

## Migrations and Django commands (Phase 1)

Run these from `backend/` with its virtual environment activated and PostgreSQL running:

```bash
python manage.py makemigrations
python manage.py migrate
python manage.py showmigrations
python manage.py runserver
```

Do not run `makemigrations` as a substitute for reviewing migration files. pytest-django creates and destroys the configured test database during database-backed test runs; the PostgreSQL user therefore needs test-database creation privileges.

## First Admin account

There is no Django Admin interface and no HTTP route that creates an Admin. Register the account normally, then promote that existing account from `backend/`:

```bash
python manage.py seed_admin admin@example.com
```

The command is idempotent. It refuses missing, suspended, or banned accounts, and changes only the Admin role: it does not change verification or sanction state, grant Django superuser permissions, create a wallet, or print credentials. A Questly Admin has no wallet; the React SPA authenticates through the same login endpoint as other accounts.

## Environment variables

Copy `backend/.env.example` rather than creating an untracked configuration from scratch.

| Variable | Purpose |
| --- | --- |
| `DJANGO_SECRET_KEY` | Placeholder for the Phase 1 Django secret; replace outside disposable local development |
| `DJANGO_DEBUG` | Local debug switch |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated local hosts |
| `DATABASE_URL` | PostGIS connection URL matching the Compose database |
| `TEST_DATABASE_NAME` | Dedicated PostgreSQL database name for pytest-django in Phase 1 |
| `AWS_S3_ENDPOINT_URL` | Local MinIO S3 API endpoint |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | Placeholder local-only MinIO credentials |
| `AWS_STORAGE_BUCKET_NAME` | Private object bucket (`questly-private`) |
| `AWS_S3_REGION_NAME`, `AWS_S3_USE_SSL` | S3 client connection settings |
| `AWS_QUERYSTRING_AUTH` | Keeps object access behind presigned URLs |
| `SEARCH_RADIUS_KM` | Locked at `2`; the boundary a Guild search may cover, and the only radius a caller may ask for |
| `MAX_QUEST_TITLE_LENGTH` | Locked at `100` characters |
| `ASSIGNMENT_START_GRACE_HOURS` | Locked at `2` hours |
| `AUTO_RELEASE_ENABLED` | Locked at `true` |
| `AUTO_RELEASE_HOURS` | Locked at `24` hours |
| `KTP_RETENTION_POLICY` | Locked at `retain_after_decision`; KTP objects remain private and retained |
| `KTP_PENDING_MAX_AGE_HOURS` | Locked at `168`; how long an undecided submission may wait before escalation |
| `KTP_ORPHAN_MAX_AGE_HOURS` | Locked at `24`; bound for deleting an object whose row never committed |
| `REVIEW_CLAIM_TTL_MINUTES` | `30`; how long one Admin holds a verification submission before it returns to the queue |
| `IDEMPOTENCY_TTL_HOURS` | `24`; how long a completed idempotency record can replay its stored response |
| `CURSOR_TTL_HOURS` | `24`; a cursor older than this is refused with `INVALID_CURSOR` |
| `CACHE_URL` / `REDIS_URL` | Shared cache for login lockout and throttling; locmem when neither is set |
| `XENDIT_SECRET_KEY` | Shared HMAC secret used by `XenditProvider` to verify incoming payment and payout webhooks |
| `XENDIT_WEBHOOK_TOKEN` | The gateway's own callback verification token, accepted as an alternative to the HMAC signature |
| `XENDIT_MODE` | `sandbox` issues deterministic instructions locally; `live` calls the gateway. Nothing else may decide which runs |
| `XENDIT_REQUEST_TIMEOUT_SECONDS` | Timeout (`10` seconds) for the invoice call that produces payment instructions |
| `GATEWAY_BANK_CODES` | Bank codes a payout destination may name; configuration rather than a literal in request validation |
| `WITHDRAWAL_SUBMIT_TIMEOUT_SECONDS` | Timeout (`10` seconds) before a gateway submission is recorded as `unknown` |

The locked operational values mirror `docs/decisions.md`; change decisions there before changing any implementation default.
