from collections import Counter
from typing import Any

from rest_framework import serializers

from apps.gamification.services import trust
from apps.users.enums import VerificationDecision, VerificationStatus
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
    """Another account's public profile, trust metrics, work history, and reviews.

    Email, phone number, legal name, account status, and raw verification status
    are absent on purpose: they are identifiers or moderation state, and another
    user has no reason to read them. A boolean `is_verified` badge plus public
    trust metrics, completed work history, and Quest Giver reviews are what a
    Quest Giver needs to decide whom to approve.
    """

    photo_url = serializers.SerializerMethodField()
    is_verified = serializers.SerializerMethodField()
    average_rating = serializers.SerializerMethodField()
    reviews_count = serializers.SerializerMethodField()
    completed_quests_count = serializers.SerializerMethodField()
    completion_rate = serializers.SerializerMethodField()
    top_category = serializers.SerializerMethodField()
    work_history = serializers.SerializerMethodField()
    reviews = serializers.SerializerMethodField()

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
            "is_verified",
            "average_rating",
            "reviews_count",
            "completed_quests_count",
            "completion_rate",
            "top_category",
            "work_history",
            "reviews",
            "created_at",
        ]

    def _trust_bundle(self, user: User) -> tuple[trust.TrustInputs, trust.TrustScore]:
        cache: dict[Any, tuple[trust.TrustInputs, trust.TrustScore]] = getattr(
            self, "_trust_cache", {}
        )
        if user.id not in cache:
            inputs = trust.inputs_for(user)
            cache[user.id] = (inputs, trust.compute_trust(inputs))
            self._trust_cache = cache
        return cache[user.id]

    def _completed_quests(self, user: User) -> list[Any]:
        cache: dict[Any, list[Any]] = getattr(self, "_work_cache", {})
        if user.id not in cache:
            from apps.quests.enums import ApplicationStatus, QuestStatus
            from apps.quests.models import Quest

            rows = list(
                Quest.objects.filter(
                    status__in=(QuestStatus.COMPLETED, QuestStatus.PAID),
                    applications__adventurer=user,
                    applications__status=ApplicationStatus.ACCEPTED,
                )
                .distinct()
                .order_by("-updated_at", "-created_at")[:10]
            )
            cache[user.id] = rows
            self._work_cache = cache
        return cache[user.id]

    def get_photo_url(self, user: User) -> str | None:
        return _photo_url(user)

    def get_is_verified(self, user: User) -> bool:
        return user.verification_status == VerificationStatus.VERIFIED

    def get_average_rating(self, user: User) -> str:
        _, computed = self._trust_bundle(user)
        return str(computed.rating_average)

    def get_reviews_count(self, user: User) -> int:
        from apps.ratings.models import Rating

        return Rating.objects.filter(reviewee=user).count()

    def get_completed_quests_count(self, user: User) -> int:
        inputs, _ = self._trust_bundle(user)
        return inputs.completed_paid

    def get_completion_rate(self, user: User) -> str:
        _, computed = self._trust_bundle(user)
        return str(computed.completion_rate)

    def get_top_category(self, user: User) -> str | None:
        quests = self._completed_quests(user)
        if not quests:
            return None
        counts = Counter(q.category for q in quests)
        return counts.most_common(1)[0][0]

    def get_work_history(self, user: User) -> list[dict[str, Any]]:
        quests = self._completed_quests(user)
        return [
            {
                "id": str(quest.id),
                "title": quest.title,
                "category": quest.category,
                "completed_at": quest.updated_at.isoformat(),
            }
            for quest in quests
        ]

    def get_reviews(self, user: User) -> list[dict[str, Any]]:
        from apps.ratings.models import Rating

        rows = (
            Rating.objects.filter(reviewee=user)
            .select_related("reviewer", "quest")
            .order_by("-created_at", "-id")[:10]
        )
        return [
            {
                "id": str(row.id),
                "score": row.score,
                "review": row.review,
                "created_at": row.created_at.isoformat(),
                "quest_id": str(row.quest.id),
                "quest_title": row.quest.title,
                "quest_category": row.quest.category,
                "reviewer": {
                    "id": str(row.reviewer.id),
                    "username": row.reviewer.username,
                    "photo_url": _photo_url(row.reviewer),
                },
            }
            for row in rows
        ]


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

    is_staff = serializers.BooleanField(read_only=True)
    is_superuser = serializers.BooleanField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "role",
            "is_staff",
            "is_superuser",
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
