from django.urls import path

from apps.ratings import views

urlpatterns = [
    # `rating` is the submission and `ratings` the read, as the contract spells
    # them: two different nouns, so neither can shadow the other.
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
