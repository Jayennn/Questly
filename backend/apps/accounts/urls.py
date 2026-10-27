"""Routes owned by the accounts module.

The project URL configuration mounts this module under the shared `/api/`
prefix, so the paths here are relative to it. All paths are published without
a trailing slash.
"""

from django.urls import path

from apps.accounts.views import (
    LoginView,
    LogoutView,
    MeView,
    PublicProfileView,
    RefreshView,
    RegisterView,
)

app_name = "accounts"

urlpatterns = [
    path("auth/register", RegisterView.as_view(), name="register"),
    path("auth/login", LoginView.as_view(), name="login"),
    path("auth/refresh", RefreshView.as_view(), name="refresh"),
    path("auth/logout", LogoutView.as_view(), name="logout"),
    path("users/me", MeView.as_view(), name="me"),
    path("users/<str:user_id>", PublicProfileView.as_view(), name="public-profile"),
]
