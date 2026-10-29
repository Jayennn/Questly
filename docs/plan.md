# Implementation Plan

**Owns:** the ordered build tasks, their verification steps, and the follow-up list (original chapter 15).

> **Section numbering.** Chapter 15 keeps its original number. Task numbers are local to this file and are cited as `plan.md Task N`.

---

## 15. Follow-Up Steps

Every product decision is now locked. Nothing in this specification depends on a value that has not been chosen, so the remaining work is delivery rather than design.

1. Implementation follows this file in task order, beginning with the repository baseline.
2. The quest state machine in Section 6.1 is the reference for code. STD-001 version 2.0 already carries every transition, including Accepted to Open, Accepted to Expired, In Progress to Expired, and the assignment timeout.
3. Identity verification still needs an official use case number and an official FR number. It is specified and implemented as unnumbered behaviour until the course assigns those identifiers.
4. Chapters 4 and 11 must be reflected in any future revision of the use cases, functional requirements, and UML diagrams that the course requires as separate deliverables.
5. Diagram exports are regenerated from their sources whenever a `.puml` file changes; a stale PNG must not be submitted alongside an updated source.
6. No implementation may introduce a value that contradicts Section 13.1. If a value must change, it changes here first, with a revision entry.

---

> **For Hermes:** Use the subagent-driven-development workflow to implement this plan task by task, with a specification review and a code-quality review after each task.
>
> **Mandatory review gate.** Every task below that writes or changes code is reviewed with the `thermo-nuclear-code-quality-review` skill before it may be marked done. The skill sets `disable-model-invocation: true`, so it does not load by itself: the operator triggers it. A green test suite is not approval on its own — the skill's approval bar also requires no structural regression, no missed simplification, no file-size explosion, and no spaghetti growth from special-case branching. Task 21, Task 22, and Task 23 are review tasks and carry the same gate.

**Goal:** Build the Questly MVP backend, admin application, mobile application, scheduled jobs, and verification suite from the approved specification, ERD, and API contract.

**Architecture:** Django + Django REST Framework provides the API and contains the business service layer. PostgreSQL + PostGIS stores the relational and spatial data. React Native + Expo provides the mobile client, while React + Vite + TypeScript provides the Admin SPA. S3-compatible object storage is private and accessed through backend-issued presigned URLs. Polling replaces WebSocket infrastructure in the MVP.

**Tech Stack:** Python 3.x, Django, Django REST Framework, PostgreSQL, PostGIS, pytest/pytest-django, React, Vite, TypeScript, React Native, Expo, Expo Push Notifications, S3-compatible storage, Xendit sandbox adapter. `django.contrib.admin` is not enabled; the backend is API only and every Admin feature is served by the same API.

**Authoritative documents:**
- `docs/QUESTLY-SPEC-2026-001.md` v2.11
- `docs/QUESTLY-ERD-DESIGN.md`
- `docs/QUESTLY-API-CONTRACT-2026-001.md` v1.11
- `docs/QUESTLY-IMPL-2026-001.md`
- `diagram/sequence-diagram/SD-001` through `SD-020`

**Testing boundaries:**
1. Django HTTP API boundary for externally observable application behavior.
2. Escrow service layer for balanced ledger postings, idempotency, atomicity, and reconciliation behavior that HTTP responses cannot prove.

There is no separate state-machine seam. Quest transitions are tested through the HTTP endpoints that trigger them.

---

## Phase 0: Repository and development baseline

### Task 1: Create the project layout

**Objective:** Create separate backend, mobile, and Admin application roots without changing the approved documents.

**Files:**
- Create: `backend/`
- Create: `admin/`
- Create: `mobile/`
- Create: `backend/pyproject.toml`
- Create: `backend/.env.example`
- Create: `docker-compose.yml`
- Create: `README.md`

**Steps:**
1. Create the directories and initialize the Python and frontend package manifests.
2. Add services for PostgreSQL/PostGIS and the local S3-compatible object store.
3. Document local setup, test commands, migrations, and environment variables.
4. Keep secrets out of source control and provide only placeholders in `.env.example`. Include the locked operational values explicitly: `ASSIGNMENT_START_GRACE_HOURS=2`, `AUTO_RELEASE_ENABLED=true`, `AUTO_RELEASE_HOURS=24`, and `KTP_RETENTION_POLICY=retain_after_decision`.

**Verification:**
```bash
cd backend && python -m pytest -q
cd ../admin && npm run build
cd ../mobile && npx expo-doctor
```

Expected result: the commands either pass against the initial empty test/build targets or fail only with the explicitly documented initial scaffold message.

### Task 2: Add backend quality gates

**Objective:** Make formatting, linting, type checking, and tests reproducible before feature work begins.

**Files:**
- Modify: `backend/pyproject.toml`
- Create: `backend/tests/conftest.py`
- Create: `backend/tests/test_health.py`
- Create: `backend/pytest.ini`
- Create: `backend/Makefile`

**Steps:**
1. Configure pytest-django and a test database.
2. Add a health endpoint test as the first red-green test.
3. Add commands for `format`, `lint`, `typecheck`, `test`, and `test-api`.
4. Configure the frontend build and lint scripts in both frontend manifests.

**Verification:**
```bash
cd backend && make test
cd ../admin && npm run lint && npm run build
```

Expected result: all baseline checks pass.

---

## Phase 1: Django foundation and cross-cutting contracts

### Task 3: Scaffold Django and application modules

**Objective:** Create the Django project and the ten bounded backend modules defined by the implementation reference.

**Files:**
- Create: `backend/manage.py`
- Create: `backend/config/settings/`
- Create: `backend/config/urls.py`
- Create: `backend/apps/accounts/`
- Create: `backend/apps/wallet/`
- Create: `backend/apps/escrow/`
- Create: `backend/apps/quests/`
- Create: `backend/apps/chat/`
- Create: `backend/apps/gamification/`
- Create: `backend/apps/ratings/`
- Create: `backend/apps/reports/`
- Create: `backend/apps/notifications/`
- Create: `backend/apps/audit/`

**Steps:**
1. Create the Django project and register the apps.
2. Configure DRF, JWT authentication, PostgreSQL/PostGIS, and timezone handling.
3. Keep cross-module imports directed toward service interfaces rather than circular model imports.
4. Do not add `django.contrib.admin` to `INSTALLED_APPS`; the backend is API only. Create a `seed_admin` management command that promotes an existing user by email, and make it idempotent.

**Verification:**
```bash
cd backend
python manage.py check
python manage.py showmigrations
```

Expected result: Django checks pass and all initial migrations are discoverable.

### Task 4: Implement authentication, account status, and permission gates

**Objective:** Implement the two independent account fields and one centralized authorization policy.

**Files:**
- Create: `backend/apps/accounts/models.py`
- Create: `backend/apps/accounts/permissions.py`
- Create: `backend/apps/accounts/services.py`
- Create: `backend/apps/accounts/serializers.py`
- Create: `backend/apps/accounts/views.py`
- Create: `backend/apps/accounts/urls.py`
- Test: `backend/tests/api/test_authentication.py`
- Test: `backend/tests/api/test_account_gates.py`

**Steps:**
1. Add `verification_status` and `account_status` with the exact lowercase API values.
2. Implement registration, login, logout, refresh, profile read, and profile update.
3. Re-check account state on every authenticated request.
4. Make `suspended` accounts readable but unable to mutate money or work state; refuse banned accounts at authentication.
5. Require both `verification_status=verified` and `account_status=active` for money-moving or work-taking actions.

**Verification:**
```bash
cd backend && pytest tests/api/test_authentication.py tests/api/test_account_gates.py -q
```

Expected result: duplicate identifiers, revoked sessions, suspended writes, banned authentication, and verification gates are covered.

### Task 5: Implement the API error, pagination, and idempotency infrastructure

**Objective:** Ensure all endpoints share the contract's error envelope, cursor semantics, and persisted idempotency behavior.

**Files:**
- Create: `backend/config/exceptions.py`
- Create: `backend/config/pagination.py`
- Create: `backend/apps/accounts/idempotency.py`
- Create: `backend/apps/accounts/migrations/`
- Test: `backend/tests/api/test_contract_infrastructure.py`

**Steps:**
1. Implement stable error codes and HTTP statuses from contract Section 20.
2. Implement signed cursor payloads with filter fingerprints, TTL, sequence tie-breakers, and mismatch errors.
3. Persist idempotency records scoped by actor, endpoint operation, and client key.
4. Reject a reused key with a different request fingerprint.
5. Re-check authentication and resource ownership before replaying a completed response.

**Verification:**
```bash
cd backend && pytest tests/api/test_contract_infrastructure.py -q
```

---

## Phase 2: Data model and ledger foundation

### Task 6: Implement identity, verification, and audit models

**Objective:** Create the identity and review records required by the ERD and verification contract.

**Files:**
- Modify: `backend/apps/accounts/models.py`
- Modify: `backend/apps/audit/models.py`
- Create: `backend/apps/accounts/migrations/`
- Test: `backend/tests/models/test_identity_models.py`

**Steps:**
1. Add `USER_VERIFICATION` with KTP-only validation, review status, reviewer, reason, and timestamps.
2. Add nullable object-key handling after purge.
3. Add append-only `AUDIT_LOG` records for authentication-sensitive and Admin actions.
4. Add database constraints for unique email, phone, and active review rules.

### Task 7: Implement the double-entry ledger

**Objective:** Implement balanced journal transactions and derived balances without mutable balance columns.

**Files:**
- Create: `backend/apps/wallet/models.py`
- Create: `backend/apps/wallet/ledger.py`
- Create: `backend/apps/wallet/services.py`
- Create: `backend/apps/wallet/migrations/`
- Test: `backend/tests/escrow/test_ledger.py`

**Steps:**
1. Create `WALLET`, `LEDGER_ACCOUNT`, `LEDGER_TRANSACTION`, and `LEDGER_ENTRY` models.
2. Implement account codes for `USER_AVAILABLE`, `USER_ESCROW`, `PLATFORM_COMMISSION`, `WITHDRAWAL_CLEARING`, and `EXTERNAL_GATEWAY`.
3. Implement a journal-posting function that rejects unbalanced debit/credit sets.
4. Derive available, held, and clearing balances from entries.
5. Make journal identity and idempotency unique at the database level.
6. Test top-up, hold, release, refund, reserve, settle, and reversal postings with both round and odd amounts.

**Verification:**
```bash
cd backend && pytest tests/escrow/test_ledger.py -q
```

Acceptance criteria: every tested transaction is zero-sum; no balance is stored as a mutable total; repeated journal identity cannot post twice.

### Task 8: Implement escrow and withdrawal service behavior

**Objective:** Implement the financial operations that require row locking and provider reconciliation.

**Files:**
- Create: `backend/apps/escrow/models.py`
- Create: `backend/apps/escrow/services.py`
- Create: `backend/apps/wallet/withdrawals.py`
- Test: `backend/tests/escrow/test_escrow_service.py`
- Test: `backend/tests/escrow/test_withdrawal_reconciliation.py`

**Steps:**
1. Create one escrow hold per quest with `held`, `released`, and `refunded` states.
2. Use `transaction.atomic()` and `select_for_update()` around balance checks and state transitions.
3. Implement commission as a configured rate, defaulting to 10 percent.
4. Implement withdrawal states `requested`, `reserved`, `submitted`, `settled`, `failed`, and `unknown`.
5. Keep `unknown` funds in `WITHDRAWAL_CLEARING` until provider evidence or Admin reconciliation; never auto-refund a timeout.
6. Make provider reference and idempotency keys unique.

**Verification:**
```bash
cd backend && pytest tests/escrow -q
```

### Task 9: Implement payment provider adapters and webhooks

**Objective:** Isolate Xendit sandbox behavior behind a provider interface and make callbacks idempotent. The interface is provider-neutral; Xendit is the only concrete adapter in the MVP.

**Files:**
- Create: `backend/apps/wallet/providers/base.py`
- Create: `backend/apps/wallet/providers/xendit.py`
- Create: `backend/apps/wallet/webhooks.py`
- Test: `backend/tests/api/test_payment_webhooks.py`

**Steps:**
1. Define provider-neutral top-up and payout event schemas.
2. Verify signatures and preserve raw event identity without logging secrets.
3. Store duplicate, pending, late, and unknown provider events.
4. Return the contract's response code for each provider event state.
5. Route payout uncertainty to reconciliation instead of reversal.

---

### Task 9b: Implement identity verification review endpoints

**Objective:** Close the gap Tasks 4 and 6 leave between them: the endpoints that make `verification_status` reachable over HTTP. Without them no account can become `verified` through the API, so every money-moving endpoint stays refused and the payment flow can only be demonstrated from a shell.

**Contract:** `E-06`, `E-07`, `E-09`, `E-10`, `E-63`. `E-05` and `E-08` are deliberately not here; they need private object storage and presigned URLs, which is Task 13.

**Files:**
- Create: `backend/apps/accounts/verification_review.py`
- Create: `backend/config/query_params.py`
- Create: `backend/apps/accounts/migrations/0012_reviewclaim.py`
- Modify: `backend/apps/accounts/models.py`, `permissions.py`, `serializers.py`, `views.py`, `urls.py`
- Modify: `backend/config/settings/base.py`, `backend/config/canonical.py`
- Test: `backend/tests/api/test_verification_review.py`

**Steps:**
1. Add the review claim entity: one live claim per submission, bounded by `REVIEW_CLAIM_TTL_MINUTES`.
2. Add the Admin-only half of the role gate, so an Admin endpoint refuses a user token in one place.
3. Implement the owner's status read, including the locked retention policy object.
4. Implement the review queue with status, claim, and submission-window filters, oldest first.
5. Implement claim, approve, and reject, each in one transaction with the submission and account rows locked.
6. Write the audit row for every claim and decision, recording the verification state before and after.

**Dependencies owned by later tasks:**
- `E-05` (submit a document) and `E-08` (read one submission) require Task 13.
- The `MODERATION_ACTION` row a decision records requires Task 16.
- The `verification_approved` and `verification_rejected` notifications require Task 17.

Until those land, a submission row is created by a test or a shell, and a decision writes no moderation row and sends no notification. Both are contract debt recorded here rather than silent omissions.

**Verification:**
```bash
cd backend && make container-test && make container-lint && make container-typecheck
```

Expected result: an Admin can claim and decide a submission, a decision writes `verification_status` and never `account_status`, and an approved account passes the money gate.

---

## Phase 3: Quest lifecycle and spatial behavior

### Task 10: Implement quest, location, and application models

**Objective:** Create the PostGIS-backed quest model and application constraints.

**Files:**
- Create: `backend/apps/quests/models.py`
- Create: `backend/apps/quests/migrations/`
- Create: `backend/apps/quests/validators.py`
- Test: `backend/tests/models/test_quest_constraints.py`

**Steps:**
1. Add quest fields, fuzzy area, precise point, deadlines, and status.
2. Add historical location updates with monotonic sequence values.
3. Add applications with partial uniqueness for one live application per Adventurer and one accepted application per quest.
4. Add constraints for the 2 km MVP boundary and valid payment/deadline values.
5. Use the exact application statuses: `applied`, `accepted`, `rejected`, `withdrawn`, `expired`, `cancelled_by_giver`, and `cancelled_by_admin`.

### Task 11: Implement the centralized quest state machine

**Objective:** Make every quest transition pass through one service with explicit guards and side effects.

**Files:**
- Create: `backend/apps/quests/state_machine.py`
- Create: `backend/apps/quests/services.py`
- Test: `backend/tests/api/test_quest_transitions.py`

**Steps:**
1. Implement publish, apply, approve, reject, start, proof completion, confirm, Adventurer withdrawal, QG cancellation, and expiry transitions.
2. Allow multiple applications while `applied`; approve exactly one and reject the rest atomically.
3. Allow QG cancellation only while `open` or `applied`; close applications as `cancelled_by_giver` and refund once.
4. Set Adventurer withdrawal to `withdrawn`, reopen the quest, retain escrow, and decrease Trust Score.
5. Make expiry cover both `open` and `applied`; close undecided applications as `expired`.
6. Run auto-release 24 hours after `completed`, using the same atomic release path as confirmation.

### Task 12: Implement Guild filtering and privacy-safe location reads

**Objective:** Implement 2 km filtering and precise-location authorization without inference leaks.

**Files:**
- Create: `backend/apps/quests/querysets.py`
- Create: `backend/apps/quests/location_permissions.py`
- Create: `backend/apps/quests/views.py`
- Test: `backend/tests/api/test_quest_visibility.py`
- Test: `backend/tests/api/test_location_privacy.py`

**Steps:**
1. Filter Guild results by fuzzy PostGIS geometry, excluding non-open quests.
2. Return precise coordinates only to the Quest Giver and current accepted Adventurer while `accepted`, `in_progress`, or `completed`.
3. Make completed-state location reads read-only for both participants.
4. Reject new location updates outside `in_progress`.
5. Delete precise coordinates and location history after `paid`, `cancelled`, `expired`, or deletion.
6. Return `404` for unrelated callers rather than leaking private resource existence.

---

## Phase 4: Evidence, chat, moderation, and trust

### Task 13: Implement private object storage and moderation

**Objective:** Handle KTP, evidence, avatar, and chat attachments through private storage and explicit moderation states.

**Files:**
- Create: `backend/config/storage.py`
- Create: `backend/apps/accounts/verification_storage.py`
- Create: `backend/apps/quests/evidence.py`
- Create: `backend/apps/chat/attachments.py`
- Create: `backend/apps/quests/moderation.py`
- Test: `backend/tests/api/test_upload_moderation.py`

**Steps:**
1. Upload objects to private S3-compatible storage only.
2. Issue short-lived presigned URLs after resource authorization.
3. Implement text, image, and identity-document moderation classes.
4. Return `image_moderation` for approved non-identity images.
5. Keep simulated image review as `pending`, not approved; retry failed moderation.
6. Purge KTP objects according to the current open policy object and preserve decision metadata.

### Task 14: Implement chat and sequence-based polling

**Objective:** Implement assignment-scoped conversations and lossless polling.

**Files:**
- Create: `backend/apps/chat/models.py`
- Create: `backend/apps/chat/services.py`
- Create: `backend/apps/chat/views.py`
- Test: `backend/tests/api/test_chat_and_polling.py`

**Steps:**
1. Scope every conversation and message to an assignment.
2. Revoke the previous Adventurer after reassignment while preserving Quest Giver read-only history.
3. Add optional `conversation_id` for closed-history reads by the Quest Giver.
4. Poll with `after_seq`, `updated_seq`, tombstones, and backfill limits.
5. Make chat read-only from `completed` onward.

### Task 15: Implement ratings, XP, levels, and Trust Score

**Objective:** Make reputation values reproducible from stored events.

**Files:**
- Create: `backend/apps/ratings/models.py`
- Create: `backend/apps/gamification/models.py`
- Create: `backend/apps/gamification/services.py`
- Test: `backend/tests/api/test_ratings_gamification.py`

**Steps:**
1. Allow two-way ratings only after `paid` and within the 3-day window.
2. Store XP events rather than only mutable totals.
3. Recalculate Trust Score from rating average and completion rate with the configured weights.
4. Recompute on rating, paid, and non-completion events.
5. Keep XP thresholds configuration-backed until the product decision is finalized.

### Task 16: Implement reports, Admin moderation, and audit behavior

**Objective:** Provide complete report resolution and auditable Admin actions.

**Files:**
- Create: `backend/apps/reports/models.py`
- Create: `backend/apps/reports/services.py`
- Create: `backend/apps/reports/views.py`
- Create: `backend/apps/audit/services.py`
- Test: `backend/tests/api/test_admin_moderation.py`

**Steps:**
1. Prevent duplicate reports for the same reporter and target.
2. Implement open, forwarded, resolved, and rejected report states.
3. Implement message deletion with optional `report_id` and sequence tombstones.
4. Implement quest deletion only for allowed states and make it idempotent.
5. Implement suspension, ban, verification review, sanction lift, and audit events.
6. Ensure Admin sees only fuzzy locations and no cross-user wallet aggregation.

---

## Phase 5: Notifications and scheduled workers

### Task 17: Implement durable notifications and Expo Push delivery

**Objective:** Persist every notification and treat push delivery as best effort.

**Files:**
- Create: `backend/apps/notifications/models.py`
- Create: `backend/apps/notifications/services.py`
- Create: `backend/apps/notifications/providers/expo.py`
- Test: `backend/tests/api/test_notifications.py`

**Steps:**
1. Implement the exact notification enum, including `quest_cancelled`.
2. Add notification sequence values and `after_seq` polling.
3. Deliver best-effort Expo Push messages without failing the originating transaction.
4. Include `cancelled_by` values `quest_giver`, `admin`, or `system_expiry` only on `quest_cancelled` payloads.
5. Keep application status separate from notification metadata.

### Task 18: Implement scheduled jobs

**Objective:** Run expiry, moderation retry, retention, and rating-window jobs safely and idempotently.

**Files:**
- Create: `backend/apps/quests/management/commands/expire_quests.py`
- Create: `backend/apps/quests/management/commands/expire_assignments.py`
- Create: `backend/apps/quests/management/commands/timeout_assignments.py`
- Create: `backend/apps/wallet/management/commands/auto_release.py`
- Create: `backend/apps/quests/management/commands/purge_locations.py`
- Create: `backend/apps/quests/management/commands/retry_moderation.py`
- Create: `backend/apps/ratings/management/commands/close_rating_windows.py`
- Create: `backend/apps/wallet/management/commands/reconcile_withdrawals.py`
- Create: `backend/apps/accounts/management/commands/expire_sanctions.py`
- Test: `backend/tests/jobs/`

**Steps:**
1. Make each job process one locked record per transaction.
2. Make reruns safe through state guards and idempotency keys.
3. Keep auto-release enabled per configuration; the scheduled worker performs it after 24 hours.
4. Expire only suspensions whose `sanction_expires_at` has passed; never expire a ban automatically.
5. Resolve a timed-out assignment to `open` with the hold intact, or to `expired` with a full refund when `expires_at` has passed, and set the application to `timed_out`.
6. Evaluate the start-window timeout before the deadline sweep, so a quest is never timed out and expired by two jobs.
7. Expire `accepted` and `in_progress` quests whose deadline has passed, refunding in full with no commission, because a started quest whose Adventurer disappears must not hold escrow.
8. Log job outcomes without logging KTP URLs, secrets, or payment credentials.

---

## Phase 6: Admin and mobile clients

### Task 19: Build the Admin SPA foundation

**Objective:** Create an authenticated React Admin shell for verification, moderation, reports, and operational views.

**Files:**
- Create: `admin/src/app/`
- Create: `admin/src/api/`
- Create: `admin/src/auth/`
- Create: `admin/src/routes/`
- Create: `admin/src/components/`
- Test: `admin/src/**/*.test.tsx`

**Steps:**
1. Configure Vite, TypeScript, routing, API client, and token handling.
2. Add Admin login and protected routes.
3. Add verification queue/detail/review, report queue, moderation actions, withdrawal reconciliation, and audit views.
4. Render API enums through label maps; never display raw snake_case values to users.
5. Hide precise locations and KTP URLs unless the backend grants the current review claim.

### Task 20: Build the mobile application foundation

**Objective:** Create the Expo navigation and authenticated client shell for Quest Giver and Adventurer workflows.

**Files:**
- Create: `mobile/src/api/`
- Create: `mobile/src/auth/`
- Create: `mobile/src/navigation/`
- Create: `mobile/src/features/`
- Test: `mobile/src/**/*.test.ts`

**Steps:**
1. Configure Expo, navigation, API client, secure token storage, and environment selection.
2. Add registration, login, profile, verification, Guild, quest detail, wallet, and notifications screens.
3. Add application, approval, work, evidence, confirmation, rating, chat, and location polling flows.
4. Use a central label map for all API enum values.
5. Ensure completed-state location history is read-only and terminal states remove it.

---

## Phase 7: Acceptance verification and release readiness

### Task 21: Complete HTTP API acceptance tests

**Objective:** Verify the full public business flow through Django REST endpoints.

**Files:**
- Modify: `backend/tests/api/`
- Create: `backend/tests/api/test_happy_path.py`
- Create: `backend/tests/api/test_failure_paths.py`

**Required scenarios:**
1. Registration, verification, and account-gate behavior.
2. Top-up callback and duplicate callback.
3. Quest publication with escrow hold.
4. Multiple applications and atomic approval.
5. QG cancellation in `open` and `applied`.
6. Adventurer withdrawal and quest reopening.
7. Evidence moderation and completed-state location reads.
8. Confirmation, 10 percent commission, ratings, and notifications.
9. Expiry of both `open` and `applied` quests.
10. Admin verification, moderation, report resolution, and idempotent deletion.
11. Assignment start-window timeout: a timed-out assignment reopens the quest while the deadline is live, and expires it with a full refund once the deadline has passed.
12. Deadline expiry from `accepted` and `in_progress`, covering the case where an Adventurer starts work and then disappears without submitting evidence.
13. Sanction lifecycle: automatic suspension expiry, ban side effects on quests and applications, and the self-lift guard that refuses the imposing Admin unless they are the only active one.

**Verification:**
```bash
cd backend && pytest tests/api -q
```

### Task 22: Complete escrow service acceptance tests

**Objective:** Prove the financial invariants that HTTP tests cannot establish.

**Files:**
- Modify: `backend/tests/escrow/`
- Create: `backend/tests/escrow/test_concurrency.py`
- Create: `backend/tests/escrow/test_reconciliation.py`

**Required assertions:**
1. Every journal transaction has equal debit and credit totals.
2. Derived balances equal the sum of ledger entries.
3. Duplicate top-up and payout callbacks do not post twice.
4. Concurrent hold attempts cannot spend the same available balance.
5. Cancellation and expiry refund exactly once.
6. Unknown withdrawal outcomes remain in clearing until reconciliation.
7. Commission and Adventurer net amounts sum to the quest payment.

**Verification:**
```bash
cd backend && pytest tests/escrow -q
```

### Task 23: Run contract and schema consistency checks

**Objective:** Detect drift between the API contract, ERD, spec, and implementation before demonstration.

**Files:**
- Create: `backend/scripts/check_contract_consistency.py`
- Create: `backend/scripts/check_enum_consistency.py`
- Create: `backend/scripts/check_openapi.py`

**Checks:**
1. Endpoint identifiers and routes match E-01 through E-67.
2. API enum values match serializers, models, and client label maps.
3. Ledger and withdrawal state values match the ERD and contract.
4. OpenAPI output contains the required response and error schemas.
5. No public storage URL or precise coordinate is exposed to unauthorized roles.

### Task 24: Prepare deployment and demonstration configuration

**Objective:** Make the MVP reproducible in a local or course-demo environment.

**Files:**
- Create: `deploy/docker-compose.prod.yml`
- Create: `deploy/nginx/`
- Create: `deploy/systemd/` or worker configuration
- Modify: `README.md`
- Create: `docs/DEMO-RUNBOOK.md`

**Steps:**
1. Document PostgreSQL/PostGIS, private object storage, API, worker, Admin, and mobile configuration.
2. Document sandbox-only payment behavior and the disabled auto-release default.
3. Add seed data that does not contain real KTP images or personal data.
4. Document the exact happy-path demonstration and reset procedure.
5. Run the complete verification suite before declaring the MVP implementation-ready.

**Final verification:**
```bash
cd backend && pytest -q
cd ../admin && npm run lint && npm run build
cd ../mobile && npx expo-doctor
```

---

## Explicit non-goals for this implementation

- No WebSocket or Django Channels infrastructure in the MVP.
- No public KTP or evidence storage URLs.
- No automatic escrow release outside the configured 24-hour auto-release worker.
- No Admin force-release or dispute UI.
- No multi-Adventurer quest assignment.
- No legal-investigation or evidence-disclosure workflow beyond the approved MVP audit and report mechanisms.
- No balance columns that bypass the double-entry ledger.

## Implementation handoff

The plan is complete and saved. Implementation should begin with Phase 0 and proceed in order. Each task should be implemented with a failing test first, verified at its declared seam, and reviewed against the three authoritative documents before the next task starts.
