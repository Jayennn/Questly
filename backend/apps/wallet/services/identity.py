"""Who the platform believes the account holder is, and how strongly it knows.

The name a payout may go to comes from the approved identity submission, not from
a field on `User`: the submission is where a reviewer recorded it, and a
projection of it onto the account would be a second place to keep in step.

`names_match` lives here beside it because the comparison rule is part of the
same decision. It is used twice, deliberately:

- when a bank account is saved, so a user learns immediately that the name will
  not be accepted, while they can still fix it;
- when a withdrawal is made, because an identity can be re-verified with a
  corrected name afterwards, and a saved account must not keep routing money to
  the old one.

Two checks of one rule is not duplication: they answer different questions, and
the second one is the one that moves money.
"""

from apps.users.enums import VerificationDecision, VerificationStatus
from apps.users.models import User, VerificationSubmission
from config.errors import ErrorCode, ServiceError


def verified_legal_name(user: User) -> str:
    """The name on the account's newest approved identity submission.

    Refuses rather than returns an empty string, because both callers would
    otherwise have to decide what "no name" means, and the only safe answer is to
    stop.
    """
    if user.verification_status != VerificationStatus.VERIFIED:
        raise ServiceError(
            "Only verified accounts can withdraw. Submit a verification request first.",
            403,
            code=ErrorCode.IDENTITY_VERIFICATION_REQUIRED,
        )

    submission = (
        VerificationSubmission.objects.filter(
            user=user, status=VerificationDecision.APPROVED
        )
        .order_by("-reviewed_at")
        .first()
    )
    if submission is None:
        # Verified without a submission — seeded, or set by hand. There is no
        # name to compare against, so the safe answer is to refuse rather than
        # to skip the check that makes withdrawals safe.
        raise ServiceError(
            "This account has no approved identity on file, so a withdrawal "
            "cannot be matched to a name",
            409,
            code=ErrorCode.IDENTITY_NOT_ON_FILE,
        )
    return submission.legal_name


def names_match(first: str, second: str) -> bool:
    """Whether two names are the same name, for the purpose of a payout.

    Case and spacing only. A bank compares the string, and "BUDI  SANTOSO"
    against "Budi Santoso" is a mismatch a person would call a match — refusing it
    would fail honest users over a shifted space. Anything looser than this starts
    accepting names that differ, which is the failure that matters.
    """
    return " ".join(first.split()).casefold() == " ".join(second.split()).casefold()
