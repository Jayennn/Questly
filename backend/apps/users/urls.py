from django.urls import path

from apps.users import views

urlpatterns = [
    path("auth/register/", views.register, name="register"),
    path("auth/verify-otp/", views.verify_otp, name="verify-otp"),
    path("auth/resend-otp/", views.resend_otp, name="resend-otp"),
    path("auth/login/", views.login, name="login"),
    path("auth/refresh/", views.refresh, name="token-refresh"),
    path("auth/logout/", views.logout, name="logout"),
    path("users/", views.index, name="user-list"),
    path("users/me/", views.me, name="profile-me"),
    path("users/me/avatar/", views.avatar, name="profile-avatar"),
    path(
        "users/me/verification/",
        views.my_verification,
        name="profile-verification",
    ),
    path(
        "users/kyc/extract-ktp/",
        views.extract_ktp,
        name="kyc-extract-ktp",
    ),
    path("users/<uuid:user_id>/", views.public_profile, name="profile-public"),
    path(
        "admin/verifications/",
        views.verification_queue,
        name="admin-verification-queue",
    ),
    path(
        "admin/verifications/<uuid:submission_id>/claim/",
        views.claim_verification,
        name="admin-verification-claim",
    ),
    path(
        "admin/verifications/<uuid:submission_id>/",
        views.verification_detail,
        name="admin-verification-detail",
    ),
    path(
        "admin/verifications/<uuid:submission_id>/approve/",
        views.approve_verification,
        name="admin-verification-approve",
    ),
    path("admin/users/", views.admin_index, name="admin-user-list"),
    path(
        "admin/users/<uuid:user_id>/suspend/",
        views.suspend_user,
        name="admin-user-suspend",
    ),
    path(
        "admin/users/<uuid:user_id>/ban/",
        views.ban_user,
        name="admin-user-ban",
    ),
    path(
        "admin/users/<uuid:user_id>/sanction/lift/",
        views.lift_sanction,
        name="admin-user-sanction-lift",
    ),
    path(
        "admin/verifications/<uuid:submission_id>/reject/",
        views.reject_verification,
        name="admin-verification-reject",
    ),
]
