from django.urls import path

from apps.quests import views

urlpatterns = [
    path("quests/", views.index, name="quest-list"),
    path("quests/<uuid:quest_id>/", views.detail, name="quest-detail"),
]
