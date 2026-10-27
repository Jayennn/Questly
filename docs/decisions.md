# Decisions

**Owns:** original chapters 13, 14

> **Section numbering.** Section numbers in this file are inherited from the original single-document specification and are deliberately not renumbered. The API contract cites specification sections by number in 159 places, so preserving them keeps every cross-document reference valid. This file owns the chapters listed above; the remaining chapters live in the sibling documents named in `README.md`.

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
| 24 | Payment gateway is Xendit (sandbox). Chosen over Midtrans because Adventurer withdrawal (E-18) requires a disbursement API to a third-party bank account, which Xendit provides and Midtrans does not; the Xendit sandbox also ships a pre-funded test balance, so escrow and withdrawal can be tested end to end. The contract stays provider-agnostic behind the adapter in api-contract.md §8.1 | Locked |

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
| Payment gateway | Xendit (sandbox); adapter-isolated, no provider format leaks past the adapter | Locked |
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
8. Do not call a payment gateway directly outside the adapter in api-contract.md §8.1, and do not hard-code a provider wire format into a service or a view.
9. Do not change this document without updating the Revision History.

---
