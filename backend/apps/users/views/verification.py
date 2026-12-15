"""The account's own verification request. Reading and opening one, never deciding."""

from typing import Any, cast

from rest_framework import status
from rest_framework.decorators import (
    api_view,
    parser_classes,
    permission_classes,
)
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.users import selectors, services
from config.errors import ServiceError
from config.responses import serviceErrorResponse, successResponse
from config.throttling import throttled


# Submissions only. Each one queues an identity review for a person, which is
# what the 3/day ceiling protects; reading your own status costs nothing and must
# stay possible while the ceiling is spent.
@throttled("verification", methods=("POST",))
@api_view(["GET", "POST"])
# Multipart because the submission carries a document. DRF's default parser set
# already includes it, but naming it here says why the endpoint accepts one form
# and not JSON: a JSON body cannot carry a five-megabyte image.
@parser_classes([MultiPartParser, FormParser, JSONParser])
@permission_classes([IsAuthenticated])
def my_verification(request: Request) -> Response:
    """Read the caller's latest verification request, or open a new one.

    The account can see its own submission and ask for another; it cannot decide
    one. `verification_status` is written only by the review endpoints in
    `admin_verification`.
    """
    if request.method == "GET":
        submission = selectors.read_latest(request.user)
        if submission is None:
            return successResponse(
                message="Verification retrieved successfully",
                data=None,
            )
        # The submission plus the two facts a client needs to explain the state:
        # the account's standing, and the retention policy the document is kept
        # under. Without the policy the client cannot say how long an identity
        # image is held, which UU 27/2022 requires to be stated.
        data = services.payload(submission)
        data["verification_status"] = request.user.verification_status
        data["account_status"] = request.user.account_status
        data["retention"] = services.retention_policy()
        return successResponse(
            message="Verification retrieved successfully",
            data=data,
        )

    try:
        submission = services.submit(request.user, cast(dict[str, Any], request.data))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Verification submitted for review",
        data=services.payload(submission),
        status_code=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@parser_classes([MultiPartParser, FormParser])
@permission_classes([IsAuthenticated])
def extract_ktp(request: Request) -> Response:
    """Extract e-KTP fields locally via RapidOCR to auto-fill the mobile KYC form."""
    uploaded = cast(dict[str, Any], request.data).get("file")
    try:
        extracted = services.extract_ktp_preview(uploaded)
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="KTP extracted successfully",
        data=extracted,
    )
