# Deployment

Three scheduled units, the process commands, and the environment a production
host has to set. Everything the product promises on a timer — a quest expiring,
an assignment timing out, escrow auto-releasing, a suspension lapsing, an
identity document being deleted at the end of its retention — depends on these
running.

## Install (systemd)

```bash
sudo cp deploy/systemd/questly-*.service /etc/systemd/system/
sudo cp deploy/systemd/questly-*.timer   /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now questly-sweep.timer questly-reconcile.timer \
  questly-maintenance.timer
```

Check them:

```bash
systemctl list-timers 'questly-*'
journalctl -u questly-sweep.service -n 20
```

The units assume `/srv/questly/backend` and a `questly` service account. Adjust
`WorkingDirectory`, `User`, and `EnvironmentFile` to match the deployment; they
are written out rather than defaulted so a wrong path fails loudly at the first
run instead of silently running nothing.

## Install (cron)

```bash
sudo cp deploy/cron/questly.cron /etc/cron.d/questly
```

The cron file carries the same intervals as the timers. `/etc/cron.d` requires the
user field, which is why the entries name one.

## Railway

Railway runs the same image four times instead of installing units on a host:
`api` serves HTTP, and `sweep`, `reconcile` and `maintenance` are cron services
running the commands the systemd units run. The project is defined in
[`../.railway/railway.ts`](../.railway/railway.ts) — Railway's Infrastructure as
Code — and applied through the CLI (5.42.1 or newer, because the IaC engine
ships in it):

```bash
railway login
railway init                 # a new project, or `railway link` for an existing one
bun install                  # the `railway` package: the authoring file imports it
railway config plan          # what would be added, changed or removed
railway config apply
```

`railway config plan` evaluates `.railway/` as committed at `HEAD` (`--source-tree`
defaults to `git rev-parse HEAD:.railway`), so an uncommitted edit to the file is
invisible to it. The deployment itself builds the GitHub source named in the file,
which is why the commit must also be pushed and why Railway's GitHub App needs
access to the repository. To deploy an uncommitted change, `railway up --service
api` from `backend/` builds the local directory instead.

Railway's older Config as Code (`railway.json`, `railway.toml`) is deprecated and
closed to new services. Do not add one; a service may be managed by only one of
the two systems.

### What the file creates

| Service | Start command | Schedule |
|---|---|---|
| `api` | gunicorn on `$PORT` | — |
| `sweep` | `manage.py sweep` | `*/5 * * * *` |
| `reconcile` | `manage.py reconcile_top_ups`, then `reconcile_withdrawals` | `*/30 * * * *` |
| `maintenance` | `manage.py purge_orphan_objects`, then `purge_expired_documents`, then `purge_unverified_users` | `17 3 * * *` |

All four build `backend/Dockerfile`, run in the Singapore region, and read the
same `DATABASE_URL` from the Postgres service. The API's `preDeploy` command is
`manage.py migrate`, so a failed migration stops the deploy instead of leaving
old code on a new schema. The healthcheck is `/api/v1/health/` — liveness, since
Railway has no load balancer to ask the readiness probe.

Railway refuses cron schedules closer than five minutes apart and schedules in
UTC. The intervals here are the ones in `SWEEP_INTERVAL_MINUTES` and
`RECONCILE_INTERVAL_MINUTES`, and `apps/quests/tests/test_scheduling.py` fails if
any of the three schedules (timers, cron file, IaC file) drifts from them.

### After the first apply

- **Generate the address.** `railway domain --service api` creates the
  `*.up.railway.app` host. `config/settings.py` appends Railway's
  `RAILWAY_PUBLIC_DOMAIN` to `ALLOWED_HOSTS`, so the generated host needs no
  variable of its own; if the service was already running, redeploy it once
  (`railway redeploy --service api`) for the variable to reach the container, and
  a custom domain goes into `DJANGO_ALLOWED_HOSTS`. Railway's healthcheck arrives
  with `healthcheck.railway.app` as the `Host` header, which is why the IaC file
  sets that one.
- **Object storage.** Set `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`,
  `AWS_S3_ENDPOINT_URL`, `AWS_S3_REGION_NAME`, `AWS_S3_ADDRESSING_STYLE`, and
  `KTP_BUCKET_NAME` / `EVIDENCE_BUCKET_NAME` / `AVATAR_BUCKET_NAME` on the `api`
  and `maintenance` services — the IaC file marks them `preserve()`, so an
  `apply` will not delete them. Railway Buckets cannot back this app: they issue
  one credential pair per bucket, while `config/storage.py` signs all three
  buckets with one pair. Use an S3-compatible account (AWS S3, Cloudflare R2)
  whose key is scoped to the three buckets. Until then every upload answers
  `503 STORAGE_UNAVAILABLE`, which blocks identity verification, avatars and
  completion evidence, and `manage.py purge_orphan_objects` in the `maintenance`
  job exits with `NoCredentialsError`.

  **`variables: managed` is a trap worth knowing.** The IaC file owns every
  variable on its services, so a variable set in the dashboard or with `railway
  variable set` but *not* declared in `.railway/railway.ts` is deleted by the
  next `apply`. That is why each secret above is `preserve()`d rather than left
  out: `preserve()` means "keep whatever is there". Railway's own `RAILWAY_*`
  variables need no entry — they are injected at runtime, not stored as service
  variables.
- **Payment gateway.** `XENDIT_SECRET_KEY` (a `xnd_development_` key while
  `XENDIT_MODE=test`; the settings refuse a live key in test mode) and
  `XENDIT_WEBHOOK_TOKEN`, on the `api` and `reconcile` services — `reconcile`
  runs both reconciliation commands and exits with `CommandError:
  XENDIT_SECRET_KEY is not set` until they are there. Point Xendit's callbacks at
  `https://<host>/api/v1/wallet/top-ups/webhook/` and
  `https://<host>/api/v1/wallet/withdrawals/webhook/`. `XENDIT_MODE` is a literal
  in `.railway/railway.ts`, not a variable to set: going live is an edit to that
  file plus an `apply`, because a value set in the dashboard instead would be
  pruned by the next `apply`.
- **Admin account.** Register a key once (`railway ssh keys add`), then
  `railway ssh --service api python manage.py createsuperuser` creates the first
  Django admin login. `railway run` cannot do this: it runs the command on your
  machine with the service's variables, and the database is reachable only as
  `postgres.railway.internal`, inside the project's private network — the
  Postgres service has no public URL, so there is nothing to connect to locally.

### Two things the image does differently from a host install

- **Static files are collected at build time**, not at startup, and served by
  WhiteNoise from `STATIC_ROOT`; there is no separate static host. `STATIC_URL`
  is `/static/` so the admin's assets resolve below `/admin/`.
- **`SECURE_SSL_REDIRECT` is on, with the probes exempt.** Railway's healthcheck
  is plain HTTP and requires a 2xx; without `SECURE_REDIRECT_EXEMPT` it would get
  a `301` and the deploy would fail before any traffic arrived.

Email is wired through Resend's HTTPS API (`https://api.resend.com/emails`) via
`config.mail.ResendEmailBackend`, because Railway blocks outbound SMTP ports
(`25`, `465`, `587`) on non-Pro plans. Django 6.1 keeps the transport in
`MAILERS["default"]["OPTIONS"]`, which `config/settings.py` builds from
`RESEND_API_KEY`, `RESEND_API_URL` and `EMAIL_TIMEOUT`. Setting `RESEND_API_KEY`
selects the Resend backend; when it is unset the console backend is used, which
is right locally and fails `manage.py check --deploy` with `mail.E001`. The
scheduled services keep the console backend because they do not set
`RESEND_API_KEY`.

`DEFAULT_FROM_EMAIL` defaults to `Questly <onboarding@resend.dev>` when
`RESEND_API_KEY` is set. Without a verified custom domain on Resend,
`onboarding@resend.dev` can only deliver to the Resend account's own email
address; once a custom domain is verified in Resend, set `DEFAULT_FROM_EMAIL` to
an address on that domain (e.g. `Questly <noreply@questly.id>`) and store
`RESEND_API_KEY` as a Railway variable, never in git.

## The API process

`manage.py runserver` is a development server: single-threaded, no timeouts, and
Django says so on every start. Production runs **gunicorn** (it is a dependency of
`backend`, so `uv sync` installs it):

```bash
cd /srv/questly/backend
uv sync --frozen
uv run python manage.py migrate
uv run python manage.py collectstatic --noinput

# 4 workers is `2 x cores + 1` for a 2-vCPU host; the request work here is
# database-bound, so more workers than that mostly adds connection pressure.
uv run gunicorn config.wsgi:application \
  --bind 127.0.0.1:8000 \
  --workers 4 \
  --timeout 30 \
  --graceful-timeout 30 \
  --access-logfile - \
  --error-logfile -
```

- **`--timeout 30`** is above the slowest endpoint (an image upload with its
  re-encode) and below a load balancer's patience. A worker that exceeds it is
  killed and replaced, which is the behaviour a stuck request should get.
- **`--bind 127.0.0.1`**, not `0.0.0.0`: the reverse proxy terminates TLS and is
  the only thing that should reach the port.
- **`collectstatic`** populates `STATIC_ROOT` (`backend/staticfiles` by default,
  `DJANGO_STATIC_ROOT` to move it) for the Django admin. Nothing else in this
  project serves static files; the console in `admin/` is a separate build.
- **`CONN_MAX_AGE`** (`DJANGO_CONN_MAX_AGE`) is 0 by default, which opens and
  closes a connection per request. Set it to 60 on a host with no pooler, or to
  the pooler's idle timeout at most when there is one — a connection held longer
  than the pooler allows is a connection the pooler has already closed.

### The admin console

`admin/` is a Vite build, not a Django app. It can be served from the same host
as the API, or from a separate static host such as Vercel:

```bash
cd /srv/questly/admin
bun install --frozen-lockfile
bun run build          # tsc -b && vite build -> dist/
```

Serve `dist/` as static files from the reverse proxy, with a fallback to
`index.html` for the client-side routes (`/verifications`, `/moderation`, …). The
console's `src/lib/api.ts` uses a relative `/api/v1` prefix when `VITE_API_URL`
is unset (one origin, one proxy, no CORS preflight), and that full API base URL
when set — required for a cross-origin deployment such as Vercel. On Vercel the
repo-root `admin/vercel.json` supplies the SPA rewrite.

### Health and readiness

Two probes, both unauthenticated because the load balancer has no token:

| Path | Answers | Wire it to |
|---|---|---|
| `GET /api/v1/health/` | `200 {"status":"ok"}` from memory, touching nothing | the liveness probe — a failure means restart the process |
| `GET /api/v1/health/ready/` | `200` with `checks.database` and `checks.cache`, or `503` | the readiness probe — a failure means take it out of rotation |

Readiness runs `SELECT 1` on the database and a write-then-read against the
shared cache, because those are the two dependencies every request needs and the
cache is where the throttle counters live. Its body names only the failing
dependency — `{"status":"unavailable","checks":{"database":"unavailable",
"cache":"ok"}}` — and never an exception, a hostname, a port or a stack trace:
the endpoint is public by necessity, so the detail goes to the log with its
traceback and a bare word goes over the wire.

## The two cadences

| Unit | Interval | What it does |
|---|---|---|
| `questly-sweep` | 5 min | `manage.py sweep` — assignment timeout, quest expiry, auto-release, sanction expiry, in that order |
| `questly-reconcile` | 30 min | `manage.py reconcile_top_ups`, then `reconcile_withdrawals` |
| `questly-maintenance` | daily 03:17 | `manage.py purge_orphan_objects`, then `purge_expired_documents`, then `purge_unverified_users` |

The split is not cosmetic. The sweep is internal and idempotent: every step is a
no-op when nothing is due, so running it more often than necessary costs a few
queries. The reconciliation makes outbound calls to Xendit, and a gateway outage
must not be able to delay a quest from expiring — so it runs in its own unit, on
its own schedule, and a failure there is contained.

**The intervals are settings.** `SWEEP_INTERVAL_MINUTES` and
`RECONCILE_INTERVAL_MINUTES` in `backend/config/settings.py` are the source of
truth; the timer files carry the same numbers, and
`backend/apps/quests/tests/test_scheduling.py::CadenceTests` fails if the two
disagree. A schedule that silently drifts from the documented cadence is the
failure those settings exist to prevent, and nothing else in the suite would
catch it.

## Why one `sweep` command

The order between the sweeps is a rule, and a rule that lives in a crontab is a
rule nobody can read or test. `sweep` runs them in the contract's order — the
start-window timeout (T13) before the deadline sweep (T14) — so a quest that was
accepted and never started is recorded as `timed_out` rather than `expired`. The
two mean different things to the Adventurer's completion rate.

The individual commands still exist and still work for one-off use:

```bash
manage.py expire_quests --dry-run
manage.py expire_assignments --dry-run
manage.py auto_release --dry-run
manage.py expire_sanctions --dry-run
manage.py sweep --dry-run          # all four, counts only
```

## Not scheduled here

- `manage.py backfill_xp` — one-off, for quests paid before XP existed.
- `manage.py reconcile_top_ups` / `reconcile_withdrawals` — scheduled, but in the
  reconciliation unit rather than the sweep.
- The nightly gamification reconciliation the contract describes. `recalculate`
  is the function it would call; nothing schedules it, and it is not written.
- `manage.py purge_orphan_objects` / `purge_expired_documents` /
  `purge_unverified_users` — scheduled, but in the maintenance unit rather than
  the sweep: the first two touch object storage, the third reclaims unverified
  signups older than 24 hours.

## Production environment

Everything below is off by default, so a local run needs none of it: `DEBUG=true`
over plain HTTP keeps working, the mobile web build keeps reaching the API, and
the test suite is unaffected. A deployment sets them, and `manage.py check
--deploy` is the check that they were set.

| Variable | Production value | Why |
|---|---|---|
| `DJANGO_DEBUG` | `false` | A debug page prints settings, SQL and tracebacks |
| `DJANGO_SECRET_KEY` | a generated 50+ char value | Signs every JWT; rotating it signs everyone out |
| `DJANGO_ALLOWED_HOSTS` | the real hostnames, comma-separated | A wildcard lets a forged `Host` header through |
| `DJANGO_BEHIND_TLS_PROXY` | `true` | Trusts `X-Forwarded-Proto` from the proxy — without it Django sees plain HTTP behind TLS |
| `DJANGO_SECURE_SSL_REDIRECT` | `true` | Redirects HTTP to HTTPS |
| `DJANGO_SECURE_COOKIES` | `true` | Secure-only session **and** CSRF cookies |
| `DJANGO_SECURE_HSTS_SECONDS` | `31536000` | HSTS, one year. `0` (the default) sends no header — correct for a host that is not HTTPS-only |
| `DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS` | `true` | Only once every subdomain is HTTPS |
| `DJANGO_SECURE_HSTS_PRELOAD` | `true` | Only once you intend to submit to the preload list |
| `DJANGO_CONN_MAX_AGE` | `60` (or the pooler's idle timeout) | Reuse connections between requests |
| `RESEND_API_KEY` | your Resend API key (`re_…`) | Selects `config.mail.ResendEmailBackend` over HTTPS; leave unset locally to fall back to the console backend (`mail.E001` in a deployment). Kept as `preserve()` in `.railway/railway.ts` and never committed |
| `RESEND_API_URL` | `https://api.resend.com/emails` | Resend API endpoint (optional; defaults to `https://api.resend.com/emails`) |
| `EMAIL_TIMEOUT` | `10` | HTTPS request timeout in seconds |
| `DEFAULT_FROM_EMAIL` | `Questly <onboarding@resend.dev>` | Sender header; defaults to `Questly <onboarding@resend.dev>` when `RESEND_API_KEY` is set. Use a verified domain address to deliver to arbitrary recipients |
| `CORS_ALLOWED_ORIGINS` | the console's origin(s) | Defaults are `localhost:8081` for the dev server |
| `CORS_ALLOWED_ORIGIN_REGEXES` | `^https://[a-z0-9-]+\.vercel\.app$` | Allows Vercel production and preview deployments without listing each preview hostname |
| `CSRF_TRUSTED_ORIGINS` | `https://*.vercel.app` | Trusts Vercel origins for cookie-backed CSRF views |
| `DATABASE_URL` | `postgresql://…` | One URL instead of `POSTGRES_*`, which is what a managed platform hands over. It wins when both are set; `sslmode` in its query string is passed to psycopg |
| `RAILWAY_PUBLIC_DOMAIN` | set by Railway | Appended to `ALLOWED_HOSTS`, because the generated `*.up.railway.app` host does not exist when the deployment is configured |

`SECURE_REDIRECT_EXEMPT` is not a variable: the two health probes are exempt from
`SECURE_SSL_REDIRECT` in `config/settings.py`, because a platform healthcheck is
plain HTTP and requires a 2xx.

**`DJANGO_BEHIND_TLS_PROXY` and `DJANGO_SECURE_SSL_REDIRECT` travel together.**
Enabling the redirect without the proxy header is a redirect loop: Django never
learns the request was already HTTPS. Enabling the proxy header without a proxy
that overwrites it is worse — a client can send `X-Forwarded-Proto: https` itself.

The full check, as CI and a deployment run it:

```bash
DJANGO_DEBUG=false \
DJANGO_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(50))')" \
DJANGO_ALLOWED_HOSTS=questly.example.com \
DJANGO_BEHIND_TLS_PROXY=true DJANGO_SECURE_SSL_REDIRECT=true \
DJANGO_SECURE_COOKIES=true DJANGO_SECURE_HSTS_SECONDS=31536000 \
DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS=true DJANGO_SECURE_HSTS_PRELOAD=true \
DJANGO_CONN_MAX_AGE=60 \
RESEND_API_KEY=ci-placeholder \
DEFAULT_FROM_EMAIL="Questly <onboarding@resend.dev>" \
uv run python manage.py check --deploy
```

Expected: `System check identified no issues (0 silenced).`

### Push delivery

`PUSH_DISPATCHER` defaults to `apps.notifications.services.push.LocalDispatcher`,
which writes a DEBUG line and returns — no network call. Notifications are still
written and readable through `E-47`…`E-51`, because the row is the durable record
and the push is an optimisation on top of it. A deployment that wants delivery to
devices sets the variable to its own `PushDispatcher` implementation:

```bash
PUSH_DISPATCHER=myproject.push.ExpoDispatcher
```

The class implements one method — `dispatch(*, tokens, notification)` — and is
resolved per call, so a failure inside it never fails the request that produced
the notification. Nothing else changes: the tokens come from `PUSH_DEVICE`, which
`E-50` fills.

`X-Request-ID` is exposed to browsers by `CORS_EXPOSE_HEADERS` and allowed on
requests by `CORS_ALLOW_HEADERS`; both are set unconditionally, so a deployment
gets the same correlation behaviour the dev proxy has. The header is on every
response including the probes.

## Logs

Every record is one JSON object on stdout, which is where journald reads it:

```bash
journalctl -u questly-sweep.service -n 20
journalctl -u questly-sweep.service -o cat | jq -r 'select(.level=="ERROR") | .message'
```

Each line carries `time`, `level`, `logger`, `message`, `request_id`, and an
`extra` object for whatever the call site added. A request-scoped line has the id
from that request's `X-Request-ID`; a sweep line has `"-"`, because no request
produced it.

**The formatter redacts before it writes**: bearer tokens, JWTs,
`password=`/`token=` pairs, presigned-URL signatures, and 16-digit numbers
(identity and account numbers). That is a net rather than the policy — a call
site should not pass those values to a logger at all — but it is the difference
between a redacted line and a leaked one.

`DJANGO_LOG_LEVEL` sets the root level (default `INFO`).

## Cache and rate limits

The cache is Django's database backend over a `questly_cache` table in the same
PostgreSQL instance. `manage.py migrate` creates it; there is no service to start
and no second connection string to configure.

**Why the database and not Redis.** The rate limits are the only thing that
depends on the cache today, and they are a handful of short-lived counters. This
deployment already has exactly one stateful service to supervise, back up and
monitor; adding a second one for those counters would be more moving parts than
the problem is worth. The cost is a count, a read and a write per throttled
request on a connection the request has already opened.

**`MAX_ENTRIES` is a working-set size, not a safety net.** Django's
`DatabaseCache` runs `SELECT COUNT(*)` over the table on every write, and it
deletes expired rows *only* when that count passes `MAX_ENTRIES` — nothing sweeps
them below it. So the bound is simultaneously the table's steady size and the
per-write scan cost:

- Too high (Django's default of 100 000 would be), and every throttled request
  pays a scan over a table of dead throttle keys.
- Too low (Django's default of 300 is), and the cull starts deleting **live**
  counters in cache-key order, resetting a client's budget mid-window. The limit
  then lets more through than its rate says.

It is set to 10 000 in `backend/config/settings.py`, against a live working set of
a few thousand: seven scopes, of which two are keyed by IP per minute, one by IP
per hour, two by user per hour and two by user per day. With `CULL_FREQUENCY` at
Django's default of 3, the table oscillates between roughly 6 700 and 10 000 rows.

If traffic grows, raise it — and watch the symptom in the other direction: a rate
limit that admits more than its rate is a bound that is too low.

**Why it is not the default `LocMemCache`.** That backend is a dictionary inside
one worker. With N workers behind a load balancer, a limit of 20 logins per minute
becomes N x 20 — each worker counts only the requests it happened to receive, and
the ceiling a deployment believes it enforces is not the one it enforces.

If a later workload makes the round-trip matter, the migration to Redis is one
setting: replace the `default` entry in `CACHES` (`backend/config/settings.py`)
with `django.core.cache.backends.redis.RedisCache` pointed at a Redis URL, add the
`redis` Python package, and drop the table. Nothing else reads the cache by
backend-specific name.

The test suite pins `LocMemCache` in `config/settings_test.py` on purpose: tests
must not write counters into a table a running server is reading.

## Object storage

Three private S3-compatible buckets: identity documents, quest completion photos,
and profile avatars. Locally they are MinIO from `docker-compose.yml`; in a
deployment they are S3, and the backend reaches all three through the same client
— only the endpoint and the bucket names differ.

```bash
docker compose up -d minio minio-init
```

`minio-init` creates **all three** buckets once and then exits. It is a separate
service rather than a line in the README because a bucket that does not exist
makes every upload answer `503 STORAGE_UNAVAILABLE`, and "run this curl by hand"
is a setup step that gets forgotten.

| Setting | Value locally | What it holds |
|---|---|---|
| `KTP_BUCKET_NAME` | `questly-ktp` | identity documents (E-05) |
| `EVIDENCE_BUCKET_NAME` | `questly-evidence` | completion photos (E-34) |
| `AVATAR_BUCKET_NAME` | `questly-avatar` | profile photos (E-68) |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | `questly` / `questly-secret` | — |
| `AWS_S3_ENDPOINT_URL` | `http://127.0.0.1:9000` | — |
| `AWS_S3_PUBLIC_ENDPOINT_URL` | unset — same as `AWS_S3_ENDPOINT_URL` | The host presigned URLs are signed for. Set it when readers reach storage at a different address than the API does; a signed URL is bound to its host, so a reader cannot rewrite one. |
| `AWS_S3_ADDRESSING_STYLE` | `path` — MinIO serves buckets path-style | — |

**Three buckets, not one with three prefixes.** A prefix is a naming convention;
a bucket is a policy. An IAM principal scoped to `KTP_BUCKET_NAME` cannot read the
evidence or avatar bucket, so a mistake in one path cannot expose the others. A
deployment gives the application exactly those three buckets and nothing else.
Avatars get a bucket of their own rather than a prefix in either of the other two
because they are the one class meant to be drawn on quest cards for anyone signed
in to see, while a KTP and a proof of work are not — separate buckets are what let
the two private classes stay readable only by signature.

**All three buckets are private and nothing here can make them otherwise.** No ACL
is set on upload, no custom domain is configured, and every read is a presigned
URL that expires in `PRESIGNED_URL_TTL_SECONDS` (600). A signed URL is a bearer
token for one document, one photo or one avatar: it is never logged, never cached,
and never embedded in a notification.

Completion photos are additionally bounded and re-encoded on the way in —
`EVIDENCE_MAX_BYTES` (8 MB), `EVIDENCE_MIN_WIDTH`/`EVIDENCE_MIN_HEIGHT`
(320x240), `EVIDENCE_MAX_ITEMS` (5 per quest). The re-encode is what strips EXIF,
so a photo of a doorstep does not carry the coordinates of the doorstep.

Avatars are bounded and re-encoded the same way — `AVATAR_MAX_BYTES` (5 MB),
`AVATAR_MIN_WIDTH`/`AVATAR_MIN_HEIGHT` (96x96).

### If the MinIO image is unavailable

Some networks and registries refuse `minio/minio` — this one did, on every tag,
from Docker Hub, Quay and GHCR alike. Nothing in the backend is MinIO-specific, so
any S3-compatible server works. Two that do:

**`versitygw` — used to verify this build.** It enforces bucket policy and
presigned signatures, which is exactly what has to be true for the privacy claim
to mean anything.

```bash
mkdir -p /tmp/vgw-data
podman run -d --name vgw -p 9000:7070 \
  -e ROOT_ACCESS_KEY=questly -e ROOT_SECRET_KEY=questly-secret \
  -v /tmp/vgw-data:/data:Z \
  docker.io/versity/versitygw:latest posix /data
```

Then create the bucket once:

```bash
.venv/bin/python -c "
import boto3
from botocore.config import Config
c = boto3.client('s3', endpoint_url='http://127.0.0.1:9000',
                 aws_access_key_id='questly', aws_secret_access_key='questly-secret',
                 region_name='us-east-1',
                 config=Config(s3={'addressing_style': 'path'}))
c.create_bucket(Bucket='questly-ktp')
c.create_bucket(Bucket='questly-evidence')
"
```

Verified against it: an upload through the API, then the signed URL the review
endpoint returns answers `200 image/jpeg`, while the same path without its query
string answers `403`, a signature with one character changed answers `403`, and a
URL past two minutes with `X-Amz-Expires=60` answers `403`.

**`moto` — convenient, and it checks nothing.** It is already a dev dependency:

```bash
cd backend
.venv/bin/moto_server -H 127.0.0.1 -p 9000
```

It serves an object to anyone who asks, with a valid signature, a corrupted one,
or none. The tests prove the backend *asks* for a signed URL; they cannot prove
the store *enforces* the signature, because moto does not. Use it for
request-level work, and use MinIO or `versitygw` at least once before trusting the
privacy claim.

### The orphan sweep

An object written without a committed row is deleted within
`ORPHAN_OBJECT_MAX_AGE_HOURS` (24):

```bash
direnv exec . .venv/bin/python manage.py purge_orphan_objects --dry-run
direnv exec . .venv/bin/python manage.py purge_orphan_objects
```

The upload path deletes its own object when the row fails to commit, so the sweep
exists for the case that path cannot cover: the process dying between the write
and the delete. **One run sweeps all three buckets** — identity documents,
completion evidence and profile photos. A deployment that remembered one timer and
forgot the others would leave the rest growing forever.

It is not part of `sweep`, because it touches object storage rather than the
database and a storage outage must not delay a quest from expiring. It runs on
`questly-maintenance` (daily, 03:17) together with the retention purge below.

### The retention purge

A decision sets `retention_until` — `KTP_RETENTION_YEARS` (5) from the moment of
the decision. When it passes, the image is deleted:

```bash
direnv exec . .venv/bin/python manage.py purge_expired_documents --dry-run
direnv exec . .venv/bin/python manage.py purge_expired_documents
```

The submission row survives; `document_state` becomes `purged` and `object_key` is
cleared. What expires is the identity document, not the record that a decision was
made — an audit trail that forgets its decisions is not one. Each purge writes
`ktp_document_purged` with the retention deadline and the key that was removed.

Run it daily alongside the orphan sweep — both live in the same unit
(`questly-maintenance.service`, 03:17). It is deliberately not part of `sweep`:
that command is about quest state, and a storage outage must not be able to delay
a quest from expiring.

If the delete fails because storage is unreachable, `delete_document` tolerates it
and the row is still marked purged. The object is then referenced by nothing,
which is what the orphan sweep deletes — a failed purge degrades to a deferred
one.
