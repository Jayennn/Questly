from django.urls import path

from apps.users import views

urlpatterns = [
    # Auth endpoints
    path("auth/register/", views.register, name="register"),
    path("auth/login/", views.login, name="login"),
    # Users endpoints
    path("users/", views.index, name="user-list"),
]
