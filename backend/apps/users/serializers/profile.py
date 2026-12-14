from rest_framework import serializers

from apps.users.enums import VerificationDecision
from apps.users.models import User, VerificationSubmission


def approved_legal_name(user: User) -> str | None:
    """The name on the account's newest approved identity submission.

    The same row the withdrawal name-match rule reads, so the profile screen and
    the bank-account form cannot show two spellings of one person's name. `None`
    for an account with no approved submission — a seeded account can be
    `verified` without one, and inventing a name is worse than an empty row.
    """
    submission = (
        VerificationSubmission.objects.filter(
            user=user, status=VerificationDecision.APPROVED
        )
        .order_by("-reviewed_at")
        .first()
    )
    return submission.legal_name if submission is not None else None


def _photo_url(user: User) -> str | None:
    # Imported here: `apps.users.services` imports this module, so a module-level
    # import of the service would be a cycle.
    from apps.users.services.avatars import photo_url

    return photo_url(user.avatar_key)


class ProfileSerializer(serializers.ModelSerializer):
    """The caller's own profile. Only reachable by that account.

    The single shape for a user as returned by register, login and the profile
    read, so the three endpoints cannot drift into describing the same row
    differently.

    `full_name` and `photo_url` are derived, not columns: the legal name lives on
    the approved verification submission, and the photo is an object key that is
    signed per read. Neither is writable here — the name comes from a review, and
    the photo has its own endpoint.
    """

    full_name = serializers.SerializerMethodField()
    photo_url = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "phone_number",
            "full_name",
            "photo_url",
            "bio",
            "social_media",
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

    def get_full_name(self, user: User) -> str | None:
        return approved_legal_name(user)

    def get_photo_url(self, user: User) -> str | None:
        return _photo_url(user)


class PublicProfileSerializer(serializers.ModelSerializer):
    """Another account's profile.

    Email, phone number, legal name, account status and verification status are
    absent on purpose: they are identifiers or moderation state, and another user
    has no reason to read them. Avatar, bio and social handle are here because
    they are what an applicant list is for — deciding who to accept.

    The avatar is a signed URL, so it expires; a client caches the response, not
    the image path.
    """

    photo_url = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "photo_url",
            "bio",
            "social_media",
            "level",
            "trust_score",
            "created_at",
        ]

    def get_photo_url(self, user: User) -> str | None:
        return _photo_url(user)


class AdminAccountSerializer(serializers.ModelSerializer):
    """One account as the Admin directory lists it.

    Wider than `PublicProfileSerializer` and narrower than `ProfileSerializer`:
    `account_status` and `verification_status` are here because the directory
    filters on them and a filtered list whose rows cannot show the filtered field
    is a list an operator has to take on trust. Email is here because it is how a
    support message identifies an account.

    `phone_number` is deliberately absent. It is the one field the moderation
    detail needs and a list does not: a directory that prints every phone number
    on the screen turns one account lookup into a scrollable contact list.
    """

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "account_status",
            "verification_status",
            "level",
            "trust_score",
            "created_at",
        ]


class ProfileUpdateSerializer(serializers.ModelSerializer):
    """What the owner may change about themselves.

    Three fields, all public: the display name, a short bio and one social
    handle. Email and phone number are login/contact identifiers, and changing
    either without a verification step would be an account takeover path; the
    legal name comes from a review; the photo has its own endpoint.
    """

    username = serializers.CharField(
        required=False,
        min_length=2,
        max_length=150,
        trim_whitespace=True,
    )
    bio = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=160,
        trim_whitespace=True,
    )
    social_media = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=100,
        trim_whitespace=True,
    )

    class Meta:
        model = User
        fields = ["username", "bio", "social_media"]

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
