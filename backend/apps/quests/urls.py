from django.urls import path

from apps.quests import views

urlpatterns = [
    path("quests/", views.index, name="quest-list"),
    path("quests/<uuid:quest_id>/", views.detail, name="quest-detail"),
    path("quests/<uuid:quest_id>/tip/", views.tip, name="quest-tip"),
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
        "quests/<uuid:quest_id>/reassign/",
        views.reassign,
        name="quest-reassign",
    ),
    path(
        "quests/<uuid:quest_id>/release-suspended-assignee/",
        views.release_suspended_assignee,
        name="quest-release-suspended-assignee",
    ),
    path(
        "admin/quests/<uuid:quest_id>/release-suspended-assignee/",
        views.admin_release_suspended_assignee,
        name="admin-quest-release-suspended-assignee",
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
    # Completion evidence (E-34 / E-35). One path for the collection: `GET` lists
    # it, `POST` attaches one photo — the two are one resource, and a client that
    # uploads then reads uses the same address for both.
    path(
        "quests/<uuid:quest_id>/evidence/",
        views.evidence,
        name="quest-evidence",
    ),
    # Removal is an Admin decision, so it is its own path and its own permission.
    # A `DELETE` on the item would read as the uploader withdrawing it, which is
    # not the same act and not one this build offers.
    path(
        "quests/<uuid:quest_id>/evidence/<uuid:evidence_id>/remove/",
        views.remove,
        name="quest-evidence-remove",
    ),
    path(
        "quests/<uuid:quest_id>/confirm/",
        views.confirm,
        name="quest-confirm",
    ),
    path(
        "quests/<uuid:quest_id>/revision/",
        views.revision,
        name="quest-revision",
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
