"""The notification vocabulary, fixed by the API contract.

`NotificationType` is the union of the contract's `notification_type` enum
(§3.12) and its production matrix (§16.2). Every value has a producer in
`apps/notifications/services/emitting.py` or in the domain service that raises
it — a value with no writer would be a branch a client could never take, which
is the same defect as an error code nothing raises.

`new_message` and `message_removed` are declared and not produced: chat is
Post-MVP (`E-39`, `E-40`, `E-46`, `E-67`), and the contract fixes the enum
before the feature exists so that adding chat later does not change a client's
type table.
"""

from django.db import models


class NotificationType(models.TextChoices):
    """Every notification the API can carry."""

    # Quest applications (FR-036 to FR-038).
    NEW_APPLICATION = "new_application"
    APPLICATION_APPROVED = "application_approved"
    APPLICATION_REJECTED = "application_rejected"
    # The assignment ended without the work starting, and the quest reopened.
    ASSIGNMENT_TIMED_OUT = "assignment_timed_out"
    # The quest was ended: by its giver, by an Admin, or by the deadline sweep.
    QUEST_CANCELLED = "quest_cancelled"
    QUEST_REOPENED = "quest_reopened"
    QUEST_EXPIRED = "quest_expired"
    # Work evidence and its payout.
    EVIDENCE_UPLOADED = "evidence_uploaded"
    FUNDS_RELEASED = "funds_released"
    # Ratings and identity review.
    NEW_RATING = "new_rating"
    VERIFICATION_APPROVED = "verification_approved"
    VERIFICATION_REJECTED = "verification_rejected"
    # Money leaving the system.
    WITHDRAWAL_SETTLED = "withdrawal_settled"
    WITHDRAWAL_FAILED = "withdrawal_failed"
    # Moderation.
    SANCTION_LIFTED = "sanction_lifted"
    # Declared for chat, which is not built.
    NEW_MESSAGE = "new_message"
    MESSAGE_REMOVED = "message_removed"


class PushPlatform(models.TextChoices):
    """The device families Expo Push accepts."""

    ANDROID = "android"
    IOS = "ios"
