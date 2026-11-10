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
    path("users/<uuid:user_id>/", views.public_profile, name="profile-public"),
]
