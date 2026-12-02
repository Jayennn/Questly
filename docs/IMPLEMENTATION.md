# Questly — Implementation Notes

**File:** `docs/IMPLEMENTATION.md`
**Version:** 1.0
**Date:** 20 October 2026 (**aligned with the built system 2 December 2026**)
**Status:** Implemented — reconciled with the codebase
**Reference document:** [`docs/SPECIFICATION.md`](SPECIFICATION.md) v2.12 (single source of truth)

> **Alignment note (2 December 2026).** This document was written as a
> build-instruction ("Ready for agent") before the MVP existed. It has been
> reconciled with what was actually built. Where an instruction and the code
> disagree, the code is authoritative and the passage here records the difference
> and why. The endpoint-by-endpoint map is `docs/IMPLEMENTATION-STATUS.md`; the
> testing and module sections below now describe the delivered system rather than
> the plan.

---

## Problem Statement

Students around campus have difficulty finding minor assistance quickly and in a structured manner. Requests such as buying and delivering items, delivering goods, helping with moving, or helping with assignments are currently scattered across disorganized campus chat groups: there is no searchable list, no filtering by distance, and, most damagingly, no payment guarantee.

For those who need assistance (Quest Giver), the problem is that there is no fast way to find someone nearby who is willing to help, and no assurance that the money already set aside will actually reach the right recipient.

For those willing to help (Adventurer), the problem is that there is no certainty they will be paid after the work is completed. Offering help through a chat group means personally bearing the full risk: if the person requesting help disappears after the work is completed, there is no mechanism at all for collecting payment.

As a result, minor tasks that could actually be completed in a matter of minutes often do not happen, because neither party has a basis for trusting the other.

## Solution

Questly provides a location-based job board (Guild) that displays assistance requests within a 2 km radius. Each quest has its payment held by the platform from the time the quest is published, so the Adventurer knows the funds are actually available and the Quest Giver knows the funds will not disappear.

The core flow is: the Quest Giver tops up the wallet, publishes a quest (the funds are locked as escrow), the Adventurer applies, the Quest Giver selects one applicant, the Adventurer performs the work and uploads proof photos, the Quest Giver confirms, and then the funds are released to the Adventurer after deducting a 10 percent platform commission. Both parties then rate each other.

To prevent fake accounts in paid transactions, users must verify their identity with KTP before they can create or take a quest. Users can still browse the Guild without verification, so the entry barrier remains low.

Long-term trust is built through gamification: XP and level as indicators of experience, and Trust Score as an indicator of work quality that the Quest Giver can use when selecting an applicant.

## User Stories

### Accounts and Verification

1. As a new user, I want to register with my email and phone number, so that I can try the application immediately without significant obstacles.
2. As a new user, I want to be able to browse the Guild immediately after registering, so that I can assess whether the application is useful before submitting personal documents.
3. As a user, I want to be clearly informed that I am not yet verified, so that I understand why the create and take quest buttons are inactive.
4. As a user, I want to upload a photo of my KTP, so that I can obtain full access for transactions.
5. As a user, I want to see the status of my verification submission (pending review, approved, rejected), so that I know whether I need to do anything.
6. As a user whose submission was rejected, I want to see the reason for rejection, so that I can resubmit correctly.
7. As a user, I want to resubmit verification without creating a new account, so that my history is not lost.
8. As a user, I want to log in with my email and password, so that my session can continue on another device.
9. As a user, I want to log out of the application, so that my account is secure when someone else uses the device.
10. As a user, I want to change my name, profile photo, and phone number, so that my data remains accurate.
11. As a user, I want to be rejected when changing my phone number to a number already used by another account, so that identity confusion does not occur.

### Wallet

12. As a Quest Giver, I want to top up my wallet balance, so that I have funds to publish a quest.
13. As a Quest Giver, I want to see payment instructions after selecting an amount, so that I know how to complete the top-up.
14. As a Quest Giver, I want my balance to increase automatically after a payment succeeds, so that I do not need to confirm it manually.
15. As a Quest Giver, I want my balance not to increase twice even if the gateway confirms a payment repeatedly, so that funds are not recorded incorrectly.
16. As a user, I want to see a detailed wallet transaction history, so that I know where every rupiah goes.
17. As a user, I want to see available balance and held balance separately, so that I understand why the remaining balance is smaller than I expected.
18. As an Adventurer, I want to request a balance withdrawal to a bank account, so that my earnings can be used.
19. As an Adventurer, I want a withdrawal to be rejected if it exceeds the available balance, so that I cannot withdraw funds to which I am not yet entitled.

### Quest Giver

20. As a Quest Giver, I want to create a quest with a title, description, category, location, payment, minimum level, and deadline, so that my assistance request can be understood clearly.
21. As a Quest Giver, I want quest publication to be rejected when my balance is insufficient, so that I do not make a payment promise I cannot keep.
22. As a Quest Giver, I want to see my funds locked when the quest is published, so that I know the funds have been set aside and cannot be used for another quest.
23. As a Quest Giver, I want to see a list of applicants together with their respective levels and Trust Scores, so that I can choose based on their track records.
24. As a Quest Giver, I want to approve one applicant, so that the quest is performed by only one person.
25. As a Quest Giver, I want to reject an applicant without closing the quest, so that another Adventurer can still apply.
26. As a Quest Giver, I want to see the Adventurer's precise location while the work is in progress, so that I know the work is actually being performed.
27. As a Quest Giver, I want to see proof photos before confirming, so that I can assess the result.
28. As a Quest Giver, I want to confirm completion, so that the funds are released to the Adventurer immediately.
29. As a Quest Giver, I want to cancel the quest before any Adventurer is approved, so that my funds are returned in full.
30. As a Quest Giver, I want my funds to be returned automatically if the quest expires without an applicant, so that I do not need to request a refund.
31. As a Quest Giver, I want to be notified if the Adventurer I approved cancels the work, so that I know my quest is open again.

### Adventurer

32. As an Adventurer, I want to see a list of quests within a 2 km radius of my location, so that I only see reachable jobs.
33. As an Adventurer, I want to filter quests by distance, category, and payment range, so that I can find work suited to my abilities and schedule.
34. As an Adventurer, I want to see the quest location only as an approximate area before I am approved, so that the precise location of the quest owner is not exposed publicly.
35. As an Adventurer, I want to see the precise location after I am approved, so that I can find the place.
36. As an Adventurer, I want to be rejected when applying for a quest that requires a level higher than my level, so that I do not waste time applying for work I cannot obtain.
37. As an Adventurer, I want to be rejected when applying for my own quest, so that there are no fake transactions to move funds.
38. As an Adventurer, I want to mark that I have started working, so that location updates become active and the Quest Giver knows the work has started.
39. As an Adventurer, I want to upload proof photos of completion, so that I can show that the work is finished.
40. As an Adventurer, I want to be notified when my proof photos are rejected, so that I can upload them again.
41. As an Adventurer, I want to cancel the work after being approved with the consequence that my Trust Score decreases, so that I cancel only when truly necessary.
42. As an Adventurer, I want to see that the quest is open again after I cancel, so that I know the quest is no longer my responsibility.

### Communication

43. As a Quest Giver or Adventurer, I want to open a chat room after the quest is approved, so that we can coordinate without exchanging personal contact information.
44. As a user, I want chat to be unavailable before the quest is approved, so that I am not contacted by strangers without work-related context.
45. As a user, I want to send text messages and images, so that I can explain details or show the condition of an item.
46. As a user, I want messages that violate the rules to be rejected before they are sent, so that I am protected from harassment and fraud.
47. As a user, I want to report a message, quest, or user, so that I can report harmful behavior.
48. As a user, I want duplicate reports of the same object to be prevented, so that the admin report queue is not filled with duplicates.

### Ratings and Gamification

49. As a Quest Giver, I want to rate and review the Adventurer after the quest is paid, so that other Adventurers can assess their track record.
50. As an Adventurer, I want to rate and review the Quest Giver, so that other users know what it is like to work with that person.
51. As a user, I want to be unable to change a rating after it is submitted, so that ratings remain honest.
52. As a user, I want to be unable to give a rating after 3 days have passed, so that ratings do not accumulate on old transactions.
53. As an Adventurer, I want to receive 10 XP for every completed quest, so that my effort is visible and my level increases.
54. As an Adventurer, I want to level up when my XP reaches a certain threshold, so that I can apply for quests with higher level requirements.
55. As an Adventurer, I want my level never to decrease, so that I do not lose an achievement because of a single mistake.
56. As a Quest Giver, I want to see an applicant's Trust Score, so that I can distinguish experienced Adventurers from those who have not yet been proven.
57. As a Quest Giver, I want the Trust Score to reflect quality and completion rate, so that the score is genuinely useful as a basis for decisions.
58. As an Adventurer, I want to see my position on the leaderboard, so that I have an additional reason to remain active.
59. As an Adventurer, I want to receive badges for certain achievements, so that my effort receives recognition.

### Admin

60. As an Admin, I want to see the KTP verification submission queue, so that I can process it in order.
61. As an Admin, I want to see the KTP photo and decide whether to accept or reject it, so that only valid identities can transact.
62. As an Admin, I want to see the list of reported quests, so that I can follow up on user reports.
63. As an Admin, I want to delete violating quests with the escrow funds returned to the Quest Giver, so that the Quest Giver is not harmed by a violation that was not their fault.
64. As an Admin, I want to reject unfounded reports, so that reporters who abuse the reporting feature do not harm other users.
65. As an Admin, I want to suspend or block users, so that harmful users can be stopped.
66. As an Admin, I want to see the list of reports by category, so that I can prioritize handling them.
67. As an Admin, I want to forward reports to the appropriate moderation flow (quest, user, or message), so that each type of report is handled using the proper procedure.
68. As an Admin, I want every action I take to be recorded in the audit log, so that moderation decisions can be held accountable.

### Notifications

69. As a Quest Giver, I want to receive a notification when an Adventurer applies, so that I do not need to keep opening the application.
70. As an Adventurer, I want to receive a notification when my application is approved or rejected, so that I know its status.
71. As a Quest Giver, I want to receive a notification when the Adventurer uploads proof, so that I can check it immediately.
72. As an Adventurer, I want to receive a notification when the funds have been released, so that I know the payment has arrived.
73. As a user, I want to receive a notification when there is a new message, so that the conversation is not interrupted.
74. As a user, I want to receive a notification when my verification is approved or rejected, so that I do not wait without certainty.

## Implementation Decisions

### Testing Seams

Two seams are defined, rather than one, because escrow has special properties: errors within it are not always visible from the HTTP response. The balance may appear correct in the API even though its mutations are unbalanced.

1. **Django HTTP API boundary.** The entire business flow is tested through public endpoints. This is the primary seam and covers the majority of behavior.
2. **Escrow service layer.** Tested directly because ledger balance, webhook idempotency, and atomicity cannot be proven from API responses alone.

There is no third seam. The quest state machine is tested through transitions triggered by endpoints, rather than through separate internal tests.

### Component Structure

- **API (Django + DRF)** — provides all functionality. It contains no presentation logic.
- **Mobile application (React Native + Expo)** — Quest Giver and Adventurer interfaces.
- **Admin application (React + Vite + TypeScript)** — Admin interface, a separate SPA behind authentication.
- **Scheduled worker** — handling expired quests and closing rating windows.

Django admin remains enabled as a data inspection tool and is not shown in the demo.

**Caveat, as built.** `AUTH_USER_MODEL` is **unset**, so `/admin/` authenticates against Django's own `auth.User`, not this project's `users.User`. `admin.site.register(User)` exposes the table, but an account created through the API cannot log into `/admin/` — the login page checks a different table. The consequence is smaller than it sounds: the React console in `admin/` is the real moderation surface and uses every API route, so `/admin/` is a fallback that mostly does not work. Setting `AUTH_USER_MODEL` is recorded as post-MVP tidying in `docs/IMPLEMENTATION-STATUS.md` §2.1.

### Backend Modules

The planned module names and the built Django apps do not match one-for-one. The
built layout is authoritative; the mapping is given so a reader of either document
can find the code.

| Planned module | Built app | What it actually contains |
|---|---|---|
| `accounts` | **`apps.users`** | users, authentication, profiles, KTP verification submissions and reviews, account status, revoked-token records |
| `wallet` | **`apps.wallet`** | balances, double-entry ledger, top-ups, gateway webhooks, withdrawals, **saved bank accounts** |
| `escrow` | **inside `apps.wallet`** | `services/escrow.py`: holds, releases, refunds, commission split. Not a separate app — a hold is a ledger posting, and splitting it from the ledger would let the two disagree. |
| `quests` | **`apps.quests`** | quest lifecycle, applications, radius filtering and filters, **completion evidence** |
| `chat` | — | `[Deferred to Post-MVP]` — no app, no models, no routes |
| `gamification` | **`apps.gamification`** | XP, level, Trust Score, leaderboard (weekly and monthly). No badges. |
| `ratings` | **`apps.ratings`** | two-way ratings and the closing window |
| `reports` | **`apps.moderation`** | reports **and** the moderation flow: quest deletion, user sanctions, reported-quest and reported-user queues |
| `notifications` | **`apps.notifications`** | the inbox (`NOTIFICATION`), push devices (`PUSH_DEVICE`), and a `PUSH_DISPATCHER` seam whose shipped implementation makes no network call |
| `audit` | **`apps.audit`** | the append-only log of Admin actions and transactions, plus request-id correlation and the liveness/readiness probes |

### Key Technical Decisions

**Mutation-based ledger, not a balance column.** The balance is not stored as a single updated number. Every movement of funds is recorded as a typed mutation row (top-up, hold, release, commission, refund, withdraw) with a reference to the related quest and user. Available balance and held balance are calculated from aggregated mutations. Goal: every rupiah can be traced, and imbalances are detected early.

**Escrow atomicity.** Operations that change funds and quest status are performed in a single database transaction with row locking. This includes: deducting available balance and creating a hold when a quest is published; changing the status to Paid, deducting the commission, and adding to the Adventurer's balance upon confirmation; returning the hold when a quest ends without completion.

**Webhook idempotency.** Every callback from the payment gateway is stored with a unique gateway transaction identity. Repeated callbacks with the same identity do not add the balance a second time. This also closes the replay gap at the gateway.

**Escrow policy as configuration.** Values remain configurable without scattering literals through the code. Auto-release is enabled with `AUTO_RELEASE_ENABLED = true` and `AUTO_RELEASE_HOURS = 24`. The grace period after each quest's `start_by` is also configurable. The 10 percent commission remains a parameter, not a literal scattered throughout the code.

**Quest state machine as the single source of transitions.** Status transitions are not rewritten in each endpoint. One module defines valid statuses, permitted transitions, and their conditions. Endpoints request a transition rather than setting the status directly. This prevents two endpoints from producing contradictory statuses.

The transitions that must be supported, including one new transition not yet present in STD-001:

```
Draft      -> Open        publish, sufficient balance, escrow locked
Open       -> Applied     adventurer apply, sufficient level
Applied    -> Accepted    quest giver approve one applicant
Applied    -> Open        quest giver reject
Accepted   -> In Progress adventurer starts work
Accepted   -> Open        adventurer cancels or assignment timeout after start_by grace, trust score decreases, escrow remains (expires_at still in the future)
Accepted   -> Expired     assignment timeout or deadline reached after expires_at, escrow refunded in full
In Progress-> Open        adventurer cancels or assignment timeout before the quest deadline, trust score decreases, escrow remains
In Progress-> Expired     quest deadline passes without accepted evidence, escrow refunded in full
Completed  -> Paid        quest giver confirms
Completed  -> Paid        auto-release after 24 hours without Quest Giver action
Open       -> Expired     deadline passes, escrow returned
Open       -> Cancelled   quest giver cancels, escrow returned
```

**Separation of access based on verification status.** The rules for "may browse" and "may transact" are implemented as one centralized permission check, rather than conditions scattered across each endpoint. Endpoints that require verification use the same check.

**Location.** The 2 km radius is calculated using database spatial capabilities. Before approval, the endpoint returns only an approximate area (a shifted point with reduced precision), not the actual coordinates. Precise coordinates are returned only to the approved Adventurer and the Quest Giver who owns the quest.

**File storage.** KTP photos and proof photos are stored in an S3-compatible service. Objects are never public. Access is provided through short-lived signed URLs created by the backend after checking permissions. KTP photos can only be accessed by the Admin currently reviewing the submission.

**Content moderation.** Checks are performed before content is stored, not afterward. If the moderation service cannot be reached, the system uses a keyword filter as a fallback so that the flow does not stop.

**Polling, not WebSocket.** Chat and location updates use periodic polling at an interval of 3 to 5 seconds. There is no real-time infrastructure in the MVP.

**Trust Score.** It is calculated from the average rating and completion rate with weights of 0.6 and 0.4, with the rating normalised to a percentage. Recalculation is triggered by four events: a quest reaching `paid`, a new rating, a cancellation or assignment timeout after acceptance, and a nightly reconciliation pass over stored events.

### Main API Contract

| Area | Core endpoint |
|---|---|
| Authentication | register, login, logout, refresh token |
| Profile | view and update profile |
| Verification | submit verification, view submission status; admin side: queue list, detail, approve, reject |
| Wallet | view balance and mutations, request top-up, request withdrawal; gateway webhook without user authentication |
| Quest | create, list with radius and filters, detail, cancel |
| Applications | submit application, list applicants, approve, reject, cancel by Adventurer |
| Work | start work, send location updates, upload proof, confirm completion |
| Chat | message history, send message |
| Ratings | submit rating |
| Reports | submit report; admin side: list, detail, forward, reject |
| Moderation | admin side: list reported quests, delete quest, suspend and block users |
| Gamification | gamification profile, leaderboard |

Detailed request and response formats are determined during implementation with reference to the existing SD-001 through SD-020 sequence diagrams.

### New Schema Changes

In addition to the entities already implied by the DFD (users, quests, wallet, chat, ratings, reports, notifications, audit, location), the following additions are required:

- A double-entry ledger: `LEDGER_TRANSACTION` as the journal header, `LEDGER_ENTRY` as the balanced lines, and `LEDGER_ACCOUNT` per holder and per quest, with a unique idempotency key on every transaction.
- A verification submission entity, storing status, document type, stored-object pointer, rejection reason, and reviewer.
- Account statuses expanded to: unverified, pending review, verified, suspended, banned.
- Level and XP columns on the user, as well as a Trust Score value stored as a calculated result.
- Timestamps for `start_by`, quest expiry, rating window, and quest confirmation deadline.
- `ASSIGNMENT_START_GRACE_HOURS=2`, `AUTO_RELEASE_ENABLED=true`, and `AUTO_RELEASE_HOURS=24` configuration values.
- KTP object retention after verification decision in private storage.

**What was actually built, and the deltas:**

| Planned | Built |
|---|---|
| `LEDGER_TRANSACTION` / `LEDGER_ENTRY` / `LEDGER_ACCOUNT` | ✅ All three, with a unique idempotency key per transaction. Balances derived, never stored. |
| Verification submission entity | ✅ `users_verification_submission` — status, document type, object key, rejection reason, reviewer, claim, `retention_until`, `document_state` |
| Account statuses expanded | ✅ `verification_status` (`unverified`/`pending_review`/`verified`/`rejected`) is a separate field from `account_status` (`active`/`suspended`/`banned`) — one field would have made a ban erase the fact that an identity was verified |
| Level/XP/Trust Score columns | ✅ Cached columns, **recomputed from stored events** on every read; the columns are a projection, not the source |
| Timestamps for `start_by`, expiry, rating window, confirmation deadline | ✅ `start_by`, `expires_at`, `paid_at` (the window is derived from it), `confirmation_deadline_at` |
| `ASSIGNMENT_START_GRACE_HOURS=2`, `AUTO_RELEASE_ENABLED=true`, `AUTO_RELEASE_HOURS=24` | ✅ All three, environment-overridable |
| KTP retention in private storage | ✅ Retained, but **with a 5-year deadline** rather than forever — `KTP_RETENTION_YEARS`, `retention_until`, `manage.py purge_expired_documents` (see SPEC §5.7) |
| — | **Added:** `wallet_bank_account` (saved payout destinations), `quests_quest_evidence` (completion photos), `wallet_withdrawal` reconciliation columns |
| `notifications_notification`, `notifications_push_device` | **Added:** the inbox and the delivery addresses. `seq` comes from a PostgreSQL sequence (`notifications_notification_seq`) via `db_default` |
| — | **Not built:** `CONVERSATION`, `MESSAGE`, `LOCATION_UPDATE`, `BADGE`, `USER_BADGE` |

## Testing Decisions

**Principle.** Testing checks only behavior observable from outside the unit: endpoint responses, stored statuses, recorded mutations, and sent notifications. Testing does not check internal function names, class structures, or invocation counts. Tests that must be changed when code is refactored without changing behavior indicate that the tests are too deep.

**Modules tested through the HTTP API seam:**

- Authentication and profile, including rejection of duplicate email addresses and phone numbers.
- Verification gating: unverified accounts can view the Guild but are rejected when creating or applying for a quest.
- The complete quest flow from publication through payment.
- Radius filtering, including the 2 km boundary (below, exactly at, and above the boundary).
- Level requirements and the prohibition on applying for one's own quest.
- The one-Adventurer-per-quest rule, including an attempt to approve a second applicant.
- Chat availability before and after approval.
- The 3-day rating window.
- Admin flow: verification review, deletion of a quest with refund, suspension, and blocking.

**Modules tested through the escrow service seam:**

- Ledger balance: total mutations always equal the reported balance for every sequence of operations.
- Webhook idempotency: the same callback does not add the balance twice.
- Atomicity: a failure in the middle of an operation does not leave the quest status changed without the corresponding mutation, or vice versa.
- Commission calculation: payment amount, commission, and net amount are always consistent across various values, including odd values.
- Refund: expired quests and cancelled quests return the full funds without commission.

**Prior art.** *(Rewritten 2 December 2026 — the original said "there is no code in this repository yet", which is no longer true.)* The testing patterns were built from scratch against the functional test case set in `tugas/quis.md` (TC-01 through TC-42), mapped directly to endpoints. Auto-release is enabled and is tested as a 24-hour scheduled transition; the quiz's earlier deferred wording is not authoritative.

**As built.** `manage.py test apps` runs **1060 tests** with zero failures, against PostgreSQL. The two seams hold:

- **HTTP API** — every endpoint in `docs/IMPLEMENTATION-STATUS.md` §1 has request-level tests, including the refusals (`401`, `403`, `404`, `409`, `410`, `413`, `415`, `429`, `503`) rather than only the happy path.
- **Escrow service** — `apps/wallet/tests/test_ledger_post.py` and friends assert balance conservation, webhook idempotency, atomicity and the commission split directly, because none of those are provable from an HTTP response.

Two further seams were added where the plan assumed a third: the **storage** seam (`config/testing_storage.py` runs the real `S3Boto3Storage` code path against `moto`, including presigned URL generation — a fake would be how a test passes while the deployment 403s), and the **probe** seam (`apps/audit/tests/test_health.py` patches a dependency to fail and asserts the `503` leaks no host, port or traceback).

The suite is also where the *documents* are checked: `apps/audit/tests/test_api_version.py` fails if any route escapes `/api/v1/`, and `apps/quests/tests/test_scheduling.py::CadenceTests` fails if a deployed timer or cron entry disagrees with `SWEEP_INTERVAL_MINUTES` / `RECONCILE_INTERVAL_MINUTES`.

## Out of Scope

> **Corrected label (2 December 2026).** v1.0 filed auto-release and banned-account
> resolution under "Out of Scope" while their descriptions said they were *in*
> scope. Both are **in scope and implemented**. The list below separates the two
> groups that the original heading conflated.

**In scope, implemented, and therefore not "out of scope":**

- **Auto-release.** Implemented: 24 hours after `completed` without Quest Giver
  action, `AUTO_RELEASE_ENABLED` default true, run by `manage.py sweep` on
  `questly-sweep.timer`. It posts the same balanced release as confirmation under
  the idempotency key `escrow_release:quest:{id}`, so a repeated sweep cannot pay
  twice. There is no public auto-release endpoint.
- **Banned-account resolution.** Implemented: balances remain in the ledger and
  withdrawals are blocked; open/applied Quest Giver quests are cancelled and
  refunded; active Adventurer assignments reopen or expire by deadline; completed
  quests remain eligible for confirmation or auto-release.
- **Adventurer cancellation while `In Progress`.** Implemented (E-30), with the
  quest reopening before the deadline and expiring after it.
- **Assignment start-by timeout.** Implemented as T13
  (`manage.py expire_assignments`), with a two-hour grace after `start_by`.

**Genuinely out of scope:**

- **WebSocket and real-time communication.** Polling was the MVP decision; in
  practice neither chat nor location updates is built at all, so nothing polls.
- **High-frequency real-time GPS tracking.** Periodic updates were planned; they
  are not built. Location is a static per-quest point.
- **Banned-account resolution.** Balances remain in the ledger and withdrawals are blocked; active quests are resolved by current state and open/applied QG quests are cancelled and refunded.
- **WebSocket and real-time communication.** Uses polling in the MVP.
- **High-frequency real-time GPS tracking.** Uses periodic location updates.
- **Dispute UI and force-release by Admin.** Removed from scope.
- **Voice and video calls.**
- **Bidding or price negotiation system.**
- **Multi-Adventurer per quest.**
- **Subscription.**
- **Automatic KTP verification through e-KYC/OCR.** Uses manual review.
- **KTM as a verification document.**
- **Production iOS and Android applications.** Testing is performed on development builds.
- **Data migration from a previous system.** There is no previous system.

## Further Notes

**Dependency on lecturer decisions.** Every product decision is now locked: auto-release at 24 hours, KTP retention with no purge on decision, per-quest start timing with a two-hour grace period, banned-account resolution, In Progress cancellation, XP thresholds, the Trust Score recompute triggers, and the sanction-lift grounds. No product value remains open; the grace period is fixed at two hours.

**Document inconsistencies to be addressed during implementation:**

- STD-001 version 2.0 includes the Accepted to Open transition, along with Accepted to Expired, In Progress to Expired, and the assignment timeout.
- SD-019 version 2.0 mentions KTP only, matching the implementation.
- Use case and functional requirement numbering for identity verification is not yet official; implementation follows the spec, with numbering to follow in the SRS revision.
- The PNG export files for several diagrams are not synchronized with their source files.

**Terms that must be used consistently.** Use Quest Giver, Adventurer, Admin, Guest, Quest, Guild, escrow, Trust Score, XP, level, fuzzy location, and quest status as written in the spec. Do not introduce synonymous terms such as "task giver" or "worker" in code, comments, or the interface.

**Known constraints.** Building a separate admin application adds burden to the four admin use cases and the KTP verification flow. Django admin was kept enabled as a fallback so development would not stop if time ran short; in the event the console was built, so the fallback was not needed — and, because `AUTH_USER_MODEL` is unset, it would not have worked (see the caveat above).
