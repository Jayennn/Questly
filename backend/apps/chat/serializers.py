from collections.abc import Mapping
from typing import Any

from rest_framework import serializers

from apps.quests.services.evidence import presigned_url
from apps.users.models import User
from apps.users.services.avatars import photo_url

from .models import Message


class ChatQuery(serializers.Serializer):
    conversation_id = serializers.UUIDField(required=False)
    assignment_id = serializers.UUIDField(required=False)
    cursor = serializers.CharField(required=False, max_length=2048)
    limit = serializers.IntegerField(default=20, min_value=1)
    after_seq = serializers.IntegerField(
        required=False, min_value=0, max_value=2**63 - 1
    )
    since = serializers.DateTimeField(required=False)
    mark_read = serializers.BooleanField(default=False)


class SendInput(serializers.Serializer):
    body = serializers.CharField(
        required=False, allow_blank=True, max_length=1000, default=""
    )
    file = serializers.FileField(required=False)
    assignment_id = serializers.UUIDField(required=False)
    client_id = serializers.UUIDField(required=False)

    def validate(self, attrs):
        if not isinstance(self.initial_data, Mapping):
            raise serializers.ValidationError("Expected message fields.")
        if not attrs["body"] and "file" not in attrs:
            raise serializers.ValidationError({"body": ["Provide text or an image."]})
        if not isinstance(self.initial_data.get("body", ""), str):
            raise serializers.ValidationError({"body": ["Message must be text."]})
        if "conversation_id" in self.initial_data:
            raise serializers.ValidationError(
                {"conversation_id": ["Send to the current assignment only."]}
            )
        return attrs


class RemovalInput(serializers.Serializer):
    reason = serializers.CharField(min_length=10, max_length=500)
    report_id = serializers.UUIDField(required=False)


def participant(user: User) -> dict[str, Any]:
    return {
        "id": str(user.pk),
        "full_name": user.username,
        "photo_url": photo_url(user.avatar_key),
    }


def message_payload(message: Message, viewer: User) -> dict[str, Any]:
    own = message.sender.pk == viewer.pk
    attachment = None
    if message.object_key and (own or message.moderation_status == "approved"):
        url, expires_at = presigned_url(message.object_key)
        attachment = {
            "url": url,
            "expires_at": expires_at,
            "moderation_status": message.moderation_status,
        }
    return {
        "id": str(message.pk),
        "conversation_id": str(message.conversation.pk),
        "assignment_id": str(message.conversation.assignment.pk),
        "seq": message.seq,
        "updated_seq": message.updated_seq,
        "sender": participant(message.sender),
        "body": message.body if own or message.moderation_status == "approved" else "",
        "attachment": attachment,
        "moderation_status": message.moderation_status,
        **({"moderation_engine": message.moderation_engine} if own else {}),
        "sent_at": message.created_at.isoformat(),
        "read_at": message.read_at.isoformat() if message.read_at else None,
        "deleted_at": message.deleted_at.isoformat() if message.deleted_at else None,
    }
