"""OpenAPI documentation extensions for quests, applications, and tracking views.

Provides schema annotations for quest discovery, creation, lifecycle management,
applicant review, work execution, location streaming, and completion confirmation.
"""

from __future__ import annotations

from drf_spectacular.extensions import OpenApiViewExtension
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiParameter,
    extend_schema,
    extend_schema_view,
)
from rest_framework.views import APIView

from apps.quests.models import ApplicationStatus, QuestCategory, QuestStatus
from apps.quests.querysets import VALID_SCOPES, VALID_SORTS
from apps.quests.serializers import (
    LocationUpdateSerializer,
    QuestApplicantApproveSerializer,
    QuestApplicantRejectSerializer,
    QuestApplySerializer,
    QuestAssignmentCancelSerializer,
    QuestCancelSerializer,
    QuestPublishSerializer,
)
from config.openapi import CURSOR_PAGINATION_PARAMETERS, STANDARD_ERROR_RESPONSES


class QuestListCreateViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for listing and publishing quests."""

    target_class = "apps.quests.views.QuestListCreateView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            get=extend_schema(
                operation_id="quests_list",
                summary="List and search quests",
                description=(
                    "Browse quests within spatial boundaries, or filter by caller scope "
                    "(guild for nearby open quests, mine for created quests, "
                    "assigned for accepted work)."
                ),
                parameters=[
                    OpenApiParameter(
                        name="scope",
                        type=str,
                        location=OpenApiParameter.QUERY,
                        enum=list(VALID_SCOPES),
                        default="guild",
                        description="Filtering scope: guild, mine, or assigned.",
                    ),
                    OpenApiParameter(
                        name="latitude",
                        type=float,
                        location=OpenApiParameter.QUERY,
                        description=(
                            "Caller latitude for spatial filtering and distance calculation."
                        ),
                    ),
                    OpenApiParameter(
                        name="longitude",
                        type=float,
                        location=OpenApiParameter.QUERY,
                        description=(
                            "Caller longitude for spatial filtering and distance calculation."
                        ),
                    ),
                    OpenApiParameter(
                        name="radius_km",
                        type=float,
                        location=OpenApiParameter.QUERY,
                        description="Search radius in kilometers (must equal 2.0 when provided).",
                    ),
                    OpenApiParameter(
                        name="distance_max_km",
                        type=float,
                        location=OpenApiParameter.QUERY,
                        description="Maximum distance filter in kilometers.",
                    ),
                    OpenApiParameter(
                        name="category",
                        type=str,
                        location=OpenApiParameter.QUERY,
                        enum=list(QuestCategory.values),
                        description="Filter by quest category.",
                    ),
                    OpenApiParameter(
                        name="payment_min",
                        type=int,
                        location=OpenApiParameter.QUERY,
                        description="Minimum reward amount in IDR.",
                    ),
                    OpenApiParameter(
                        name="payment_max",
                        type=int,
                        location=OpenApiParameter.QUERY,
                        description="Maximum reward amount in IDR.",
                    ),
                    OpenApiParameter(
                        name="minimum_level_max",
                        type=int,
                        location=OpenApiParameter.QUERY,
                        description="Filter quests requiring at most this adventurer level.",
                    ),
                    OpenApiParameter(
                        name="status",
                        type=str,
                        location=OpenApiParameter.QUERY,
                        enum=list(QuestStatus.values),
                        description="Filter by quest status.",
                    ),
                    OpenApiParameter(
                        name="sort",
                        type=str,
                        location=OpenApiParameter.QUERY,
                        enum=list(VALID_SORTS),
                        description="Ordering field and direction.",
                    ),
                    *CURSOR_PAGINATION_PARAMETERS,
                ],
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            ),
            post=extend_schema(
                operation_id="quests_publish",
                summary="Publish quest",
                description=(
                    "Create and publish a new quest with payment held in escrow. "
                    "Requires an Idempotency-Key header."
                ),
                request=QuestPublishSerializer,
                responses={
                    201: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            ),
        )(Decorated)


class QuestDetailViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for retrieving single quest details."""

    target_class = "apps.quests.views.QuestDetailView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            get=extend_schema(
                operation_id="quests_retrieve",
                summary="Retrieve quest details",
                description=(
                    "Retrieve comprehensive details for a quest, with location privacy "
                    "enforced based on the caller's relationship to the quest."
                ),
                parameters=[
                    OpenApiParameter(
                        name="quest_id",
                        type=OpenApiTypes.UUID,
                        location=OpenApiParameter.PATH,
                        description="Unique quest identifier.",
                    ),
                ],
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class QuestCancelViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for cancelling a quest."""

    target_class = "apps.quests.views.QuestCancelView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            post=extend_schema(
                operation_id="quests_cancel",
                summary="Cancel quest",
                description=(
                    "Cancel an open quest as Quest Giver, refunding escrow and cancelling "
                    "pending applications."
                ),
                parameters=[
                    OpenApiParameter(
                        name="quest_id",
                        type=OpenApiTypes.UUID,
                        location=OpenApiParameter.PATH,
                        description="Unique quest identifier.",
                    ),
                ],
                request=QuestCancelSerializer,
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class QuestEscrowViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for inspecting escrow status."""

    target_class = "apps.quests.views.QuestEscrowView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            get=extend_schema(
                operation_id="quests_escrow_retrieve",
                summary="Retrieve escrow status",
                description=(
                    "Retrieve escrow hold details and balance allocation for a specific quest."
                ),
                parameters=[
                    OpenApiParameter(
                        name="quest_id",
                        type=OpenApiTypes.UUID,
                        location=OpenApiParameter.PATH,
                        description="Unique quest identifier.",
                    ),
                ],
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class QuestApplyViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for submitting quest applications."""

    target_class = "apps.quests.views.QuestApplyView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            post=extend_schema(
                operation_id="quests_apply",
                summary="Apply for quest",
                description="Submit an application to undertake an open quest as an Adventurer.",
                parameters=[
                    OpenApiParameter(
                        name="quest_id",
                        type=OpenApiTypes.UUID,
                        location=OpenApiParameter.PATH,
                        description="Unique quest identifier.",
                    ),
                ],
                request=QuestApplySerializer,
                responses={
                    201: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class QuestApplicantsListViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for listing applicants on a quest."""

    target_class = "apps.quests.views.QuestApplicantsListView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            get=extend_schema(
                operation_id="quests_applicants_list",
                summary="List quest applicants",
                description=(
                    "List all adventurer applications submitted for a quest (Quest Giver only)."
                ),
                parameters=[
                    OpenApiParameter(
                        name="quest_id",
                        type=OpenApiTypes.UUID,
                        location=OpenApiParameter.PATH,
                        description="Unique quest identifier.",
                    ),
                    OpenApiParameter(
                        name="status",
                        type=str,
                        location=OpenApiParameter.QUERY,
                        enum=list(ApplicationStatus.values),
                        description="Filter applications by status.",
                    ),
                    OpenApiParameter(
                        name="trust_score_min",
                        type=int,
                        location=OpenApiParameter.QUERY,
                        description="Filter by minimum applicant trust score.",
                    ),
                    OpenApiParameter(
                        name="trust_score_max",
                        type=int,
                        location=OpenApiParameter.QUERY,
                        description="Filter by maximum applicant trust score.",
                    ),
                    OpenApiParameter(
                        name="sort",
                        type=str,
                        location=OpenApiParameter.QUERY,
                        enum=["applied_at", "-applied_at", "-trust_score", "-level"],
                        description="Ordering field and direction.",
                    ),
                ],
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class QuestApplicantApproveViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for approving a quest applicant."""

    target_class = "apps.quests.views.QuestApplicantApproveView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            post=extend_schema(
                operation_id="quests_applicant_approve",
                summary="Approve quest applicant",
                description=(
                    "Accept an applicant for the quest, transitioning the quest to assigned "
                    "and rejecting all other pending applications."
                ),
                parameters=[
                    OpenApiParameter(
                        name="quest_id",
                        type=OpenApiTypes.UUID,
                        location=OpenApiParameter.PATH,
                        description="Unique quest identifier.",
                    ),
                ],
                request=QuestApplicantApproveSerializer,
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class QuestApplicantRejectViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for rejecting a quest applicant."""

    target_class = "apps.quests.views.QuestApplicantRejectView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            post=extend_schema(
                operation_id="quests_applicant_reject",
                summary="Reject quest applicant",
                description=(
                    "Reject an individual applicant for a quest with an optional explanation."
                ),
                parameters=[
                    OpenApiParameter(
                        name="quest_id",
                        type=OpenApiTypes.UUID,
                        location=OpenApiParameter.PATH,
                        description="Unique quest identifier.",
                    ),
                ],
                request=QuestApplicantRejectSerializer,
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class QuestAssignmentCancelViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for cancelling an accepted quest assignment."""

    target_class = "apps.quests.views.QuestAssignmentCancelView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            post=extend_schema(
                operation_id="quests_assignment_cancel",
                summary="Cancel quest assignment",
                description="Cancel an accepted quest assignment as the assigned adventurer.",
                parameters=[
                    OpenApiParameter(
                        name="quest_id",
                        type=OpenApiTypes.UUID,
                        location=OpenApiParameter.PATH,
                        description="Unique quest identifier.",
                    ),
                ],
                request=QuestAssignmentCancelSerializer,
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class QuestStartWorkViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for starting work on an assigned quest."""

    target_class = "apps.quests.views.QuestStartWorkView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            post=extend_schema(
                operation_id="quests_start_work",
                summary="Start quest work",
                description=(
                    "Transition assigned quest to in_progress, optionally recording "
                    "initial adventurer coordinates."
                ),
                parameters=[
                    OpenApiParameter(
                        name="quest_id",
                        type=OpenApiTypes.UUID,
                        location=OpenApiParameter.PATH,
                        description="Unique quest identifier.",
                    ),
                ],
                request=LocationUpdateSerializer,
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class QuestLocationViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for reporting and reading quest locations."""

    target_class = "apps.quests.views.QuestLocationView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            post=extend_schema(
                operation_id="quests_location_update",
                summary="Report location update",
                description=(
                    "Record one position report from the active Adventurer under a 3-second "
                    "rate limit."
                ),
                parameters=[
                    OpenApiParameter(
                        name="quest_id",
                        type=OpenApiTypes.UUID,
                        location=OpenApiParameter.PATH,
                        description="Unique quest identifier.",
                    ),
                ],
                request=LocationUpdateSerializer,
                responses={
                    202: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            ),
            get=extend_schema(
                operation_id="quests_location_retrieve",
                summary="Retrieve latest location",
                description=(
                    "Return the latest recorded coordinate to authorized quest participants."
                ),
                parameters=[
                    OpenApiParameter(
                        name="quest_id",
                        type=OpenApiTypes.UUID,
                        location=OpenApiParameter.PATH,
                        description="Unique quest identifier.",
                    ),
                ],
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            ),
        )(Decorated)


class QuestConfirmViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for confirming quest completion."""

    target_class = "apps.quests.views.QuestConfirmView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            post=extend_schema(
                operation_id="quests_confirm",
                summary="Confirm quest completion",
                description=(
                    "Confirm quest completion and disburse escrow funds to the Adventurer "
                    "minus the platform commission."
                ),
                parameters=[
                    OpenApiParameter(
                        name="quest_id",
                        type=OpenApiTypes.UUID,
                        location=OpenApiParameter.PATH,
                        description="Unique quest identifier.",
                    ),
                ],
                request=None,
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)
