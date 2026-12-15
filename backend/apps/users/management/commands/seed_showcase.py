"""Comprehensive, idempotent marketplace seeder for local & demo previews.

Populates every screen in both the mobile app and the web admin console with
zero empty states while strictly respecting domain services, double-entry
ledger invariants, escrow holds/releases, gamification XP/Trust Score, and
audit logs.

Usage:
    uv run python manage.py seed_showcase
    uv run python manage.py seed_showcase --email you@example.com
    uv run python manage.py seed_showcase --reset
    uv run python manage.py seed_showcase --email you@example.com --reset
"""

import contextlib
import io
import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandParser
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from PIL import Image, ImageDraw

from apps.audit import services as audit
from apps.audit.models import AuditAction, AuditLog
from apps.gamification.models import XpTransaction
from apps.gamification.services import recalculate as recalculate_gamification
from apps.moderation.models import (
    ModerationAction,
    Report,
    ReportStatus,
    ReportTargetType,
)
from apps.moderation.services import reports as reports_service
from apps.notifications.enums import NotificationType
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.quests.enums import QuestStatus
from apps.quests.models import Quest, QuestApplication, QuestEvidence
from apps.quests.services import (
    apply_to_quest,
    approve_application,
    cancel_quest,
    complete_work,
    confirm_completion,
    publish_quest,
    start_work,
)
from apps.quests.services import evidence as evidence_service
from apps.ratings.models import Rating
from apps.ratings.services import submission as rating_submission
from apps.users.enums import (
    AccountStatus,
    Role,
    VerificationDecision,
    VerificationStatus,
)
from apps.users.models import ReviewClaim, User, VerificationSubmission
from apps.users.services import avatars as avatar_service
from apps.users.services import documents as document_service
from apps.wallet.enums import TopUpStatus, WithdrawalStatus
from apps.wallet.models import (
    BankAccount,
    EscrowHold,
    LedgerAccount,
    LedgerEntry,
    LedgerTransaction,
    TopUp,
    Wallet,
    Withdrawal,
)
from apps.wallet.services import bank_accounts as bank_account_service
from apps.wallet.services import topup as topup_service
from apps.wallet.services import withdrawals as withdrawal_service
from apps.wallet.services.ledger import account_for, balance_for

from ._showcase_data import (
    DEFAULT_ADMIN_EMAIL,
    DEFAULT_PASSWORD,
    DEFAULT_PRIMARY_EMAIL,
    LIFECYCLE_QUESTS,
    NEARBY_OPEN_QUESTS,
    PRIMARY_OPEN_QUESTS,
    PRIMARY_USER_SPEC,
    SHOWCASE_BANK_PREFIX,
    SHOWCASE_QUEST_TITLES,
    SHOWCASE_REPORTS,
    SHOWCASE_TOPUP_PREFIX,
    SHOWCASE_WITHDRAWAL_PREFIX,
    SUPPORTING_EMAILS,
    SUPPORTING_USERS,
    LifecycleQuestSpec,
    OpenQuestSpec,
    UserSpec,
)

# ------------------------------------------------------------- synthetic media


def _make_avatar_png(rgb: tuple[int, int, int]) -> bytes:
    """Create a clean 256x256 geometric avatar PNG in memory."""
    img = Image.new("RGB", (256, 256), color=rgb)
    draw = ImageDraw.Draw(img)
    lighter = tuple(min(255, c + 48) for c in rgb)
    darker = tuple(max(0, c - 36) for c in rgb)
    draw.ellipse((28, 28, 228, 228), fill=lighter)
    draw.ellipse((86, 62, 170, 146), fill=darker)
    draw.pieslice((48, 152, 208, 280), start=180, end=360, fill=darker)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _make_evidence_jpeg(variant: int) -> bytes:
    """Create a synthetic 800x600 completion-proof JPEG (>= 640x480 for APPROVED)."""
    palettes = [
        ((236, 244, 255), (5, 109, 255), (16, 185, 129)),
        ((240, 253, 244), (22, 163, 74), (245, 158, 11)),
        ((254, 249, 195), (217, 119, 6), (59, 130, 246)),
        ((243, 232, 255), (124, 58, 237), (14, 165, 233)),
    ]
    bg, accent, secondary = palettes[variant % len(palettes)]
    img = Image.new("RGB", (800, 600), color=bg)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((60, 60, 740, 540), radius=28, fill=(255, 255, 255))
    draw.rounded_rectangle((100, 100, 700, 360), radius=18, fill=accent)
    draw.ellipse((320, 150, 480, 310), fill=secondary)
    draw.rounded_rectangle((100, 395, 520, 430), radius=10, fill=(203, 213, 225))
    draw.rounded_rectangle((100, 450, 420, 480), radius=10, fill=(226, 232, 240))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88, optimize=True)
    return buf.getvalue()


def _make_ktp_png(variant: int) -> bytes:
    """Create a synthetic, redacted 800x500 demo KTP card PNG (no real PII)."""
    img = Image.new("RGB", (800, 500), color=(219, 234, 254))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((24, 24, 776, 476), radius=24, fill=(191, 219, 254))
    draw.rectangle((48, 56, 752, 112), fill=(30, 64, 175))
    # Redacted text bars
    for i in range(6):
        y = 148 + i * 44
        width = 320 + ((variant * 37 + i * 53) % 140)
        draw.rounded_rectangle((64, y, 64 + width, y + 22), radius=6, fill=(51, 65, 85))
    # Photo placeholder box
    draw.rounded_rectangle((560, 148, 728, 368), radius=12, fill=(147, 197, 253))
    draw.ellipse((608, 184, 680, 256), fill=(30, 58, 138))
    draw.pieslice((582, 264, 706, 384), start=180, end=360, fill=(30, 58, 138))
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


# --------------------------------------------------------------------- command


class Command(BaseCommand):
    help = (
        "Seed a comprehensive, idempotent Balikpapan marketplace showcase "
        "(users, KYC queue, quests, applicants, escrow, evidence, ratings, "
        "reports, withdrawals, and notifications)."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--email",
            default=DEFAULT_PRIMARY_EMAIL,
            help=(
                "Email of the primary demo user to attach showcase data to "
                "(default: %(default)s)"
            ),
        )
        parser.add_argument(
            "--admin-email",
            default=DEFAULT_ADMIN_EMAIL,
            help="Email of the admin account (default: %(default)s)",
        )
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Remove previously seeded showcase records before re-seeding",
        )
        parser.add_argument(
            "--skip-media",
            action="store_true",
            help="Skip S3 media uploads for avatars and KTP previews",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        primary_email = str(options["email"]).strip().lower()
        admin_email = str(options["admin_email"]).strip().lower()
        do_reset = bool(options["reset"])
        skip_media = bool(options["skip_media"])

        if do_reset:
            self._reset_showcase(primary_email)

        admin = self._ensure_admin(admin_email)
        primary, primary_legal_name = self._ensure_primary_user(
            primary_email, admin, skip_media=skip_media
        )
        users: dict[str, User] = {"primary": primary}
        for idx, spec in enumerate(SUPPORTING_USERS):
            users[spec.slug] = self._ensure_supporting_user(
                spec, admin, variant=idx, skip_media=skip_media
            )

        # 1. Fund wallets via genuine settled TopUps (double-entry ledger)
        self._seed_top_ups(users)

        # 2. Save verified bank accounts for primary user and Rina
        primary_banks = self._seed_bank_accounts(primary, primary_legal_name)
        rina_banks = self._seed_supporting_bank_account(users["rina"])

        # 3. Seed lifecycle quests first (paid -> awards XP & Trust Score,
        #    active in_progress / completed, and cancelled with escrow refund)
        quests_by_slug: dict[str, Quest] = {}
        for idx, lspec in enumerate(LIFECYCLE_QUESTS):
            quests_by_slug[lspec.slug] = self._seed_lifecycle_quest(
                lspec, users, variant=idx
            )

        # 4. Seed primary user's open quests (each with 4-5 applicants)
        for ospec in PRIMARY_OPEN_QUESTS:
            quests_by_slug[ospec.slug] = self._seed_open_quest(ospec, users)

        # 5. Seed nearby open quests in Balikpapan (Explore list & map)
        for ospec in NEARBY_OPEN_QUESTS:
            quests_by_slug[ospec.slug] = self._seed_open_quest(ospec, users)

        # 6. Seed withdrawals (1 succeeded + 1 processing for primary;
        #    1 processing for Rina)
        self._seed_withdrawals(primary, primary_banks, users["rina"], rina_banks)

        # 7. Seed moderation reports (open & forwarded quest + user reports)
        self._seed_reports(admin, users, quests_by_slug)

        # 8. Ensure rich notification mix (read + unread across all event types)
        self._seed_notifications(primary)

        # 9. Summary
        primary.refresh_from_db()
        bal = balance_for(account_for(primary))
        unread = Notification.objects.filter(
            recipient=primary, read_at__isnull=True
        ).count()
        total_notif = Notification.objects.filter(recipient=primary).count()
        pending_kyc = VerificationSubmission.objects.filter(
            status=VerificationDecision.PENDING
        ).count()
        open_reports = Report.objects.filter(
            status__in=(ReportStatus.OPEN, ReportStatus.FORWARDED)
        ).count()
        pending_wd = Withdrawal.objects.filter(
            status=WithdrawalStatus.PROCESSING
        ).count()

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("=== Showcase seeding complete ==="))
        self.stdout.write(
            f"Primary user : {primary.email} (@{primary.username}) "
            f"| Lv.{primary.level} | XP {primary.experience} "
            f"| Trust {primary.trust_score}"
        )
        self.stdout.write(
            f"Wallet       : Rp {bal.available:,.0f} available "
            f"| {BankAccount.objects.filter(user=primary).count()} bank accounts"
        )
        self.stdout.write(f"Notifications: {total_notif} total ({unread} unread)")
        self.stdout.write(
            f"Admin account: {admin.email} (@{admin.username}) [role={admin.role}]"
        )
        self.stdout.write(
            f"Admin queues : {pending_kyc} pending KYC "
            f"| {open_reports} open/forwarded reports "
            f"| {pending_wd} processing withdrawals"
        )

    # ------------------------------------------------------------------ reset

    def _reset_showcase(self, primary_email: str) -> None:
        """Delete previously seeded showcase records in reverse-FK order."""
        self.stdout.write("Resetting previous showcase data...")

        supporting_users = list(User.objects.filter(email__in=SUPPORTING_EMAILS))
        supporting_ids = [u.id for u in supporting_users]

        primary = User.objects.filter(email__iexact=primary_email).first()

        showcase_quests = list(
            Quest.all_objects.filter(title__in=SHOWCASE_QUEST_TITLES)
        )
        quest_ids = [q.id for q in showcase_quests]

        # Best-effort object cleanup for showcase evidence before deleting rows
        for ev in QuestEvidence.objects.filter(quest_id__in=quest_ids):
            with contextlib.suppress(Exception):
                evidence_service.evidence_storage().delete(ev.object_key)

        with transaction.atomic():
            # 1. Ratings & XP
            Rating.objects.filter(
                Q(quest_id__in=quest_ids)
                | Q(reviewer_id__in=supporting_ids)
                | Q(reviewee_id__in=supporting_ids)
            ).delete()
            XpTransaction.objects.filter(
                Q(quest_id__in=quest_ids) | Q(user_id__in=supporting_ids)
            ).delete()

            # 2. Reports & ModerationActions
            showcase_reports = Report.objects.filter(
                Q(reporter_id__in=supporting_ids)
                | Q(target_type=ReportTargetType.QUEST, target_id__in=quest_ids)
                | Q(target_type=ReportTargetType.USER, target_id__in=supporting_ids)
            )
            report_ids = list(showcase_reports.values_list("id", flat=True))
            ModerationAction.objects.filter(
                Q(report_id__in=report_ids)
                | Q(target_id__in=quest_ids)
                | Q(target_id__in=supporting_ids)
            ).delete()
            showcase_reports.delete()

            # 3. Evidence & Applications
            QuestEvidence.objects.filter(quest_id__in=quest_ids).delete()
            QuestApplication.objects.filter(
                Q(quest_id__in=quest_ids) | Q(adventurer_id__in=supporting_ids)
            ).delete()

            # 4. Escrow holds
            escrow_account_ids = list(
                EscrowHold.objects.filter(quest_id__in=quest_ids).values_list(
                    "ledger_account_id", flat=True
                )
            )
            EscrowHold.objects.filter(quest_id__in=quest_ids).delete()

            # 5. Withdrawals & TopUps
            showcase_withdrawals = Withdrawal.objects.filter(
                Q(external_id__startswith=SHOWCASE_WITHDRAWAL_PREFIX)
                | Q(user_id__in=supporting_ids)
            )
            withdrawal_ids = list(showcase_withdrawals.values_list("id", flat=True))

            showcase_topups = TopUp.objects.filter(
                Q(external_id__startswith=SHOWCASE_TOPUP_PREFIX)
                | Q(user_id__in=supporting_ids)
            )
            topup_ids = list(showcase_topups.values_list("id", flat=True))

            clearing_codes = [f"WITHDRAWAL_CLEARING:{wid}" for wid in withdrawal_ids]
            supporting_account_ids = list(
                LedgerAccount.objects.filter(
                    Q(user_id__in=supporting_ids)
                    | Q(id__in=escrow_account_ids)
                    | Q(code__in=clearing_codes)
                ).values_list("id", flat=True)
            )

            # 6. LedgerEntries & LedgerTransactions tied to showcase events
            tx_ids = list(
                LedgerTransaction.objects.filter(
                    Q(reference_id__in=quest_ids)
                    | Q(reference_id__in=withdrawal_ids)
                    | Q(reference_id__in=topup_ids)
                    | Q(entries__account_id__in=supporting_account_ids)
                )
                .distinct()
                .values_list("id", flat=True)
            )
            LedgerEntry.objects.filter(
                Q(transaction_id__in=tx_ids) | Q(account_id__in=supporting_account_ids)
            ).delete()
            LedgerTransaction.objects.filter(id__in=tx_ids).delete()

            showcase_withdrawals.delete()
            showcase_topups.delete()

            # 7. BankAccounts (supporting + primary's showcase bank accounts)
            BankAccount.objects.filter(user_id__in=supporting_ids).delete()
            if primary is not None:
                BankAccount.objects.filter(
                    user=primary, account_number__startswith=SHOWCASE_BANK_PREFIX
                ).delete()

            # 8. Quests
            Quest.all_objects.filter(id__in=quest_ids).delete()

            # 9. Notifications
            Notification.objects.filter(recipient_id__in=supporting_ids).delete()
            if primary is not None:
                quest_id_strs = {str(qid) for qid in quest_ids}
                wd_id_strs = {str(wid) for wid in withdrawal_ids}
                notif_to_delete: list[uuid.UUID] = []
                for n in Notification.objects.filter(recipient=primary):
                    payload = n.payload or {}
                    if (
                        str(payload.get("quest_id", "")) in quest_id_strs
                        or str(payload.get("withdrawal_id", "")) in wd_id_strs
                        or payload.get("showcase") is True
                    ):
                        notif_to_delete.append(n.id)
                if notif_to_delete:
                    Notification.objects.filter(id__in=notif_to_delete).delete()

            # 10. AuditLogs tied to showcase objects or supporting actors
            AuditLog.objects.filter(
                Q(object_id__in=quest_ids)
                | Q(object_id__in=withdrawal_ids)
                | Q(object_id__in=report_ids)
                | Q(actor_id__in=supporting_ids)
            ).delete()

            # 11. Verifications, Wallets, LedgerAccounts, and Supporting Users
            ReviewClaim.objects.filter(submission__user_id__in=supporting_ids).delete()
            VerificationSubmission.objects.filter(user_id__in=supporting_ids).delete()
            LedgerAccount.objects.filter(id__in=supporting_account_ids).delete()
            Wallet.objects.filter(user_id__in=supporting_ids).delete()
            User.objects.filter(id__in=supporting_ids).delete()

            # 12. Recalculate primary user's gamification state cleanly
            if primary is not None:
                recalculate_gamification(primary)

        self.stdout.write(
            f"Reset complete: removed {len(quest_ids)} showcase quests and "
            f"{len(supporting_ids)} supporting users."
        )

    # ------------------------------------------------------------------ users

    def _ensure_admin(self, email: str) -> User:
        existing = User.objects.filter(email__iexact=email).first()
        if existing is not None:
            existing.role = Role.ADMIN
            existing.account_status = AccountStatus.ACTIVE
            existing.verification_status = VerificationStatus.VERIFIED
            existing.is_email_verified = True
            existing.save(
                update_fields=[
                    "role",
                    "account_status",
                    "verification_status",
                    "is_email_verified",
                    "updated_at",
                ]
            )
            return existing

        admin = User.objects.create(
            username=self._unique_username("questly_admin"),
            email=email,
            phone_number=self._unique_phone("+6281234567899"),
            password=make_password(DEFAULT_PASSWORD),
            role=Role.ADMIN,
            account_status=AccountStatus.ACTIVE,
            verification_status=VerificationStatus.VERIFIED,
            is_email_verified=True,
            bio="Administrator operasional Questly.",
        )
        self.stdout.write(f"Created admin account: {admin.email}")
        return admin

    def _ensure_primary_user(
        self, email: str, admin: User, *, skip_media: bool
    ) -> tuple[User, str]:
        spec = PRIMARY_USER_SPEC
        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            user = User.objects.create(
                username=self._unique_username(spec.username),
                email=email,
                phone_number=self._unique_phone(spec.phone_number),
                password=make_password(DEFAULT_PASSWORD),
                role=Role.USER,
                account_status=AccountStatus.ACTIVE,
                verification_status=VerificationStatus.VERIFIED,
                is_email_verified=True,
                bio=spec.bio,
                social_media=spec.social_media,
            )
            self.stdout.write(f"Created primary user: {user.email}")
        else:
            user.account_status = AccountStatus.ACTIVE
            user.verification_status = VerificationStatus.VERIFIED
            user.is_email_verified = True
            if not user.bio:
                user.bio = spec.bio
            if not user.social_media:
                user.social_media = spec.social_media
            user.save(
                update_fields=[
                    "account_status",
                    "verification_status",
                    "is_email_verified",
                    "bio",
                    "social_media",
                    "updated_at",
                ]
            )
            self.stdout.write(f"Using existing primary user: {user.email}")

        # Ensure an approved verification exists so publishing & withdrawals work
        approved = VerificationSubmission.objects.filter(
            user=user, status=VerificationDecision.APPROVED
        ).first()
        if approved is None:
            approved = VerificationSubmission.objects.create(
                user=user,
                legal_name=spec.legal_name,
                id_number="6471000000000100",
                birth_date=spec.birth_date,
                document_type="ktp",
                name_matches_document=True,
                status=VerificationDecision.APPROVED,
                reviewed_by=admin,
                reviewed_at=timezone.now() - timedelta(days=14),
            )

        if not skip_media and not user.avatar_key:
            self._upload_avatar_safe(user, spec.avatar_rgb)

        return user, approved.legal_name

    def _ensure_supporting_user(
        self,
        spec: UserSpec,
        admin: User,
        *,
        variant: int,
        skip_media: bool,
    ) -> User:
        user = User.objects.filter(email__iexact=spec.email).first()
        if user is None:
            user = User.objects.create(
                username=self._unique_username(spec.username),
                email=spec.email,
                phone_number=self._unique_phone(spec.phone_number),
                password=make_password(DEFAULT_PASSWORD),
                role=Role.USER,
                account_status=AccountStatus.ACTIVE,
                verification_status=spec.verification_status,
                is_email_verified=True,
                bio=spec.bio,
                social_media=spec.social_media,
            )
        else:
            user.account_status = AccountStatus.ACTIVE
            user.verification_status = spec.verification_status
            user.is_email_verified = True
            user.bio = spec.bio
            user.social_media = spec.social_media
            user.save(
                update_fields=[
                    "account_status",
                    "verification_status",
                    "is_email_verified",
                    "bio",
                    "social_media",
                    "updated_at",
                ]
            )

        if spec.verification_status == VerificationStatus.VERIFIED:
            if not VerificationSubmission.objects.filter(
                user=user, status=VerificationDecision.APPROVED
            ).exists():
                VerificationSubmission.objects.create(
                    user=user,
                    legal_name=spec.legal_name,
                    id_number=f"647100000000{variant + 200:04d}",
                    birth_date=spec.birth_date,
                    document_type="ktp",
                    name_matches_document=True,
                    status=VerificationDecision.APPROVED,
                    reviewed_by=admin,
                    reviewed_at=timezone.now() - timedelta(days=10),
                )
        elif spec.verification_status == VerificationStatus.PENDING_REVIEW:
            if not VerificationSubmission.objects.filter(
                user=user, status=VerificationDecision.PENDING
            ).exists():
                sub_id = uuid.uuid4()
                object_key = ""
                if not skip_media:
                    object_key = self._upload_ktp_safe(user.id, sub_id, variant)
                VerificationSubmission.objects.create(
                    id=sub_id,
                    user=user,
                    legal_name=spec.legal_name,
                    id_number=f"647100000000{variant + 300:04d}",
                    birth_date=spec.birth_date,
                    document_type="ktp",
                    object_key=object_key,
                    status=VerificationDecision.PENDING,
                )
        elif (
            spec.verification_status == VerificationStatus.REJECTED
            and not VerificationSubmission.objects.filter(
                user=user, status=VerificationDecision.REJECTED
            ).exists()
        ):
            VerificationSubmission.objects.create(
                user=user,
                legal_name=spec.legal_name,
                id_number=f"647100000000{variant + 400:04d}",
                birth_date=spec.birth_date,
                document_type="ktp",
                name_matches_document=False,
                status=VerificationDecision.REJECTED,
                rejection_reason=spec.rejection_reason,
                reviewed_by=admin,
                reviewed_at=timezone.now() - timedelta(days=3),
            )

        if not skip_media and not user.avatar_key:
            self._upload_avatar_safe(user, spec.avatar_rgb)

        return user

    def _upload_avatar_safe(self, user: User, rgb: tuple[int, int, int]) -> None:
        try:
            avatar_service.set_avatar(user, _make_avatar_png(rgb))
        except Exception as exc:  # pragma: no cover - storage fallback
            self.stderr.write(
                self.style.WARNING(f"Skipping avatar upload for {user.username}: {exc}")
            )

    def _upload_ktp_safe(
        self, user_id: uuid.UUID, submission_id: uuid.UUID, variant: int
    ) -> str:
        try:
            validated = document_service.validate_document(_make_ktp_png(variant))
            key = document_service.object_key(
                user_id, submission_id, validated.extension
            )
            document_service.store_document(key, validated)
            return key
        except Exception as exc:  # pragma: no cover - storage fallback
            self.stderr.write(
                self.style.WARNING(f"Skipping KTP document upload: {exc}")
            )
            return ""

    def _unique_username(self, base: str) -> str:
        if not User.objects.filter(username__iexact=base).exists():
            return base
        for i in range(1, 100):
            candidate = f"{base}_{i}"
            if not User.objects.filter(username__iexact=candidate).exists():
                return candidate
        return f"{base}_{uuid.uuid4().hex[:6]}"

    def _unique_phone(self, preferred: str) -> str:
        if not User.objects.filter(phone_number=preferred).exists():
            return preferred
        for i in range(200, 999):
            candidate = f"+628139900{i:04d}"
            if not User.objects.filter(phone_number=candidate).exists():
                return candidate
        return f"+62813{uuid.uuid4().int % 10**9:09d}"

    # ------------------------------------------------------------ wallet/banks

    def _seed_top_ups(self, users: dict[str, User]) -> None:
        """Fund primary and verified supporting users through settled TopUps."""
        plan: list[tuple[str, str, Decimal]] = [
            ("primary", "primary_1", Decimal("2500000.00")),
            ("primary", "primary_2", Decimal("1500000.00")),
            ("sari", "sari_1", Decimal("1200000.00")),
            ("citra", "citra_1", Decimal("1000000.00")),
            ("nadia", "nadia_1", Decimal("1000000.00")),
            ("hendra", "hendra_1", Decimal("1000000.00")),
            ("putri", "putri_1", Decimal("1000000.00")),
            ("bagas", "bagas_1", Decimal("1000000.00")),
            ("rina", "rina_1", Decimal("1000000.00")),
            ("dimas", "dimas_1", Decimal("1000000.00")),
            ("fajar", "fajar_1", Decimal("1000000.00")),
        ]
        for slug, tag, amount in plan:
            user = users[slug]
            ext_id = f"{SHOWCASE_TOPUP_PREFIX}{tag}"
            top_up, _ = TopUp.objects.get_or_create(
                external_id=ext_id,
                defaults={
                    "user": user,
                    "amount": amount,
                    "status": TopUpStatus.PENDING,
                    "provider": "xendit",
                    "provider_ref": ext_id,
                    "channel_code": "ID_QRIS",
                },
            )
            if top_up.status != TopUpStatus.PAID:
                topup_service.settle(
                    top_up.id,
                    paid_amount=amount,
                    payment_method="QRIS",
                    payment_channel="ID_QRIS",
                )

    def _seed_bank_accounts(self, user: User, legal_name: str) -> list[BankAccount]:
        destinations = [
            ("BCA", f"{SHOWCASE_BANK_PREFIX}12345678"),
            ("MANDIRI", f"{SHOWCASE_BANK_PREFIX}87654321"),
        ]
        saved: list[BankAccount] = []
        for bank_code, acc_num in destinations:
            existing = BankAccount.objects.filter(
                user=user, bank_code=bank_code, account_number=acc_num
            ).first()
            if existing is None:
                existing = bank_account_service.add(
                    user,
                    {
                        "bank_code": bank_code,
                        "account_number": acc_num,
                        "account_holder_name": legal_name,
                    },
                )
            saved.append(existing)
        return saved

    def _seed_supporting_bank_account(self, user: User) -> BankAccount:
        approved = VerificationSubmission.objects.filter(
            user=user, status=VerificationDecision.APPROVED
        ).first()
        holder = approved.legal_name if approved else user.username
        acc_num = f"{SHOWCASE_BANK_PREFIX}55551111"
        existing = BankAccount.objects.filter(
            user=user, bank_code="BNI", account_number=acc_num
        ).first()
        if existing is None:
            existing = bank_account_service.add(
                user,
                {
                    "bank_code": "BNI",
                    "account_number": acc_num,
                    "account_holder_name": holder,
                },
            )
        return existing

    # ------------------------------------------------------------------ quests

    def _seed_open_quest(self, spec: OpenQuestSpec, users: dict[str, User]) -> Quest:
        giver = users[spec.giver_slug]
        quest = Quest.all_objects.filter(quest_giver=giver, title=spec.title).first()
        if quest is None:
            now = timezone.now()
            quest = publish_quest(
                giver,
                {
                    "title": spec.title,
                    "description": spec.description,
                    "category": spec.category,
                    "location": {
                        "latitude": spec.latitude,
                        "longitude": spec.longitude,
                    },
                    "payment_amount": spec.payment_amount,
                    "minimum_level": spec.minimum_level,
                    "start_by": now + timedelta(hours=spec.start_in_hours),
                    "expires_at": now + timedelta(hours=spec.expire_in_hours),
                },
            )

        for app_spec in spec.applicants:
            applicant = users[app_spec.user_slug]
            if not QuestApplication.objects.filter(
                quest=quest, adventurer=applicant
            ).exists():
                apply_to_quest(applicant, quest.id, app_spec.message)

        quest.refresh_from_db()
        return quest

    def _seed_lifecycle_quest(
        self, spec: LifecycleQuestSpec, users: dict[str, User], *, variant: int
    ) -> Quest:
        giver = users[spec.giver_slug]
        adventurer = users[spec.adventurer_slug]

        quest = Quest.all_objects.filter(quest_giver=giver, title=spec.title).first()
        if quest is None:
            now = timezone.now()
            quest = publish_quest(
                giver,
                {
                    "title": spec.title,
                    "description": spec.description,
                    "category": spec.category,
                    "location": {
                        "latitude": spec.latitude,
                        "longitude": spec.longitude,
                    },
                    "payment_amount": spec.payment_amount,
                    "minimum_level": 1,
                    "start_by": now + timedelta(hours=12),
                    "expires_at": now + timedelta(hours=72),
                },
            )

        # Cancelled branch
        if spec.target_status == QuestStatus.CANCELLED:
            if quest.status == QuestStatus.OPEN:
                apply_to_quest(adventurer, quest.id, spec.apply_message)
                quest.refresh_from_db()
            if quest.status in {QuestStatus.OPEN, QuestStatus.APPLIED}:
                cancel_quest(giver, quest.id, spec.cancellation_reason)
                quest.refresh_from_db()
            return quest

        # Apply -> Approve -> Start
        app = QuestApplication.objects.filter(
            quest=quest, adventurer=adventurer
        ).first()
        if app is None and quest.status in {QuestStatus.OPEN, QuestStatus.APPLIED}:
            app = apply_to_quest(adventurer, quest.id, spec.apply_message).application
            quest.refresh_from_db()

        if app is not None and quest.status == QuestStatus.APPLIED:
            approve_application(giver, quest.id, app.id)
            quest.refresh_from_db()

        if quest.status == QuestStatus.ACCEPTED:
            start_work(adventurer, quest.id)
            quest.refresh_from_db()

        # Upload evidence while in_progress (or completed)
        existing_evidence = QuestEvidence.objects.filter(quest=quest).count()
        needed = max(0, spec.evidence_count - existing_evidence)
        for i in range(needed):
            if quest.status in {QuestStatus.IN_PROGRESS, QuestStatus.COMPLETED}:
                self._attach_evidence(quest, adventurer, variant + i)

        if spec.target_status == QuestStatus.IN_PROGRESS:
            return quest

        # Complete work
        if quest.status == QuestStatus.IN_PROGRESS:
            complete_work(adventurer, quest.id)
            quest.refresh_from_db()

        if spec.target_status == QuestStatus.COMPLETED:
            return quest

        # Confirm & pay
        if quest.status == QuestStatus.COMPLETED:
            confirm_completion(giver, quest.id)
            quest.refresh_from_db()

        # Submit rating (Quest Giver -> Adventurer)
        if (
            quest.status == QuestStatus.PAID
            and spec.rating_score is not None
            and not Rating.objects.filter(quest=quest, reviewer=giver).exists()
        ):
            rating_submission.submit(
                giver,
                quest.id,
                {"score": spec.rating_score, "review": spec.rating_review},
            )

        return quest

    def _attach_evidence(self, quest: Quest, adventurer: User, variant: int) -> None:
        jpeg_bytes = _make_evidence_jpeg(variant)
        try:
            evidence_service.add_evidence(adventurer, quest.id, jpeg_bytes)
        except Exception as exc:  # pragma: no cover - offline storage fallback
            self.stderr.write(
                self.style.WARNING(
                    f"Falling back to DB-only evidence row for quest {quest.id}: {exc}"
                )
            )
            QuestEvidence.objects.create(
                quest=quest,
                uploaded_by=adventurer,
                object_key=f"evidence/{quest.id}/{uuid.uuid4()}.jpg",
                content_type="image/jpeg",
                byte_size=len(jpeg_bytes),
                width=800,
                height=600,
            )

    # ------------------------------------------------------------ withdrawals

    def _seed_withdrawals(
        self,
        primary: User,
        primary_banks: list[BankAccount],
        rina: User,
        rina_bank: BankAccount,
    ) -> None:
        fee = Decimal(str(settings.WITHDRAWAL_FEE)).quantize(Decimal("0.01"))
        specs: list[tuple[str, User, BankAccount, Decimal, bool]] = [
            (
                f"{SHOWCASE_WITHDRAWAL_PREFIX}primary_settled",
                primary,
                primary_banks[0],
                Decimal("250000.00"),
                True,
            ),
            (
                f"{SHOWCASE_WITHDRAWAL_PREFIX}primary_pending",
                primary,
                primary_banks[1],
                Decimal("150000.00"),
                False,
            ),
            (
                f"{SHOWCASE_WITHDRAWAL_PREFIX}rina_pending",
                rina,
                rina_bank,
                Decimal("75000.00"),
                False,
            ),
        ]

        for ext_id, user, bank, amount, should_settle in specs:
            withdrawal = Withdrawal.objects.filter(external_id=ext_id).first()
            if withdrawal is None:
                with transaction.atomic():
                    withdrawal = Withdrawal.objects.create(
                        user=user,
                        bank_account=bank,
                        amount=amount,
                        fee=fee,
                        total_debited=amount + fee,
                        bank_code=bank.bank_code,
                        account_number=bank.account_number,
                        account_holder_name=bank.account_holder_name,
                        status=WithdrawalStatus.PROCESSING,
                        provider="xendit",
                        provider_ref=ext_id,
                        external_id=ext_id,
                    )
                    withdrawal_service._reserve(withdrawal)

            if should_settle and withdrawal.status == WithdrawalStatus.PROCESSING:
                withdrawal_service.settle(withdrawal.id)

    # ---------------------------------------------------------------- reports

    def _seed_reports(
        self,
        admin: User,
        users: dict[str, User],
        quests_by_slug: dict[str, Quest],
    ) -> None:
        for rspec in SHOWCASE_REPORTS:
            reporter = users[rspec.reporter_slug]
            target_id = (
                quests_by_slug[rspec.target_slug].id
                if rspec.target_type == ReportTargetType.QUEST
                else users[rspec.target_slug].id
            )
            report = Report.objects.filter(
                reporter=reporter,
                target_type=rspec.target_type,
                target_id=target_id,
            ).first()
            if report is None:
                report = reports_service.create_report(
                    reporter,
                    {
                        "target_type": rspec.target_type,
                        "target_id": str(target_id),
                        "category": rspec.category,
                        "reason": rspec.reason,
                    },
                )
            if rspec.forward_to and report.status == ReportStatus.OPEN:
                reports_service.forward(
                    admin, report.id, {"destination": rspec.forward_to}
                )

    # ---------------------------------------------------------- notifications

    def _seed_notifications(self, primary: User) -> None:
        """Ensure primary user has a realistic mix of read and unread notifications."""
        if not Notification.objects.filter(
            recipient=primary, type=NotificationType.VERIFICATION_APPROVED
        ).exists():
            notify(
                recipient=primary,
                type=NotificationType.VERIFICATION_APPROVED,
                payload={"showcase": True},
            )
            audit.record(
                action=AuditAction.VERIFICATION_APPROVED,
                object_type="user_verification",
                object_id=primary.id,
                actor_label="system",
                metadata={"showcase": True},
            )

        # Keep the newest 6 notifications unread so the badge is live, and mark
        # older ones as read so both All and Unread tabs feel realistic.
        all_notifs = list(
            Notification.objects.filter(recipient=primary).order_by("-seq")
        )
        read_ids = [n.id for n in all_notifs[6:] if n.read_at is None]
        if read_ids:
            Notification.objects.filter(id__in=read_ids).update(
                read_at=timezone.now() - timedelta(hours=2)
            )
