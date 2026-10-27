# Requirements

**Owns:** original chapters 7, 8, 10

> **Section numbering.** Section numbers in this file are inherited from the original single-document specification and are deliberately not renumbered. The API contract cites specification sections by number in 159 places, so preserving them keeps every cross-document reference valid. This file owns the chapters listed above; the remaining chapters live in the sibling documents named in `README.md`.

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
| FR-005 | Edit profile information consisting of name, photo, and phone number |

### 8.2 Wallet, Payment Gateway, and Escrow (FR-006 through FR-011)

| ID | Requirement |
|---|---|
| FR-006 | Integration with a payment gateway for balance top-up |
| FR-007 | Receipt of webhooks from the payment gateway |
| FR-008 | Locking of escrow funds when a quest is published |
| FR-009 | Deduction of a 10 percent commission and release of funds upon confirmation |
| FR-010 | Auto-release 24 hours after the quest reaches Completed if the Quest Giver takes no action |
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
| FR-022 | Periodic location updates while In Progress |
| FR-023 | Stop location updates when Paid or Cancelled |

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
| FR-024 | Chat is active only after a quest is Accepted |
| FR-025 | Chat supports text and images |
| FR-026 | AI moderation for chat text and quest descriptions |
| FR-027 | AI moderation for evidence photos |
| FR-028 | Reporting feature for messages, quests, and users |

### 8.6 Gamification (FR-029 through FR-033)

| ID | Requirement |
|---|---|
| FR-029 | Award +10 XP per quest with the status Paid |
| FR-030 | Automatic level increase when XP reaches the threshold |
| FR-031 | Trust Score is calculated as (average rating x 0,6) + (completion rate x 0,4) |
| FR-032 | Weekly and monthly leaderboard |
| FR-033 | Automatic badges based on milestones |

### 8.7 Rating and Review (FR-034 through FR-035)

| ID | Requirement |
|---|---|
| FR-034 | Rating from 1 to 5 with a text review, applied in both directions |
| FR-035 | Automatic closure of rating submission after 3 days |

### 8.8 Notifications (FR-036 through FR-038)

| ID | Requirement |
|---|---|
| FR-036 | Push notification when a new application is received |
| FR-037 | Push notification upon approval, evidence upload, and fund release |
| FR-038 | Push notification when a new message is received |

### 8.9 Admin Moderation (FR-039 through FR-042)

| ID | Requirement |
|---|---|
| FR-039 | Report dashboard for the Admin |
| FR-040 | Admin can suspend and ban users |
| FR-041 | Admin can delete violating quests |
| FR-042 | Audit log for all Admin actions and transactions |

### 8.10 New Requirements Not Yet Numbered

Identity verification (Chapter 4) is not yet included in the list of 42 FRs above and must receive an official number in the SRS revision. Its scope includes uploading a KTP photo, storing the submission status, manual review by an Admin, transaction restrictions for Unverified accounts, and audit recording of verification decisions.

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
