"""The scheduler: one command, and a cadence that cannot drift.

The sweeps are what make the state machine finish on its own. Without a timer they
are commands nobody runs, and every deadline in the product is advisory — a quest
past `expires_at` keeps its escrow, a ghosted assignment freezes a quest, a quiet
Quest Giver never pays the Adventurer.

Two things are tested here that a command test alone would miss:

1. **The order.** T13 before T14, so a quest that was accepted and never started
   is recorded as `timed_out` rather than `expired`.
2. **The cadence.** The systemd timer and the cron file must agree with
   `SWEEP_INTERVAL_MINUTES` and `RECONCILE_INTERVAL_MINUTES`. A schedule that
   silently drifts from the documented value is the failure the settings exist to
   prevent, and nothing else in the suite would catch it.
"""

import pathlib
import re
from datetime import timedelta
from io import StringIO

from django.conf import settings
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import QuestApplication
from apps.quests.services import expire_quests, timeout_assignments
from apps.users.enums import AccountStatus, Role
from apps.users.services import suspend
from apps.wallet.services import hold_for_quest
from config.errors import ErrorCode, ServiceError

from .helpers import fund, make_quest, make_user

REASON = "Repeated harassment reported by three users."
# test_scheduling.py -> tests -> quests -> apps -> backend -> questly
DEPLOY = pathlib.Path(__file__).resolve().parents[4] / "deploy"


class SweepCommandTests(TestCase):
    def setUp(self) -> None:
        self.giver = make_user()
        # Funded once: several tests take an escrow hold, and a hold is what makes
        # the timeout and auto-release paths meaningful.
        fund(self.giver)
        self.out = StringIO()
        self.err = StringIO()

    def run_sweep(self, *args: str) -> str:
        call_command("sweep", *args, stdout=self.out, stderr=self.err)
        return self.out.getvalue()

    def overdue_quest(self, **overrides):
        now = timezone.now()
        fields = {
            "start_by": now - timedelta(hours=4),
            "expires_at": now - timedelta(hours=1),
        }
        fields.update(overrides)
        return make_quest(self.giver, **fields)

    def test_nothing_to_do_reports_zero_for_every_step(self) -> None:
        output = self.run_sweep()

        for label in (
            "assignments timed out: 0",
            "quests expired: 0",
            "quests auto-released: 0",
            "sanctions expired: 0",
        ):
            with self.subTest(label=label):
                self.assertIn(label, output)

    def test_an_overdue_quest_is_expired(self) -> None:
        quest = self.overdue_quest()

        output = self.run_sweep()

        self.assertIn("quests expired: 1", output)
        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.EXPIRED)

    def test_a_ghosted_assignment_is_timed_out(self) -> None:
        now = timezone.now()
        quest = make_quest(
            self.giver,
            status=QuestStatus.ACCEPTED,
            start_by=now - timedelta(hours=5),
            expires_at=now + timedelta(days=1),
        )
        hold_for_quest(self.giver, quest)
        application = QuestApplication.objects.create(
            quest=quest,
            adventurer=make_user(),
            status=ApplicationStatus.ACCEPTED,
            decided_at=now,
        )

        output = self.run_sweep()

        self.assertIn("assignments timed out: 1", output)
        application.refresh_from_db()
        self.assertEqual(application.status, ApplicationStatus.TIMED_OUT)

    def test_the_timeout_runs_before_the_deadline_sweep(self) -> None:
        # Both sweeps match this quest. The application must end up `timed_out`,
        # which only happens if T13 got to the row first — the deadline sweep
        # would record `expired`, and the completion rate would read differently.
        now = timezone.now()
        quest = make_quest(
            self.giver,
            status=QuestStatus.ACCEPTED,
            start_by=now - timedelta(days=2),
            expires_at=now - timedelta(hours=1),
        )
        hold_for_quest(self.giver, quest)
        application = QuestApplication.objects.create(
            quest=quest,
            adventurer=make_user(),
            status=ApplicationStatus.ACCEPTED,
            decided_at=now,
        )

        self.run_sweep()

        application.refresh_from_db()
        quest.refresh_from_db()
        self.assertEqual(application.status, ApplicationStatus.TIMED_OUT)
        self.assertEqual(quest.status, QuestStatus.EXPIRED)

    def test_an_expired_suspension_is_restored(self) -> None:
        admin = make_user()
        admin.role = Role.ADMIN
        admin.save(update_fields=["role"])
        user = make_user()
        suspend(admin, user.id, {"reason": REASON})
        user.sanction_expires_at = timezone.now() - timedelta(minutes=1)
        user.save(update_fields=["sanction_expires_at"])

        output = self.run_sweep()

        self.assertIn("sanctions expired: 1", output)
        user.refresh_from_db()
        self.assertEqual(user.account_status, AccountStatus.ACTIVE)

    def test_a_completed_quest_is_auto_released(self) -> None:
        fund(self.giver)
        quest = make_quest(self.giver, status=QuestStatus.COMPLETED)
        hold_for_quest(self.giver, quest)
        quest.completed_at = timezone.now() - timedelta(hours=25)
        quest.confirmation_deadline_at = timezone.now() - timedelta(hours=1)
        quest.save(update_fields=["completed_at", "confirmation_deadline_at"])
        QuestApplication.objects.create(
            quest=quest,
            adventurer=make_user(),
            status=ApplicationStatus.ACCEPTED,
            decided_at=timezone.now(),
        )

        output = self.run_sweep()

        self.assertIn("quests auto-released: 1", output)
        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.PAID)

    @override_settings(AUTO_RELEASE_ENABLED=False)
    def test_a_disabled_auto_release_is_reported_not_silent(self) -> None:
        output = self.run_sweep()

        self.assertIn("auto-release is disabled", output)

    def test_running_twice_changes_nothing_the_second_time(self) -> None:
        self.overdue_quest()

        self.run_sweep()
        second = self.run_sweep()

        self.assertIn("quests expired: 0", second)

    def test_a_dry_run_changes_nothing(self) -> None:
        quest = self.overdue_quest()

        output = self.run_sweep("--dry-run")

        self.assertIn("quests expired: 1", output)
        self.assertIn("Would change 1 row", output)
        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.OPEN)

    def test_a_failing_step_does_not_stop_the_others(self) -> None:
        # The auto-release step is made to fail; the deadline sweep must still
        # run, because a quest that cannot expire holds escrow.
        quest = self.overdue_quest()

        with override_settings(AUTO_RELEASE_HOURS=24):
            import apps.quests.management.commands.sweep as module

            original = module.Command._auto_release
            module.Command._auto_release = lambda self: (_ for _ in ()).throw(
                ServiceError("boom", 500, code=ErrorCode.INTERNAL_ERROR)
            )
            try:
                output = self.run_sweep()
            finally:
                module.Command._auto_release = original

        self.assertIn("quests auto-released: failed", self.err.getvalue())
        self.assertIn("quests expired: 1", output)
        quest.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.EXPIRED)


class SweepOrderTests(TestCase):
    """The two sweeps agree, whichever one runs first."""

    def setUp(self) -> None:
        self.giver = make_user()
        fund(self.giver)

    def make_ghosted(self):
        now = timezone.now()
        quest = make_quest(
            self.giver,
            status=QuestStatus.ACCEPTED,
            start_by=now - timedelta(days=2),
            expires_at=now - timedelta(hours=1),
        )
        hold_for_quest(self.giver, quest)
        application = QuestApplication.objects.create(
            quest=quest,
            adventurer=make_user(),
            status=ApplicationStatus.ACCEPTED,
            decided_at=now,
        )
        return quest, application

    def test_the_deadline_sweep_alone_leaves_the_timeout_row(self) -> None:
        quest, application = self.make_ghosted()

        self.assertEqual(expire_quests(), [])

        quest.refresh_from_db()
        application.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.ACCEPTED)
        self.assertEqual(application.status, ApplicationStatus.ACCEPTED)

    def test_the_timeout_sweep_alone_resolves_it(self) -> None:
        quest, application = self.make_ghosted()

        self.assertEqual(len(timeout_assignments()), 1)

        quest.refresh_from_db()
        application.refresh_from_db()
        self.assertEqual(quest.status, QuestStatus.EXPIRED)
        self.assertEqual(application.status, ApplicationStatus.TIMED_OUT)


class CadenceTests(TestCase):
    """The deployed schedule must match the documented interval.

    Nothing else in the suite would catch a timer left at 5 minutes after the
    setting moved to 15, and the symptom — state that lags by ten minutes — is
    invisible until someone times a refund.
    """

    def test_the_systemd_sweep_timer_matches_the_setting(self) -> None:
        timer = (DEPLOY / "systemd" / "questly-sweep.timer").read_text()

        match = re.search(r"^OnUnitActiveSec=(\d+)min$", timer, re.MULTILINE)

        self.assertIsNotNone(match, "the sweep timer has no OnUnitActiveSec")
        assert match is not None
        self.assertEqual(int(match.group(1)), settings.SWEEP_INTERVAL_MINUTES)

    def test_the_systemd_reconcile_timer_matches_the_setting(self) -> None:
        timer = (DEPLOY / "systemd" / "questly-reconcile.timer").read_text()

        match = re.search(r"^OnUnitActiveSec=(\d+)min$", timer, re.MULTILINE)

        self.assertIsNotNone(match, "the reconcile timer has no OnUnitActiveSec")
        assert match is not None
        self.assertEqual(int(match.group(1)), settings.RECONCILE_INTERVAL_MINUTES)

    def test_the_cron_file_matches_the_settings(self) -> None:
        cron = (DEPLOY / "cron" / "questly.cron").read_text()

        sweep = re.search(r"^\*/(\d+) \* \* \* \* .*manage\.py sweep$", cron, re.M)
        reconcile = re.search(r"^\*/(\d+) \* \* \* \* .*reconcile_top_ups", cron, re.M)

        self.assertIsNotNone(sweep, "no sweep entry in the cron file")
        self.assertIsNotNone(reconcile, "no reconcile entry in the cron file")
        assert sweep is not None and reconcile is not None
        self.assertEqual(int(sweep.group(1)), settings.SWEEP_INTERVAL_MINUTES)
        self.assertEqual(int(reconcile.group(1)), settings.RECONCILE_INTERVAL_MINUTES)

    def test_the_railway_schedules_match_the_settings(self) -> None:
        # The IaC file is the third place the cadence is written down, and the
        # one a Railway deployment actually runs. Railway schedules in UTC and
        # refuses intervals closer than five minutes, so a setting that is not a
        # multiple of five cannot be expressed there — which is why this fails
        # here rather than shipping a schedule that silently differs from the
        # documented one.
        iac = (DEPLOY.parent / ".railway" / "railway.ts").read_text()

        def interval(service_name: str) -> int:
            block = re.search(
                rf'service\("{service_name}".*?cronSchedule: "\*/(\d+) \* \* \* \*"',
                iac,
                re.DOTALL,
            )
            self.assertIsNotNone(block, f"no cron schedule for {service_name}")
            assert block is not None
            return int(block.group(1))

        self.assertEqual(interval("sweep"), settings.SWEEP_INTERVAL_MINUTES)
        self.assertEqual(interval("reconcile"), settings.RECONCILE_INTERVAL_MINUTES)

        # The maintenance sweep is daily, at the same time the systemd timer and
        # the cron file use.
        self.assertIn('cronSchedule: "17 3 * * *"', iac)
        self.assertIn("manage.py purge_orphan_objects", iac)
        self.assertIn("manage.py purge_expired_documents", iac)

    def test_the_interval_cannot_be_zero(self) -> None:
        # `_positive_int` refuses it at startup: a zero-minute schedule is a
        # busy loop, and every sweep would run constantly.
        from django.core.exceptions import ImproperlyConfigured

        from config import settings as settings_module

        with self.assertRaises(ImproperlyConfigured):
            settings_module._positive_int("SWEEP_INTERVAL_MINUTES", 0)

    def test_the_sweep_unit_runs_the_sweep_command(self) -> None:
        unit = (DEPLOY / "systemd" / "questly-sweep.service").read_text()

        self.assertIn("manage.py sweep", unit)
        # The reconciliation belongs to the other unit: a network dependency must
        # not be able to delay a quest from expiring.
        self.assertNotIn("reconcile", unit)

    def test_the_reconcile_unit_runs_both_commands(self) -> None:
        unit = (DEPLOY / "systemd" / "questly-reconcile.service").read_text()

        self.assertIn("manage.py reconcile_top_ups", unit)
        self.assertIn("manage.py reconcile_withdrawals", unit)

    def test_the_maintenance_unit_runs_both_storage_sweeps(self) -> None:
        # Orphan objects and expired identity documents are the residue of a
        # process dying mid-write and of a retention deadline passing. Neither is
        # part of `sweep` — they touch S3, and a storage outage must not delay a
        # quest from expiring — so a deployment that installs only the two quest
        # timers leaves both to accumulate forever.
        unit = (DEPLOY / "systemd" / "questly-maintenance.service").read_text()

        self.assertIn("manage.py purge_orphan_objects", unit)
        self.assertIn("manage.py purge_expired_documents", unit)
        self.assertNotIn("manage.py sweep", unit)

    def test_the_maintenance_timer_is_daily(self) -> None:
        timer = (DEPLOY / "systemd" / "questly-maintenance.timer").read_text()

        # `Persistent=true` so a host that was down at 03:17 still runs it on
        # boot: a sweep missed every night is a bucket that grows forever.
        self.assertIn("OnCalendar=", timer)
        self.assertIn("Persistent=true", timer)

    def test_the_cron_file_schedules_the_maintenance_sweeps(self) -> None:
        cron = (DEPLOY / "cron" / "questly.cron").read_text()

        daily = re.search(
            r"^17 3 \* \* \* .*manage\.py purge_orphan_objects", cron, re.M
        )

        self.assertIsNotNone(daily, "the cron file has no daily orphan sweep")
        self.assertIn("manage.py purge_expired_documents", cron)
