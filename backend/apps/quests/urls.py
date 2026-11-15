from django.urls import path

from apps.quests import views

urlpatterns = [
    path("quests/", views.index, name="quest-list"),
    path("quests/<uuid:quest_id>/", views.detail, name="quest-detail"),
    path(
        "quests/<uuid:quest_id>/apply/",
        views.apply_to_quest,
        name="quest-apply",
    ),
    path(
        "quests/<uuid:quest_id>/applicants/",
        views.applicants,
        name="quest-applicants",
    ),
    path(
        "quests/<uuid:quest_id>/approve/",
        views.approve,
        name="quest-approve",
    ),
    path(
        "quests/<uuid:quest_id>/reject/",
        views.reject,
        name="quest-reject",
    ),
    path(
        "quests/<uuid:quest_id>/start/",
        views.start,
        name="quest-start",
    ),
    path(
        "quests/<uuid:quest_id>/complete/",
        views.complete,
        name="quest-complete",
    ),
    path(
        "quests/<uuid:quest_id>/confirm/",
        views.confirm,
        name="quest-confirm",
    ),
    path(
        "quests/<uuid:quest_id>/cancel/",
        views.cancel,
        name="quest-cancel",
    ),
    # The Adventurer's own cancellation. `/application/cancel` rather than
    # `/cancel`, because the two are different acts by different principals: the
    # Quest Giver calls the quest off, the Adventurer walks away from their
    # assignment.
    path(
        "quests/<uuid:quest_id>/application/cancel/",
        views.withdraw,
        name="quest-assignment-cancel",
    ),
]
