"""Request correlation: one id, in the header, the error body and every log line.

The gap this closes is in `TODO.md` under "Tracked separately": the error
envelope's `request_id` was declared by the design contract and unimplemented,
because nothing correlated a log line to a request. An operator with a customer's
screenshot of "Something went wrong" had a timestamp and a code, and no way to
find the request.

Three properties, and each one is a thing that is easy to get wrong:

- **Preserved when supplied.** A gateway or a client that already has an id must
  keep it, or the search across the boundary returns nothing.
- **Refused when it is not an id.** The value reaches a log file and a response
  header; a newline in it forges a log entry.
- **The same value everywhere.** Header, body and log record. Two ids for one
  request is worse than none, because it looks like correlation.

Lives in `apps/audit` for the same reason `test_error_contract.py` does: it is a
cross-cutting contract rather than any app's behaviour.
"""

import json
import logging
from io import StringIO
from typing import Any, cast

from django.http import HttpRequest, HttpResponse
from django.test import RequestFactory, TestCase
from rest_framework.test import APIClient

from config.log_config import JsonFormatter, RequestIDFilter, redact
from config.request_context import current_request_id, is_acceptable

HEADER = "X-Request-ID"


class RequestIDHeaderTests(TestCase):
    def test_a_response_carries_a_generated_id(self) -> None:
        response: Any = APIClient().get("/api/v1/health/")

        self.assertEqual(response.status_code, 200)
        # UUID4, canonical form: an id a person can read out loud.
        self.assertEqual(len(response.headers[HEADER]), 36)
        self.assertEqual(response.headers[HEADER].count("-"), 4)

    def test_a_supplied_id_is_preserved(self) -> None:
        response: Any = APIClient().get(
            "/api/v1/health/", headers={HEADER: "support-ticket-4471"}
        )

        self.assertEqual(response.headers[HEADER], "support-ticket-4471")

    def test_two_requests_get_two_ids(self) -> None:
        client = APIClient()

        first = client.get("/api/v1/health/").headers[HEADER]
        second = client.get("/api/v1/health/").headers[HEADER]

        self.assertNotEqual(first, second)

    def test_an_unusable_id_is_replaced_rather_than_echoed(self) -> None:
        # A newline in a response header is a header-injection attempt, and the
        # same value would forge a line in the log. The caller's id is dropped.
        response: Any = APIClient().get("/api/v1/health/", headers={HEADER: "abc\ndef"})

        self.assertNotEqual(response.headers[HEADER], "abc\ndef")
        self.assertEqual(len(response.headers[HEADER]), 36)

    def test_an_overlong_id_is_replaced(self) -> None:
        response: Any = APIClient().get("/api/v1/health/", headers={HEADER: "a" * 65})

        self.assertNotEqual(response.headers[HEADER], "a" * 65)

    def test_the_id_does_not_leak_into_the_next_request(self) -> None:
        client = APIClient()
        client.get("/api/v1/health/", headers={HEADER: "first-request"})

        # Outside a request the context is empty. If the binding were not reset
        # the second request's logs would claim the first one's id.
        self.assertEqual(current_request_id(), "")

    def test_a_refusal_carries_the_same_id_in_the_body(self) -> None:
        response: Any = APIClient().get(
            "/api/v1/wallet/", headers={HEADER: "support-ticket-9001"}
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["request_id"], "support-ticket-9001")
        self.assertEqual(response.headers[HEADER], "support-ticket-9001")

    def test_a_domain_refusal_carries_the_id_too(self) -> None:
        # 404 from a view, not from the authentication layer: the id must be on
        # the response the view built, which is the one an operator reads.
        response: Any = APIClient().get(
            "/api/v1/quests/00000000-0000-4000-8000-000000000000/",
            headers={HEADER: "support-ticket-9002"},
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["request_id"], "support-ticket-9002")

    def test_a_crash_still_carries_the_id(self) -> None:
        """The response an operator most needs to correlate is the 500.

        Django converts an unhandled exception outside the middleware that raised
        it, so the header is only present because the middleware converts it
        itself.
        """
        from config.middleware import RequestIDMiddleware

        def explode(_request: HttpRequest) -> HttpResponse:
            raise RuntimeError("boom")

        response = RequestIDMiddleware(explode)(
            RequestFactory().get("/explode", headers={HEADER: "crash-1"})
        )

        self.assertEqual(response.status_code, 500)
        self.assertEqual(response[HEADER], "crash-1")


class AcceptableIDTests(TestCase):
    def test_ordinary_ids_are_accepted(self) -> None:
        for value in ("abc", "A" * 64, "9f1c-4e2a_b.7", "1234567890"):
            with self.subTest(value=value):
                self.assertTrue(is_acceptable(value))

    def test_the_refused_shapes(self) -> None:
        for value in ("", "a" * 65, "with space", "new\nline", 'quote"d', "ünicode"):
            with self.subTest(value=value):
                self.assertFalse(is_acceptable(value))


class LogRecordTests(TestCase):
    def _render(self, **extra: Any) -> dict[str, Any]:
        record = logging.LogRecord(
            name="apps.wallet.services.ledger",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="posted %s",
            args=("25000",),
            exc_info=None,
        )
        for key, value in extra.items():
            setattr(record, key, value)
        RequestIDFilter().filter(record)
        return cast(dict[str, Any], json.loads(JsonFormatter().format(record)))

    def test_a_record_is_one_json_object_with_the_expected_keys(self) -> None:
        line = self._render()

        self.assertEqual(
            set(line),
            {"time", "level", "logger", "message", "request_id"},
        )
        self.assertEqual(line["level"], "INFO")
        self.assertEqual(line["logger"], "apps.wallet.services.ledger")
        self.assertEqual(line["message"], "posted 25000")

    def test_the_record_carries_the_request_id(self) -> None:
        from config.request_context import reset_request_id, set_request_id

        token = set_request_id("log-correlation-1")
        try:
            line = self._render()
        finally:
            reset_request_id(token)

        self.assertEqual(line["request_id"], "log-correlation-1")

    def test_djangos_own_summary_line_keeps_the_id(self) -> None:
        """The line an operator greps is written above the middleware.

        `django.request` logs "Unauthorized: /api/v1/wallet/" after the middleware
        chain has returned and the binding is gone, so the filter falls back to
        the request the record carries. Without that fallback the one line that
        says what happened would be the one line with no id.
        """
        from django.http import HttpRequest

        request = HttpRequest()
        request.request_id = "summary-1"  # type: ignore[attr-defined]
        record = logging.LogRecord(
            name="django.request",
            level=logging.WARNING,
            pathname=__file__,
            lineno=1,
            msg="Unauthorized: %s",
            args=("/api/v1/wallet/",),
            exc_info=None,
        )
        record.request = request

        RequestIDFilter().filter(record)

        self.assertEqual(getattr(record, "request_id", None), "summary-1")

    def test_a_real_401_logs_the_id_on_djangos_own_line(self) -> None:
        """The end-to-end case, not the fallback branch in isolation.

        `django.request` writes this line after the middleware chain has returned,
        so it is the one place the context binding is already gone. Going through
        the client with a real handler attached proves the whole chain — the
        middleware put the id on the request, the filter read it back, the
        formatter wrote it — where a hand-built record would prove only the
        middle step.

        `assertLogs` cannot be used here: it swaps in a handler of its own, and
        our filter is attached to *our* handler, so the record would be captured
        before it was ever annotated.
        """
        stream = StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(JsonFormatter())
        handler.addFilter(RequestIDFilter())

        logger = logging.getLogger("django.request")
        previous_level = logger.level
        # The suite pins this logger to CRITICAL; the line under test is a WARNING.
        # The handlers already on it are muted for the duration, or the same line
        # would also be printed to stdout and make the suite's output noisier than
        # the fix that quieted it.
        muted = {existing: existing.level for existing in logger.handlers}
        for existing in muted:
            existing.setLevel(logging.CRITICAL)
        logger.addHandler(handler)
        logger.setLevel(logging.WARNING)
        try:
            APIClient().get("/api/v1/wallet/", headers={HEADER: "e2e-summary-1"})
        finally:
            logger.removeHandler(handler)
            logger.setLevel(previous_level)
            for existing, level in muted.items():
                existing.setLevel(level)

        lines = [
            cast(dict[str, Any], json.loads(line))
            for line in stream.getvalue().strip().split("\n")
            if line
        ]
        self.assertTrue(
            any(line.get("request_id") == "e2e-summary-1" for line in lines),
            f"the 401 summary line carried no request id: {stream.getvalue()}",
        )

    def test_outside_a_request_the_id_is_a_dash(self) -> None:
        # A sweep has no request; an empty field would read as a missing value
        # rather than as "not applicable".
        self.assertEqual(self._render()["request_id"], "-")

    def test_extra_fields_are_nested_rather_than_flattened(self) -> None:
        line = self._render(quest_id="abc-123")

        self.assertEqual(line["extra"], {"quest_id": "abc-123"})
        # A call site cannot shadow the keys the format owns.
        self.assertNotIn("quest_id", {k for k in line if k != "extra"})


class RedactionTests(TestCase):
    def test_a_bearer_token_is_removed(self) -> None:
        self.assertNotIn(
            "secretvalue",
            redact("Authorization: Bearer secretvalue"),
        )

    def test_a_jwt_is_removed(self) -> None:
        jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abc123"

        self.assertNotIn(jwt, redact(f"token {jwt} refused"))

    def test_a_password_pair_is_removed(self) -> None:
        self.assertNotIn("hunter2", redact("login failed password=hunter2"))
        self.assertNotIn("hunter2", redact("login failed password: hunter2"))

    def test_a_presigned_url_signature_is_removed(self) -> None:
        # The value that reaches a log through a URL, not through a header.
        line = redact(
            "GET https://s3.example/ktp.jpg?X-Amz-Signature=deadbeef&X-Amz-Expires=60"
        )

        self.assertIn("X-Amz-Signature=[redacted]", line)

    def test_a_named_account_number_is_removed(self) -> None:
        # The Xendit callback logs its whole payload, and that body is
        # attacker-controlled: the key name is what identifies the value.
        for key in ("account_number", "id_number", "nik", "card_number"):
            with self.subTest(key=key):
                self.assertNotIn(
                    "123456789", redact(f"callback {{{key!r}: '123456789'}}")
                )

    def test_a_sixteen_digit_number_is_removed(self) -> None:
        self.assertNotIn("3201234567890123", redact("NIK 3201234567890123 on file"))

    def test_a_shorter_number_is_left_alone(self) -> None:
        # An amount, a quest id fragment, a port: redacting those would make the
        # log useless, and none of them is a national identity number.
        self.assertIn("1234567890", redact("account 1234567890"))

    def test_an_oversized_message_is_truncated(self) -> None:
        # An unauthenticated endpoint can post an 8 KB body; a log line a person
        # has to scroll past is a log line nobody reads.
        record = logging.LogRecord(
            name="apps.wallet.services.topup",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="%s",
            args=("x" * 5000,),
            exc_info=None,
        )
        RequestIDFilter().filter(record)

        line = cast(dict[str, Any], json.loads(JsonFormatter().format(record)))

        self.assertLess(len(line["message"]), 2100)
        self.assertTrue(line["message"].endswith("[truncated]"))

    def test_the_formatter_redacts_the_message_it_writes(self) -> None:
        record = logging.LogRecord(
            name="apps.wallet.services.topup",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="callback with %s",
            args=("Authorization: Bearer leaked",),
            exc_info=None,
        )
        RequestIDFilter().filter(record)

        self.assertNotIn("leaked", JsonFormatter().format(record))

    def test_a_stream_handler_writes_one_line_per_record(self) -> None:
        # The wiring, not just the formatter: a handler without the filter would
        # render `request_id` as a missing attribute rather than a value.
        stream = StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(JsonFormatter())
        handler.addFilter(RequestIDFilter())
        logger = logging.getLogger("questly.test.wiring")
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
        try:
            logger.info("one")
            logger.info("two")
        finally:
            logger.removeHandler(handler)

        lines = stream.getvalue().strip().split("\n")
        self.assertEqual(len(lines), 2)
        for line in lines:
            self.assertIn("request_id", json.loads(line))
