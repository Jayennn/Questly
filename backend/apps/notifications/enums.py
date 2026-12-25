"""The notification vocabulary, fixed by the API contract.

`NotificationType` is the union of the contract's `notification_type` enum
(§3.12) and its production matrix (§16.2). Every value has a producer in
`apps/notifications/services/emitting.py` or in the domain service that raises
it — a value with no writer would be a branch a client could never take, which
is the same defect as an error code nothing raises.
"""

from django.db import models


class NotificationType(models.TextChoices):
    """Every notification the API can carry."""

    NEW_APPLICATION = "new_application"
    APPLICATION_APPROVED = "application_approved"
    APPLICATION_REJECTED = "application_rejected"
    ASSIGNMENT_TIMED_OUT = "assignment_timed_out"
    QUEST_CANCELLED = "quest_cancelled"
    QUEST_REOPENED = "quest_reopened"
    QUEST_EXPIRED = "quest_expired"
    EVIDENCE_UPLOADED = "evidence_uploaded"
    FUNDS_RELEASED = "funds_released"
    TIP_RECEIVED = "tip_received"
    NEW_RATING = "new_rating"
    VERIFICATION_APPROVED = "verification_approved"
    VERIFICATION_REJECTED = "verification_rejected"
    WITHDRAWAL_SETTLED = "withdrawal_settled"
    WITHDRAWAL_FAILED = "withdrawal_failed"
    SANCTION_LIFTED = "sanction_lifted"
    NEW_MESSAGE = "new_message"
    MESSAGE_REMOVED = "message_removed"


class PushPlatform(models.TextChoices):
    """The device families Expo Push accepts."""

    ANDROID = "android"
    IOS = "ios"
