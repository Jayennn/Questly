# Deployment

Two scheduled units, and nothing else. Everything the product promises on a timer
— a quest expiring, an assignment timing out, escrow auto-releasing, a suspension
lapsing — depends on these running.

## Install (systemd)

```bash
sudo cp deploy/systemd/questly-*.service /etc/systemd/system/
sudo cp deploy/systemd/questly-*.timer   /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now questly-sweep.timer questly-reconcile.timer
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

## The two cadences

| Unit | Interval | What it does |
|---|---|---|
| `questly-sweep` | 5 min | `manage.py sweep` — assignment timeout, quest expiry, auto-release, sanction expiry, in that order |
| `questly-reconcile` | 30 min | `manage.py reconcile_top_ups`, then `reconcile_withdrawals` |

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

Identity documents live in a private S3-compatible bucket. Locally that is MinIO
from `docker-compose.yml`; in a deployment it is S3, and the backend reaches both
through the same client — only the endpoint differs.

```bash
docker compose up -d minio minio-init
```

`minio-init` creates the bucket once and then exits. It is a separate service
rather than a line in the README because a bucket that does not exist makes every
upload answer `503`, and "run this curl by hand" is a setup step that gets
forgotten.

| Setting | Value locally |
|---|---|
| `KTP_BUCKET_NAME` | `questly-ktp` |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | `questly` / `questly-secret` |
| `AWS_S3_ENDPOINT_URL` | `http://127.0.0.1:9000` |
| `AWS_S3_ADDRESSING_STYLE` | `path` — MinIO serves buckets path-style |

**The bucket is private and nothing here can make it otherwise.** No ACL is set
on upload, no custom domain is configured, and every read is a presigned URL that
expires in `PRESIGNED_URL_TTL_SECONDS` (600). A signed URL is a bearer token for
one identity document: it is never logged, never cached, and never embedded in a
notification.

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
and the delete. It is not part of `sweep`, because it touches object storage
rather than the database and a storage outage must not delay a quest from
expiring — run it on its own timer, daily is enough.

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

Run it daily alongside the orphan sweep. It is deliberately not part of `sweep`:
that command is about quest state, and a storage outage must not be able to delay
a quest from expiring.

If the delete fails because storage is unreachable, `delete_document` tolerates it
and the row is still marked purged. The object is then referenced by nothing,
which is what the orphan sweep deletes — a failed purge degrades to a deferred
one.
