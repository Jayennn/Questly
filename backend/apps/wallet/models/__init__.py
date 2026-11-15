"""The ledger, and the money that moves through it.

Money is not stored as a balance anywhere. Every movement is an entry, and a
balance is the sum of the entries against an account. That is deliberate: a
stored balance cannot express a hold, and an imbalance between what was debited
and what was credited becomes invisible the moment the number is kept in a
column.

One module per concept, re-exported here because `apps.wallet.models` is the name
Django, the migrations and every caller already use. The split is for navigation;
the import path stays.

- `wallet` — `Wallet` and the ledger account that holds a balance.
- `ledger` — the journal: `LedgerTransaction` and its `LedgerEntry` lines.
- `escrow` — the hold a published quest places on the Quest Giver's money.
- `topup` — money in, through the gateway.
- `bank_account` — a destination the user saved.
- `withdrawal` — money out, to a saved destination.

`TopUp` sits beside the ledger rather than inside it: it records a request to the
payment gateway and the gateway's answer. The money itself only appears in the
ledger once the gateway says it settled, so a top-up that was never paid leaves
no trace on any balance.

`BankAccount` and `Withdrawal` are the same shape of thing in the other direction:
a saved destination is an input, and a payout is a record. The payout copies the
destination rather than pointing at it, because history must not change when the
saved account does.
"""

from .bank_account import BankAccount
from .escrow import EscrowHold
from .ledger import LedgerEntry, LedgerTransaction, signed_amount
from .topup import TopUp
from .wallet import LedgerAccount, Wallet
from .withdrawal import Withdrawal

__all__ = [
    "BankAccount",
    "EscrowHold",
    "LedgerAccount",
    "LedgerEntry",
    "LedgerTransaction",
    "TopUp",
    "Wallet",
    "Withdrawal",
    "signed_amount",
]
