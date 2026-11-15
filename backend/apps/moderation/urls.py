from django.urls import path

from apps.moderation import views

urlpatterns = [
    # The reporter's side.
    path("reports/", views.create, name="report-create"),
    # Admin: the report queue and its decisions.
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
    # Admin: quest moderation. `reported` before the `<uuid>` route in reading
    # order, though the converter would not match "reported" either way.
    path(
        "admin/quests/reported/",
        views.reported_quests,
        name="admin-quests-reported",
    ),
    # GET reads it for review, DELETE soft-deletes it: one resource, one path.
    path(
        "admin/quests/<uuid:quest_id>/",
        views.quest_moderation,
        name="admin-quest-moderation",
    ),
    # Admin: user moderation.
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
