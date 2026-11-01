"""Request and response serializers for quest lifecycle and browsing endpoints.

Encapsulates input validation for quest creation, applications, decisions, and
location tracking, as well as canonical dictionary formatters for quests and
participants across all visibility roles.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from django.conf import settings
from django.utils import timezone
from rest_framework import serializers

from apps.accounts.models import User
from apps.accounts.serializers import BodyPolicy
from apps.quests.location_permissions import (
    get_quest_applications,
    resolve_viewer_role,
    serialize_quest_location,
)
from apps.quests.models import (
    MAX_EXPIRY_WINDOW,
    MAX_MINIMUM_LEVEL,
    MAX_QUEST_PAYMENT,
    MIN_EXPIRY_WINDOW,
    MIN_MINIMUM_LEVEL,
    MIN_QUEST_PAYMENT,
    Quest,
    QuestApplication,
    QuestCategory,
)
from apps.wallet.serializers import StrictIntegerField
from config.canonical import iso_utc


class LocationInputSerializer(BodyPolicy):
    """Validate geographic coordinates and human-readable label for a new quest."""

    strict = True

    latitude = serializers.FloatField(min_value=-90.0, max_value=90.0)
    longitude = serializers.FloatField(min_value=-180.0, max_value=180.0)
    label: Any = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")


class QuestPublishSerializer(BodyPolicy):
    """Validate request payload when publishing a new quest."""

    strict = True

    title = serializers.CharField(min_length=5, max_length=settings.MAX_QUEST_TITLE_LENGTH)
    description = serializers.CharField(min_length=20, max_length=2000)
    category = serializers.ChoiceField(choices=QuestCategory.choices)
    payment_amount = StrictIntegerField(
        min_value=MIN_QUEST_PAYMENT,
        max_value=MAX_QUEST_PAYMENT,
    )
    minimum_level = StrictIntegerField(
        min_value=MIN_MINIMUM_LEVEL,
        max_value=MAX_MINIMUM_LEVEL,
    )
    start_by = serializers.DateTimeField()
    expires_at = serializers.DateTimeField()
    location = LocationInputSerializer()

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Validate start window ordering and deadline bounds relative to the present moment."""
        now = timezone.now()
        start_by: datetime = attrs["start_by"]
        expires_at: datetime = attrs["expires_at"]

        errors: dict[str, list[str]] = {}
        if start_by <= now:
            errors.setdefault("start_by", []).append("must be in the future")

        if start_by >= expires_at:
            errors.setdefault("start_by", []).append("must be before expires_at")

        if expires_at < now + MIN_EXPIRY_WINDOW:
            errors.setdefault("expires_at", []).append("must be at least 1 hour in the future")

        if expires_at > now + MAX_EXPIRY_WINDOW:
            errors.setdefault("expires_at", []).append("must be at most 14 days in the future")

        if errors:
            raise serializers.ValidationError(errors)

        return attrs


class QuestCancelSerializer(BodyPolicy):
    """Validate optional cancellation reason submitted by the Quest Giver."""

    strict = True

    reason = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class QuestApplySerializer(BodyPolicy):
    """Validate optional message submitted with an Adventurer application."""

    strict = True

    message = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class QuestApplicantApproveSerializer(BodyPolicy):
    """Validate application selection submitted by the Quest Giver."""

    strict = True

    application_id = serializers.UUIDField()


QuestApproveSerializer = QuestApplicantApproveSerializer


class QuestApplicantRejectSerializer(BodyPolicy):
    """Validate application rejection submitted by the Quest Giver."""

    strict = True

    application_id = serializers.UUIDField()
    reason = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


QuestRejectSerializer = QuestApplicantRejectSerializer


class QuestAssignmentCancelSerializer(BodyPolicy):
    """Validate withdrawal reason submitted by the assigned Adventurer."""

    strict = True

    reason = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class LocationUpdateSerializer(BodyPolicy):
    """Validate real-time location coordinate updates sent by the active Adventurer."""

    strict = True

    latitude = serializers.FloatField(min_value=-90.0, max_value=90.0)
    longitude = serializers.FloatField(min_value=-180.0, max_value=180.0)
    accuracy_m = serializers.IntegerField(
        min_value=0, max_value=5000, required=False, allow_null=True
    )
    recorded_at = serializers.DateTimeField(required=False, allow_null=True)


def serialize_quest_giver(giver: User) -> dict[str, Any]:
    """Format the Quest Giver profile summary for quest representations."""
    return {
        "id": str(giver.id),
        "full_name": giver.full_name,
        "photo_url": getattr(giver, "photo_url", None) or None,
        "level": giver.level,
        "trust_score": float(giver.trust_score),
        "completed_quests": getattr(giver, "completed_quests", 0),
    }


def serialize_adventurer(adventurer: User) -> dict[str, Any]:
    """Format an Adventurer candidate summary with trust and verification attributes."""
    return {
        "id": str(adventurer.id),
        "full_name": adventurer.full_name,
        "photo_url": getattr(adventurer, "photo_url", None) or None,
        "level": adventurer.level,
        "trust_score": float(adventurer.trust_score),
        "completion_rate": 0.0,
        "completed_quests": getattr(adventurer, "completed_quests", 0),
        "cancelled_after_approval": 0,
        "account_status": adventurer.account_status,
        "verification_status": adventurer.verification_status,
    }


def serialize_application(application: QuestApplication) -> dict[str, Any]:
    """Format one quest application with applicant profile and decision timestamp."""
    return {
        "id": str(application.id),
        "quest_id": str(application.quest_id),
        "adventurer": serialize_adventurer(application.adventurer),
        "status": application.status,
        "applied_at": iso_utc(application.applied_at),
        "decided_at": iso_utc(application.decided_at),
    }


def serialize_quest(quest: Quest, viewer: User | None = None) -> dict[str, Any]:
    """Format full quest dictionary with viewer-specific visibility and role attributes."""
    giver = quest.quest_giver
    role = resolve_viewer_role(quest, viewer)

    distance_km: float | None = None
    if hasattr(quest, "distance") and quest.distance is not None:
        distance_km = round(quest.distance.km, 1)

    applications = get_quest_applications(quest)

    application_count: int | None = None
    if viewer is not None and viewer.id == quest.quest_giver_id:
        application_count = len(applications)

    my_application: dict[str, Any] | None = None
    if viewer is not None:
        for app in applications:
            if app.adventurer_id == viewer.id:
                my_application = {
                    "id": str(app.id),
                    "status": app.status,
                    "applied_at": iso_utc(app.applied_at),
                }
                break

    data: dict[str, Any] = {
        "id": str(quest.id),
        "title": quest.title,
        "description": quest.description,
        "category": quest.category,
        "payment_amount": quest.payment_amount,
        "currency": "IDR",
        "minimum_level": quest.minimum_level,
        "status": quest.status,
        "location": serialize_quest_location(quest, viewer),
        "distance_km": distance_km,
        "quest_giver": serialize_quest_giver(giver),
        "application_count": application_count,
        "start_by": iso_utc(quest.start_by),
        "expires_at": iso_utc(quest.expires_at),
        "created_at": iso_utc(quest.created_at),
        "my_application": my_application,
        "my_role": role,
    }

    if quest.accepted_at:
        data["accepted_at"] = iso_utc(quest.accepted_at)
    if quest.started_at:
        data["started_at"] = iso_utc(quest.started_at)
    if quest.completed_at:
        data["completed_at"] = iso_utc(quest.completed_at)
    if quest.confirmation_deadline_at:
        data["confirmation_deadline_at"] = iso_utc(quest.confirmation_deadline_at)
    if quest.paid_at:
        data["paid_at"] = iso_utc(quest.paid_at)
    if quest.cancelled_at:
        data["cancelled_at"] = iso_utc(quest.cancelled_at)

    return data
