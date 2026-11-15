from django.urls import path

from apps.audit import views

urlpatterns = [
    path("admin/audit-logs/", views.index, name="admin-audit-logs"),
]
