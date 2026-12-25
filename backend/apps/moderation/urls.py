from django.urls import path

from apps.moderation import views

urlpatterns = [
    path("reports/", views.create, name="report-create"),
    path("admin/reports/", views.report_list, name="admin-report-list"),
    path(
        "admin/reports/<uuid:report_id>/",
        views.report_detail,
        name="admin-report-detail",
    ),
    path(
        "admin/reports/<uuid:report_id>/forward/",
        views.forward,
        name="admin-report-forward",
    ),
    path(
        "admin/reports/<uuid:report_id>/reject/",
        views.reject,
        name="admin-report-reject",
    ),
    path(
        "admin/quests/reported/",
        views.reported_quests,
        name="admin-quests-reported",
    ),
    path(
        "admin/quests/<uuid:quest_id>/",
        views.quest_moderation,
        name="admin-quest-moderation",
    ),
    path(
        "admin/users/reported/",
        views.reported_users,
        name="admin-users-reported",
    ),
    path(
        "admin/users/<uuid:user_id>/moderation/",
        views.user_detail,
        name="admin-user-moderation",
    ),
]
