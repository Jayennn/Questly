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
    MyVerificationView,
    PublicProfileView,
    RefreshView,
    RegisterView,
    VerificationApproveView,
    VerificationClaimView,
    VerificationQueueView,
    VerificationRejectView,
)

app_name = "accounts"

#: The Admin review routes address one resource, so its path is written once.
admin_review = "admin/verifications/<uuid:verification_id>"

urlpatterns = [
    path("auth/register", RegisterView.as_view(), name="register"),
    path("auth/login", LoginView.as_view(), name="login"),
    path("auth/refresh", RefreshView.as_view(), name="refresh"),
    path("auth/logout", LogoutView.as_view(), name="logout"),
    path("users/me", MeView.as_view(), name="me"),
    path("users/<str:user_id>", PublicProfileView.as_view(), name="public-profile"),
    path("users/me/verification", MyVerificationView.as_view(), name="my-verification"),
    path("admin/verifications", VerificationQueueView.as_view(), name="verification-queue"),
    path(f"{admin_review}/claim", VerificationClaimView.as_view(), name="verification-claim"),
    path(f"{admin_review}/approve", VerificationApproveView.as_view(), name="verification-approve"),
    path(f"{admin_review}/reject", VerificationRejectView.as_view(), name="verification-reject"),
]
