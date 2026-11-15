"""HTTP surface for reports and Admin moderation.

One module per resource, mirroring the three groupings in `urls.py`: the reports a
user files and the decisions an Admin takes on them, quest moderation, and user
moderation. Re-exported here because `apps.moderation.urls` and any caller refer
to `views.<name>`. Views stay thin: they authenticate, hand the request to a
service or a selector, and translate a `ServiceError` into the error envelope. No
view makes a decision about a report.
"""

from .quests import quest_moderation, reported_quests
from .reports import (
    create,
    forward,
    reject,
    report_detail,
    report_list,
    report_payload,
)
from .users import reported_users, user_detail

__all__ = [
    "create",
    "forward",
    "quest_moderation",
    "reject",
    "report_detail",
    "report_list",
    "report_payload",
    "reported_quests",
    "reported_users",
    "user_detail",
]
