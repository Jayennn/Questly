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
