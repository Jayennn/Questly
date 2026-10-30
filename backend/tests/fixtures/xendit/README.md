# Captured gateway payloads

These files are not written by hand. Each one is a body the payment gateway
actually sent — a webhook it delivered, or the error it answered a submission
with — captured on 2026-10-29 from the gateway's test environment. They are stored
verbatim, formatting included, because the point is to test against what arrived
rather than against what we would have designed.

| File | What it is | How it was obtained |
|---|---|---|
| `invoice_paid.json` | A paid top-up invoice for Rp3,000,000, paid through QRIS, referencing an invoice this application created | The application created the invoice through its own live code path, the payment was simulated in the gateway's test mode, and the gateway delivered this body to a public request catcher |
| `invoice_paid_bank_transfer.json` | A paid invoice where the payer transferred through a bank, so the body carries `bank_code`, `adjusted_received_amount`, and `fees_paid_amount` | Produced by the gateway's own webhook test facility in the dashboard |
| `v3_payout_succeeded.json` | A successful payout in the newer event form: an `event` name plus a `data` object, with no top-level identifier | Produced by the gateway's own webhook test facility in the dashboard |
| `disbursement_completed.json` | A completed payout (disbursement) of Rp45,000 to a BCA account, in the flat form: `id`, `external_id`, and `status` at the top level | The application submitted a payout through its own live code path, the disbursement was completed in the gateway's test mode, and the gateway delivered this body to a public request catcher |
| `disbursement_refused_bank_code.json` | A refused payout: a bank code the gateway does not support, answered with `BANK_CODE_NOT_SUPPORTED_ERROR` | A submission sent straight to the disbursement API with an unsupported channel code, in the gateway's test environment |
| `disbursement_refused_validation.json` | A refused payout: an empty account holder name, answered with `API_VALIDATION_ERROR` and a per-field `errors` array | A submission sent straight to the disbursement API with the holder name omitted, in the gateway's test environment |

## What the captures establish

- A top-up callback is flat: `id`, `external_id`, `status`, `amount`, `currency`.
  The settlement means are carried in `paid_amount`, and `payment_method` and
  `payment_channel` name the channel as two different values (`QR_CODE` and
  `QRIS`), so neither may be used as a synonym for the other.
- A payout callback also arrives flat, and its two identifiers are different
  things. `id` is the gateway's own payout identifier, which the platform stores
  as the withdrawal's provider reference and which a callback must therefore be
  matched on. `external_id` echoes the reference the platform minted for the
  payout. A parser that reads the anchor from `external_id` searches the stored
  column for the wrong string and never matches a real payout.
- A bank transfer top-up is still an invoice callback. Banking vocabulary in the
  body is not a signal that money is leaving the platform.
- A payout callback in the newer event form is nested, names the money as
  `source_amount` and `source_currency` inside `data`, and identifies the payout
  through `data.payout_id` because there is no top-level `id`; the platform's own
  reference is echoed in `data.reference_id`.
- A refusal is a `400` whose body is `error_code` plus `message`, and the codes the
  gateway uses — `BANK_CODE_NOT_SUPPORTED_ERROR`, `API_VALIDATION_ERROR` — are its
  own, not the reasons this platform declares to its clients. That is why the
  adapter maps a refusal onto a declared reason and keeps the gateway's sentence in
  the detail beside it. The validation body also carries an `errors` array with one
  entry per offending field; nothing downstream reads it, because the reason and the
  sentence are enough to act on.
- A payout to an account number shorter than the platform's own rule was **accepted**
  by the gateway, not refused. The length rule is therefore this platform's, and a
  refusal cannot be assumed just because a destination looks wrong.
- Every delivery carried `x-callback-token` and `webhook-id` headers. The
  verification token is the header this application checks; `webhook-id` is not
  used, because the body already carries the event identifier. Only the header
  names are recorded here; the values are not, because the token authenticates
  the sender.

## Not stored here

Header values. A callback token authenticates the sender, so keeping one in the
repository would be the same mistake as keeping an API key. Only the header names
are recorded above.