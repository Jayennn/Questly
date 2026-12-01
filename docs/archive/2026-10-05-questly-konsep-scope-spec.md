# Questly Concept and Scope Specification

**Document Number:** QUESTLY-SPEC-2026-001
**Version:** 1.1
**Date:** 5 October 2026 (revised 20 October 2026)
**Status:** Approved by Project Owner
**Reference Document:** PROJECT_CONTEXT.md v3.0 (27 September 2026)
**Document Relationship Note:** This document is a refinement of PROJECT_CONTEXT.md v3.0 and does not replace it. Document SUMMARY.md v2.0 is declared obsolete and is no longer used as a reference because it contains provisions that have been changed (search radius, dispute status, auto-release, and Live GPS tracking).

---

## 1. Introduction

### 1.1 Background

Questly is a location-based mobile application that connects Quest Givers (parties who need assistance) with Adventurers (parties who provide assistance) through a paid quest mechanism. Each quest is secured through an escrow mechanism, and trust among users is built through gamification and a two-way rating system.

This document was prepared based on the results of the concept and scope refinement brainstorming session held on 5 October 2026. Its purpose is to formalize conceptual decisions that had previously remained implicit or been scattered across several documents, so that they can serve as a single foundation for the next design stages (ERD, API design, and UML diagram revisions).

### 1.2 Document Objectives

1. Establish product positioning: the relationship between the long-term vision and MVP constraints.
2. Establish the user identity verification mechanism.
3. Establish the escrow, commission, top-up, and failure-handling mechanisms, and record items that are still awaiting the lecturer's decision.
4. Establish the division of roles among gamification elements.
5. Establish the MVP scope model and its effort justification.
6. Define the follow-up steps to be carried out after this document.

### 1.3 Terminology Definitions

| Term | Definition |
|---|---|
| Quest Giver | A user who posts a quest and pays for its completion. |
| Adventurer | A user who applies for and works on a quest. |
| Guild | The central job board where the list of quests is displayed. |
| Escrow | A mechanism for the platform to hold quest funds while the quest is in progress. |
| Happy path | The main flow that must run smoothly as the determinant of MVP success. |
| MVP | Minimum Viable Product, the minimal version that proves the product concept. |
| Trust Score | A user's reputation score calculated from rating and completion rate. |
| XP | Experience Points, experience points earned by completing quests. |

---

## 2. Product Positioning: Public Vision, Student MVP

### 2.1 Decision

Questly's long-term vision is a platform open to the general public (public), in accordance with the supervising lecturer's guidance. However, for the purposes of the course-assignment MVP, the scope is limited to the student community around the campus and boarding houses.

### 2.2 Rationale

There is tension between two interests that must be reconciled. On the one hand, the lecturer expects the scope to be open to the public so that the product has generalization potential. On the other hand, the project owner considers MVP testing to be much more manageable when conducted on a homogeneous and accessible population, namely students around the campus.

The agreed reconciliation is to separate the time horizons: the public vision serves as the long-term direction, while the student MVP serves as the first validation step. Thus, no party is disadvantaged: the lecturer's guidance is accommodated in the vision, and the need for realistic testing is accommodated in the MVP.

### 2.3 Implications of the 2-Kilometer Radius

The 2 km search radius established in PROJECT_CONTEXT.md v3.0 functions as the MVP's geographic boundary, not as the product's final vision. This value is considered appropriate for the density of the campus and boarding-house community, where light assistance (purchasing and delivering items on behalf of someone, transporting goods, and light physical assistance) is meaningful within walking distance or a short vehicle ride. When expanding to the public, this radius value must be reevaluated.

### 2.4 MVP Quest Categories

All quest categories operate without a featured category, including purchasing and delivering items on behalf of someone, light physical assistance, tutoring/assignment assistance, cleaning, and light technical assistance. This decision was made because there is not yet data showing which category best proves the concept; therefore, narrowing the scope to one category at this stage risks producing biased conclusions.

The testing consequence of this decision is that MVP testing must include at least one quest from each category so that validation does not favor only one type of work.

### 2.5 MVP Happy Path

The following flow is established as the happy path that must run smoothly and serves as the determinant of MVP success:

1. The Quest Giver creates a quest; escrow funds are locked.
2. The Adventurer applies.
3. The Quest Giver approves the applicant.
4. The Adventurer works on the quest.
5. The Adventurer uploads a completion-evidence photo.
6. The Quest Giver confirms completion.
7. The funds are released to the Adventurer and two-way rating is opened.

All eighteen use cases (UC-001 through UC-018) remain fully applicable, but features outside the happy path, such as admin moderation, reporting, and search filters, are supporting features. This means defects in supporting features can be tolerated, whereas defects in the happy path cause the MVP to fail.

### 2.6 Identity Constraints

The MVP user segment is geographically restricted through the radius, rather than through verification of student status. A campus email address or KTM is not required to enter and browse the application.

This provision does not conflict with the identity verification described in Chapter 3. The two operate at different layers: segment restriction is geographic and is used to determine who is within the testing range, whereas identity verification is transactional and applies to all users without exception before they perform activities involving money. In other words, identity verification is not a segment-restriction mechanism, but a fraud-prevention mechanism.

This decision keeps the barrier to entry low and allows testing to begin sooner.

---

## 3. User Identity Verification: Staged Model

### 3.1 Problem Addressed

Questly brings strangers together for paid work involving money transactions and physical meetings. This combination makes fake accounts and fraud the primary risks. The initial registration mechanism (email and phone number) is considered insufficient to mitigate these risks, so a document-based identity verification layer is required.

### 3.2 Decision: Staged Verification (Model B)

New users register with an email address and phone number and can immediately enter the application with an Unverified status. In this status, users are allowed to browse the Guild but are not allowed to create quests or apply for quests. Full access (Verified status) is obtained after the user uploads a photo of their KTP and passes a manual review by an Admin.

The only accepted identity document is the Indonesian Resident Identity Card (KTP). KTM is not used because the product vision is a public platform, so a document whose eligibility is tied to student status cannot serve as a generally applicable basis for verification. With KTP, the same mechanism remains valid when expanding beyond the campus segment without needing to change the verification rules.

### 3.3 Alternatives Considered and Rejected

Option A, namely mandatory blocking verification during registration in which a new account becomes active only after the document is approved by an Admin, was rejected because it creates high onboarding friction for students, makes the Admin a registration bottleneck, and forces every registrant to submit sensitive data before experiencing the application's value.

Option C, namely automated verification via a third-party e-KYC/OCR service, was rejected because it is disproportionate for a course assignment: it incurs costs, adds integration complexity, and its result would still be a simulation, providing no meaningful added value over manual review.

### 3.4 Rationale for Selecting the Staged Model

The staged model separates the point of entry (made as easy as possible) from the point of transaction (secured as strictly as possible). Fraud in paid quests remains prevented because all activities involving money, namely creating and taking quests, require Verified status. At the same time, prospective users can explore the application before deciding to submit identity documents, thereby preserving registration conversion.

### 3.5 Impact on Other Documents

This decision creates a need for changes to design artifacts that must be followed up in the next revision:

1. Add account statuses (Unverified / Verified, in addition to the existing active/suspended/banned statuses).
2. Add a document-verification review flow by an Admin, separate from UC-015 and UC-016 (both of which specifically handle reports).
3. Add provisions for storing sensitive data (KTP photos) to the privacy and security NFR, including retention and access controls.

---

## 4. Escrow, Commission, and Failure-Handling Mechanisms

### 4.1 Decision Status

This section contains three groups of decisions with different statuses. This separation is intentional because not all escrow mechanisms have the same basis.

| Group | Status | Description |
|---|---|---|
| In-App Wallet + Escrow Model | Locked | Serves as the implementation reference |
| Requirement to top up before publishing a quest | Locked | Serves as the implementation reference |
| 10 percent platform commission | Locked | Serves as the implementation reference |
| Auto-release after the confirmation deadline | Deferred | Awaiting consultation with the lecturer; stored as a configuration |
| Handling an Adventurer cancelling after approval | Locked | Serves as the implementation reference |
| Escrow refund for expired or cancelled quests | Locked | Serves as the implementation reference |

### 4.2 Locked Escrow Model

Questly escrow operates by having the platform hold funds while the quest is in progress, with the following allocation when the funds are released.

**Stage 1, top-up.** The Quest Giver tops up the wallet balance through a payment gateway (Midtrans or Xendit, in simulation mode for the course assignment). The funds move from the Quest Giver's account to the platform's account, and the Quest Giver's available balance increases.

**Stage 2, quest publishing and escrow locking.** When the quest is published, the system moves funds equal to the quest payment from the available balance to the held balance. The quest can only be published if the available balance is sufficient. Funds that have entered escrow cannot be used for another quest until that quest is completed.

**Stage 3, fund release.** When the Quest Giver confirms completion, the escrow is divided into two: 10 percent becomes platform revenue and 90 percent is added to the Adventurer's available balance. The Quest Giver is not charged an additional fee because the full amount was paid in Stage 2. Example: a quest worth Rp50.000 generates Rp5.000 for the platform and Rp45.000 for the Adventurer.

**Stage 4, withdrawal.** The Adventurer requests a balance withdrawal to a bank account through the payment gateway. The balance decreases and funds leave the platform's account.

The platform income principle follows the same pattern as delivery services: the user pays in full, and the service provider receives the amount after the commission is deducted. A commission arises only when a quest is actually completed. For a failed quest, the commission is zero.

### 4.3 Top-Up Requirement: Rationale and Consequences

The top-up requirement is a direct consequence of the escrow model, not a design choice that can be removed separately. The platform can only hold funds that are already inside the system, so the Quest Giver must top up the balance before the quest can be published.

The consciously accepted consequence is one additional step in the user flow before the first quest can be created. This step is considered worthwhile because it provides three benefits: assurance that funds are actually available when the quest is published, the ability to return funds in full for a failed quest, and an auditable record of fund movements.

### 4.4 Handling an Adventurer Cancelling After Approval

If an approved Adventurer does not continue the work, the system applies the following provisions:

1. The quest status is changed from Accepted back to Open, so the quest is displayed in the Guild again and can be applied for by other Adventurers.
2. Precise location data and chat access for the previous Adventurer are closed.
3. The Adventurer's Trust Score is lowered because cancellation after approval is counted as a completion failure.
4. Escrow funds remain held and are not returned to the Quest Giver because the quest has not ended and may still be completed by another party.

This provision has consequences for behavior modeling: the quest state machine requires a transition from Accepted to Open that is not yet listed in STD-001 version 1.0. This transition must be added in the diagram revision.

### 4.5 Escrow Refund

Escrow funds are returned in full to the Quest Giver without a commission deduction if the quest ends with Expired status (the deadline passes without an applicant) or Cancelled status (cancelled by the Quest Giver before any Adventurer has been approved). Neither condition generates revenue for the platform.

### 4.6 Auto-Release: Deferred Status

The auto-release mechanism, namely the automatic release of funds after the confirmation deadline passes without action by the Quest Giver, remains Deferred and awaits consultation with the supervising lecturer. PROJECT_CONTEXT.md v3.0 itself has marked this item as not yet final.

The reason for the deferral is conceptual, not technical. Auto-release transfers the decision to assess the work result from a human to the system, so it must be established that this transfer can be justified in an academic context, including the consequences if the actual work result does not meet the Quest Giver's expectations.

While its status is not final, this behavior must not be stated as an applicable provision in any document. During implementation, its value is stored as a separate configuration parameter (for example, `AUTO_RELEASE_HOURS`) that can be enabled, changed, or disabled without changing the system structure. The 2x24-hour value stated in PROJECT_CONTEXT.md is treated as an initial proposal, not a determination.

---

## 5. Gamification: Division of Roles for XP, Level, and Trust Score

### 5.1 Agreed Primary Function

The primary function of gamification in Questly is to encourage Adventurers to actively take and complete quests (a motivational function), rather than merely decorate the interface.

### 5.2 XP and Level: Record of Work Quantity

XP and level serve as the primary drivers. Each completed quest awards +10 XP, accumulated XP increases the level based on thresholds, and the level never decreases. This element has a dual role: providing Adventurers with a sense of progress while also serving as a functional requirement, because the minimum quest level blocks Adventurers who do not meet the requirement from applying.

### 5.3 Trust Score: Record of Work Quality

Trust Score serves as a trust filter used by the Quest Giver when choosing among applicants. The applicable formula remains: (Average Rating x 0,6) + (Completion Rate x 0,4). Unlike level, Trust Score can increase or decrease; poor ratings and frequent quest cancellations will lower it.

The conceptual distinction is that XP answers the question of how diligent this user is, whereas Trust Score answers the question of how trustworthy this user is. Both are necessary because being diligent without quality is as problematic as being high-quality without being active.

### 5.4 Leaderboard and Badge: Decorative Elements

Leaderboard and badge are designated as decorative elements with the lowest implementation priority within the gamification group. Both may complement motivation but must not serve as the primary foundation of the motivation design.

### 5.5 Gaps That Must Be Completed During Implementation

The current reference document does not yet specify the following three items, which must be completed before or during implementation so that gamification can function:

1. XP thresholds for each level increase.
2. The timing and triggers for recalculating Trust Score.
3. Concrete consequences of a low Trust Score (currently, only the level requirement has a blocking effect).

---

## 6. MVP Scope: Slim MVP Model

### 6.1 Decision

The MVP scope uses Model B (Slim MVP): all core features are developed fully, while high-risk features are simplified or simulated.

### 6.2 Feature Effort Map

The following estimates are prepared specifically for the context of a course assignment with a limited team and timeframe.

High-effort group (primary MVP risk): real-time Live GPS tracking requires a persistent WebSocket connection, high-frequency PostGIS coordinate updates, and battery and location-permission management, making it the most costly combination in the current scope. Real-time 1-on-1 chat per quest through Django Channels also demands real-time infrastructure, although its burden is more limited than GPS.

Medium-effort group: escrow logic and payment-gateway webhooks are critical because they require transactional accuracy (ACID), but they use patterns that are standard and extensively documented. The admin dashboard and audit log involve many screens but are not technically difficult. Push notification is considered medium-to-low effort when implemented through Expo Push rather than raw FCM.

Low-effort or simulatable group: AI moderation requires only one API call per piece of content with a simulation-mode fallback acceptable for a course assignment. Leaderboard and badge require only aggregate queries plus a periodic cron. XP, level, and Trust Score calculations are ordinary database arithmetic.

### 6.3 Alternatives Considered and Rejected

Option A, namely Full v3.0 with all features developed fully, was rejected because real-time Live GPS and WebSocket chat risk consuming the development time and threatening completion of the core happy path that determines MVP acceptance.

Option C, namely a minimal MVP without Live GPS and without AI moderation, was rejected because it would require a downward revision of the agreed PROJECT_CONTEXT.md v3.0 and remove the product differentiation that is precisely Questly's selling point as a location-based application.

### 6.4 Contents of the Slim MVP Model

1. Full core features: authentication with staged verification (Chapter 3), quest CRUD, apply/approve, simulated escrow, evidence upload, confirmation, two-way rating, and basic admin functions.
2. Live GPS is simplified into periodic location updates (polling), rather than real-time tracking.
3. AI moderation and leaderboard use simulated or simple versions.

### 6.5 Evaluation Principle

What is evaluated in this MVP is the end-to-end quest and escrow flow, not the smoothness of real-time GPS. Every decision on the allocation of development time must adhere to this principle.

---

## 7. Decision Status Summary

| Number | Decision | Status |
|---|---|---|
| 1 | Public vision, student MVP, 2 km radius as the MVP boundary | Locked |
| 2 | Staged verification: free browsing, verified status required for transactions | Locked |
| 3 | KTP is the only verification document; KTM is not used | Locked |
| 4 | In-App Wallet + Escrow model with a top-up requirement | Locked |
| 5 | 10 percent platform commission, deducted from the Adventurer's payment | Locked |
| 6 | Full refund without commission for Expired or Cancelled quests | Locked |
| 7 | Adventurer cancels after approval: quest returns to Open, Trust Score decreases, escrow remains held, and a new Accepted-to-Open transition is required in STD-001 | Locked |
| 8 | Auto-release after the confirmation deadline | Deferred, awaiting lecturer consultation, stored as a configuration |
| 9 | XP/Level as the driver, Trust Score as the filter, leaderboard as a decorative element | Locked |
| 10 | Model B MVP scope (GPS polling, simulated moderation and leaderboard) | Locked |

## 8. Follow-Up Steps

1. Conduct a consultation with the supervising lecturer on auto-release as the only item in Chapter 4 that remains Deferred. The escrow, commission, top-up, refund, and Adventurer cancellation items are Locked and do not need to wait.
2. Translate Chapter 3 (KTP-based account verification status) and Chapter 6 (GPS simplification) into revisions of the relevant use cases, functional requirements, and UML diagrams (activity, sequence, and state diagrams).
3. Add the Accepted-to-Open transition to STD-001 in accordance with Section 4.4.
4. Align SD-019 so that it mentions only KTP, by removing all references to KTM.
5. Proceed to the ERD and API design stages using the conceptual foundation in this document.
6. Complete the three gamification gaps in Section 5.5 before implementation.

---

## 9. Revision History

| Version | Date | Changes |
|---|---|---|
| 1.0 | 5 October 2026 | Initial version; escrow had an overall Deferred status; verification accepted KTP or KTM |
| 1.1 | 20 October 2026 | Chapter 4 was divided into six subsections with separate statuses: escrow, top-up, commission, refund, and Adventurer cancellation became Locked, while auto-release remained Deferred. KTM was removed from Chapter 3 because it is not valid for the public segment. Section 2.6 was clarified so that it does not conflict with Chapter 3. The decision summary was expanded from five to ten items. |