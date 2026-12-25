"""What a publish request accepts, and what a quest looks like in a response."""

from datetime import timedelta
from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers

from apps.quests.enums import ApplicationStatus, QuestCategory, QuestStatus
from apps.quests.geo import FUZZY_DECIMAL_PLACES, FUZZY_RADIUS_M, fuzzy_center
from apps.quests.models import (
    MAX_LEVEL,
    MAX_PAYMENT_AMOUNT,
    MIN_LEVEL,
    MIN_PAYMENT_AMOUNT,
    Quest,
    QuestApplication,
    QuestEvidence,
)
from apps.quests.policy import auto_release_enabled
from apps.users.enums import AccountStatus, VerificationStatus
from apps.users.services.avatars import photo_url

MIN_TITLE_LENGTH = 5
MAX_TITLE_LENGTH = 100
MAX_DESCRIPTION_LENGTH = 2000
MIN_LEAD_TIME = timedelta(hours=1)
MAX_WINDOW = timedelta(days=14)


class QuestLocationInputSerializer(serializers.Serializer):
    latitude = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        min_value=Decimal(-90),
        max_value=Decimal(90),
    )
    longitude = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        min_value=Decimal(-180),
        max_value=Decimal(180),
    )


class QuestCreateSerializer(serializers.Serializer):
    """Validates a publish request.

    The same rules exist as database constraints; this layer exists to return
    them as per-field errors instead of an IntegrityError. Where the two differ,
    the database is the authority.
    """

    title = serializers.CharField(
        min_length=MIN_TITLE_LENGTH,
        max_length=MAX_TITLE_LENGTH,
        trim_whitespace=True,
    )
    description = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
        max_length=MAX_DESCRIPTION_LENGTH,
        trim_whitespace=True,
    )
    category = serializers.ChoiceField(choices=QuestCategory.choices)
    location = QuestLocationInputSerializer()
    payment_amount = serializers.IntegerField(
        min_value=MIN_PAYMENT_AMOUNT,
        max_value=MAX_PAYMENT_AMOUNT,
    )
    minimum_level = serializers.IntegerField(
        min_value=MIN_LEVEL,
        max_value=MAX_LEVEL,
        default=MIN_LEVEL,
    )
    start_by = serializers.DateTimeField()
    expires_at = serializers.DateTimeField()

    def validate(self, attrs):
        now = timezone.now()
        start_by = attrs["start_by"]
        expires_at = attrs["expires_at"]

        if start_by <= now:
            raise serializers.ValidationError({"start_by": ["must be in the future"]})
        if start_by >= expires_at:
            raise serializers.ValidationError(
                {"start_by": ["must be before expires_at"]}
            )
        if expires_at < now + MIN_LEAD_TIME:
            raise serializers.ValidationError(
                {"expires_at": ["must be at least 1 hour from now"]}
            )
        if expires_at > now + MAX_WINDOW:
            raise serializers.ValidationError(
                {"expires_at": ["must be at most 14 days from now"]}
            )
        return attrs

    def create(self, validated_data):
        location = validated_data.pop("location")
        return Quest.objects.create(
            latitude=location["latitude"],
            longitude=location["longitude"],
            **validated_data,
        )


def money(value: Decimal) -> str:
    """A money amount as the API always prints it: two decimals, as a string.

    Balances and amounts read from a `DecimalField` arrive with two places
    already, but a value computed in memory does not — `split_commission` rounds
    the commission to whole rupiah, so `str()` gives "5000" next to "45000.00"
    for the net. Two renderings of the same kind of number in one response is how
    a client ends up parsing one of them as an integer.
    """
    return str(Decimal(value).quantize(Decimal("0.01")))


def confirmation_deadline(quest: Quest) -> dict:
    """When the platform will confirm on the Quest Giver's behalf, if ever.

    Read from `quest.confirmation_deadline_at`, which is written once at
    completion, rather than recomputed from the current setting: the deadline is
    a promise made when the work was finished, and shortening or lengthening the
    window later must not move it for a quest already waiting.

    `null` before completion, because there is nothing to confirm yet, and `null`
    when the deployment has the sweep switched off, because a promise the worker
    will not keep is worse than no promise.
    """
    enabled = auto_release_enabled()
    at = quest.confirmation_deadline_at if enabled else None
    return {
        "auto_release_enabled": enabled,
        "auto_release_at": at.isoformat() if at is not None else None,
    }


def quest_payload(
    quest: Quest,
    viewer_id,
    distance_km: float | None = None,
    my_application: QuestApplication | None = None,
    application_count: int | None = None,
) -> dict:
    """The quest object as one viewer sees it.

    Built in one place on purpose: a second builder is how a list endpoint
    leaks the precise point that the detail endpoint carefully hides.
    """
    # Compared through the related object: django-stubs does not expose the
    # `<fk>_id` attribute to pyright, and every caller select_relateds it.
    is_giver = quest.quest_giver.id == viewer_id

    is_accepted_adventurer = (
        my_application is not None
        and my_application.status == ApplicationStatus.ACCEPTED
        and quest.status in {QuestStatus.ACCEPTED, QuestStatus.IN_PROGRESS}
    )

    # The precise point goes to the owner always, and to the accepted Adventurer
    # only while the work is live. After that it is history, and the owner is the
    # only one who keeps it.
    if is_giver or is_accepted_adventurer:
        location = {
            "precision": "precise",
            "point": {
                "latitude": str(quest.latitude),
                "longitude": str(quest.longitude),
            },
            "label": None,
        }
    else:
        center_lat, center_lng = fuzzy_center(quest.latitude, quest.longitude)
        location = {
            "precision": "fuzzy",
            "center": {
                "latitude": str(center_lat),
                "longitude": str(center_lng),
            },
            "radius_m": FUZZY_RADIUS_M,
            "label": None,
        }

    if is_giver:
        my_role = "quest_giver"
    elif is_accepted_adventurer:
        my_role = "accepted_adventurer"
    elif my_application is not None:
        my_role = "applicant"
    else:
        my_role = "viewer"

    from apps.quests.enums import LIVE_APPLICATION_STATUSES
    from apps.quests.serializers.application import application_payload
    from apps.quests.services.applications import can_reassign_quest

    assigned_applicant = None
    is_participant_suspended = False
    if (is_giver or is_accepted_adventurer) and quest.status in {
        QuestStatus.ACCEPTED,
        QuestStatus.IN_PROGRESS,
        QuestStatus.COMPLETED,
        QuestStatus.PAID,
    }:
        accepted_app = (
            QuestApplication.objects.select_related("adventurer")
            .filter(quest=quest, status=ApplicationStatus.ACCEPTED)
            .first()
        )
        if accepted_app is not None:
            adv = accepted_app.adventurer
            is_participant_suspended = adv.account_status == AccountStatus.SUSPENDED
            # Hide suspended executor details from non-owners.
            if is_giver or not is_participant_suspended:
                assigned_applicant = {
                    "application_id": str(accepted_app.id),
                    "id": str(adv.id),
                    "username": adv.username,
                    "photo_url": photo_url(adv.avatar_key),
                    "level": adv.level,
                    "trust_score": str(adv.trust_score),
                    "is_verified": (
                        adv.verification_status == VerificationStatus.VERIFIED
                    ),
                    "account_status": adv.account_status,
                    "is_suspended": is_participant_suspended,
                    "message": accepted_app.message,
                    "accepted_at": (
                        quest.accepted_at.isoformat() if quest.accepted_at else None
                    ),
                }

    # Role-based applicant visibility: Quest Giver sees live applicants (active
    # first, then suspended with `is_suspended=True`; banned excluded). Public /
    # other Adventurers never receive suspended or banned applicants.
    visible_applicants: list[dict] = []
    if is_giver:
        owner_apps = list(
            QuestApplication.objects.select_related("adventurer")
            .filter(quest=quest, status__in=LIVE_APPLICATION_STATUSES)
            .exclude(adventurer__account_status=AccountStatus.BANNED)
            .order_by("applied_at", "id")
        )
        owner_apps.sort(
            key=lambda row: row.adventurer.account_status == AccountStatus.SUSPENDED
        )
        visible_applicants = [
            application_payload(row, include_moderation_state=True)
            for row in owner_apps
        ]

    can_release_suspended_assignee = (
        is_giver
        and quest.status in {QuestStatus.ACCEPTED, QuestStatus.IN_PROGRESS}
        and is_participant_suspended
        and not QuestEvidence.objects.filter(quest=quest).exists()
    )

    payload = {
        "id": str(quest.id),
        "title": quest.title,
        "description": quest.description,
        "category": quest.category,
        "payment_amount": quest.payment_amount,
        "currency": "IDR",
        "minimum_level": quest.minimum_level,
        "status": quest.status,
        "location": location,
        "quest_giver": {
            "id": str(quest.quest_giver.id),
            "username": quest.quest_giver.username,
            "level": quest.quest_giver.level,
            "trust_score": str(quest.quest_giver.trust_score),
            "photo_url": photo_url(quest.quest_giver.avatar_key),
        },
        # Only the owner learns how many people are competing for the quest.
        "application_count": (application_count or 0) if is_giver else None,
        "start_by": quest.start_by.isoformat(),
        "expires_at": quest.expires_at.isoformat(),
        "accepted_at": quest.accepted_at.isoformat() if quest.accepted_at else None,
        "reassign_count": quest.reassign_count if is_giver else None,
        "can_reassign": can_reassign_quest(quest) if is_giver else False,
        "revision_count": quest.revision_count,
        "max_revisions": 2,
        "can_request_revision": (
            is_giver
            and quest.status == QuestStatus.COMPLETED
            and quest.revision_count < 2
        ),
        "revision_note": quest.revision_note or None,
        "confirmation_deadline_at": (
            quest.confirmation_deadline_at.isoformat()
            if quest.confirmation_deadline_at
            else None
        ),
        "assigned_applicant": assigned_applicant,
        "applicants": visible_applicants,
        "is_participant_suspended": is_participant_suspended,
        "can_release_suspended_assignee": can_release_suspended_assignee,
        "created_at": quest.created_at.isoformat(),
        "my_application": (
            {
                "id": str(my_application.id),
                "status": my_application.status,
                "applied_at": my_application.applied_at.isoformat(),
            }
            if my_application is not None
            else None
        ),
        "my_role": my_role,
    }

    if is_giver:
        tip = getattr(quest, "tip", None)
        payload["tip_amount"] = tip.amount if tip else None

    # Present only when the request supplied a position, so a caller can tell
    # "0 km away" from "distance unknown".
    if distance_km is not None:
        payload["distance_km"] = round(distance_km, 2)

    return payload


__all__ = [
    "FUZZY_DECIMAL_PLACES",
    "QuestCreateSerializer",
    "QuestLocationInputSerializer",
    "confirmation_deadline",
    "money",
    "quest_payload",
]
