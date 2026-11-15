from django.urls import path

from apps.gamification import views

urlpatterns = [
    path("gamification/me/", views.me, name="gamification-me"),
    path(
        "gamification/leaderboard/",
        views.leaderboard,
        name="gamification-leaderboard",
    ),
]
