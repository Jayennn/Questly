# Architecture

**Owns:** original chapters 1.1, 1.2, 2, 3, 9, 11, 12

> **Section numbering.** Section numbers in this file are inherited from the original single-document specification and are deliberately not renumbered. The API contract cites specification sections by number in 159 places, so preserving them keeps every cross-document reference valid. This file owns the chapters listed above; the remaining chapters live in the sibling documents named in `README.md`.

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

| Component | Technology |
|---|---|
| Backend server | Django (Python) with Django REST Framework, serving as an API only |
| Mobile client | React Native (Expo) |
| Admin client | React with Vite and TypeScript, as a separate SPA behind authentication |
| Database | PostgreSQL with PostGIS |
| Cloud storage | S3-compatible (Cloudflare R2 or MinIO), accessed through presigned URL |
| Location API | OpenStreetMap |
| Push notification | Expo Push Notification Service |
| Real-time communication | Periodic polling in the MVP; WebSocket (Django Channels) outside the MVP scope |
| Payment gateway | Xendit (sandbox mode for the course assignment), isolated behind the adapter in api-contract.md §8.1 |
| AI moderation | OpenAI Moderation API or Google Perspective API, with keyword-based fallback |
| Server operating system | Ubuntu Server 24.04 LTS or Debian 11 |

### 2.3 Rationale for Stack Selection

**Django backend as an API only.** Django was selected not merely because it had already appeared in the previous document, but because two core Questly requirements receive the most mature support in this ecosystem. First, GeoDjango handles PostGIS natively, so a 2 km radius query requires only one distance operation without raw SQL. Second, the combination of `transaction.atomic()` and `select_for_update()` is the appropriate tool for fulfilling the ACID principle in escrow transactions. Django REST Framework provides serializers, pagination, permission, and throttling without requiring them to be written from scratch.

**Alternatives considered and rejected.** Three backend alternatives were evaluated before the stack was fixed. Elysia on Bun was the strongest competitor: it offers end-to-end type safety across the Admin and mobile clients and a faster runtime. It was rejected because the two riskiest requirements of this project, PostGIS queries and the escrow transaction protocol, are precisely where the Django ecosystem is most mature and the TypeScript ecosystem requires hand assembly. FastAPI with SQLAlchemy and GeoAlchemy2 was also considered; it keeps Python and produces a typed OpenAPI schema, but it replaces Django's ORM and built-in admin with libraries that must be integrated. Runtime speed was not a deciding factor at the scale of a campus MVP.

**The admin is a separate React application, and `django.contrib.admin` is not enabled.** Every admin feature is served by the same Django API, so there is no duplication of business logic and no second write surface. The accepted consequence is that four admin use cases (UC-015 through UC-018), together with the KTP verification flow, must be built as an interface rather than inherited. Because the Django admin is absent, the first Admin account is created by the `seed_admin` management command at deploy time; `role` is persisted on `USER` and is the only authority that admits Admin endpoints. No HTTP path creates an Admin.

**React with Vite, not Next.js.** The admin application is internal, behind authentication, and does not require search-engine optimization or server-side rendering. Vite provides much faster build and reload times for this purpose without adding routing and deployment complexity.

**Object storage uses an S3-compatible service.** Firebase Storage was removed from the stack because it requires managing a Firebase project and a second authentication system alongside Django JWT. An S3-compatible service requires only one SDK and presigned URL, with access control fully managed by the backend. KTP photo files can never be accessed publicly.

**Polling, not WebSocket, in the MVP.** Chat and location updates use periodic polling. For the low conversation volume per quest, polling at 3- to 5-second intervals is sufficient and eliminates the need for Redis infrastructure and ASGI connection management. WebSocket remains recorded as a subsequent development outside the MVP scope.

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

## 9. Non-Functional Requirements

| Category | Requirement |
|---|---|
| Compatibility | Android 8.0+ (API 26) and iOS 13.0+ |
| Performance | Guild loading response time under 2 seconds |
| Performance | Location-update latency under 3 seconds |
| Security | Passwords hashed with bcrypt 12 rounds |
| Security | TLS/HTTPS for all communications |
| Security | RBAC and JWT for authorization |
| Privacy | Fuzzy location before approval; precise coordinates limited to the quest owner and the accepted Adventurer |
| Privacy | Precise coordinate data deleted after the quest reaches a terminal status |
| Privacy | KTP photos kept in private object storage and reachable only through short-lived presigned URLs issued to a reviewing Admin |
| Privacy | KTP retention is locked: the object is retained in private storage after the decision, and no purge job runs against a decided submission |
| Reliability | ACID principle for all escrow transactions |
| Reliability | Every ledger transaction balances; balances are derived, never updated in place |
| Reliability | Withdrawal requests keep funds in a clearing account until the gateway confirms settlement |
| Reliability | The auto-release worker runs every five minutes and posts the same balanced release as confirmation, guarded by an idempotency key |
| Availability | 99 percent uptime with redundant servers |
| Scalability | Horizontal scaling of the Django API tier |
| Scalability | Periodic polling for location updates instead of persistent WebSocket connections |
| Usability | Push notifications, informative error messages, bottom tab navigation |
| Usability | Rate limiting to prevent quest and chat spam |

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
