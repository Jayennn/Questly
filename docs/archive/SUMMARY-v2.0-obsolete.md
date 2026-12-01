> **OBSOLETE.** This summary describes version 2.0 of the project and is superseded by `docs/QUESTLY-SPEC-2026-001.md`. It is kept for history only. Known differences: the search radius is now 2 km, the `Confirmed` and `Disputed` statuses were removed in favour of auto-release, Live GPS is replaced by polling, and push uses Expo Push rather than FCM. Do not cite this file.

---

```markdown
# Questly – Project Summary (v2.0)

**Application Name:** Questly
**Document Version:** 2.0
**Date:** 26 September 2026
**Status:** MVP – Course Assignment (Scope Public)

---

## 1. Project Overview

Questly is a location-based platform that connects people who need help (Quest Givers) with people who are ready to help (Adventurers) nearby. The application adopts a gamification concept resembling an *Adventurer's Guild* system, where each request for help is displayed as a "Quest" on the job board (Guild).

Each quest is paid and has a minimum level requirement. The more often an Adventurer completes quests, the higher their Level and Trust Score become.

---

## 2. Application Objectives

1. Make it easier for people to get help with simple tasks around them.
2. Give users the opportunity to earn additional income by providing location-based assistance.
3. Create a structured and motivating assistance system through gamification.
4. Build trust between users through the Trust Score and verification system.
5. Deliver an experience of helping others that feels like playing a game.

---

## 3. Target Users & Scope

| Aspect | Detail |
| --- | --- |
| Primary | Generation Z (students & young professionals) |
| Secondary | The general public who need quick assistance |
| Initial Scope | Public (open to the public), limited to a specific area radius |
| Development Context | Course assignment with payment simulation |

---

## 4. User Roles

| Role | Description | Notes |
| --- | --- | --- |
| Quest Giver | Posts quests, determines the payment, minimum level, and confirms completion | One account can act as both a Quest Giver and an Adventurer |
| Adventurer | Views, applies for, and works on quests | One account can act as both an Adventurer and a Quest Giver |
| Admin | Manages moderation, verification, disputes, and platform security | Separate role, accessed through a dedicated dashboard |

> **Note:** There is no separate role during registration. Regular users can switch roles (Quest Giver ↔ Adventurer) freely. The Admin is a separate entity.

---

## 5. Main Features

### 5.1 Quest Management

Quest Givers can create quests with the following information:

| Field | Required/Optional | Description |
| --- | --- | --- |
| Quest Title | Required | Maximum 100 characters |
| Description | Required | Details of the requested work |
| Quest Category | Required | Selection from a fixed list |
| Location | Required | Fuzzy location before accepted, precise after accepted |
| Payment | Required | In Rupiah, with a minimum & maximum |
| Minimum Adventurer Level | Required | Default: Level 1 |
| Estimated Time | Optional | Estimated completion duration |
| Difficulty Level | Optional | Low / Medium |
| Deadline (Expiry) | Required | The quest automatically expires if it is not taken within a certain period |

**Quest Rules:**

- A quest can be taken by only **1 (one) Adventurer**.
- A Quest Giver **may not** take their own quest.
- A quest that has been approved no longer appears in the public list.

---

### 5.2 Quest Lifecycle (Status)

```text
Draft → Open → Applied → Accepted → In Progress
  → Completed (Adventurer uploads photo evidence)
  → Confirmed (Quest Giver confirms)
  → Paid (Funds are released to the Adventurer's wallet)

Branches:
  → Cancelled (cancelled before accepted)
  → Disputed (a conflict exists, handled by the Admin)
  → Expired (no one takes it by the deadline)
```

---

### 5.3 Adventurer's Guild System

- A central job board displaying the list of quests.
- Quests are displayed based on **location proximity** (radius).
- Before accepted: the location is **fuzzy** (area/approximate).
- After accepted: the **precise** location (pin/full address) is displayed.
- Adventurers can filter by: distance, payment, category.

---

### 5.4 Quest Accept System (Approval)

- The Adventurer presses the **"Apply"** button on the quest.
- The Quest Giver receives a notification and views the Adventurer's profile (Level, Trust Score, history).
- The Quest Giver selects **Approve** or **Reject**.
- If approved → the quest status changes to **Accepted**.
- If rejected → other Adventurers can still apply.

---

### 5.5 Gamification System

#### XP & Level

| Aspect | Rule |
| --- | --- |
| XP Earned | +10 XP per successfully completed quest |
| Level Increase | Accumulated XP reaches a certain threshold |
| Level does not decrease | Level can only increase, not decrease |
| Cancelled Quest | No XP is awarded |

#### Trust Score

| Aspect | Rule |
| --- | --- |
| Formula | (Average Rating × 0.6) + (Completion Rate × 0.4) |
| Rating Scale | 1 – 5 |
| Completion Rate | Percentage of completed quests versus total quests taken |
| Penalty | Trust Score decreases if there are many poor ratings or quests are frequently cancelled |

#### Benefits of High Level & Trust

- Can take quests with a higher minimum level.
- Receives priority in the recommendation system.
- Receives titles and badges (future feature).

---

### 5.6 Payment System (In-App Wallet + Escrow)

| Aspect | Detail |
| --- | --- |
| Method | In-App Wallet (top up balance) |
| Mechanism | Escrow – funds are held by the platform when the quest is created |
| Platform Commission | Deducted from the Adventurer's earnings (10%) |
| Fund Release | After the Quest Giver confirms completion OR the Admin force-releases funds via a dispute |
| Auto Release | None – all releases occur through manual confirmation or the Admin |
| Withdraw | Adventurers can withdraw their balance to a bank account (simulation) |
| MVP Status | Payment simulation (for a course assignment) |

**Payment Flow:**

```text
Quest Giver tops up the balance
  → Create Quest (funds are locked/escrowed)
  → Quest is completed & confirmed
  → System deducts the commission (10%)
  → Remaining funds enter the Adventurer's Wallet
  → Adventurer can request a Withdraw
```

---

### 5.7 Communication System (Chat)

| Aspect | Rule |
| --- | --- |
| Availability | Chat is active only after the quest is approved (Accepted) |
| Message Types | Text and images (for evidence/discussion) |
| Moderation | Sharing personal contacts before the quest is completed is prohibited |
| Report | A report button is available within the chat |

---

### 5.8 Quest Completion Evidence

- The Adventurer **must upload at least 1 photo** as evidence of quest completion.
- The Quest Giver views the photo evidence before confirming.
- The photo is stored as an archive for dispute purposes.

---

### 5.9 Rating & Review

| Aspect | Rule |
| --- | --- |
| Timing | After the quest status is Paid |
| Scale | 1 – 5 stars |
| Text Review | Optional |
| Direction | Two-way (Quest Giver ↔ Adventurer) |
| Editing | Cannot be edited after submission |
| Time Limit | 3 days after Paid; after that, it closes automatically |

---

## 6. Main Workflows (User Flow)

### 6.1 Quest Giver Flow

```text
1. Register / Log in
2. Top up wallet balance
3. Create Quest (title, description, category, location, payment, min. level, expiry)
4. Funds are locked (escrow)
5. Quest appears in the Guild (fuzzy location)
6. Receive a notification that an Adventurer has applied
7. Review the Adventurer's profile → Approve / Reject
8. Chat with the Adventurer (after approval)
9. Adventurer completes the quest + uploads photo evidence
10. Quest Giver confirms → funds are released (commission deducted)
11. Rate the Adventurer
```

### 6.2 Adventurer Flow

```text
1. Register / Log in
2. Browse the Guild → filter by location, payment, category
3. Select a quest → press "Apply"
4. Wait for approval from the Quest Giver
5. If approved → precise location appears, chat becomes active
6. Work on the quest
7. Upload photo evidence of completion
8. Wait for confirmation from the Quest Giver
9. Funds enter the wallet (after the commission is deducted)
10. Earn XP → Level increases
11. Rate the Quest Giver
```

### 6.3 Admin Flow

```text
1. Log in to the Admin Dashboard
2. Moderate quests (remove violating quests)
3. Moderate users (suspend / ban)
4. Handle reports from users
5. Handle disputes (problematic quests)
6. Force-release funds if necessary
7. View transaction logs and the audit trail
```

---

## 7. Security & Moderation

| Feature | Detail |
| --- | --- |
| Verification | Email + Phone Number |
| Report User | Users can report other users |
| Report Quest | Users can report suspicious quests |
| Block User | Users can block other users |
| Prohibited Quests | Illegal activities, violence, adult content, drugs, weapons, fraud, high-risk work |
| Admin Moderation | Manual review for reports and disputes |
| Audit Log | The system records important activity (transactions, status changes, admin actions) |

---

## 8. Location & Privacy

| Aspect | Rule |
| --- | --- |
| Before Accepted | Fuzzy location (area/approximate, e.g.: "Around District X") |
| After Accepted | Precise location (pin/full address) |
| Live Tracking | None in the MVP |
| Default Radius | 5 km |
| Location Permission | Requested when the application is opened for the first time |
| Storage | The location is not stored permanently after the quest is completed |

---

## 9. Notifications

| Trigger | Channel |
| --- | --- |
| An Adventurer applies for a quest | In-app notification |
| Quest is approved / rejected | In-app notification |
| Quest is completed (evidence uploaded) | In-app notification |
| Payment is released | In-app notification |
| New chat message | In-app notification |
| Dispute is opened | In-app notification |

> **Note:** Push notifications and email notifications are advanced features (not part of the MVP).

---

## 10. Business Model

| Aspect | Detail |
| --- | --- |
| Commission | Deducted from the Adventurer's payout per quest |
| Commission Amount | 10% |
| Subscription | Deferred (future feature) |

---

## 11. Assumptions and Constraints

### Assumptions

- The application requires access to the user's location.
- Payments are **simulated** for the course assignment.
- Quests are limited to low- to medium-risk activities.
- One quest is for only one Adventurer.
- Users are prohibited from transacting outside the platform.

### Constraints

- No live GPS tracking.
- No voice/video calls.
- No bidding system (price negotiation).
- No auto-release of payments.
- No multi-Adventurer quests.
- No leaderboard in the MVP.

---

## 12. Out of Scope (Deferred to the Next Version)

| Feature | Reason for Deferral |
| --- | --- |
| Live GPS Tracking | High complexity, requires real-time WebSocket |
| Voice / Video Call | Requires WebRTC infrastructure |
| Bidding System | Adds complexity to the approval flow |
| Complex Leaderboard & Badges | Not part of the MVP core |
| Multi-Adventurer per Quest | Requires payment-splitting logic |
| Adventurer Subscription | Business model has not yet been validated |
| AI Moderation | Requires a dataset and an ML model |
| Push Notification (FCM/APNs) | Can be added after the MVP is stable |

---

## 13. Non-Functional Requirements (Summary)

| Aspect | Target |
| --- | --- |
| Response Time | Quest list appears in < 3 seconds |
| Password Security | Hashing (bcrypt / argon2) |
| Data Encryption | HTTPS / TLS for all communications |
| Location Privacy | Fuzzy before accepted, precise after accepted |
| Availability | 99% uptime (for the MVP) |
| Audit Trail | All transactions and status changes are recorded |
| Rate Limiting | Prevents quest / chat spam |

---

## 14. Allowed Quest Categories (MVP)

| Category | Example |
| --- | --- |
| Deliver / Pick Up Items | Pick up a package, deliver documents |
| Buy / Purchase on Behalf | Buy food, buy medicine |
| Light Physical Assistance | Help with moving, lift items |
| Queue / Wait | Queue for tickets, wait for a package |
| Tutoring / Teaching | Help with assignments, teach basic skills |
| Cleaning | Clean a room, wash a motorcycle |
| Light Technical Assistance | Install software, help set up a phone |

### Prohibited Categories

- Illegal activities / violations of the law
- Violence / intimidation
- Adult content / pornography
- Illegal drugs / weapons
- Fraud / impersonation
- High-risk work (construction, high-voltage electricity)
- Human transportation (motorcycle taxi/taxi) without a permit

---

## 15. Glossary

| Term | Definition |
| --- | --- |
| Quest | A request for help posted by a Quest Giver |
| Guild | The job board where quests are displayed |
| Adventurer | A user who works on quests |
| Quest Giver | A user who posts quests |
| XP | Experience Points, earned by completing quests |
| Level | An Adventurer's rank based on accumulated XP |
| Trust Score | A reputation score based on rating and completion rate |
| Escrow | Funds held by the platform while a quest is in progress |
| Wallet | A user's digital balance within the application |
| Dispute | A conflict between a Quest Giver and an Adventurer that requires Admin mediation |
| Fuzzy Location | An approximate location (area), not a precise point |

---