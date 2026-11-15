"""The audit log: one append-only row per decision an Admin made, or the system's.

One module, re-exported here because `apps.audit.models` is the name Django, the
migrations and every caller already use. The split is for navigation; the import
path stays.

- `log` — `AuditLog`, and the `AuditAction` catalogue its `action` column draws
  from. The catalogue lives beside the row because a value with no writer is a
  filter that silently lies.
"""

from .log import AuditAction, AuditLog

__all__ = [
    "AuditAction",
    "AuditLog",
]
