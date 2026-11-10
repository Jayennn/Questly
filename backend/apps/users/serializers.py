from django.contrib.auth.hashers import make_password
from rest_framework import serializers

from apps.users.models import User


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "phone_number",
            "account_status",
            "verification_status",
            "level",
            "experience",
            "trust_score",
            "created_at",
            "updated_at",
        ]


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "phone_number",
            "password",
        ]

    def create(self, validated_data):
        # Hash password before saving
        validated_data["password"] = make_password(validated_data["password"])
        return User.objects.create(**validated_data)


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)


class ProfileSerializer(serializers.ModelSerializer):
    """The caller's own profile. Only reachable by that account."""

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "phone_number",
            "account_status",
            "verification_status",
            "level",
            "experience",
            "trust_score",
            "created_at",
            "updated_at",
        ]


class PublicProfileSerializer(serializers.ModelSerializer):
    """Another account's profile.

    Email, phone number, account status and verification status are absent on
    purpose: they are identifiers or moderation state, and another user has no
    reason to read them.
    """

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "level",
            "trust_score",
            "created_at",
        ]


class ProfileUpdateSerializer(serializers.ModelSerializer):
    username = serializers.CharField(
        required=False,
        min_length=2,
        max_length=150,
        trim_whitespace=True,
    )
    phone_number = serializers.RegexField(
        r"^\+\d{10,15}$",
        required=False,
        error_messages={
            "invalid": "must be an E.164 number, for example +6281234567890",
        },
    )

    class Meta:
        model = User
        fields = ["username", "phone_number"]

    def validate(self, attrs):
        # DRF drops unknown keys, so an attempt to change the login identifier
        # would otherwise succeed as a no-op. Refuse it instead of ignoring it.
        supplied = self.initial_data if isinstance(self.initial_data, dict) else {}
        read_only = set(supplied) - set(self.fields)
        if read_only:
            raise serializers.ValidationError(
                {field: "is read-only" for field in sorted(read_only)}
            )
        return attrs
