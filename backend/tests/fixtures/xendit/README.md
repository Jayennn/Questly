# Captured gateway payloads

These files are not written by hand. Each one is the body of a webhook the payment
gateway actually delivered, captured on 2026-10-29 from the gateway's test
environment. They are stored verbatim, formatting included, because the point is
to test against what arrived rather than against what we would have designed.

| File | What it is | How it was obtained |
|---|---|---|
| `invoice_paid.json` | A paid top-up invoice for Rp3,000,000, paid through QRIS, referencing an invoice this application created | The application created the invoice through its own live code path, the payment was simulated in the gateway's test mode, and the gateway delivered this body to a public request catcher |
| `invoice_paid_bank_transfer.json` | A paid invoice where the payer transferred through a bank, so the body carries `bank_code`, `adjusted_received_amount`, and `fees_paid_amount` | Produced by the gateway's own webhook test facility in the dashboard |
| `v3_payout_succeeded.json` | A successful payout in the newer event form: an `event` name plus a `data` object, with no top-level identifier | Produced by the gateway's own webhook test facility in the dashboard |

## What the captures establish

- A top-up callback is flat: `id`, `external_id`, `status`, `amount`, `currency`.
  The settlement means are carried in `paid_amount`, and `payment_method` and
  `payment_channel` name the channel as two different values (`QR_CODE` and
  `QRIS`), so neither may be used as a synonym for the other.
- A bank transfer top-up is still an invoice callback. Banking vocabulary in the
  body is not a signal that money is leaving the platform.
- A payout callback is nested, names the money as `source_amount` and
  `source_currency` inside `data`, and identifies itself through `data.payout_id`
  because there is no top-level `id`.
- Every delivery carried `x-callback-token` and `webhook-id` headers. The
  verification token is the header this application checks; `webhook-id` is not
  used, because the body already carries the event identifier.

## Not stored here

Header values. A callback token authenticates the sender, so keeping one in the
repository would be the same mistake as keeping an API key. Only the header names
are recorded above.