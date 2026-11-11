from django.urls import path

from apps.users import views

urlpatterns = [
    # Auth endpoints
    path("auth/register/", views.register, name="register"),
    path("auth/login/", views.login, name="login"),
    path("auth/refresh/", views.refresh, name="token-refresh"),
    path("auth/logout/", views.logout, name="logout"),
    # Profile endpoints
    path("users/", views.index, name="user-list"),
    path("users/me/", views.me, name="profile-me"),
    path(
        "users/me/verification/",
        views.my_verification,
        name="profile-verification",
    ),
    path("users/<uuid:user_id>/", views.public_profile, name="profile-public"),
    # Review endpoints. Under their own prefix so "is this admin-only?" is
    # answerable from the URL, rather than from reading each view.
    path(
        "admin/verifications/",
        views.verification_queue,
        name="admin-verification-queue",
    ),
    path(
        "admin/verifications/<uuid:submission_id>/approve/",
        views.approve_verification,
        name="admin-verification-approve",
    ),
    path(
        "admin/verifications/<uuid:submission_id>/reject/",
        views.reject_verification,
        name="admin-verification-reject",
    ),
]
