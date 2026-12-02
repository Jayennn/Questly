"""The notification and device routes.

Paths follow the contract (§16.3 to §16.7) with the project's trailing slash, as
every route in this API has. `read-all` is declared before the UUID route so the
file reads in the order a caller meets it; the `uuid` converter would not match
the literal anyway.
"""

from django.urls import path

from apps.notifications import views

urlpatterns = [
    path("notifications/", views.index, name="notifications"),
    path("notifications/read-all/", views.read_all, name="notifications-read-all"),
    path(
        "notifications/<uuid:notification_id>/read/",
        views.read,
        name="notification-read",
    ),
    path("devices/", views.register, name="devices"),
    path(
        "devices/<str:expo_push_token>/",
        views.remove,
        name="device-remove",
    ),
]
