import re

from django.contrib.auth.hashers import make_password
from rest_framework import serializers

from apps.users.models import User

# E-01's password rule, in the units the contract states them: a character floor
# because it is a usability bound, and a byte ceiling because bcrypt hashes at
# most 72 bytes and silently ignores the rest — so a longer password would be
# accepted here and truncated somewhere else, letting a different string
# authenticate.
PASSWORD_MIN_CHARACTERS = 8
PASSWORD_MAX_BYTES = 72

# E.164 as this platform stores it: `+62` and the subscriber number, nothing
# else. The column is 15 characters, so the subscriber part is 8 to 12 digits —
# a full 15-digit E.164 number cannot be written with its plus sign inside it.
INDONESIAN_E164 = re.compile(r"^\+62[2-9]\d{7,11}$")


class RegisterSerializer(serializers.ModelSerializer):
    # Declared rather than generated, for the three fields whose model column
    # cannot express the contract's rule: `username` is not a unique column (its
    # uniqueness is a `Lower()` constraint DRF cannot see), `email` needs a
    # case-insensitive duplicate check plus normalisation, and `password` needs
    # the composition rule. Each is validated below.
    username = serializers.CharField(min_length=2, max_length=150)
    # `max_length` restated because declaring the field explicitly drops the
    # ceiling DRF would have generated from the column: without it a longer
    # address reaches the database and fails there as a 500.
    email = serializers.EmailField(max_length=254)
    # `trim_whitespace=False`: DRF's default would silently strip a leading or
    # trailing space from the password before it is hashed, so the credential
    # stored is not the one typed. A password is an opaque secret; it is neither
    # padded nor trimmed.
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    # `phone_number` is a unique column, so declaring the field explicitly drops
    # the `UniqueValidator` DRF would have generated: that validator refuses
    # any duplicate, while this form must accept a number held by an unverified
    # signup (the recovery path in `services.auth.register_user` clears it). The
    # verified-only refusal lives in `validate_phone_number`.
    phone_number = serializers.CharField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "phone_number",
            "password",
        ]

    def validate_username(self, value: str) -> str:
        """Refuse a name a verified account already displays, ignoring case.

        `USER.username` is not a unique column; `user_username_ci_unique` is a
        `Lower("username")` constraint, so the check has to be written here or
        the collision surfaces as a 500. It is reported like the other two
        duplicate identifiers — `VALIDATION_ERROR` with the field in `details` —
        because a client fixes all three the same way: pick another value.

        Only verified accounts block a name. An unverified signup is a claim
        nobody has proven ownership of, and it is the recovery path's job (see
        `services.auth.register_user`) to clear stale claims, not the form's job
        to punish a user for an email they never received.
        """
        if User.objects.filter(username__iexact=value, is_email_verified=True).exists():
            raise serializers.ValidationError("is already taken")
        return value

    def validate_email(self, value: str) -> str:
        """Store the address lowercased, and refuse a case variant of a known one.

        E-01 normalises the address to lowercase and calls it unique. The column
        is case-sensitive, so without both halves of this, `Case@x.com` and
        `case@x.com` are two accounts that a person cannot tell apart — and the
        login, which matches `iexact`, would sign into whichever row it found.

        As with `username`, only a verified account refuses the address. An
        unverified row on the same address is the same person recovering their
        half-finished signup; `register_user` updates that row instead of
        creating a second one.
        """
        normalised = value.strip().lower()
        if User.objects.filter(
            email__iexact=normalised, is_email_verified=True
        ).exists():
            raise serializers.ValidationError("is already taken")
        return normalised

    def validate_phone_number(self, value: str) -> str:
        """Require the stored form the contract names, not whatever was typed.

        The column is a plain `CharField`, so it accepts `0812…` or `not a
        phone` as readily as `+62812…`. Nothing else on the platform formats a
        number for display, which means a local-format row is a contact detail
        no client can dial — refused here rather than stored and discovered
        later.
        """
        if not INDONESIAN_E164.match(value):
            raise serializers.ValidationError("must be an E.164 number written +62…")
        if User.objects.filter(phone_number=value, is_email_verified=True).exists():
            raise serializers.ValidationError("is already taken")
        return value

    def validate_password(self, value: str) -> str:
        """Apply E-01's composition rule, in characters and in bytes.

        The character floor is a usability bound; the byte ceiling is the
        cryptographic one. Checking `len(value)` for the ceiling would accept a
        30-character password in a multibyte script whose encoding is 90 bytes.
        """
        if len(value) < PASSWORD_MIN_CHARACTERS:
            raise serializers.ValidationError(
                f"must be at least {PASSWORD_MIN_CHARACTERS} characters"
            )
        if len(value.encode()) > PASSWORD_MAX_BYTES:
            raise serializers.ValidationError(
                f"must be at most {PASSWORD_MAX_BYTES} bytes"
            )
        if not re.search(r"[A-Za-z]", value) or not re.search(r"\d", value):
            raise serializers.ValidationError(
                "must contain at least one letter and one digit"
            )
        return value

    def create(self, validated_data):
        validated_data["password"] = make_password(validated_data["password"])
        return User.objects.create(**validated_data)


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    # Untrimmed, matching `RegisterSerializer`: a password that begins or ends
    # with a space must authenticate exactly as it was stored.
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class VerifyOTPSerializer(serializers.Serializer):
    """The address being verified and the six-digit code sent to it.

    `code` is accepted as a plain string so a malformed code is reported as
    `OTP_INVALID` by the service rather than as a generic field validation
    error: the client shows the same "code is wrong" message for both.
    """

    email = serializers.EmailField(max_length=254)
    code = serializers.CharField(max_length=12, trim_whitespace=True)


class ResendOTPSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
