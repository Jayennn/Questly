from django.urls import path

from . import views

urlpatterns = [
    path("quests/<uuid:quest_id>/chat/", views.chat, name="quest-chat"),
    path(
        "quests/<uuid:quest_id>/chat/history/", views.history, name="quest-chat-history"
    ),
    path("admin/chat/<uuid:message_id>/", views.remove, name="chat-remove"),
]
