"""The error contract: one envelope, one code per condition, no dead codes.

Lives in `apps/audit` because that app already owns the other catalogue-integrity
test — `ModerationWritersTests` in `test_audit.py` walks the source tree to prove
every moderation action has a writer. A new app for one test file would be
structure for its own sake, and the envelope is the one thing every app has to
agree on, so the test belongs with the check that already spans them.

Three rules, and each one has caught a real defect somewhere in this codebase's
history:

- **Every code has a writer.** A value a client can branch on but never receive
  is a dead branch in the client. Same defect as an audit action with no writer.
- **Every code is declared.** A refusal that invents its own string is a client
  break waiting for a typo, and `ErrorCode` is the only place a code may come
  from.
- **The envelope is exactly the standard's.** No `success` on a failure, and
  `details` is always an object so a client can read it without a null check.
"""

import pathlib
import re
from typing import Any

from django.test import TestCase
from rest_framework import exceptions as drf_exceptions
from rest_framework.test import APIClient

from config.errors import ErrorCode
from config.exceptions import _CODE_BY_STATUS

SOURCE_ROOTS = ("apps", "config")

# Files that define or enumerate the catalogue rather than consume it.
DEFINITION_SITES = {"config/errors.py"}


def _source_files() -> list[pathlib.Path]:
    """Every Python file that could raise or translate a refusal."""
    files: list[pathlib.Path] = []
    for root in SOURCE_ROOTS:
        for path in pathlib.Path(root).rglob("*.py"):
            text = str(path)
            if "__pycache__" in text or "migrations" in text:
                continue
            if "tests" in path.parts:
                continue
            if text in DEFINITION_SITES:
                continue
            files.append(path)
    return files


class CatalogueTests(TestCase):
    def test_every_code_has_a_writer(self) -> None:
        """A code nothing raises is a branch a client can never take."""
        corpus = "\n".join(path.read_text() for path in _source_files())

        unwritten = [
            value for value in ErrorCode if f"ErrorCode.{value.name}" not in corpus
        ]

        self.assertEqual(
            [value.name for value in unwritten],
            [],
            "these codes are declared but nothing raises them",
        )

    def test_every_code_value_is_screaming_snake_case(self) -> None:
        """API-STANDARD §3. A client may key a translation table on these."""
        pattern = re.compile(r"^[A-Z][A-Z0-9_]*$")

        for value in ErrorCode:
            with self.subTest(code=value.name):
                self.assertRegex(str(value), pattern)
                # The name and the value are the same string, so a log line, a
                # client table and the source all agree on one spelling.
                self.assertEqual(str(value), value.name)


class StatusMapTests(TestCase):
    def test_the_transport_map_covers_every_drf_status(self) -> None:
        """A DRF exception with no code would have to invent one.

        The handler refuses to leak `default_code` — `token_not_valid`,
        `not_authenticated` — because pinning a framework's internal name as a
        client identifier makes a DRF upgrade a breaking API change.
        """
        statuses = {
            cls.status_code
            for cls in vars(drf_exceptions).values()
            if isinstance(cls, type) and issubclass(cls, drf_exceptions.APIException)
        }

        self.assertEqual(statuses - set(_CODE_BY_STATUS), set())


class EnvelopeTests(TestCase):
    def test_a_refusal_uses_the_standard_envelope(self) -> None:
        """An unauthenticated call is refused before any view runs."""
        response: Any = APIClient().get("/api/v1/wallet/")

        self.assertEqual(response.status_code, 401)
        body = response.json()

        self.assertIn("error", body)
        self.assertEqual(
            set(body),
            {"error"},
            "a failure carries `error` and nothing else",
        )
        self.assertEqual(
            set(body["error"]),
            {"code", "message", "details", "request_id"},
        )
        self.assertEqual(body["error"]["code"], ErrorCode.AUTHENTICATION_REQUIRED)
        # An object, always, so a client reads it without a null check.
        self.assertIsInstance(body["error"]["details"], dict)
        # The id a person quotes to support, and the one the log line carries.
        self.assertEqual(body["error"]["request_id"], response.headers["X-Request-ID"])

    def test_a_domain_refusal_carries_its_code_and_field_details(self) -> None:
        """The shape a screen actually branches on.

        `BANK_ACCOUNT_HOLDER_MISMATCH` is API-STANDARD §3's own example, and it
        proves `code` and `details` are not the same thing: the code names the
        condition, `details` names the field that failed.
        """
        from apps.users.enums import VerificationDecision
        from apps.users.models import VerificationSubmission
        from apps.users.tests.test_verification import make_user
        from apps.wallet.services import add_bank_account
        from config.errors import ServiceError

        user = make_user(verified=True)
        VerificationSubmission.objects.create(
            user=user,
            legal_name="Budi Santoso",
            id_number="3201234567890123",
            status=VerificationDecision.APPROVED,
        )

        with self.assertRaises(ServiceError) as caught:
            add_bank_account(
                user,
                {
                    "bank_code": "BCA",
                    "account_number": "1234567890",
                    "account_holder_name": "Someone Else",
                },
            )

        self.assertEqual(caught.exception.code, ErrorCode.BANK_ACCOUNT_HOLDER_MISMATCH)
        self.assertEqual(caught.exception.status_code, 403)
        self.assertIn("account_holder_name", caught.exception.details or {})
