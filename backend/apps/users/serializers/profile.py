from rest_framework import serializers

from apps.users.models import User


class ProfileSerializer(serializers.ModelSerializer):
    """The caller's own profile. Only reachable by that account.

    The single shape for a user as returned by register, login and the profile
    read, so the three endpoints cannot drift into describing the same row
    differently.
    """

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "phone_number",
            # The account's own role, so a client can decide whether to offer the
            # review screens. Not in `PublicProfileSerializer`: another user has
            # no reason to know who is an admin.
            "role",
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
                dict.fromkeys(sorted(read_only), "is read-only")
            )
        return attrs
