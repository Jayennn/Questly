"""URL route definitions for quests, applications, work execution, and location tracking."""

from django.urls import path

from apps.quests.views import (
    QuestApplicantApproveView,
    QuestApplicantRejectView,
    QuestApplicantsListView,
    QuestApplyView,
    QuestAssignmentCancelView,
    QuestCancelView,
    QuestConfirmView,
    QuestDetailView,
    QuestEscrowView,
    QuestListCreateView,
    QuestLocationView,
    QuestStartWorkView,
)

urlpatterns = [
    path("quests", QuestListCreateView.as_view(), name="quest-list-create"),
    path("quests/<uuid:quest_id>", QuestDetailView.as_view(), name="quest-detail"),
    path("quests/<uuid:quest_id>/cancel", QuestCancelView.as_view(), name="quest-cancel"),
    path("quests/<uuid:quest_id>/escrow", QuestEscrowView.as_view(), name="quest-escrow"),
    path("quests/<uuid:quest_id>/apply", QuestApplyView.as_view(), name="quest-apply"),
    path(
        "quests/<uuid:quest_id>/applicants",
        QuestApplicantsListView.as_view(),
        name="quest-applicants",
    ),
    path(
        "quests/<uuid:quest_id>/approve",
        QuestApplicantApproveView.as_view(),
        name="quest-applicant-approve",
    ),
    path(
        "quests/<uuid:quest_id>/reject",
        QuestApplicantRejectView.as_view(),
        name="quest-applicant-reject",
    ),
    path(
        "quests/<uuid:quest_id>/application/cancel",
        QuestAssignmentCancelView.as_view(),
        name="quest-assignment-cancel",
    ),
    path("quests/<uuid:quest_id>/start", QuestStartWorkView.as_view(), name="quest-start-work"),
    path("quests/<uuid:quest_id>/location", QuestLocationView.as_view(), name="quest-location"),
    path("quests/<uuid:quest_id>/confirm", QuestConfirmView.as_view(), name="quest-confirm"),
]
