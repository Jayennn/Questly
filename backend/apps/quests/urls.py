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
]
