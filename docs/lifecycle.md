# Lifecycle

**Owns:** quest states and transitions, the escrow and withdrawal lifecycle, and the scheduled jobs that advance them.

> **Section numbering.** Sections 5, 6, 3.14, 10.6, and 19 keep their original numbers so that the citations in `api-contract.md` continue to resolve. The state machine has exactly one home: this file. `api-contract.md` keeps the same headings as pointers and never restates a transition table.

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

KTP submissions are retained after verification because the lecturer approved retention for identity accountability and future verification review. The object remains private, is never sent to AI moderation, and is accessible only to the Admin currently assigned to review the submission. Access uses a short-lived presigned URL, and the URL is never logged.

Retention is locked: `decision_status = locked`, `policy = retain_after_decision`, and `document_state = retained`. No purge runs when a submission is approved or rejected, so the object and the metadata row both survive the decision. A future retention schedule would require a separate decision and a new policy value; it is not configurable in the MVP. Orphan objects written without a committed row are still deleted within 24 hours, because an orphan is not a submission. Any legal hold or deletion exception must be specified separately before implementation.

---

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

---

## State machine reference (moved from the API contract)

The three sections below were extracted from `api-contract.md` so that transitions are defined once. Everything else in that document that mentions a transition number refers here.

### 3.14 Quest state machine reference

Every state change in this document is one of the transitions below. No endpoint sets a quest status directly (IMPL: "Quest state machine as the single source of transitions").

| # | From | To | Trigger | Preconditions | Escrow effect |
|---|---|---|---|---|---|
| T1 | (draft) | `open` | `POST /api/quests` | `verification_status = verified`, `account_status = active`, validation passes, available balance ≥ payment, category permitted, moderation passes | `escrow_hold` journal entry: available → escrow account |
| T2 | `open` **or** `applied` | `applied` | `POST /api/quests/{id}/apply` | Verified, level ≥ `minimum_level`, quest in `open` or `applied`, `expires_at` still in the future at commit time, no live application by the caller, not the caller's own quest | None |
| T3 | `applied` | `accepted` | `POST /api/quests/{id}/approve` | Quest Giver only, quest `applied`, chosen application `applied`, applicant still eligible; every other `applied` application becomes `rejected` in the same transaction | None |
| T4 | `applied` | `applied` (stays) or `open` | `POST /api/quests/{id}/reject` | Quest Giver only; returns to `open` only when no `applied` application remains | None |
| T5 | `accepted` | `in_progress` | `POST /api/quests/{id}/start` | Adventurer of the current assignment | None |
| T6 | `accepted` or `in_progress` | `open` or `expired` | `POST /api/quests/{id}/application/cancel` | Adventurer of current assignment; before deadline reopens, after deadline expires and refunds | Trust Score decreases; escrow held if reopened, refunded if expired |
| T7 | `in_progress` | `completed` | `POST /api/quests/{id}/proof` accepted by moderation | Adventurer of the current assignment | None |
| T8 | `completed` | `paid` | `POST /api/quests/{id}/confirm` | Quest Giver only | `escrow_release`: 90 % to the Adventurer's available account, 10 % to `PLATFORM_COMMISSION` |
| T9 | `completed` | `paid` | Scheduled auto-release after 24 hours without QG action | Worker only; auto-release enabled by configuration | Identical to T8 |
| T10 | `open` **or** `applied` | `expired` | Scheduled expiry worker | No accepted assignment, `expires_at` passed; every undecided application becomes `expired` in the same transaction | `escrow_refund`: full amount back to the Quest Giver's available account |
| T11 | `open` **or** `applied` | `cancelled` | `POST /api/quests/{id}/cancel` | Quest Giver only, and no accepted assignment; every pending application closed in the same transaction | `escrow_refund`: full amount; no commission line |
| T12 | `open`, `applied`, `cancelled`, or `expired` | deleted | `DELETE /api/admin/quests/{id}` | Admin only; refused for `accepted`, `in_progress`, `completed`, `paid` | `escrow_refund` **only if the hold is still `held`**; an already-refunded hold produces no second movement |
| T13 | `accepted` | `open` or `expired` | Assignment-timeout worker | The Adventurer has not started by `start_by + ASSIGNMENT_START_GRACE_HOURS`; the application becomes `timed_out`; Trust Score decreases | `escrow_refund` only on the `expired` branch; the hold stays `held` on the `open` branch |
| T14 | `accepted` or `in_progress` | `expired` | Scheduled deadline worker | `expires_at` passed while the assignment is still live and T13 has not already resolved it; the application becomes `expired`; Trust Score decreases because an Adventurer held the assignment and did not deliver | `escrow_refund`: full amount, no commission |
| — | `accepted`, `in_progress`, `completed`, `paid` | refused | `DELETE /api/admin/quests/{id}` | Admin only | None; the refusal is audited as `quest_delete_refused` |

Terminal-status effects shared by T8, T10, T11, T12, T14, and the `expired` branch of T6 and T13: precise coordinates and every `LOCATION_UPDATE` row are deleted, and precise location is no longer returned to anyone, including the participants (FR-023, ERD invariant 9).

T4 and T11 deserve emphasis. With several applications, rejecting one applicant does not cancel the quest: the quest stays `applied` while at least one undecided application remains, and returns to `open` only when none does. Cancelling an `applied` quest is permitted and closes every pending application atomically (lifecycle.md §5.5 items 1 to 4); version 1.0 refused it and contradicted both the specification and its own "cancel before acceptance" prose (R-07).

---

### 10.6 Scheduled transitions (no endpoint)

Five scheduled jobs have no HTTP trigger and must be implemented by the worker named in the IMPL component list. The first three are quest transitions; the fourth is account-level:

| Transition | Schedule | Behaviour |
|---|---|---|
| **T13** `accepted` → `open` or `expired` | Every 5 minutes (`ASSIGNMENT_TIMEOUT_SWEEP_INTERVAL_MINUTES`) | Quests in `accepted` whose `start_by + ASSIGNMENT_START_GRACE_HOURS` has passed. The application becomes `timed_out`, Trust Score is recomputed, chat and precise location are revoked, and the Quest Giver is notified with `assignment_timed_out`. If `expires_at` has not passed the quest returns to `open` and the hold stays `held`; otherwise it becomes `expired` with a full refund and no commission |
| **T14** `accepted` or `in_progress` → `expired` | Every 5 minutes (`EXPIRY_SWEEP_INTERVAL_MINUTES`) | Quests whose `expires_at` has passed while an assignment is still live. T13 is evaluated first: if the start window has also closed, the timeout owns the transition and T14 skips the row, so a quest is never expired and timed out twice. The application becomes `expired`, Trust Score is recomputed as a failure to deliver, chat and precise location are revoked, escrow is refunded in full with no commission, the Quest Giver receives `quest_expired`, and the Adventurer receives `quest_cancelled` with `cancelled_by: system_expiry`. This is the only transition that resolves a quest stuck `in_progress` past its deadline, which would otherwise hold escrow indefinitely |
| **T10** `open` or `applied` → `expired` | Every 5 minutes (`EXPIRY_SWEEP_INTERVAL_MINUTES`) | Quests whose `expires_at < now()` and which have no accepted assignment become `expired`; escrow refunded in full; undecided applications closed as `expired`; location deleted; Quest Giver notified (user story 30) and each closed applicant notified (user story 70) |
| **T9** `completed` → `paid` (auto-release) | Every 5 minutes when `AUTO_RELEASE_ENABLED = true`, which is the MVP default | Quests in `completed` whose `completed_at + AUTO_RELEASE_HOURS` (24) has passed become `paid` through the same service and ledger path as E-36. See api-contract.md §21.1 |
| **Sanction expiry** `suspended` → `active` | Every 15 minutes (`SANCTION_EXPIRY_SWEEP_INTERVAL_MINUTES`) | Accounts in `suspended` whose `sanction_expires_at` has passed return to `active`, `sanction_expires_at` is cleared, a `MODERATION_ACTION` row records `action = "sanction_expired"`, and the user receives `sanction_lifted` with `reason_code: sanction_period_completed` and `self_lift: false`. A `banned` account is never selected, because `sanction_expires_at` is always null for a ban |

The worker holds no privileges beyond the same service functions the endpoints call, so an escrow operation can never exist only in the worker. Each sweep iteration processes one quest per transaction, so a single failure cannot strand a batch, and re-running a sweep on an already-terminal quest is a no-op because the transition is guarded by the current status and by the refund idempotency key.

**Deadline semantics.** The deadline belongs to the quest, not to its status: an `applied` quest whose `expires_at` passes expires, and its pending applications are closed. lifecycle.md §6.1 writes "Expired: deadline passes without an applicant", which does not cover the undecided-application case; this contract chooses the stricter reading, records it in Section 24.4, and enforces the same deadline in E-26 so that the five-minute sweep window cannot be used to apply to a dead quest (R-07).

---

## 19. State Transition Matrix

Every endpoint below is a trigger for exactly one transition, or for no transition at all. This table is the authoritative cross-check between Section 3.14 and the endpoint catalogue.

| Endpoint | Actor | Transition | Escrow journal | Notifications |
|---|---|---|---|---|
| E-01 register | Guest | — | none | — |
| E-02 login | Guest | — | none | — |
| E-05 submit verification | User | `verification_status → pending_review` | none | — |
| E-09 approve verification | Admin | `verification_status → verified` only | none | `verification_approved` |
| E-10 reject verification | Admin | `verification_status → rejected` only | none | `verification_rejected` |
| E-16 top-up request | User | payment → `pending` | none | — |
| E-20 webhook success | Provider | payment → `paid` | `top_up` | — |
| E-62 payout webhook | Provider | withdrawal → `settled` or `failed` | `withdrawal_settle` or `withdrawal_reversal` | `withdrawal_settled`, `withdrawal_failed` |
| E-18 withdrawal | User | withdrawal → `reserved`, `submitted`, `unknown` | `withdrawal_reserve` | — |
| E-22 create quest | Quest Giver | **T1** draft → `open` | `escrow_hold` | — |
| E-25 cancel quest | Quest Giver | **T11** `open`/`applied` → `cancelled` | `escrow_refund` | `quest_cancelled` (closed applicants) |
| E-26 apply | Adventurer | **T2** `open`/`applied` → `applied` | none | `new_application` |
| E-28 approve | Quest Giver | **T3** `applied` → `accepted` | none | `application_approved`, `application_rejected` (others) |
| E-29 reject | Quest Giver | **T4** `applied` → `applied`/`open` | none | `application_rejected` |
| E-30 adventurer cancels | Adventurer | **T6** `accepted`/`in_progress` → `open` or `expired` | held if reopened, `escrow_refund` if expired | `quest_reopened` (reopen branch only) |
| E-31 start work | Adventurer | **T5** `accepted` → `in_progress` | none | — |
| E-32 location update | Adventurer | — | none | — |
| E-34 upload proof | Adventurer | **T7** `in_progress` → `completed` when approved | none | `evidence_uploaded` |
| E-36 confirm | Quest Giver | **T8** `completed` → `paid` | `escrow_release` | `funds_released` |
| E-37 rating | Participant | — (window opens on `paid`) | none | `new_rating` |
| E-40 send message | Participant | — | none | `new_message` |
| E-44 forward report | Admin | report → `forwarded` | none | — |
| E-45 reject report | Admin | report → `rejected` | none | — |
| E-46 delete message | Admin | report → `resolved`; message tombstoned | none | `message_removed` |
| E-56 admin delete quest | Admin | **T12** `open`/`applied`/`cancelled`/`expired` → deleted | `escrow_refund` only if still `held` | `quest_cancelled` (applications closed by Admin deletion) |
| E-59 suspend | Admin | account → `suspended`; `sanction_expires_at` and `sanctioned_by_id` written | none | — |
| E-60 ban | Admin | account → `banned`; sessions revoked; `sanctioned_by_id` written, `sanction_expires_at` null | `escrow_refund` for each cancelled `open`/`applied` quest owned by the user | `quest_cancelled` (applications closed by the ban) |
| E-63 claim verification | Admin | review claim created | none | — |
| E-64 lift sanction | Admin | account → `active` | none | `sanction_lifted` |
| E-65 list withdrawals | Admin | none | none | — |
| E-66 reconcile withdrawal | Admin | withdrawal → `settled` or `failed` or stays `unknown` | `withdrawal_settle` or `withdrawal_reversal` | `withdrawal_settled`, `withdrawal_failed` |
| T9 worker (auto-release) | System | `completed` → `paid` | `escrow_release` | `funds_released` |
| T14 worker | System | **T14** `accepted`/`in_progress` → `expired` | `escrow_refund` | `quest_expired` (giver), `quest_cancelled` (adventurer, `cancelled_by: system_expiry`, application status `expired`) |
| T10 worker | System | **T10** `open`/`applied` → `expired` | `escrow_refund` | `quest_expired` (giver), `quest_cancelled` (closed applicants, `cancelled_by: system_expiry`, application status `expired`) |
| T13 worker | System | **T13** `accepted` → `open` or `expired` | held on reopen, `escrow_refund` on expiry | `assignment_timed_out` (giver) |
| Sanction-expiry worker | System | `suspended` → `active` when `sanction_expires_at` passes | none | `sanction_lifted` (`reason_code: sanction_period_completed`) |

Endpoints not listed (E-03, E-04, E-06 to E-08, E-11 to E-15, E-17, E-19, E-21, E-23, E-24, E-27, E-33, E-35, E-38, E-39, E-41 to E-43, E-47 to E-55, E-57, E-58, E-61, E-67) are reads, session operations, or reviews that change no quest, escrow, or sanction state.
