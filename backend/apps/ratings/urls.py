from django.urls import path

from apps.ratings import views

urlpatterns = [
    path(
        "quests/<uuid:quest_id>/rating/",
        views.submit,
        name="quest-rating-submit",
    ),
    path(
        "quests/<uuid:quest_id>/ratings/",
        views.read,
        name="quest-rating-list",
    ),
]
