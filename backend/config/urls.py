from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


def health(_request: object) -> JsonResponse:
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health, name="health"),
    path("api/", include("apps.users.urls")),
    path("api/", include("apps.quests.urls")),
    path("api/", include("apps.wallet.urls")),
]
