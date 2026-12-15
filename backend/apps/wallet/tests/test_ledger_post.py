"""`post()` is the one writer, so it is where the ledger's invariants live.

These tests are about the function itself rather than about a business flow:
every money path in the wallet ends up here, and the point of moving the balance
guard and the idempotent insert into it was that a caller cannot forget them.
"""

import threading
import uuid
from decimal import Decimal
from typing import Any
from unittest.mock import patch

from django.contrib.auth.hashers import make_password
from django.db import IntegrityError, connection
from django.test import TestCase, TransactionTestCase, override_settings

from apps.quests.models import Quest
from apps.users.enums import VerificationDecision, VerificationStatus
from apps.users.models import User, VerificationSubmission
from apps.wallet.enums import EntryDirection, EventType, NameCheckedBy
from apps.wallet.models import (
    BankAccount,
    LedgerEntry,
    LedgerTransaction,
)
from apps.wallet.services import (
    account_for,
    balance_for,
    credit,
    external_account,
    global_sum,
    hold_for_quest,
    xendit,
)
from apps.wallet.services import ledger as ledger_module
from apps.wallet.services import withdrawals as withdrawal_service
from apps.wallet.services.ledger import ZERO, Balance, Entry, post
from config.errors import ErrorCode, ServiceError
from config.testing import ThrottleIsolatedTestCase

# Captured before any patch, so a test can simulate a stale read and then fall
# back to the real implementation.
real_balance = balance_for


def make_user(index: int) -> User:
    user = User.objects.create(
        username=f"ledger{index}",
        email=f"ledger{index}@questly.app",
        phone_number=f"+62812350{index:05d}",
        password=make_password("Password123!"),
        is_email_verified=True,
        verification_status=VerificationStatus.VERIFIED,
    )
    VerificationSubmission.objects.create(
        user=user,
        legal_name="Budi Santoso",
        id_number="3201234567890123",
        status=VerificationDecision.APPROVED,
    )
    return user


def make_quest(giver: User, amount: int, index: int) -> Quest:
    return Quest.objects.create(
        title=f"Ledger quest {index}",
        description="A quest published to hold escrow.",
        category="buy_on_behalf",
        payment_amount=amount,
        quest_giver=giver,
        start_by="2030-01-01T00:00:00Z",
        expires_at="2030-01-02T00:00:00Z",
        latitude=Decimal("-7.771234"),
        longitude=Decimal("110.371234"),
    )


def transfer(
    *,
    source: Any,
    destination: Any,
    amount: Decimal,
    key: str,
    event_type: str = EventType.TOP_UP,
) -> LedgerTransaction:
    """A minimal balanced posting between two named accounts."""
    return post(
        event_type=event_type,
        idempotency_key=key,
        entries=[
            Entry(account=source, direction=EntryDirection.DEBIT, amount=amount),
            Entry(account=destination, direction=EntryDirection.CREDIT, amount=amount),
        ],
    )


class IdempotencyTests(ThrottleIsolatedTestCase):
    """The same key means one posting — and only for the same operation."""

    def setUp(self) -> None:
        self.user = make_user(1)
        credit(self.user, Decimal("1000000"), idempotency_key="fund-1")
        self.account = account_for(self.user)
        self.external = external_account()

    def _debit(self, amount: str, key: str) -> LedgerTransaction:
        return transfer(
            source=self.account,
            destination=self.external,
            amount=Decimal(amount),
            key=key,
            event_type=EventType.WITHDRAWAL_RESERVE,
        )

    def test_an_identical_repeat_returns_the_first_transaction(self) -> None:
        first = self._debit("100000", "same-key")
        second = self._debit("100000", "same-key")

        self.assertEqual(first.id, second.id)
        self.assertEqual(
            LedgerTransaction.objects.filter(idempotency_key="same-key").count(), 1
        )
        self.assertEqual(LedgerEntry.objects.filter(transaction=first).count(), 2)
        self.assertEqual(balance_for(self.account).available, Decimal("900000.00"))

    def test_a_repeat_under_a_different_amount_is_refused(self) -> None:
        """The key is a promise about this operation, not a licence to reuse it.

        Returning the earlier transaction here would tell the caller 200,000
        moved when 100,000 did.
        """
        self._debit("100000", "conflict-key")

        with self.assertRaises(ServiceError) as caught:
            self._debit("200000", "conflict-key")

        self.assertEqual(caught.exception.code, ErrorCode.LEDGER_INVARIANT_VIOLATED)
        self.assertEqual(balance_for(self.account).available, Decimal("900000.00"))

    def test_a_repeat_under_a_different_event_type_is_refused(self) -> None:
        self._debit("100000", "type-key")

        with self.assertRaises(ServiceError):
            transfer(
                source=self.account,
                destination=self.external,
                amount=Decimal("100000"),
                key="type-key",
                event_type=EventType.ESCROW_HOLD,
            )

    def test_a_repeat_against_a_different_account_is_refused(self) -> None:
        other = make_user(2)
        credit(other, Decimal("500000"), idempotency_key="fund-2")
        self._debit("100000", "account-key")

        with self.assertRaises(ServiceError):
            transfer(
                source=account_for(other),
                destination=self.external,
                amount=Decimal("100000"),
                key="account-key",
            )

    def test_a_repeat_under_a_different_reference_is_refused(self) -> None:
        first_reference = uuid.uuid4()
        post(
            event_type=EventType.TOP_UP,
            idempotency_key="ref-key",
            reference_type="top_up",
            reference_id=first_reference,
            entries=[
                Entry(
                    account=self.external,
                    direction=EntryDirection.DEBIT,
                    amount=Decimal("1000"),
                ),
                Entry(
                    account=self.account,
                    direction=EntryDirection.CREDIT,
                    amount=Decimal("1000"),
                ),
            ],
        )

        with self.assertRaises(ServiceError):
            post(
                event_type=EventType.TOP_UP,
                idempotency_key="ref-key",
                reference_type="top_up",
                reference_id=uuid.uuid4(),
                entries=[
                    Entry(
                        account=self.external,
                        direction=EntryDirection.DEBIT,
                        amount=Decimal("1000"),
                    ),
                    Entry(
                        account=self.account,
                        direction=EntryDirection.CREDIT,
                        amount=Decimal("1000"),
                    ),
                ],
            )


class ConstraintTests(ThrottleIsolatedTestCase):
    """A genuine violation must surface, not be mistaken for a lost race."""

    def setUp(self) -> None:
        self.user = make_user(3)
        credit(self.user, Decimal("1000000"), idempotency_key="fund-3")

    def test_a_genuine_constraint_violation_is_not_swallowed(self) -> None:
        """No transaction carries the key, so the original error is the useful one.

        The recovery branch reads the key to decide whether it lost a race. If it
        finds nothing, the `IntegrityError` came from something else — a CHECK or
        a foreign key — and reporting "no such transaction" would hide a real
        schema or data bug. Simulated at the insert, which is where a genuine
        violation would surface.
        """
        with (
            patch.object(
                LedgerEntry.objects,
                "bulk_create",
                side_effect=IntegrityError("ledger_entry_amount_positive"),
            ),
            self.assertRaises(IntegrityError),
        ):
            post(
                event_type=EventType.TOP_UP,
                idempotency_key="genuine-key",
                entries=[
                    Entry(
                        account=external_account(),
                        direction=EntryDirection.DEBIT,
                        amount=Decimal("1000"),
                    ),
                    Entry(
                        account=account_for(self.user),
                        direction=EntryDirection.CREDIT,
                        amount=Decimal("1000"),
                    ),
                ],
            )

        # The savepoint rolled the journal back, so nothing is half-written.
        self.assertFalse(
            LedgerTransaction.objects.filter(idempotency_key="genuine-key").exists()
        )

    def test_an_account_that_does_not_exist_is_a_clear_refusal(self) -> None:
        """An unsaved account is a caller bug, and says so rather than `KeyError`."""
        ghost = type(account_for(self.user))(
            id=uuid.uuid4(),
            code="USER_AVAILABLE:ghost",
            account_type=account_for(self.user).account_type,
        )

        with self.assertRaises(ServiceError) as caught:
            post(
                event_type=EventType.TOP_UP,
                idempotency_key="ghost-key",
                entries=[
                    Entry(
                        account=ghost,
                        direction=EntryDirection.DEBIT,
                        amount=Decimal("1000"),
                    ),
                    Entry(
                        account=account_for(self.user),
                        direction=EntryDirection.CREDIT,
                        amount=Decimal("1000"),
                    ),
                ],
            )

        self.assertEqual(caught.exception.code, ErrorCode.LEDGER_INVARIANT_VIOLATED)

    def test_a_non_positive_amount_is_refused_before_the_database(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            transfer(
                source=external_account(),
                destination=account_for(self.user),
                amount=Decimal("0.00"),
                key="zero-key",
            )

        self.assertEqual(caught.exception.code, ErrorCode.LEDGER_INVARIANT_VIOLATED)

    def test_an_unbalanced_posting_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            post(
                event_type=EventType.TOP_UP,
                idempotency_key="unbalanced-key",
                entries=[
                    Entry(
                        account=external_account(),
                        direction=EntryDirection.DEBIT,
                        amount=Decimal("1000"),
                    ),
                    Entry(
                        account=account_for(self.user),
                        direction=EntryDirection.CREDIT,
                        amount=Decimal("900"),
                    ),
                ],
            )

        self.assertEqual(caught.exception.code, ErrorCode.LEDGER_INVARIANT_VIOLATED)


class NonNegativityTests(ThrottleIsolatedTestCase):
    """`post()` refuses a debit that would overdraw a user's available balance."""

    def setUp(self) -> None:
        self.user = make_user(4)
        credit(self.user, Decimal("100000"), idempotency_key="fund-4")

    def test_a_debit_beyond_the_balance_is_refused(self) -> None:
        with self.assertRaises(ServiceError) as caught:
            transfer(
                source=account_for(self.user),
                destination=external_account(),
                amount=Decimal("100001"),
                key="overdraw-key",
            )

        self.assertEqual(caught.exception.code, ErrorCode.INSUFFICIENT_BALANCE)
        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("100000.00")
        )
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_a_debit_of_exactly_the_balance_is_allowed(self) -> None:
        transfer(
            source=account_for(self.user),
            destination=external_account(),
            amount=Decimal("100000"),
            key="exact-key",
        )

        self.assertEqual(balance_for(account_for(self.user)).available, Decimal("0.00"))
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_a_contra_account_may_go_negative(self) -> None:
        """`EXTERNAL_GATEWAY` is negative by design; a blanket rule breaks top-ups."""
        credit(self.user, Decimal("250000"), idempotency_key="fund-4b")

        self.assertLess(balance_for(external_account()).available, Decimal("0.00"))
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_a_credit_is_never_refused_for_lack_of_funds(self) -> None:
        broke = make_user(5)
        credit(broke, Decimal("500"), idempotency_key="fund-5")

        self.assertEqual(balance_for(account_for(broke)).available, Decimal("500.00"))


class EscrowGuardTests(ThrottleIsolatedTestCase):
    """`hold_for_quest` cannot overdraw, even though its own pre-check can be stale.

    This is the deterministic proof that the guard belongs in `post()`. The
    escrow pre-check reads the balance outside any transaction and takes no lock,
    so a concurrent reservation between that read and the debit is enough to
    overdraw the wallet — observed at -200,000 before the guard existed. Here the
    pre-check is made to lie, which is what that race looks like from inside the
    function, and only the in-`post()` check can refuse it.
    """

    def setUp(self) -> None:
        self.user = make_user(8)
        credit(self.user, Decimal("1000000"), idempotency_key="fund-8")

    def test_a_stale_pre_check_cannot_overdraw(self) -> None:
        from apps.wallet.services import escrow as escrow_service

        # Leave 500,000 available against a 600,000 hold, so only the stale
        # pre-check can make it look affordable.
        transfer(
            source=account_for(self.user),
            destination=external_account(),
            amount=Decimal("500000"),
            key="drain-8",
        )

        stale = Balance(
            available=Decimal("1000000.00"),
            held=ZERO,
            entry_count=1,
            from_seq=1,
            to_seq=1,
        )
        calls: list[int] = []

        def lying_balance(account: Any) -> Any:
            calls.append(1)
            if len(calls) == 1:
                return stale
            return real_balance(account)

        quest = make_quest(self.user, 600000, 8)

        # `hold_for_quest` imports `balance_for` from `ledger` at call time, so
        # patching the ledger module reaches both its pre-check and `post()`'s
        # own read. The counter makes only the first call — the pre-check — lie.
        with (
            patch.object(ledger_module, "balance_for", side_effect=lying_balance),
            self.assertRaises(ServiceError) as caught,
        ):
            hold_for_quest(self.user, quest)

        self.assertEqual(caught.exception.code, ErrorCode.INSUFFICIENT_BALANCE)
        # Nothing was debited: the refusal happens before any entry is written.
        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("500000.00")
        )
        self.assertFalse(escrow_service.EscrowHold.objects.filter(quest=quest).exists())
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_a_hold_the_balance_covers_is_allowed(self) -> None:
        quest = make_quest(self.user, 600000, 9)
        hold_for_quest(self.user, quest)

        self.assertEqual(
            balance_for(account_for(self.user)).available, Decimal("400000.00")
        )
        self.assertEqual(global_sum(), Decimal("0.00"))


@override_settings(XENDIT_MODE="live")
@override_settings(XENDIT_SECRET_KEY="xnd_development_test_key")
class ConcurrentReservationTests(TransactionTestCase):
    """Two real connections reserving the same balance at once.

    `TransactionTestCase`, because `TestCase` wraps each test in a transaction:
    two threads there would share it and the row locks would never be contended.
    """

    def setUp(self) -> None:
        self.user = make_user(6)
        credit(self.user, Decimal("1000000"), idempotency_key="fund-6")

    def _run_pair(self, *targets: Any) -> tuple[list[str], list[BaseException]]:
        barrier = threading.Barrier(len(targets))
        outcomes: list[str] = []
        errors: list[BaseException] = []
        guard = threading.Lock()

        def wrap(target: Any) -> Any:
            def run() -> None:
                try:
                    barrier.wait(timeout=10)
                    target()
                    with guard:
                        outcomes.append("accepted")
                except ServiceError as exc:
                    with guard:
                        outcomes.append(exc.code)
                except BaseException as exc:
                    errors.append(exc)
                finally:
                    connection.close()

            return run

        threads = [threading.Thread(target=wrap(target)) for target in targets]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        return outcomes, errors

    def test_a_withdrawal_and_an_escrow_hold_cannot_both_take_the_same_money(
        self,
    ) -> None:
        """The race that a per-caller guard could not close.

        `request_withdrawal` locks the account; `hold_for_quest` never did. With
        the guard in `post()` the two serialize against each other, and one of
        them is refused instead of the wallet reaching -200,000.
        """
        account = BankAccount.objects.create(
            user=self.user,
            bank_code="BCA",
            account_number="1234567890",
            account_holder_name="Budi Santoso",
            name_checked_by=NameCheckedBy.IDENTITY,
        )
        quest = make_quest(self.user, 600000, 1)

        def withdraw() -> None:
            with patch.object(
                xendit,
                "create_payout",
                return_value={"payout_id": "po-race-hold", "status": "ACCEPTED"},
            ):
                withdrawal_service.request_withdrawal(
                    self.user,
                    {"amount": 600000, "bank_account_id": str(account.id)},
                )

        def hold() -> None:
            hold_for_quest(self.user, quest)

        outcomes, errors = self._run_pair(withdraw, hold)

        self.assertEqual(errors, [])
        self.assertEqual(outcomes.count("accepted"), 1)
        self.assertEqual(outcomes.count(ErrorCode.INSUFFICIENT_BALANCE), 1)
        self.assertGreaterEqual(
            balance_for(account_for(self.user)).available, Decimal("0.00")
        )
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_two_withdrawals_cannot_overdraw(self) -> None:
        first = BankAccount.objects.create(
            user=self.user,
            bank_code="BCA",
            account_number="1111111111",
            account_holder_name="Budi Santoso",
            name_checked_by=NameCheckedBy.IDENTITY,
        )
        second = BankAccount.objects.create(
            user=self.user,
            bank_code="BNI",
            account_number="2222222222",
            account_holder_name="Budi Santoso",
            name_checked_by=NameCheckedBy.IDENTITY,
        )

        def attempt(bank_account_id: str) -> Any:
            def run() -> None:
                with patch.object(
                    xendit,
                    "create_payout",
                    return_value={
                        "payout_id": f"po-{bank_account_id}",
                        "status": "ACCEPTED",
                    },
                ):
                    withdrawal_service.request_withdrawal(
                        self.user,
                        {"amount": 600000, "bank_account_id": bank_account_id},
                    )

            return run

        outcomes, errors = self._run_pair(
            attempt(str(first.id)), attempt(str(second.id))
        )

        self.assertEqual(errors, [])
        self.assertEqual(outcomes.count("accepted"), 1)
        self.assertGreaterEqual(
            balance_for(account_for(self.user)).available, Decimal("0.00")
        )
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_two_debits_of_the_whole_balance_leave_exactly_one_winner(self) -> None:
        """The guard at its narrowest: same account, same amount, one may pass."""
        account = account_for(self.user)
        sink = external_account()
        outcomes: list[str] = []
        errors: list[BaseException] = []
        guard = threading.Lock()
        barrier = threading.Barrier(2)

        def attempt(key: str) -> None:
            try:
                barrier.wait(timeout=10)
                transfer(
                    source=account,
                    destination=sink,
                    amount=Decimal("1000000"),
                    key=key,
                )
                with guard:
                    outcomes.append("accepted")
            except ServiceError as exc:
                with guard:
                    outcomes.append(exc.code)
            except BaseException as exc:
                errors.append(exc)
            finally:
                connection.close()

        threads = [
            threading.Thread(target=attempt, args=("debit-a",)),
            threading.Thread(target=attempt, args=("debit-b",)),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        self.assertEqual(errors, [])
        self.assertEqual(outcomes.count("accepted"), 1)
        self.assertEqual(balance_for(account).available, Decimal("0.00"))
        self.assertEqual(global_sum(), Decimal("0.00"))

    def test_a_credit_and_a_debit_can_run_together(self) -> None:
        """A credit and a debit on the same account, at the same moment.

        The outcome is order-dependent and both orders are correct: if the credit
        commits first the debit is affordable, and if the debit takes the lock
        first it is refused for lack of funds. What must hold either way is that
        the debit never validates against a balance the credit has already
        changed, the balance never goes negative, and the books still balance.
        """
        account = account_for(self.user)
        sink = external_account()
        errors: list[BaseException] = []
        barrier = threading.Barrier(2)
        outcomes: list[str] = []
        guard = threading.Lock()

        def debit() -> None:
            try:
                barrier.wait(timeout=10)
                transfer(
                    source=account,
                    destination=sink,
                    amount=Decimal("1500000"),
                    key="mixed-debit",
                )
                with guard:
                    outcomes.append("debited")
            except ServiceError as exc:
                with guard:
                    outcomes.append(exc.code)
            except BaseException as exc:
                errors.append(exc)
            finally:
                connection.close()

        def add() -> None:
            try:
                barrier.wait(timeout=10)
                credit(self.user, Decimal("1500000"), idempotency_key="mixed-credit")
            except BaseException as exc:
                errors.append(exc)
            finally:
                connection.close()

        threads = [threading.Thread(target=debit), threading.Thread(target=add)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        self.assertEqual(errors, [])
        final = balance_for(account).available
        self.assertGreaterEqual(final, Decimal("0.00"))
        # Either the debit was refused and only the credit landed, or both did.
        self.assertIn(final, {Decimal("2500000.00"), Decimal("1000000.00")})
        self.assertEqual(
            outcomes.count("debited") + outcomes.count(ErrorCode.INSUFFICIENT_BALANCE),
            1,
        )
        self.assertEqual(global_sum(), Decimal("0.00"))


class LockOrderingTests(TransactionTestCase):
    """Two postings over the same account pair, in opposite directions.

    `post()` locks `USER_AVAILABLE` accounts in ascending primary-key order so
    two postings over the same pair cannot each hold what the other wants.

    **What this does not prove.** A two-thread race passes whether or not the
    ordering exists, because the threads rarely interleave inside the lock loop —
    verified by removing the ordering and watching it still pass. Forcing the
    interleaving by pre-holding a lock in each thread *does* produce a real
    deadlock, which shows the guarantee is conditional: ordering inside `post()`
    cannot help a caller that already holds one of the accounts in a conflicting
    order. That is recorded in `post()`'s docstring; the only caller that
    pre-holds today posts over a single `USER_AVAILABLE` account and so cannot
    deadlock.

    This class is therefore a smoke test: both directions complete and the books
    balance. It is not a proof of the ordering.
    """

    def setUp(self) -> None:
        self.first = make_user(10)
        self.second = make_user(11)
        credit(self.first, Decimal("1000000"), idempotency_key="fund-10")
        credit(self.second, Decimal("1000000"), idempotency_key="fund-11")

    def test_opposite_directions_complete_and_balance(self) -> None:
        a = account_for(self.first)
        b = account_for(self.second)
        barrier = threading.Barrier(2)
        errors: list[BaseException] = []

        def forward() -> None:
            try:
                barrier.wait(timeout=10)
                transfer(
                    source=a,
                    destination=b,
                    amount=Decimal("100000"),
                    key="forward-key",
                )
            except BaseException as exc:
                errors.append(exc)
            finally:
                connection.close()

        def backward() -> None:
            try:
                barrier.wait(timeout=10)
                transfer(
                    source=b,
                    destination=a,
                    amount=Decimal("100000"),
                    key="backward-key",
                )
            except BaseException as exc:
                errors.append(exc)
            finally:
                connection.close()

        threads = [threading.Thread(target=forward), threading.Thread(target=backward)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        self.assertEqual(errors, [])
        self.assertEqual(balance_for(a).available, Decimal("1000000.00"))
        self.assertEqual(balance_for(b).available, Decimal("1000000.00"))
        self.assertEqual(global_sum(), Decimal("0.00"))


class InvariantTests(TestCase):
    """Whatever the path, the books balance."""

    def test_the_ledger_still_nets_to_zero(self) -> None:
        user = make_user(7)
        credit(user, Decimal("1000000"), idempotency_key="fund-7")
        transfer(
            source=account_for(user),
            destination=external_account(),
            amount=Decimal("400000"),
            key="invariant-debit",
        )

        self.assertEqual(global_sum(), Decimal("0.00"))
        self.assertEqual(balance_for(account_for(user)).available, Decimal("600000.00"))
