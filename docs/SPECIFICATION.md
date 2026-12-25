# Questly — Specification

**File:** `docs/SPECIFICATION.md`
**Version:** 2.15
**Date:** 25 December 2026 (originally 5 October 2026)
**Status:** Single project document, approved by the project owner
**Document Owner:** Gian Alharitz Ueldy Secondri (NIM 11241033)
**Document Nature:** Single source of truth for all Questly product decisions

> **v2.12 — alignment with the implementation.** The MVP has been built, and the
> code is now the authority wherever this document and it disagree. This revision
> does not change any product decision the owner made; it records the ones the
> build settled differently, and marks the parts of the declared MVP scope that
> are not built yet as `[Deferred to Post-MVP]` rather than leaving them reading
> as delivered. The authoritative endpoint-by-endpoint map is
> `docs/IMPLEMENTATION-STATUS.md`; where the two differ, that file and the code
> win. A changelog entry closes this document in §12.

> **Consolidation note.** Starting with version 2.0, this document consolidates and replaces the two previous documents, namely `PROJECT_CONTEXT.md` version 3.0 and the Concept and Scope Specification version 1.1. Both are no longer valid and must not be used as references. `SUMMARY.md` version 2.0 is also obsolete, because it contains provisions that have been changed (search radius, dispute status, auto-release, and Live GPS tracking); it was moved to `docs/archive/SUMMARY-v2.0-obsolete.md` so that no current document is mistaken for the summary.

---

## 1. Introduction

### 1.1 Background

Questly is a location-based mobile application that connects Quest Givers (parties needing assistance) with Adventurers (parties providing assistance) through a paid quest mechanism. Each quest is secured by an escrow mechanism, and trust between users is built through a gamification system and two-way ratings.

This document was prepared from the results of the concept and scope refinement brainstorming conducted on 5 October 2026, and was subsequently refined through a critical review session on 20 October 2026. Its purpose is to consolidate all project decisions into a single document, so that there are no longer provisions that are scattered, contradictory, or dependent on other obsolete documents.

### 1.2 Document Objectives

1. Establish general project information, the product description, and the tech stack.
2. Establish product positioning: the relationship between the long-term vision and MVP constraints.
3. Establish the user identity verification mechanism.
4. Establish the escrow, commission, top-up, and failure-handling mechanisms, together with the status of each decision.
5. Establish the quest lifecycle as the state machine at the heart of the system.
6. List all use cases, functional requirements, and non-functional requirements.
7. Establish the division of roles among the gamification elements.
8. Establish the MVP scope model together with its effort justification.
9. Record prohibitions and follow-up steps for each contributor.

### 1.3 Terminology Definitions

| Term | Definition |
|---|---|
| Quest | A request for assistance posted by a Quest Giver |
| Quest Giver (QG) | A user who posts a quest and pays for its completion |
| Adventurer (Adv) | A user who applies for and works on a quest |
| Guild | The central job board where the list of quests is displayed |
| Escrow | The mechanism by which the platform holds quest funds while the quest is in progress |
| Fuzzy location | An approximate location represented as an area rather than a precise point |
| Happy path | The main flow that must run smoothly as the determinant of MVP success |
| MVP | Minimum Viable Product, the minimal version that proves the product concept |
| Trust Score | A user's reputation score calculated from ratings and completion rate |
| XP | Experience Points, experience points earned by completing quests |
| Locked | A decision that has been approved and must not be changed without renewed discussion |
| Deferred | A decision that is not final and is still awaiting consultation with the academic supervisor |

---

## 2. General Project Information

| Aspect | Details |
|---|---|
| Project name | Questly |
| Author | Gian Alharitz Ueldy Secondri (NIM 11241033) |
| Project type | IPPL / APPL course assignment |
| Platform | Mobile application (Android and iOS) |
| MVP segment | Students around campuses and boarding houses |
| Long-term vision | Open platform for the general public (public) |
| Document language | English |

### 2.1 Product Description

Questly connects people who need light assistance with nearby people who are ready to help, through a paid quest mechanism with an applicant approval system and gamification. Four core concepts form this product:

1. Every request for assistance is called a Quest.
2. The job board where quests are displayed is called the Guild.
3. Payment uses an escrow mechanism, in which funds are held by the platform until the quest is completed.
4. Trust between users is built through Trust Score and two-way ratings.

### 2.2 Tech Stack

As built (`v2.12`). The right-hand column records what the implementation
actually uses; where it differs from the declared choice, the reason is stated
rather than the difference being silently rewritten.

| Component | Technology (as built) |
|---|---|
| Backend server | Django 6.1 + DRF 3.18 on Python 3.14, serving an API only |
| Mobile client | React Native (Expo, Expo Router), TypeScript |
| Admin client | React + Vite + TypeScript, a separate SPA behind authentication |
| Database | **PostgreSQL without PostGIS** — plain `latitude`/`longitude` decimals with a computed distance filter. The radius is fixed at 2 km over a campus, so a spatial index buys nothing at that scale; no GIS dependency is installed. |
| Cloud storage | S3-compatible, two **private** buckets (`KTP_BUCKET_NAME`, `EVIDENCE_BUCKET_NAME`); MinIO locally, any S3 in a deployment. Presigned URLs only. |
| Location API | **Not used** — coordinates are supplied by the client; there is no geocoding call |
| Push notification | `[Deferred to Post-MVP]` — no notifications subsystem is built |
| Real-time communication | Assignment chat polls every four seconds while the mobile screen is focused |
| Payment gateway | **Xendit** — QRIS for money in, Payouts for money out, one credential pair for both; `XENDIT_MODE` refuses to start when the key and the mode disagree |
| AI moderation | Optional chat provider, local text fallback and private pending images. Evidence uses local review. Quest description moderation remains deferred. |
| Password hashing | Django's default **PBKDF2-SHA256** — one fewer dependency, same intent (a slow, salted KDF). The declared bcrypt-12 is not used. |
| Test framework | Django `TestCase` via `manage.py test` — 1060 tests over two seams (HTTP API, escrow service). The plan's pytest is not used. |
| Server operating system | Ubuntu Server 24.04 LTS or Debian 11 |

### 2.3 Rationale for Stack Selection

**Django backend as an API only.** Django was selected not merely because it had already appeared in the previous document, but because the project's riskiest requirement receives the most mature support in this ecosystem: `transaction.atomic()` combined with `select_for_update()` is the appropriate tool for the ACID principle in escrow transactions, and the whole ledger rests on it. Django REST Framework provides serializers, pagination, permission, and throttling without requiring them to be written from scratch.

**PostGIS was declared and then not used (`v2.12`).** The original rationale named GeoDjango as the second reason for choosing Django. The implementation filters by a computed great-circle distance over plain decimal columns instead. The 2 km radius is fixed, the dataset is one campus, and the Guild query is a filtered list with an `ORDER BY` on a derived value — a spatial index changes nothing at that size, while `psycopg` + PostGIS adds an extension to provision and a dependency to pin. The *capability* is present either way; only the mechanism differs.

**Alternatives considered and rejected.** Three backend alternatives were evaluated before the stack was fixed. Elysia on Bun was the strongest competitor: it offers end-to-end type safety across the Admin and mobile clients and a faster runtime. It was rejected because the two riskiest requirements of this project, PostGIS queries and the escrow transaction protocol, are precisely where the Django ecosystem is most mature and the TypeScript ecosystem requires hand assembly. FastAPI with SQLAlchemy and GeoAlchemy2 was also considered; it keeps Python and produces a typed OpenAPI schema, but it replaces Django's ORM and built-in admin with libraries that must be integrated. Runtime speed was not a deciding factor at the scale of a campus MVP.

**The admin is separated into its own React application.** Django admin is not used as the primary admin interface because its appearance is generic and inconsistent with the user interface. All admin features are still served by the same Django API, so there is no duplication of business logic. The accepted consequence is that four admin use cases (UC-015 through UC-018), together with the KTP verification flow, must be built as a separate interface. As a fallback during development, Django admin remains enabled internally for data inspection, but it is not shown in the demo.

**React with Vite, not Next.js.** The admin application is internal, behind authentication, and does not require search-engine optimization or server-side rendering. Vite provides much faster build and reload times for this purpose without adding routing and deployment complexity.

**Object storage uses an S3-compatible service.** Firebase Storage was removed from the stack because it requires managing a Firebase project and a second authentication system alongside Django JWT. An S3-compatible service requires only one SDK and presigned URL, with access control fully managed by the backend. KTP photo files can never be accessed publicly.

As built, there are **two** private buckets rather than one: identity documents and quest completion photos. A prefix is a naming convention; a bucket is a policy, and an IAM principal scoped to one cannot read the other, so a mistake on one path cannot expose both.

**Polling.** At the expected message volume, polling every 3 to 5 seconds keeps coordination timely without a persistent connection. Mobile chat polls for changes every four seconds while focused. Live location updates remain deferred.

### 2.4 User Roles

| Role | Description | Access rights |
|---|---|---|
| Guest | User who is not logged in | Registration, login |
| Registered User | User who is logged in | Manage profile, wallet, chat |
| Quest Giver | Role that posts quests | Create quest, approve/reject, confirm, rate |
| Adventurer | Role that works on quests | Browse Guild, apply, upload evidence, rate |
| Admin | Platform moderator | Moderate users and quests, handle reports, audit log |

A single account can simultaneously act as a Quest Giver and an Adventurer. Roles are not separated during registration. Admin is a separate entity with a dedicated dashboard.

---

## 3. Product Positioning: Public Vision, Student MVP

### 3.1 Decision

Questly's long-term vision is an open platform for the general public, in accordance with the academic supervisor's direction. For the course-assignment MVP, the scope is limited to the student community around campuses and boarding houses.

### 3.2 Rationale

There are two interests that must be reconciled. On the one hand, the lecturer wants the scope to be open to the general public so that the product has generalization potential. On the other hand, the project owner considers MVP testing to be much more manageable when conducted on a homogeneous and accessible population.

The agreed reconciliation is to separate the time horizons: the public vision becomes the long-term direction, while the student MVP becomes the first validation step. No party is compromised, because the lecturer's direction is accommodated in the vision and the need for realistic testing is accommodated in the MVP.

### 3.3 Implications of the 2-Kilometer Radius

The 2 km search radius serves as the MVP's geographic boundary, not as the product's final vision. This value is considered appropriate for the density of campus and boarding-house communities, where light assistance such as purchasing items on behalf of someone, delivering goods, and physical assistance is meaningful within walking distance or a short vehicle journey. When expanding to the public, the radius value must be reevaluated.

### 3.4 Permitted Quest Categories

| Category | Examples |
|---|---|
| Deliver / collect items | Collect a package, deliver documents |
| Buy / purchase on behalf | Buy food, buy medicine |
| Light physical assistance | Help with moving, lift items |
| Queue / wait | Queue for tickets, wait for a package |
| Tutoring / teaching | Help with assignments, teach a light skill |
| Cleaning | Clean a room, wash a motorcycle |
| Light technical assistance | Install software, help configure a phone |

All categories proceed without a featured category. This decision was made because there is not yet data showing which category best proves the concept, so narrowing the product to one category risks producing a biased conclusion. The testing consequence is that MVP testing must include at least one quest from every category.

**Prohibited categories:** illegal activities, violence or intimidation, adult content, illegal drugs and weapons, fraud or impersonation, high-risk work (construction, high-voltage electricity), and transportation of people without authorization.

### 3.5 MVP Happy Path

The following flow is established as the happy path that must run smoothly and determine MVP success:

1. The Quest Giver creates a quest; escrow funds are locked.
2. The Adventurer applies.
3. The Quest Giver approves the applicant.
4. The Adventurer works on the quest.
5. The Adventurer uploads a photo proving completion.
6. The Quest Giver confirms completion.
7. Funds are released to the Adventurer and two-way ratings are opened.

All eighteen use cases (UC-001 through UC-018) remain fully applicable, but features outside the happy path such as admin moderation, reporting, and search filters are supporting features. Defects in supporting features can be tolerated, whereas defects in the happy path cause the MVP to fail.

### 3.6 Identity Boundaries

The MVP user segment is geographically limited through the radius, not through verification of student status. There is no campus email or KTM requirement for entering and browsing the application.

This provision does not conflict with the identity verification in Chapter 4. They operate at different layers: segment limitation is geographic and determines who is within the testing range, whereas identity verification is transactional and applies to all users without exception before they perform activities involving money. In other words, identity verification is not a mechanism for limiting the segment, but a mechanism for preventing fraud.

---

## 4. User Identity Verification: Staged Model

### 4.1 Problem Addressed

Questly brings strangers together for paid work involving monetary transactions and physical meetings. This combination makes fake accounts and fraud the primary risks. Initial registration with an email address and phone number is considered insufficient to mitigate these risks, so an identity-document-based verification layer is required.

### 4.2 Decision: Staged Verification (Model B)

New users register with an email address and phone number, then can immediately enter the application with the status Unverified. In this status, users are allowed to browse the Guild but are not allowed to create quests or apply for quests. Full access is obtained after a user uploads a KTP photo and passes a manual review by an Admin, which changes the status to Verified.

The only accepted identity document is the Resident Identity Card (KTP). KTM is not used because the product vision is a public platform, so a document whose eligibility is tied to student status cannot serve as a generally applicable basis for verification. With KTP, the same mechanism remains valid when expanding beyond the campus segment without changing the verification rules.

### 4.3 Alternatives Considered and Rejected

**Option A, mandatory verification during registration (blocking).** A new account becomes active only after its document is approved by an Admin. Rejected because it creates high onboarding friction, makes the Admin a registration bottleneck, and forces registrants to submit sensitive data before experiencing the application's value.

**Option C, automatic verification via a third-party e-KYC/OCR service.** Rejected because it is disproportionate for a course assignment: it incurs costs, adds integration complexity, and its result would still be a simulation, providing no meaningful additional value over manual review.

### 4.4 Rationale for Choosing the Staged Model

The staged model separates the entry moment, which is made as easy as possible, from the transaction moment, which is secured as strictly as possible. Fraud in paid quests remains prevented because every activity involving money requires the status Verified. Meanwhile, prospective users can explore the application before deciding to submit identity documents, preserving the registration conversion rate.

### 4.5 Account Statuses

Sanctions follow three rules beyond the two status fields themselves.

1. A **suspension** may carry `sanction_expires_at`. When it passes, the scheduled worker restores `account_status = active`, writes an audit entry with `reason_code = sanction_period_completed`, and notifies the user.
2. A **ban** never expires automatically. Only a manual lift by another Admin ends it.
3. A sanction records `sanctioned_by_id`. The Admin who imposed a sanction may not lift it, unless that Admin is the only active Admin in the deployment; in that case the lift is allowed and audited with `self_lift = true`.

Account standing is represented by two independent fields. Verification describes whether an identity has been checked; account status describes whether the account is allowed to operate. Separating them prevents an approval from silently lifting a sanction.

**verification_status**

| Status | Access rights | Description |
|---|---|---|
| Unverified | Browse Guild, manage profile | Initial status after registration |
| Pending Review | Browse Guild, manage profile | KTP submission is under review |
| Verified | All features, including creating and taking quests | Obtained after the KTP is approved by an Admin |
| Rejected | Browse Guild, manage profile, submit again | The submission did not pass review; the reason is recorded |

**account_status**

| Status | Access rights | Description |
|---|---|---|
| Active | Follows verification_status | Normal account |
| Suspended | Read-only access; all transactions refused | Assigned by an Admin for a violation |
| Banned | Login refused | Assigned by an Admin for a serious violation |

**Precedence rules.**

1. account_status always outranks verification_status. A Suspended or Banned account cannot transact even when verification_status is Verified.
2. Approving a KTP changes verification_status only. It never clears a sanction.
3. Lifting a sanction is a separate Admin action recorded in the audit log.
4. Rejection of a verification submission does not delete the account. The user may submit again with the correct document.
5. The API exposes the two fields separately and never derives one from the other.

### 4.6 Impact on Other Artifacts

1. Addition of account statuses (Unverified, Pending Review, Verified) alongside active, suspended, and banned statuses.
2. Addition of one document-verification review flow by an Admin, separate from UC-015 and UC-016, which specifically handle reports.
3. Addition of provisions for storing sensitive data (KTP photos) in the privacy and security NFRs, including retention and access control.

---

## 5. Escrow, Commission, and Failure Handling Mechanisms

### 5.1 Decision Status

Not all escrow mechanisms have the same basis, so their statuses are explicitly separated.

| Group | Status | Description |
|---|---|---|
| In-App Wallet + Escrow Model | Locked | Serves as the implementation reference |
| Requirement to top up before publishing a quest | Locked | Serves as the implementation reference |
| 10 percent platform commission | Locked | Serves as the implementation reference |
| Handling an Adventurer who cancels after approval | Locked | Serves as the implementation reference |
| Escrow refund for an expired or cancelled quest | Locked | Serves as the implementation reference |
| Auto-release after the confirmation deadline | Locked | Enabled after lecturer consultation; 24-hour confirmation window |
| KTP data retention after verification | Locked | KTP object retained in private storage for identity accountability; access remains claim-scoped to the reviewing Admin |

### 5.2 Escrow Model

Questly escrow works by having the platform hold funds while a quest is in progress, through the following four stages.

**Stage 1, top-up.** The Quest Giver tops up the wallet balance through the payment gateway in simulation mode. Funds move from the Quest Giver's account to the platform's account, and the Quest Giver's available balance increases.

**Stage 2, quest publication and escrow locking.** When a quest is published, the system moves funds equal to the quest payment from the available balance to the held balance. A quest can be published only when the available balance is sufficient. Funds that have entered escrow cannot be used for another quest until that quest is completed.

**Stage 3, fund release.** When the Quest Giver confirms completion, escrow is divided into two parts: 10 percent becomes platform revenue and 90 percent enters the Adventurer's available balance. The Quest Giver is not charged an additional fee because the full amount was paid in Stage 2. Example: a quest valued at Rp50.000 generates Rp5.000 for the platform and Rp45.000 for the Adventurer.

**Stage 4, withdrawal.** The Adventurer requests withdrawal of the balance to a bank account through the payment gateway. The balance decreases and funds leave the platform's account.

The platform income principle follows the delivery-service model: the user pays in full, and the service provider receives the amount after commission is deducted. Commission arises only when a quest is actually completed. For a failed quest, the commission is zero.

#### 5.2.1 Double-Entry Ledger Model

Balances are not stored as columns that are updated in place. Every movement is recorded as a balanced journal entry, and every balance is derived by summing the entries of its account.

| Account | Purpose |
|---|---|
| `USER_AVAILABLE:<user_id>` | Funds the user may spend or withdraw |
| `USER_ESCROW:<quest_id>` | Funds held for one specific quest |
| `PLATFORM_COMMISSION` | Accumulated platform revenue |
| `WITHDRAWAL_CLEARING` | Funds in flight to a bank account |
| `EXTERNAL_GATEWAY` | Boundary account for money entering or leaving the platform |

Every journal entry carries a debit and a credit of equal value. The following table shows the complete set of movements.

| Event | Debit | Credit | Amount |
|---|---|---|---|
| Top-up confirmed by the gateway | `EXTERNAL_GATEWAY` | `USER_AVAILABLE` (Quest Giver) | Top-up value |
| Quest published | `USER_AVAILABLE` (Quest Giver) | `USER_ESCROW` (quest) | Quest payment |
| Quest paid | `USER_ESCROW` (quest) | `USER_AVAILABLE` (Adventurer) and `PLATFORM_COMMISSION` | 90 percent and 10 percent |
| Quest expired or cancelled | `USER_ESCROW` (quest) | `USER_AVAILABLE` (Quest Giver) | Full quest payment |
| Withdrawal requested | `USER_AVAILABLE` (Adventurer) | `WITHDRAWAL_CLEARING` | Withdrawal value |
| Withdrawal settled | `WITHDRAWAL_CLEARING` | `EXTERNAL_GATEWAY` | Withdrawal value |
| Withdrawal rejected | `WITHDRAWAL_CLEARING` | `USER_AVAILABLE` (Adventurer) | Withdrawal value |

Worked example for a quest valued at Rp50.000 funded from a Rp100.000 top-up:

```
TOP_UP        Debit  EXTERNAL_GATEWAY            100.000
              Credit USER_AVAILABLE (QG)         100.000

ESCROW_HOLD   Debit  USER_AVAILABLE (QG)          50.000
              Credit USER_ESCROW (quest)          50.000

RELEASE       Debit  USER_ESCROW (quest)          50.000
              Credit USER_AVAILABLE (Adventurer)  45.000
              Credit PLATFORM_COMMISSION           5.000
```

Three invariants apply to every transaction:

1. Total debits equal total credits. A transaction that does not balance is rejected.
2. A balance is always derived from the ledger, never written as a mutable column.
3. Every entry carries an idempotency key, so a repeated gateway callback cannot post the same movement twice.

#### 5.2.2 Withdrawal State Machine

Withdrawals are not a single step, because the platform cannot distinguish a failed payout from a lost response.

| State | Meaning |
|---|---|
| Requested | The Adventurer submitted a withdrawal request |
| Reserved | Funds moved from `USER_AVAILABLE` to `WITHDRAWAL_CLEARING`; the balance is no longer spendable |
| Submitted | The request was accepted by the payment gateway |
| Settled | The gateway confirmed the transfer; funds left the platform |
| Failed | The gateway returned a definite rejection; funds return to `USER_AVAILABLE` |
| Unknown | The result is not known, for example because of a timeout |

Rules:

1. `Reserved` is entered before the gateway is called, so the same balance cannot be withdrawn twice.
2. A definite rejection moves the request to `Failed` and posts a reversing entry to `USER_AVAILABLE`.
3. A timeout or an unreadable response moves the request to `Unknown`. Funds stay in `WITHDRAWAL_CLEARING` and are not returned automatically.
4. `Unknown` is resolved only by a gateway callback or by reconciliation against the provider's payout reference.
5. Each withdrawal carries a unique provider reference and an idempotency key that is reused on every retry.

### 5.3 Top-Up Requirement: Rationale and Consequences

The top-up requirement is a direct consequence of the escrow model, not a design choice that can be detached independently. The platform can hold only funds that have already entered the system, so the Quest Giver must top up the balance before a quest can be published.

The consciously accepted consequence is one additional step in the user flow before the first quest can be created. This step is considered worthwhile because it provides three benefits: assurance that funds are genuinely available when the quest is published, the ability to return the funds in full for a failed quest, and an auditable record of fund movements.

### 5.4 Handling an Adventurer Who Cancels After Approval

If an approved Adventurer does not continue the work, the system applies the following provisions:

1. The quest status is returned from Accepted to Open, so the quest is displayed in the Guild again and can be applied for by another Adventurer.
2. Precise location data and chat access for the previous Adventurer are closed.
3. The relevant Adventurer's Trust Score is reduced because cancellation after approval is counted as a completion failure.
4. Escrow funds remain held and are not returned to the Quest Giver because the quest has not ended and may still be completed by another party.

This provision has consequences for behavior modeling: the quest state machine requires an Accepted-to-Open transition that was not listed in STD-001 version 1.0. STD-001 version 2.0 now carries it, together with the accepted-to-expired and in-progress-to-expired transitions and the assignment timeout.

### 5.5 Escrow Refund

Escrow funds are returned in full to the Quest Giver without a commission deduction when a quest ends with the status Expired (the deadline passes without an applicant) or Cancelled. Neither condition generates revenue for the platform.

Cancellation rules:

1. The Quest Giver may cancel while the quest is Open or Applied.
2. Cancellation by the Quest Giver is refused once an Adventurer has been accepted. After that point a quest leaves `Accepted` or `In Progress` only through one of these exits:

   1. Completion: the Adventurer submits proof and the Quest Giver confirms, or auto-release fires 24 hours after `Completed`.
   2. Adventurer cancellation: the Adventurer withdraws, the quest returns to `Open` with the escrow still held when `expires_at` has not passed, or becomes `Expired` with a full refund when it has.
   3. Assignment timeout: the Adventurer does not start by `start_by` plus the grace period, which resolves the quest exactly as exit 2 does.
   4. Deadline expiry: `expires_at` passes while the quest is still `Accepted` or `In Progress`, producing `Expired` and a full refund.
   5. Admin sanction: a ban on the Adventurer releases the assignment under the same reopen-or-expire rule, and a ban on the Quest Giver cancels their `Open` and `Applied` quests with a full refund.
3. Cancelling an Applied quest closes every pending application with the outcome `cancelled_by_giver`. A rejection of one applicant remains `rejected`, an Adventurer who withdraws after acceptance is `withdrawn`, and an Adventurer who never starts inside the grace period is `timed_out`; the four outcomes are never merged. `withdrawn` and `timed_out` both count against the Trust Score, while `rejected`, `expired`, `cancelled_by_giver`, and `cancelled_by_admin` are neutral.
4. The status change, the closing of applications, and the refund form one atomic operation. A partial result cannot leave the quest cancelled without the funds returned, or the funds returned twice.
5. A repeated cancellation request is idempotent and does not produce a second refund.

### 5.6 Auto-Release

Auto-release is enabled by the lecturer-approved MVP decision. After a quest reaches `Completed`, the Quest Giver has 24 hours to confirm or take another explicitly supported action. If no action is recorded by the deadline, the scheduled worker performs the same atomic escrow release as confirmation:

```text
AUTO_RELEASE_ENABLED = true
AUTO_RELEASE_HOURS = 24
```

The worker posts one balanced `escrow_release` transaction, credits 90 percent to the Adventurer, credits 10 percent to `PLATFORM_COMMISSION`, changes the quest to `Paid`, and emits the normal fund-release notification. The idempotency key is `escrow_release:quest:<quest_id>`, so a repeated sweep cannot release the escrow twice. Auto-release is an internal scheduled behavior; there is no public auto-release endpoint.

Auto-release applies only when the quest is `Completed` and the confirmation deadline has passed. It does not resolve a missing Adventurer, a missing proof submission, an account sanction, or a dispute. The Quest Giver's silence after accepted evidence is the condition that triggers it.

### 5.7 KTP Data Retention

KTP submissions are retained after verification because the lecturer approved retention for identity accountability and future verification review. The object remains private, is never sent to AI moderation, and is accessible only to the Admin currently assigned to review the submission. Access uses a short-lived presigned URL (600 s), and the URL is never logged.

**`v2.12` — retention has a deadline.** The v2.11 rule was "retained, and no purge ever runs". The built system keeps the decision — a decision does **not** delete the document — but states the period and enforces it:

| Field | Value |
|---|---|
| `decision_status` | `locked` (unchanged) |
| `policy` | `retain_after_decision` (unchanged) |
| `document_state` | `retained` while the image exists; `purged` after the deadline |
| `retention_until` | written at the decision: `KTP_RETENTION_YEARS` (5) from then |
| `retention_years` | `5`, reported to the client in the `retention` object of E-06 and E-08 |
| `pending_max_age_hours` | `168` (7 days) — an undecided submission expires and the account returns to `unverified` |

**Why the change.** "Keep it forever" satisfies neither Indonesian obligation it would have to satisfy. UU 27/2022 Pasal 21 requires the retention period to be **stated** in the privacy notice, and Pasal 43 requires deletion once the data is no longer needed. UU 8/2010 Pasal 21(2) and POJK 8/2023 Pasal 63(1)(a) set a **five-year floor** for financial service providers. Questly is not enumerated in UU 8/2010 Pasal 17 today, but would be if it is ever treated as a payment service provider — so five years is the shortest period that satisfies all three readings at once.

**What runs.** `manage.py purge_expired_documents` deletes the image when `retention_until` passes, clears `object_key`, sets `document_state = purged`, and writes `ktp_document_purged` with the deadline and the key removed. **The submission row survives**: what expires is the identity document, not the record that a decision was made — an audit trail that forgets its decisions is not one. A failed delete degrades to a deferred one: the row is still marked purged, and the now-unreferenced object is caught by the orphan sweep.

`manage.py purge_orphan_objects` deletes any object with no committed row older than `ORPHAN_OBJECT_MAX_AGE_HOURS` (24), **in all three buckets in one run** — identity documents, completion evidence and profile photos — because an orphan is not a submission and nothing explains why it exists. Both commands run daily from `deploy/systemd/questly-maintenance.{service,timer}` (03:17) and from the equivalent cron entry. They are deliberately not part of `manage.py sweep`: that command is about quest state, and a storage outage must not be able to delay a quest from expiring.

Any legal hold or deletion exception still has to be specified separately before implementation.

---

## 6. Quest Lifecycle

The following state machine is the heart of the system. All activity diagrams, sequence diagrams, and other features must refer to it.

```
Draft ──▶ Open ──▶ Applied ──▶ Accepted ──▶ In Progress ──▶ Completed ──▶ Paid
           │         │            │              │
           │         │            ├──▶ Open      (Adventurer cancels or assignment times out)
           │         │            └──▶ Expired   (deadline passes while accepted)
           │         │
           │         ├──▶ Accepted               (Quest Giver selects one applicant)
           │         └──▶ Expired                (deadline passes while applied)
           │
           ├──▶ Expired    (deadline passes without an applicant)
           └──▶ Cancelled  (Quest Giver cancels while Open or Applied)
```

### 6.1 Status Transitions

| From | To | Trigger | Condition |
|---|---|---|---|
| Draft | Open | Quest Giver publishes quest | Sufficient balance, validation passes, escrow locked |
| Open | Applied | First Adventurer applies | Sufficient level, quest is still Open |
| Applied | Applied | Additional Adventurers apply | No status change; further applications are accepted while the quest is under review |
| Applied | Accepted | Quest Giver approves one applicant | Exactly one applicant is selected; every other pending application is rejected in the same transaction |
| Applied | Open | Quest Giver rejects all applicants | All pending applications are rejected and the quest returns to the Guild |
| Applied | Cancelled | Quest Giver cancels | No applicant has been accepted; all pending applications are closed; escrow returned in full |
| Accepted | In Progress | Adventurer presses Start Work before `start_by` plus grace period | Explicit start; location updates become active |
| Accepted | Open | Adventurer cancels after approval, or assignment start-by timeout, while `expires_at` has not passed | Trust Score decreases, escrow remains held; previous assignment access closes |
| Accepted | Expired | Assignment start-by timeout after `expires_at` has passed, or the deadline passes while the assignment is still accepted | Trust Score decreases, because an Adventurer held the assignment and never started; escrow is refunded in full |
| In Progress | Open | Adventurer cancels, or assignment timeout fires, before the quest deadline | Trust Score decreases, escrow remains held; a new Adventurer may apply |
| In Progress | Expired | Quest deadline passes without accepted evidence | Trust Score decreases, escrow is refunded in full. This transition is mandatory: without it a started quest whose Adventurer disappears would hold escrow indefinitely |
| In Progress | Completed | Adventurer uploads evidence | AI Moderation passes |
| Completed | Paid | Quest Giver confirms or the 24-hour auto-release deadline passes | Commission deducted, funds released |
| Open | Expired | Deadline passes | No applicant until expiry, escrow returned |
| Open | Cancelled | Quest Giver cancels | Before any applicant is accepted, escrow returned |

### 6.2 Meaning of Each Status

| Status | Meaning |
|---|---|
| Draft | The Quest Giver is filling out the form; the quest has not been published |
| Open | An active quest in the Guild with a fuzzy location, awaiting applications |
| Applied | At least one application has been received and the quest is under review. Further applications are still accepted, but the quest no longer appears as Open in the Guild |
| Accepted | One Adventurer has been selected. The Adventurer may start any time before `start_by` plus the configured grace period. Precise location and chat are available; location updates begin only after Start Work |
| In Progress | Work has started before the allowed start window closed, and periodic location updates are active |
| Completed | Evidence has been uploaded; awaiting Quest Giver confirmation or the 24-hour auto-release deadline |
| Paid | Funds are released, +10 XP is awarded, and ratings are opened |
| Cancelled | Cancelled by the Quest Giver while Open or Applied; funds are returned |
| Expired | The quest deadline expires without accepted evidence; funds are returned |

The Quest Giver chooses `start_by` per quest; this is not a global two-hour timeout. After `start_by`, a fixed grace period of two hours applies. If the Adventurer has not started by the end of that period, the assignment times out, Trust Score decreases, and the quest returns to Open while its deadline remains active. If the quest deadline has passed, it becomes Expired and escrow is refunded in full without commission.

---

## 7. Use Cases

| ID | Use Case Name | Actor |
|---|---|---|
| UC-001 | Register an Account | Guest |
| UC-002 | Log In | Registered User, Admin |
| UC-003 | Log Out | Registered User, Admin |
| UC-004 | Edit Profile Data | Registered User |
| UC-005 | Top Up Balance | Registered User |
| UC-006 | Request Balance Withdrawal | Registered User |
| UC-007 | Create a Quest | Quest Giver |
| UC-008 | Search for Quests (extend: Filter Quests) | Adventurer |
| UC-009 | Apply for a Quest | Adventurer |
| UC-010 | Approve or Reject an Adventurer | Quest Giver |
| UC-011 | Upload Completion Evidence | Adventurer |
| UC-012 | Confirm Completion | Quest Giver |
| UC-013 | Give a Rating and Review | Quest Giver, Adventurer |
| UC-014 | Send In-App Messages | Quest Giver, Adventurer |
| UC-015 | Moderate Quests | Admin |
| UC-016 | Moderate Users | Admin |
| UC-017 | View Reports | Admin |
| UC-018 | Handle Reports | Admin |

### 7.1 Additional Use Cases Not Yet Numbered

Identity verification in Chapter 4 does not yet have a use case number in the official list because UC-001 through UC-018 have become the SRS reference. This requirement is recorded as follows and must receive an official number in the SRS revision:

- **Verify user identity** (user and Admin): the user uploads a KTP photo and receives a review decision.
- **Report content** (user): already implemented in SD-020 but does not yet have its own UC number; it is currently covered as part of FR-028.

---

## 8. Functional Requirements

There are 42 officially registered functional requirements. This number replaces the reference to "44 FR" in the previous document, which did not correspond to the actual number of items.

### 8.1 Authentication and Account Management (FR-001 through FR-005)

| ID | Requirement |
|---|---|
| FR-001 | Registration with email, phone number, and password |
| FR-002 | Validation of email and phone-number uniqueness |
| FR-003 | Login using email and password |
| FR-004 | Logout by revoking the token and session |
| FR-005 | Edit profile information consisting of name, photo, and phone number — **as built: name and phone number**; the photo upload is `[Deferred to Post-MVP]` |

### 8.2 Wallet, Payment Gateway, and Escrow (FR-006 through FR-011)

| ID | Requirement |
|---|---|
| FR-006 | Integration with a payment gateway for balance top-up |
| FR-007 | Receipt of webhooks from the payment gateway |
| FR-008 | Locking of escrow funds when a quest is published |
| FR-009 | Deduction of a 10 percent commission and release of funds upon confirmation |
| FR-010 | Auto-release 24 hours after the quest reaches Completed if the Quest Giver takes no action ✅ (`AUTO_RELEASE_HOURS = 24`, `AUTO_RELEASE_ENABLED` default true, run by `manage.py sweep`) |
| FR-011 | Balance withdrawal through the payment gateway API |

### 8.3 Quest Management (FR-012 through FR-019)

| ID | Requirement |
|---|---|
| FR-012 | Create a quest with a title, description, category, location, payment, minimum level, start-by time, and expiry |
| FR-013 | Validate sufficient balance before publishing |
| FR-014 | Display quests within a 2 km radius |
| FR-015 | Filter quests by distance, category, and payment |
| FR-016 | Validate the Adventurer's level before applying |
| FR-017 | Quest Giver approves or rejects applicants |
| FR-018 | One quest is for only one Adventurer |
| FR-019 | Auto-expire and return escrow when the deadline passes, including assignment timeout handling |

### 8.4 Location and GPS (FR-020 through FR-023)

| ID | Requirement |
|---|---|
| FR-020 | Fuzzy location before a quest is accepted |
| FR-021 | Precise location after a quest is accepted |
| FR-022 | Periodic location updates while In Progress — `[Deferred to Post-MVP]` |
| FR-023 | Stop location updates when Paid or Cancelled — `[Deferred to Post-MVP]`, there are no updates to stop |

Location access rules:

1. Admin sees only the fuzzy location of an active quest.
2. Precise coordinates are visible to the Quest Giver who owns the quest and to the Adventurer whose application was accepted.
3. Access ends when the quest reaches a terminal status (Paid, Cancelled, or Expired).
4. Precise coordinates are removed by a retention job after the terminal status is recorded; the quest record keeps only the fuzzy area.
5. While a quest is Completed and awaiting confirmation, both the Quest Giver and the accepted Adventurer retain read-only access to the recorded location history; no new updates are recorded.
6. Auto-release does not extend location access; coordinates are deleted once the quest reaches `Paid`.

### 8.5 Communication and AI Moderation (FR-024 through FR-028)

| ID | Requirement |
|---|---|
| FR-024 | Each approved assignment opens a separate conversation for the giver and assigned Adventurer. They may send in Accepted and In Progress and read in Completed and Paid. After an assignment ends early, only the giver can read its archive. |
| FR-025 | Send trimmed text up to 1,000 characters, one JPEG, PNG or WebP up to 5 MiB, or both. Support paged history, read receipts, retry without duplicates and moderator removal. |
| FR-026 | Chat uses external moderation when configured. Text falls back to keyword checks. Unreviewed images remain private to their sender pending approval, or fail if simulated review is disabled. Quest description moderation is `[Post-MVP / Not Yet Implemented]`. |
| FR-027 | AI moderation for evidence photos — **partially built**: `EvidenceModerator` is the interface and `LocalModerator` the deterministic implementation; there is no content classifier |
| FR-028 | Reporting feature for messages, quests, and users |

### 8.6 Gamification (FR-029 through FR-033)

| ID | Requirement |
|---|---|
| FR-029 | Award +10 XP per quest with the status Paid |
| FR-030 | Automatic level increase when XP reaches the threshold |
| FR-031 | Trust Score is calculated as (average rating x 0,6) + (completion rate x 0,4) |
| FR-032 | Weekly and monthly leaderboard |
| FR-033 | Automatic badges based on milestones — `[Deferred to Post-MVP]`; `badges: []` is returned rather than a placeholder award |

### 8.7 Rating and Review (FR-034 through FR-035)

| ID | Requirement |
|---|---|
| FR-034 | Rating from 1 to 5 with a text review, applied in both directions |
| FR-035 | Automatic closure of rating submission after 3 days |

### 8.8 Notifications (FR-036 through FR-038)

| ID | Requirement |
|---|---|
| FR-036 | Notification when a new application is received — **implemented** (in-app row `new_application`, emitted in the apply transaction) |
| FR-037 | Notification upon approval, evidence upload, and fund release — **implemented** (in-app rows `application_approved` / `application_rejected`, `evidence_uploaded`, `funds_released`) |
| FR-038 | Each approved message produces a `new_message` inbox event for the other participant. Admin removal informs both participants via `message_removed`. Events exclude message content. |

**What "implemented" covers, and what it does not.** The in-app half is complete:
every live transition writes a `NOTIFICATION` row in the caller's transaction, and
`E-47`…`E-51` read and acknowledge them. Delivery to a phone is a `PUSH_DISPATCHER`
seam whose shipped implementation makes no network call — this build holds no Expo
credential — so "push" in the requirement text is satisfied by the inbox being
authoritative. Device delivery requires a configured provider.

### 8.9 Admin Moderation (FR-039 through FR-042)

| ID | Requirement |
|---|---|
| FR-039 | Report dashboard for the Admin |
| FR-040 | Admin can suspend and ban users |
| FR-041 | Admin can delete violating quests |
| FR-042 | Audit log for all Admin actions and transactions |

### 8.10 New Requirements Not Yet Numbered

**Post-completion tip (E-72).** Once work is `completed` or confirmed
(`paid`), the Quest Giver may send the accepted Adventurer one optional tip
in whole rupiah with a thank-you note of up to 200 characters. The full
amount moves immediately between available balances at 0% commission. It
does not confirm work, release escrow, award XP or depend on the rating window.
Insufficient funds leave both wallets unchanged. Retries return the existing
receipt. Record the transfer in the audit log and send the Adventurer a
`tip_received` inbox notification. Show the giver the amount on History and
Quest Detail in place of the action.

Identity verification (Chapter 4) is not yet included in the list of 42 FRs above and must receive an official number in the SRS revision. Its scope includes uploading a KTP photo, storing the submission status, manual review by an Admin, transaction restrictions for Unverified accounts, and audit recording of verification decisions.

---

## 9. Non-Functional Requirements

| Category | Requirement |
|---|---|
| Compatibility | Android 8.0+ (API 26) and iOS 13.0+ |
| Performance | Guild loading response time under 2 seconds |
| Performance | Location-update latency under 3 seconds — `[Deferred to Post-MVP]`, no location updates exist |
| Security | Passwords hashed with a slow salted KDF — **as built: Django's default PBKDF2-SHA256** *(v2.12: the declared bcrypt-12 is not used)* |
| Security | TLS/HTTPS for all communications |
| Security | RBAC and JWT for authorization |
| Privacy | Fuzzy location before approval; precise coordinates limited to the quest owner and the accepted Adventurer |
| Privacy | Precise coordinate data deleted after the quest reaches a terminal status — **as built: hidden at terminal status, not deleted**; no purge job exists `[Deferred to Post-MVP]` |
| Privacy | KTP photos kept in private object storage and reachable only through short-lived presigned URLs issued to a reviewing Admin |
| Privacy | KTP retention: the object is retained after the decision for `KTP_RETENTION_YEARS` (5), stated to the client as `retention_until`, then deleted by `manage.py purge_expired_documents` — the row survives, `document_state` becomes `purged`. *(v2.12: replaces "no purge job runs", see §5.7.)* |
| Reliability | ACID principle for all escrow transactions |
| Reliability | Every ledger transaction balances; balances are derived, never updated in place |
| Reliability | Withdrawal requests keep funds in a clearing account until the gateway confirms settlement |
| Reliability | The auto-release worker runs every five minutes and posts the same balanced release as confirmation, guarded by an idempotency key |
| Availability | 99 percent uptime with redundant servers |
| Scalability | Horizontal scaling of the Django API tier |
| Scalability | Chat uses focused polling and signed pagination. Clients merge receipts and moderator removals by message ID and version. |
| Usability | Informative error messages, bottom tab navigation ✅; push notifications `[Deferred to Post-MVP]` |
| Usability | Rate limiting per scope ✅ (login, register, top-up, withdrawal, evidence, …), overridable through `DJANGO_THROTTLE_*` |

---

## 10. Gamification: Division of Roles for XP, Level, and Trust Score

The MVP uses the following XP threshold configuration:

| Level | Total XP minimum |
|---:|---:|
| 1 | 0 |
| 2 | 30 |
| 3 | 80 |
| 4 | 150 |
| 5 | 250 |
| 6 | 400 |
| 7 | 600 |
| 8 | 850 |
| 9 | 1150 |
| 10 | 1500 |

Each paid quest awards 10 XP. Thresholds are configuration data, not hard-coded logic, so the table can be revised without changing the user or ledger schema. A user level is the highest configured threshold not exceeding their total XP.


### 10.1 Primary Function

The primary function of gamification in Questly is to encourage Adventurers to actively take and complete quests, not merely to decorate the interface.

### 10.2 XP and Level: Record of Work Quantity

XP and level serve as the primary motivators. Each completed quest awards +10 XP, accumulated XP raises the level based on a threshold, and the level never decreases. This element has a dual role: providing Adventurers with a sense of progress while also serving as a functional requirement, because the quest's minimum level blocks Adventurers who do not meet the requirement from applying.

### 10.3 Trust Score: Record of Work Quality

Trust Score serves as a trust filter used by the Quest Giver when choosing among applicants. Its formula is: (average rating x 0,6) + (completion rate x 0,4). Unlike level, Trust Score can increase or decrease; poor ratings and frequent quest cancellations will lower it.

A low Trust Score does not automatically block the Adventurer from browsing, applying, or being selected. It affects applicant sorting and filtering, and the Quest Giver may treat it as a warning when choosing among applicants. Serious violations remain the responsibility of Admin moderation through suspension or banning; Trust Score is not an automatic sanction mechanism.

The conceptual difference is that XP answers how diligently a user works, whereas Trust Score answers how trustworthy a user is. Both are needed because diligence without quality is as problematic as quality without activity.

### 10.4 Leaderboard and Badge: Decorative Elements

Leaderboard and badge are established as decorative elements with the lowest implementation priority within the gamification group. Both may complement motivation but must not become the main foundation of the motivation design.

### 10.5 Decisions Closed Before Implementation

The three gaps this chapter previously left open are now decided, so nothing in the gamification model depends on an implementation-time choice:

1. XP thresholds are the fixed table in §10.2, exposed as configuration data rather than hard-coded logic.
2. Trust Score is recalculated on a quest reaching `Paid`, on a rating being submitted, on a cancellation or assignment timeout after acceptance, and by a nightly reconciliation pass over stored events.
3. A low Trust Score affects applicant sorting and the Quest Giver's filtering, and never automatically blocks browsing, applying, or selection. Serious violations use Admin suspension or ban.

---

## 11. MVP Scope: Slim MVP Model

### 11.1 Decision

The MVP scope uses Model B (Slim MVP): all core features are developed fully, while high-risk features are simplified or simulated.

### 11.2 Feature Effort Map

The following estimates were prepared specifically for the context of a course assignment with a limited team and schedule.

**High-effort group (primary MVP risk).** Real-time Live GPS tracking requires a persistent WebSocket connection, high-frequency PostGIS coordinate updates, and battery and location-permission management, making it the most expensive combination in the current scope. One-to-one real-time chat per quest through Django Channels also requires real-time infrastructure, although its burden is more limited than GPS.

**Medium-effort group.** Escrow logic and payment-gateway webhooks are critical because they demand transactional precision (ACID), but they use standard and widely documented patterns. The admin dashboard and audit log involve many screens but are not technically difficult. Push notifications are medium-to-light effort when implemented through Expo Push rather than raw FCM.

**Light-effort or simulatable group.** AI moderation requires only one API call per piece of content, with a simulation-mode fallback acceptable for a course assignment. Leaderboard and badge are only aggregate queries plus a periodic cron job. XP, level, and Trust Score calculations are ordinary database arithmetic.

### 11.3 Alternatives Considered and Rejected

**Option A, Full v3.0 with all features fully implemented.** Rejected because real-time Live GPS and WebSocket chat risk consuming the implementation time and threatening completion of the core happy path that determines MVP approval.

**Option C, minimal MVP without Live GPS and without AI moderation.** Rejected because it would force a reversal of previously agreed decisions and remove the product differentiation that is Questly's selling point as a location-based application.

### 11.4 Contents of the Slim MVP Model

1. Full core features: authentication with staged verification (Chapter 4), quest CRUD, apply/approve, simulated escrow, evidence upload, confirmation, two-way ratings, and basic admin functions.
2. Live GPS is simplified into periodic location updates (polling), not real-time tracking.
3. AI moderation and leaderboard use simulated or simple versions.

### 11.5 Evaluation Principle

What is evaluated in this MVP is the end-to-end operation of the quest and escrow flow, not the smoothness of real-time GPS. Every work-time allocation decision must be subject to this principle.

### 11.6 Features Outside the Scope

The following features are not developed in the MVP and must not be added without renewed discussion: Dispute UI, force-release by Admin, voice and video calls, a bidding system, multiple Adventurers per quest, and subscription.

---

## 12. Data Flow Diagram

### 12.1 Main Processes (DFD Level 1)

| No | Process | Description |
|---|---|---|
| 1.0 | Authentication Management | Registration, login, logout |
| 2.0 | Account and Profile Management | Profile management |
| 3.0 | Quest Management | Create, search, approve, confirm (the heart of the system) |
| 4.0 | Wallet and Escrow Management | Top-up, escrow, commission, withdrawal |
| 5.0 | Communication Management | Chat and AI moderation |
| 6.0 | Gamification Management | XP, level, Trust Score, leaderboard |
| 7.0 | Rating and Review Management | Two-way ratings |
| 8.0 | Notification Management | Push notifications |
| 9.0 | Moderation and Reporting | Quest and user moderation, reports, audit log |
| 10.0 | Location and GPS Management | Fuzzy location and periodic location updates |

### 12.2 Data Stores

| Code | Data Store |
|---|---|
| D1 | User Data |
| D2 | Quest Data |
| D3 | Wallet Data |
| D4 | Chat Data |
| D5 | Rating Data |
| D6 | Report Data |
| D7 | Notification Data |
| D8 | Audit Log Data |
| D9 | Location Data |

### 12.3 Happy-Path Data Flow

| Stage | Actor | Data | Destination |
|---|---|---|---|
| Registration | Guest | Email, phone number, password | D1 User Data, status Unverified |
| Identity verification | User, Admin | KTP photo | Account status becomes Verified |
| Balance top-up | Quest Giver, Payment Gateway | Amount, payment webhook | D3 Wallet Data |
| Create quest and escrow | Quest Giver, System | Quest data | Escrow funds locked, D2 Quest Data status Open |
| Search and apply | Adventurer, System | Adventurer position, application data | Quest list within a 2 km radius (fuzzy location) |
| Approve and work | Quest Giver, Adventurer | Approval decision, precise location, chat, periodic coordinates | D4 Chat Data, D9 Location Data |
| Evidence and confirmation | Adventurer, Quest Giver | Evidence photo, confirmation | Cloud Storage, status Completed then Paid |
| Fund release and rating | System, Adventurer | 90 percent of funds, two-way rating | D3 Wallet Data, D5 Rating Data, Trust Score updated |

---

## 13. Decision Status Summary

| Number | Decision | Status |
|---|---|---|
| 1 | Public vision, student MVP, 2 km radius as the MVP boundary | Locked |
| 2 | Staged verification: free browsing, transactions require verification | Locked |
| 3 | KTP is the only verification document; KTM is not used | Locked |
| 4 | In-App Wallet + Escrow Model together with the top-up requirement | Locked |
| 5 | 10 percent platform commission, deducted from the Adventurer's payment | Locked |
| 6 | Full refund without commission for an Expired or Cancelled quest | Locked |
| 7 | Adventurer cancels after approval: quest returns to Open with escrow held when `expires_at` has not passed, or becomes Expired with a full refund when it has; Trust Score decreases | Locked |
| 8 | Auto-release after the confirmation deadline | Locked, 24 hours after Completed |
| 9 | XP/Level as motivator, Trust Score as filter, leaderboard as decoration | Locked |
| 10 | Model B MVP scope (GPS polling, simulated moderation and leaderboard) | Locked |
| 11 | Double-entry ledger; balances are derived from journal entries, never updated in place | Locked |
| 12 | Withdrawal state machine with a distinct Unknown state; an unknown outcome is never refunded automatically | Locked |
| 13 | Multiple applications allowed while the quest is Applied; the Quest Giver selects one and all others are rejected atomically | Locked |
| 14 | Quest Giver may cancel while the quest is Open or Applied; full refund and all pending applications are closed | Locked |
| 15 | verification_status and account_status are separate fields; a sanction always takes precedence | Locked |
| 16 | Precise location is limited to the quest owner and the accepted Adventurer, and is deleted after a terminal status | Locked |
| 17 | KTP photo retention after the verification decision | Locked |
| 18 | Implementation of decision 8: the auto-release worker runs every five minutes, posts the same balanced release as confirmation, and is guarded by an idempotency key | Locked |
| 19 | Refinement of decision 7: every quest carries `start_by`, and the grace period `ASSIGNMENT_START_GRACE_HOURS = 2` is locked; a timeout penalizes the Adventurer and reopens or expires the quest under the same rule as decision 7 | Locked |
| 20 | Banned users keep ledger balances but cannot transact; active quests resolve by state, open/applied quests they own are cancelled and refunded, assignments they hold reopen or expire, and their pending applications on other quests are closed as `cancelled_by_admin` | Locked |
| 21 | Refinement of decisions 7 and 19: the Adventurer may also cancel while In Progress, and the reopen-or-expire rule applies unchanged | Locked |
| 22 | Suspension may expire automatically; ban never expires automatically; the imposing Admin cannot lift their own sanction unless they are the only active Admin | Locked |
| 23 | Lift reasons use a closed enum: appeal_accepted, false_positive, sanction_period_completed, case_resolved, admin_error | Locked |

### 13.1 Key Parameters

| Parameter | Value | Status |
|---|---|---|
| Search radius | 2 km | Locked |
| Platform commission | 10 percent | Locked |
| XP per completed quest | 10 XP | Locked |
| Trust Score formula | (rating x 0,6) + (completion rate x 0,4) | Locked |
| Rating deadline | 3 days after Paid | Locked |
| Rating scale | 1 to 5 stars | Locked |
| Auto-release | 24 hours after Completed | Locked |
| Assignment start grace period | 2 hours, applied after each quest's `start_by`; the Quest Giver may not override it | Locked |
| Maximum quest title | 100 characters, minimum 5 | Locked |
| Quest description | 20 to 2000 characters | Locked |
| Quest payment range | 10 000 to 5 000 000 rupiah, whole rupiah | Locked |
| Quest expiry window | at least 1 hour and at most 14 days after publication | Locked |
| Quest minimum level | 1 to 50, chosen by the Quest Giver | Locked |
| Upload ceiling | 5 MB per object, JPEG, PNG, or WebP | Locked |
| KTP minimum dimensions | 640 x 480 | Locked |
| Quest evidence minimum dimensions | 320 x 240 | Locked |
| Avatar minimum dimensions | 200 x 200 | Locked |
| Identity submission rate | 3 submissions per account per 24 hours | Locked |
| Withdrawal reconciliation window | 72 hours before manual escalation, then a terminal decision is required | Locked |
| Ledger model | Double-entry, balanced journal per transaction | Locked |
| Withdrawal states | Requested, Reserved, Submitted, Settled, Failed, Unknown | Locked |
| Page size | default 20, maximum 100 | Default, configurable |
| Access and refresh token lifetime | 60 minutes and 30 days | Default, configurable |

---

## 14. Prohibitions for Contributors

The following points must not be violated without renewed discussion with the project owner.

1. Do not change the search radius from 2 km.
2. Do not add Dispute UI or force-release by Admin.
3. Do not change the platform commission from 10 percent.
4. Do not allow one quest to be taken by more than one Adventurer.
5. Do not change the escrow flow without understanding the ACID consequences.
6. Do not disable auto-release without a renewed decision; it is enabled at 24 hours in the MVP.
7. Do not use KTM as a verification document.
8. Do not change this document without updating the Revision History.

---

## 15. Follow-Up Steps

Every product decision is now locked. Nothing in this specification depends on a value that has not been chosen, so the remaining work is delivery rather than design.

1. Implementation follows the plan in `docs/plans/2026-10-21-questly-mvp-implementation-plan.md`, in task order, beginning with the repository baseline.
2. The quest state machine in Section 6.1 is the reference for code. STD-001 version 2.0 already carries every transition, including Accepted to Open, Accepted to Expired, In Progress to Expired, and the assignment timeout.
3. Identity verification still needs an official use case number and an official FR number. It is specified and implemented as unnumbered behaviour until the course assigns those identifiers.
4. Chapters 4 and 11 must be reflected in any future revision of the use cases, functional requirements, and UML diagrams that the course requires as separate deliverables.
5. Diagram exports are regenerated from their sources whenever a `.puml` file changes; a stale PNG must not be submitted alongside an updated source.
6. No implementation may introduce a value that contradicts Section 13.1. If a value must change, it changes here first, with a revision entry.

## 16. Academic References

- Sommerville, I. (2016). *Software Engineering* (10th ed.). Pearson.
- Pressman, R. S., & Maxim, B. R. (2020). *Software Engineering: A Practitioner's Approach* (9th ed.). McGraw-Hill.
- IEEE Std 830-1998: *Recommended Practice for Software Requirements Specifications*.
- IEEE Std 1016-2009: *Standard for Information Technology, Systems Design, Software Design Descriptions*.

---

## 17. Revision History

| Version | Date | Changes |
|---|---|---|
| 1.0 | 5 October 2026 | Concept and scope specification. Escrow had the status Deferred in its entirety; verification accepted KTP or KTM |
| 1.1 | 20 October 2026 | The escrow chapter was divided into six subsections with separate statuses; escrow, top-up, commission, refund, and Adventurer cancellation became Locked, while auto-release remained Deferred. KTM was removed because it is not valid for the public segment. Identity boundaries were clarified so they would not conflict with verification |
| 2.0 | 20 October 2026 | The document was merged with PROJECT_CONTEXT.md v3.0 and became the single source of truth. General project information, tech stack, user roles, quest categories, the complete state machine, the use case list, 42 functional requirements, non-functional requirements, the data flow diagram, contributor prohibitions, and academic references were added. The reference to "44 FR" was corrected to 42 FR according to the actual number of items |
| 2.1 | 20 October 2026 | The tech stack was adjusted according to new decisions: Django serves as an API only, the admin was separated into a React application with Vite, object storage moved from Firebase Storage to an S3-compatible service, push notifications use Expo Push Notification Service, and real-time communication uses polling with WebSocket removed from the MVP scope. A subsection explaining the rationale for stack selection was added |
| 2.2 | 20 October 2026 | Decisions from the API contract review were incorporated. account_status and verification_status were separated with explicit precedence rules. The double-entry ledger model and the withdrawal state machine were added to Chapter 5. Multiple applications while Applied and cancellation while Open or Applied were added to Chapter 6. Precise location access and deletion rules were added to Chapter 8.4 and to the privacy NFRs. The obsolete WebSocket scalability requirement was corrected. KTP retention remains an open decision |
| 2.3 | 20 October 2026 | Application outcome vocabulary clarified in Section 5.5: `cancelled_by_giver`, `rejected`, and `withdrawn` are distinct outcomes. Section 8.4 item 5 widened so both participants keep read-only access to location history while a quest is Completed |
| 2.4 | 21 October 2026 | Lecturer decisions incorporated: auto-release is enabled after 24 hours without Quest Giver action on Completed; KTP objects are retained in private storage after verification; each quest has a Quest Giver-defined `start_by` and configurable grace period, with assignment timeout penalizing the Adventurer and reopening or expiring the quest |
| 2.5 | 21 October 2026 | Ban policy locked: banned users retain ledger balances but cannot transact or withdraw; open/applied quests owned by a banned Quest Giver are cancelled and refunded, active Adventurer assignments reopen or expire by deadline, and completed quests remain eligible for confirmation or auto-release |
| 2.6 | 21 October 2026 | Adventurer cancellation is allowed during `In Progress`; before the quest deadline the quest reopens with escrow held, and after the deadline the quest expires with a full refund and no commission |
| 2.7 | 21 October 2026 | MVP XP thresholds locked as configuration levels 1–10 with thresholds 0, 30, 80, 150, 250, 400, 600, 850, 1150, and 1500 |
| 2.8 | 21 October 2026 | Low Trust Score consequence locked: it affects applicant sorting and Quest Giver filtering but does not automatically block browsing, applying, or selection; serious violations use Admin sanctions |
| 2.9 | 21 October 2026 | Sanction policy locked: suspension may carry an automatic expiry while a ban never expires automatically; the Admin who imposed a sanction may not lift it unless they are the only active Admin; lift reasons use a closed enum |
| 2.10 | 21 October 2026 | Fourth review corrections: retention stated as locked with no purge on decision; the full set of post-acceptance exits enumerated; `timed_out` added as an application outcome and to the state diagram; the gamification gaps closed; duplicate decision numbering disambiguated |
| 2.11 | 25 October 2026 | Assignment start grace locked at two hours, and the missing deadline transition for `Accepted` and `In Progress` added, so a started quest whose Adventurer disappears cannot hold escrow indefinitely. Section 13.1 now carries every numeric limit the contract enforces, and Section 15 now lists delivery work instead of open decisions |
| 2.15 | 25 December 2026 | Activated FR-024, FR-025, chat moderation under FR-026 and in-app FR-038. Defined per-assignment archives and read-only completion. |
| 2.14 | 24 December 2026 | Added optional one-time tips after completion, independent of confirmation and commission. |
| 2.13 | 2 December 2026 | **FR-036 and FR-037 are implemented.** §8.8 records the in-app notification rows each transition emits and states plainly that the push transport is a configured seam rather than a live provider. FR-038 remains deferred with chat. |
| 2.12 | 2 December 2026 | **Aligned with the built system.** The tech-stack table now records what is actually used (PostgreSQL without PostGIS, Xendit, Django `TestCase`, PBKDF2) with the reason for each difference stated in §2.2–2.3. KTP retention gains a stated deadline: `KTP_RETENTION_YEARS` (5), `retention_until`, `document_state = purged`, enforced by `manage.py purge_expired_documents`, with the legal reasoning in §5.7. Unbuilt MVP-scope features — chat, notifications, periodic location updates, profile avatar, badges, terminal coordinate purge, gamification nightly reconciliation — are marked `[Deferred to Post-MVP]` in §8 and §9 rather than reading as delivered. `docs/IMPLEMENTATION-STATUS.md` added as the authoritative endpoint map |