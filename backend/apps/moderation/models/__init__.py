"""What was reported, and what an Admin decided about it.

Two records, because they answer different questions. A `Report` is a person's
complaint and exists whether or not anybody acts on it; a `ModerationAction` is
the decision, which may resolve a report and may just as well have been taken on
the Admin's own observation. Neither is the audit log: the log says what happened
to the system, these say what was reported and what was decided.

One module per record, re-exported here because `apps.moderation.models` is the
name Django, the migrations and every caller already use. The split is for
navigation; the import path stays.

- `report` — `Report`, and the vocabulary it is filed in: target type, category,
  status, and resolution.
- `action` — `ModerationAction`, and `ModerationActionType` beside it, because
  the enum exists only to label these rows.

The report's target is polymorphic (`target_type` + `target_id`), so a report
outlives the quest or account it names — which is the whole point: the record of
a complaint must not disappear with the thing complained about.
"""

from .action import ModerationAction, ModerationActionType
from .report import (
    Report,
    ReportCategory,
    ReportResolution,
    ReportStatus,
    ReportTargetType,
)

__all__ = [
    "ModerationAction",
    "ModerationActionType",
    "Report",
    "ReportCategory",
    "ReportResolution",
    "ReportStatus",
    "ReportTargetType",
]
