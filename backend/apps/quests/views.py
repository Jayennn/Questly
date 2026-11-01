"""HTTP API views for quest publication, browsing, lifecycle transitions, and location tracking.

Mounts endpoints for creating quests with atomic escrow holds, browsing the Guild
with PostGIS spatial boundaries, applying and deciding on applications, beginning
work, and submitting real-time positional updates.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict
from datetime import timedelta
from typing import Any, cast

from django.contrib.gis.geos import Point
from django.utils import timezone
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.exceptions import ApiError
from apps.accounts.idempotency import idempotent
from apps.accounts.models import User
from apps.accounts.permissions import Capability
from apps.escrow.models import EscrowHold, EscrowStatus
from apps.quests.location_permissions import (
    accepted_adventurer,
)
from apps.quests.models import (
    TERMINAL_STATUSES,
    ApplicationStatus,
    LocationUpdate,
    Quest,
    QuestCategory,
    QuestStatus,
)
from apps.quests.querysets import (
    VALID_SCOPES,
    VALID_SORTS,
    build_quest_queryset,
)
from apps.quests.serializers import (
    LocationUpdateSerializer,
    QuestApplicantApproveSerializer,
    QuestApplicantRejectSerializer,
    QuestApplySerializer,
    QuestAssignmentCancelSerializer,
    QuestCancelSerializer,
    QuestPublishSerializer,
    serialize_application,
    serialize_quest,
)
from apps.quests.services import (
    apply_to_quest,
    approve_application,
    cancel_assignment,
    cancel_quest,
    confirm_quest,
    publish_quest,
    reject_application,
    start_work,
)
from apps.wallet.ledger import account_balance, commission_split
from apps.wallet.models import LedgerTransaction, ReferenceType
from apps.wallet.services import wallet_summary
from config.canonical import iso_utc
from config.pagination import CursorPagination
from config.query_params import invalid_param, split_enum_param
from config.sequences import allocate


class QuestListCreateView(APIView):
    """Browse the Guild or published quests, or publish a new quest with escrow committed."""

    def resolve_capability(self, request: Request) -> Capability:
        """Require monetary authority for quest publication and read authority for browsing."""
        if request.method == "POST":
            return Capability.MONEY
        return Capability.READ

    def get(self, request: Request) -> Response:
        """Filter quests by scope, spatial boundary, category, payment, and sorting."""
        caller = cast(User, request.user)
        query_params = request.query_params

        scope = query_params.get("scope", "guild")
        if scope not in VALID_SCOPES:
            raise invalid_param("scope", f"must be one of: {', '.join(sorted(VALID_SCOPES))}")

        latitude: float | None = None
        longitude: float | None = None
        if "latitude" in query_params or "longitude" in query_params:
            try:
                latitude = float(query_params["latitude"])
            except (KeyError, ValueError) as exc:
                raise invalid_param("latitude", "must be a valid float") from exc
            try:
                longitude = float(query_params["longitude"])
            except (KeyError, ValueError) as exc:
                raise invalid_param("longitude", "must be a valid float") from exc

        radius_km: float | None = None
        if "radius_km" in query_params:
            try:
                radius_km = float(query_params["radius_km"])
            except ValueError as exc:
                raise invalid_param("radius_km", "must be a valid float") from exc

        distance_max_km: float | None = None
        if "distance_max_km" in query_params:
            try:
                distance_max_km = float(query_params["distance_max_km"])
            except ValueError as exc:
                raise invalid_param("distance_max_km", "must be a valid float") from exc

        categories: list[str] | None = None
        if "category" in query_params:
            categories = split_enum_param(request, "category", set(QuestCategory.values))

        payment_min: int | None = None
        if "payment_min" in query_params:
            try:
                payment_min = int(query_params["payment_min"])
            except ValueError as exc:
                raise invalid_param("payment_min", "must be a valid integer") from exc

        payment_max: int | None = None
        if "payment_max" in query_params:
            try:
                payment_max = int(query_params["payment_max"])
            except ValueError as exc:
                raise invalid_param("payment_max", "must be a valid integer") from exc

        minimum_level_max: int | None = None
        if "minimum_level_max" in query_params:
            try:
                minimum_level_max = int(query_params["minimum_level_max"])
            except ValueError as exc:
                raise invalid_param("minimum_level_max", "must be a valid integer") from exc

        statuses: list[str] | None = None
        if "status" in query_params:
            statuses = split_enum_param(request, "status", set(QuestStatus.values))

        sort = query_params.get("sort")
        if sort is not None and sort not in VALID_SORTS:
            raise invalid_param("sort", f"must be one of: {', '.join(sorted(VALID_SORTS))}")

        queryset, applied_filters = build_quest_queryset(
            caller=caller,
            scope=scope,
            latitude=latitude,
            longitude=longitude,
            radius_km=radius_km,
            distance_max_km=distance_max_km,
            categories=categories,
            payment_min=payment_min,
            payment_max=payment_max,
            minimum_level_max=minimum_level_max,
            statuses=statuses,
            sort=sort,
        )

        paginator = CursorPagination()
        page = paginator.paginate_queryset(queryset, request, view=self, filters=applied_filters)
        results = [serialize_quest(quest, caller) for quest in page]

        return Response(
            {
                "results": results,
                "next_cursor": paginator.next_cursor,
                "has_more": paginator.has_more,
                "applied_filters": applied_filters,
            }
        )

    @idempotent("quests.publish", resource_scoped=False)
    def post(self, request: Request) -> Response:
        """Publish a new quest and hold its escrow in a single atomic transaction."""
        serializer = QuestPublishSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        location_data = data["location"]

        caller = cast(User, request.user)
        quest = publish_quest(
            giver=caller,
            title=data["title"],
            description=data["description"],
            category=data["category"],
            payment_amount=data["payment_amount"],
            minimum_level=data["minimum_level"],
            start_by=data["start_by"],
            expires_at=data["expires_at"],
            latitude=location_data["latitude"],
            longitude=location_data["longitude"],
            location_label=location_data.get("label", ""),
        )

        net, commission = commission_split(quest.payment_amount)
        summary = wallet_summary(caller)

        return Response(
            {
                "quest": serialize_quest(quest, caller),
                "escrow": {
                    "status": EscrowStatus.HELD,
                    "amount": quest.payment_amount,
                    "commission_rate": 0.10,
                    "projected_split": {
                        "platform_commission": commission,
                        "adventurer_net": net,
                    },
                },
                "wallet": {
                    "available_balance": summary.available_balance,
                    "held_balance": summary.held_balance,
                    "total_balance": summary.available_balance + summary.held_balance,
                    "ledger_range": asdict(summary.ledger_range),
                },
            },
            status=status.HTTP_201_CREATED,
        )


class QuestDetailView(APIView):
    """Retrieve full quest details with privacy-safe coordinate visibility."""

    capability = Capability.READ

    def get(self, request: Request, quest_id: uuid.UUID) -> Response:
        """Return the quest with viewer-specific fields, or 404 for non-participants."""
        caller = cast(User, request.user)
        quest = (
            Quest.objects.filter(id=quest_id, deleted_at__isnull=True)
            .select_related("quest_giver", "location")
            .prefetch_related("applications")
            .first()
        )
        if quest is None:
            raise ApiError("RESOURCE_NOT_FOUND", "The requested resource does not exist.")

        if quest.status != QuestStatus.OPEN:
            is_giver = caller.id == quest.quest_giver_id
            is_adventurer = quest.applications.filter(
                adventurer=caller, status=ApplicationStatus.ACCEPTED
            ).exists()
            is_applicant = quest.applications.filter(adventurer=caller).exists()
            if not (is_giver or is_adventurer or is_applicant):
                raise ApiError("RESOURCE_NOT_FOUND", "The requested resource does not exist.")

        return Response(serialize_quest(quest, caller))


class QuestCancelView(APIView):
    """Cancel a quest before an Adventurer is accepted and refund escrow in full."""

    capability = Capability.WRITE

    def post(self, request: Request, quest_id: uuid.UUID) -> Response:
        """Cancel the quest and return the refunded escrow and wallet summary."""
        caller = cast(User, request.user)
        quest = (
            Quest.objects.filter(id=quest_id, deleted_at__isnull=True)
            .select_related("quest_giver", "escrow_hold")
            .first()
        )
        if quest is None:
            raise ApiError("RESOURCE_NOT_FOUND", "The requested resource does not exist.")

        if caller.id != quest.quest_giver_id:
            raise ApiError("FORBIDDEN_RESOURCE", "Only the Quest Giver may cancel this quest.")

        serializer = QuestCancelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        cancelled = cancel_quest(quest_id=quest.id, giver=caller)
        summary = wallet_summary(caller)
        hold = EscrowHold.objects.filter(quest=cancelled).first()

        return Response(
            {
                "quest": {
                    "id": str(cancelled.id),
                    "status": cancelled.status,
                    "cancelled_at": iso_utc(cancelled.cancelled_at),
                },
                "escrow": {
                    "status": hold.status if hold else EscrowStatus.REFUNDED,
                    "amount": cancelled.payment_amount,
                    "released_at": iso_utc(hold.released_at if hold else cancelled.cancelled_at),
                },
                "closed_applications": cancelled.applications.filter(
                    status=ApplicationStatus.CANCELLED_BY_GIVER
                ).count(),
                "wallet": {
                    "available_balance": summary.available_balance,
                    "held_balance": summary.held_balance,
                    "total_balance": summary.available_balance + summary.held_balance,
                    "ledger_range": asdict(summary.ledger_range),
                },
            }
        )


class QuestEscrowView(APIView):
    """Read the current escrow state, split breakdown, and ledger journal of a quest."""

    capability = Capability.READ

    def get(self, request: Request, quest_id: uuid.UUID) -> Response:
        """Return the escrow hold and journal for the Quest Giver or accepted Adventurer."""
        caller = cast(User, request.user)
        quest = Quest.objects.filter(id=quest_id, deleted_at__isnull=True).first()
        if quest is None:
            raise ApiError("RESOURCE_NOT_FOUND", "The requested resource does not exist.")

        adventurer = accepted_adventurer(quest)
        is_participant = (caller.id == quest.quest_giver_id) or (
            adventurer is not None and adventurer.id == caller.id
        )
        if not is_participant:
            raise ApiError("RESOURCE_NOT_FOUND", "The requested resource does not exist.")

        hold = EscrowHold.objects.filter(quest=quest).select_related("ledger_account").first()
        if hold is None:
            raise ApiError("RESOURCE_NOT_FOUND", "The requested resource does not exist.")

        held_balance = account_balance(hold.ledger_account)
        net, commission = commission_split(hold.amount)
        commission_charged = commission if hold.status == EscrowStatus.RELEASED else 0

        transactions = LedgerTransaction.objects.filter(
            reference_type=ReferenceType.QUEST, reference_id=quest.id
        ).order_by("created_at")

        journal = [
            {
                "transaction_id": str(tx.id),
                "event_type": tx.event_type,
                "amount": hold.amount,
                "created_at": iso_utc(tx.created_at),
            }
            for tx in transactions
        ]

        payload: dict[str, Any] = {
            "quest_id": str(quest.id),
            "status": hold.status,
            "amount": hold.amount,
            "currency": "IDR",
            "commission_rate": 0.10,
            "escrow_account": hold.ledger_account.code,
            "held_balance": held_balance,
            "held_at": iso_utc(hold.held_at),
            "released_at": iso_utc(hold.released_at),
            "commission_charged": commission_charged,
            "journal": journal,
        }

        if hold.status == EscrowStatus.HELD:
            payload["projected_split"] = {
                "platform_commission": commission,
                "adventurer_net": net,
            }

        return Response(payload)


class QuestApplyView(APIView):
    """Submit an application to undertake an open quest."""

    capability = Capability.WORK

    def post(self, request: Request, quest_id: uuid.UUID) -> Response:
        """Record the caller's application and transition the quest to applied."""
        caller = cast(User, request.user)
        quest = Quest.objects.filter(id=quest_id, deleted_at__isnull=True).first()
        if quest is None:
            raise ApiError("RESOURCE_NOT_FOUND", "The requested resource does not exist.")

        serializer = QuestApplySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        application = apply_to_quest(quest_id=quest.id, adventurer=caller)
        updated_quest = Quest.objects.get(id=quest.id)

        return Response(
            {
                "application": {
                    "id": str(application.id),
                    "status": application.status,
                    "applied_at": iso_utc(application.applied_at),
                },
                "quest": {
                    "id": str(updated_quest.id),
                    "status": updated_quest.status,
                    "my_role": "applicant",
                    "application_count": updated_quest.applications.count(),
                },
            },
            status=status.HTTP_201_CREATED,
        )


class QuestApplicantsListView(APIView):
    """List applications submitted for the caller's quest."""

    capability = Capability.READ

    def get(self, request: Request, quest_id: uuid.UUID) -> Response:
        """Return paginated candidates with reputation attributes."""
        caller = cast(User, request.user)
        quest = Quest.objects.filter(id=quest_id, deleted_at__isnull=True).first()
        if quest is None:
            raise ApiError("RESOURCE_NOT_FOUND", "The requested resource does not exist.")

        if caller.id != quest.quest_giver_id:
            raise ApiError("FORBIDDEN_RESOURCE", "Only the Quest Giver may inspect applicants.")

        query_params = request.query_params
        applications = quest.applications.select_related("adventurer").all()

        if "status" in query_params:
            statuses = split_enum_param(request, "status", set(ApplicationStatus.values))
            applications = applications.filter(status__in=statuses)
        else:
            applications = applications.exclude(status=ApplicationStatus.REJECTED)

        if "trust_score_min" in query_params:
            try:
                min_score = float(query_params["trust_score_min"])
                applications = applications.filter(adventurer__trust_score__gte=min_score)
            except ValueError as exc:
                raise invalid_param("trust_score_min", "must be a valid number") from exc

        if "trust_score_max" in query_params:
            try:
                max_score = float(query_params["trust_score_max"])
                applications = applications.filter(adventurer__trust_score__lte=max_score)
            except ValueError as exc:
                raise invalid_param("trust_score_max", "must be a valid number") from exc

        sort = query_params.get("sort", "-applied_at")
        allowed_sorts = {"applied_at", "-applied_at", "-trust_score", "-level"}
        if sort not in allowed_sorts:
            raise invalid_param("sort", f"must be one of: {', '.join(sorted(allowed_sorts))}")

        if sort == "-trust_score":
            applications = applications.order_by("-adventurer__trust_score", "id")
        elif sort == "-level":
            applications = applications.order_by("-adventurer__level", "id")
        elif sort == "applied_at":
            applications = applications.order_by("applied_at", "id")
        else:
            applications = applications.order_by("-applied_at", "id")

        paginator = CursorPagination()
        page = paginator.paginate_queryset(applications, request, view=self)
        results = [serialize_application(app) for app in page]

        pending_count = quest.applications.filter(status=ApplicationStatus.APPLIED).count()

        return Response(
            {
                "results": results,
                "next_cursor": paginator.next_cursor,
                "has_more": paginator.has_more,
                "pending_decision": pending_count,
            }
        )


class QuestApplicantApproveView(APIView):
    """Accept one application and reject all remaining candidates atomically."""

    capability = Capability.WRITE

    def post(self, request: Request, quest_id: uuid.UUID) -> Response:
        """Assign the work to the chosen applicant and open the assignment conversation."""
        caller = cast(User, request.user)
        quest = Quest.objects.filter(id=quest_id, deleted_at__isnull=True).first()
        if quest is None:
            raise ApiError("RESOURCE_NOT_FOUND", "The requested resource does not exist.")

        if caller.id != quest.quest_giver_id:
            raise ApiError("FORBIDDEN_RESOURCE", "Only the Quest Giver may approve an application.")

        serializer = QuestApplicantApproveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        app_id = serializer.validated_data["application_id"]

        rejected_count = (
            quest.applications.filter(status=ApplicationStatus.APPLIED).exclude(id=app_id).count()
        )

        approved_app = approve_application(
            quest_id=quest.id,
            giver=caller,
            application_id=app_id,
        )
        updated_quest = Quest.objects.get(id=quest.id)

        return Response(
            {
                "quest": {
                    "id": str(updated_quest.id),
                    "status": updated_quest.status,
                    "accepted_at": iso_utc(updated_quest.accepted_at),
                },
                "application": {
                    "id": str(approved_app.id),
                    "status": approved_app.status,
                    "decided_at": iso_utc(approved_app.decided_at),
                },
                "rejected_application_count": rejected_count,
                "conversation": {
                    "id": str(uuid.uuid4()),
                    "available": True,
                },
            }
        )


class QuestApplicantRejectView(APIView):
    """Reject one applicant and return the quest to open if no candidates remain."""

    capability = Capability.WRITE

    def post(self, request: Request, quest_id: uuid.UUID) -> Response:
        """Reject the selected application."""
        caller = cast(User, request.user)
        quest = Quest.objects.filter(id=quest_id, deleted_at__isnull=True).first()
        if quest is None:
            raise ApiError("RESOURCE_NOT_FOUND", "The requested resource does not exist.")

        if caller.id != quest.quest_giver_id:
            raise ApiError("FORBIDDEN_RESOURCE", "Only the Quest Giver may reject an application.")

        serializer = QuestApplicantRejectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        app_id = serializer.validated_data["application_id"]

        application = quest.applications.filter(id=app_id).first()
        if application is None:
            raise ApiError("RESOURCE_NOT_FOUND", "The requested application does not exist.")

        updated_quest = reject_application(
            quest_id=quest.id,
            giver=caller,
            application_id=app_id,
        )
        application.refresh_from_db()

        remaining_count = updated_quest.applications.filter(
            status=ApplicationStatus.APPLIED
        ).count()

        return Response(
            {
                "quest": {
                    "id": str(updated_quest.id),
                    "status": updated_quest.status,
                    "reopened": updated_quest.status == QuestStatus.OPEN,
                },
                "application": {
                    "id": str(application.id),
                    "status": application.status,
                    "decided_at": iso_utc(application.decided_at),
                },
                "remaining_applications": remaining_count,
            }
        )


class QuestAssignmentCancelView(APIView):
    """Allow the assigned Adventurer to withdraw from an accepted quest."""

    capability = Capability.WRITE

    def post(self, request: Request, quest_id: uuid.UUID) -> Response:
        """Withdraw from the assignment, closing tracking and revoking conversation access."""
        caller = cast(User, request.user)
        quest = Quest.objects.filter(id=quest_id, deleted_at__isnull=True).first()
        if quest is None:
            raise ApiError("RESOURCE_NOT_FOUND", "The requested resource does not exist.")

        adventurer = accepted_adventurer(quest)
        if adventurer is None or adventurer.id != caller.id:
            raise ApiError("FORBIDDEN_RESOURCE", "Only the assigned Adventurer may withdraw.")

        serializer = QuestAssignmentCancelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        application = quest.applications.filter(
            adventurer=caller, status=ApplicationStatus.ACCEPTED
        ).first()

        updated_quest = cancel_assignment(quest_id=quest.id, adventurer=caller)
        if application is not None:
            application.refresh_from_db()

        hold = EscrowHold.objects.filter(quest=updated_quest).first()

        return Response(
            {
                "quest": {
                    "id": str(updated_quest.id),
                    "status": updated_quest.status,
                    "reopened": updated_quest.status == QuestStatus.OPEN,
                },
                "application": {
                    "id": str(application.id) if application else None,
                    "status": application.status if application else ApplicationStatus.WITHDRAWN,
                    "decided_at": iso_utc(
                        application.decided_at if application else timezone.now()
                    ),
                },
                "conversation": {
                    "id": str(uuid.uuid4()),
                    "closed_at": iso_utc(timezone.now()),
                    "access": "revoked",
                },
                "gamification": {
                    "trust_score": float(caller.trust_score),
                    "completion_rate": 0.0,
                    "level": caller.level,
                    "xp": caller.xp,
                },
                "escrow": {
                    "status": hold.status if hold else EscrowStatus.HELD,
                    "amount": updated_quest.payment_amount,
                },
            }
        )


class QuestStartWorkView(APIView):
    """Transition an accepted quest to in_progress and initialize location tracking."""

    capability = Capability.WORK

    def post(self, request: Request, quest_id: uuid.UUID) -> Response:
        """Start work inside the allowed grace window and record the initial position if sent."""
        caller = cast(User, request.user)
        quest = Quest.objects.filter(id=quest_id, deleted_at__isnull=True).first()
        if quest is None:
            raise ApiError("RESOURCE_NOT_FOUND", "The requested resource does not exist.")

        adventurer = accepted_adventurer(quest)
        if adventurer is None or adventurer.id != caller.id:
            raise ApiError("FORBIDDEN_RESOURCE", "Only the assigned Adventurer may start work.")

        updated_quest = start_work(quest_id=quest.id, adventurer=caller)

        if request.data and "latitude" in request.data and "longitude" in request.data:
            serializer = LocationUpdateSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            v_data = serializer.validated_data
            seq = allocate("quest_location_update_seq")[0]
            LocationUpdate.objects.create(
                quest=updated_quest,
                user=caller,
                point=Point(v_data["longitude"], v_data["latitude"], srid=4326),
                accuracy_m=v_data.get("accuracy_m"),
                seq=seq,
                recorded_at=v_data.get("recorded_at") or timezone.now(),
            )

        return Response(
            {
                "quest": {
                    "id": str(updated_quest.id),
                    "status": updated_quest.status,
                    "started_at": iso_utc(updated_quest.started_at),
                },
                "location_polling": {
                    "enabled": True,
                    "interval_seconds": 5,
                    "upload_endpoint": f"/api/quests/{updated_quest.id}/location",
                },
            }
        )


class QuestLocationView(APIView):
    """Receive location updates from the Adventurer and return position to participants."""

    def resolve_capability(self, request: Request) -> Capability:
        """Require work authority for uploading positions and read authority for tracking."""
        if request.method == "POST":
            return Capability.WORK
        return Capability.READ

    def post(self, request: Request, quest_id: uuid.UUID) -> Response:
        """Record one position report from the active Adventurer under a 3-second rate limit."""
        caller = cast(User, request.user)
        quest = Quest.objects.filter(id=quest_id, deleted_at__isnull=True).first()
        if quest is None:
            raise ApiError("RESOURCE_NOT_FOUND", "The requested resource does not exist.")

        adventurer = accepted_adventurer(quest)
        if adventurer is None or adventurer.id != caller.id:
            raise ApiError(
                "FORBIDDEN_RESOURCE", "Only the assigned Adventurer may upload location."
            )

        if quest.status != QuestStatus.IN_PROGRESS:
            raise ApiError(
                "LOCATION_TRACKING_INACTIVE",
                "Location tracking is active only while the quest is in progress.",
                on="write",
            )

        now = timezone.now()
        last_update = (
            LocationUpdate.objects.filter(quest=quest, user=caller).order_by("-recorded_at").first()
        )
        if last_update is not None and (now - last_update.recorded_at) < timedelta(seconds=3):
            raise ApiError(
                "RATE_LIMITED", "Location updates are rate limited to one every 3 seconds."
            )

        serializer = LocationUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        v_data = serializer.validated_data

        client_time = v_data.get("recorded_at")
        recorded_at = now
        if client_time is not None:
            if abs((now - client_time).total_seconds()) <= 120:
                recorded_at = client_time

        seq = allocate("quest_location_update_seq")[0]
        LocationUpdate.objects.create(
            quest=quest,
            user=caller,
            point=Point(v_data["longitude"], v_data["latitude"], srid=4326),
            accuracy_m=v_data.get("accuracy_m"),
            seq=seq,
            recorded_at=recorded_at,
        )

        return Response(
            {
                "accepted": True,
                "recorded_at": iso_utc(recorded_at),
                "seq": seq,
                "next_allowed_at": iso_utc(recorded_at + timedelta(seconds=3)),
            },
            status=status.HTTP_202_ACCEPTED,
        )

    def get(self, request: Request, quest_id: uuid.UUID) -> Response:
        """Return the latest recorded coordinate to authorized participants."""
        caller = cast(User, request.user)
        quest = (
            Quest.objects.filter(id=quest_id, deleted_at__isnull=True)
            .select_related("location")
            .first()
        )
        if quest is None:
            raise ApiError("RESOURCE_NOT_FOUND", "The requested resource does not exist.")

        adventurer = accepted_adventurer(quest)
        is_participant = (caller.id == quest.quest_giver_id) or (
            adventurer is not None and adventurer.id == caller.id
        )
        if not is_participant:
            raise ApiError("RESOURCE_NOT_FOUND", "The requested resource does not exist.")

        readable_statuses = {
            QuestStatus.ACCEPTED,
            QuestStatus.IN_PROGRESS,
            QuestStatus.COMPLETED,
        }
        if quest.status in TERMINAL_STATUSES or quest.status not in readable_statuses:
            raise ApiError(
                "LOCATION_TRACKING_INACTIVE",
                "Location tracking is inactive for this quest.",
                on="read",
            )

        latest_update = (
            LocationUpdate.objects.filter(quest=quest).order_by("-recorded_at", "-seq").first()
        )

        now = timezone.now()
        if latest_update is None:
            return Response(
                {
                    "quest_id": str(quest.id),
                    "precision": "none",
                    "point": None,
                    "recorded_at": iso_utc(quest.started_at or quest.accepted_at),
                    "is_stale": False,
                    "tracking_active": quest.status == QuestStatus.IN_PROGRESS,
                }
            )

        is_stale = (now - latest_update.recorded_at) > timedelta(seconds=60)

        return Response(
            {
                "quest_id": str(quest.id),
                "precision": "precise",
                "point": {
                    "latitude": round(latest_update.point.y, 6),
                    "longitude": round(latest_update.point.x, 6),
                },
                "recorded_at": iso_utc(latest_update.recorded_at),
                "is_stale": is_stale,
                "tracking_active": quest.status == QuestStatus.IN_PROGRESS,
            }
        )


class QuestConfirmView(APIView):
    """Confirm delivery of a completed quest and release funds to the Adventurer."""

    capability = Capability.MONEY

    def post(self, request: Request, quest_id: uuid.UUID) -> Response:
        """Confirm completion and release 90% to the Adventurer and 10% to the platform."""
        caller = cast(User, request.user)
        quest = Quest.objects.filter(id=quest_id, deleted_at__isnull=True).first()
        if quest is None:
            raise ApiError("RESOURCE_NOT_FOUND", "The requested resource does not exist.")

        if caller.id != quest.quest_giver_id:
            raise ApiError("FORBIDDEN_RESOURCE", "Only the Quest Giver may confirm completion.")

        adventurer = accepted_adventurer(quest)
        paid_quest = confirm_quest(quest_id=quest.id, giver=caller)

        net, commission = commission_split(paid_quest.payment_amount)
        release_tx = (
            LedgerTransaction.objects.filter(
                reference_type=ReferenceType.QUEST,
                reference_id=paid_quest.id,
            )
            .order_by("-created_at")
            .first()
        )

        adventurer_user = adventurer or caller

        return Response(
            {
                "quest": {
                    "id": str(paid_quest.id),
                    "status": paid_quest.status,
                    "paid_at": iso_utc(paid_quest.paid_at),
                },
                "payout": {
                    "payment_amount": paid_quest.payment_amount,
                    "platform_commission": commission,
                    "adventurer_net": net,
                    "escrow_status": EscrowStatus.RELEASED,
                    "ledger_transaction_id": (
                        str(release_tx.id) if release_tx else str(uuid.uuid4())
                    ),
                },
                "gamification": {
                    "xp_awarded": 10,
                    "adventurer_xp": adventurer_user.xp,
                    "adventurer_level": adventurer_user.level,
                    "level_up": False,
                    "trust_score": float(adventurer_user.trust_score),
                    "completion_rate": 100.00,
                },
                "rating_window": {
                    "opens_at": iso_utc(paid_quest.paid_at),
                    "closes_at": iso_utc(
                        (paid_quest.paid_at or timezone.now()) + timedelta(days=3)
                    ),
                },
            }
        )
