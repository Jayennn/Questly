"""Refuse `UPDATE` and `DELETE` on `audit_auditlog` in the database.

`AUDIT_LOG` is append-only: no endpoint may update or delete an entry,
including Admin endpoints. The model's `save()` guard only covers ORM writes
that go through an instance; a queryset `.update()`, `.delete()`, a data
migration, or a psql session bypass it. A trigger is the narrowest place that
covers every caller.

`restrict_violation` (SQLSTATE 23001) makes Django surface the refusal as
`IntegrityError`, the same class a unique or check violation raises, so callers
do not need a second exception vocabulary for "this table is immutable".

The trigger belongs to the table, not to the model: any later migration that
recreates `audit_auditlog` (a `CREATE TABLE … LIKE` plus a rename, a squash, or
a manual copy) must re-install it. A plain `ALTER TABLE … RENAME` is safe,
because the trigger follows the table's OID. `tests/models/test_identity_models.py`
asserts the trigger exists so that a silent loss fails the suite rather than
quietly un-protecting the table.
"""

from django.db import migrations

CREATE_TRIGGER = """
CREATE FUNCTION questly_audit_log_append_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'AUDIT_LOG is append-only; % is refused', TG_OP
        USING ERRCODE = 'restrict_violation',
              HINT = 'Write a new row instead of changing or removing one.';
END;
$$;

CREATE TRIGGER audit_log_append_only
    BEFORE UPDATE OR DELETE ON audit_auditlog
    FOR EACH ROW EXECUTE FUNCTION questly_audit_log_append_only();
"""

DROP_TRIGGER = """
DROP TRIGGER IF EXISTS audit_log_append_only ON audit_auditlog;
DROP FUNCTION IF EXISTS questly_audit_log_append_only();
"""


class Migration(migrations.Migration):
    """Install the PostgreSQL trigger blocking UPDATE and DELETE on audit_auditlog."""

    dependencies = [
        ("audit", "0002_auditlog_audit_actor_created_idx_and_more"),
    ]

    operations = [
        migrations.RunSQL(sql=CREATE_TRIGGER, reverse_sql=DROP_TRIGGER),
    ]
