from django.urls import path

from apps.wallet import views

urlpatterns = [
    path("wallet/", views.index, name="wallet"),
    path("wallet/transactions/", views.transactions, name="wallet-statement"),
    # Top-ups
    path("wallet/top-ups/", views.create_top_up, name="wallet-top-up-create"),
    # Before the detail route in reading order, though the UUID converter would
    # not match "webhook" either way: a reader should not have to know that.
    path(
        "wallet/top-ups/webhook/",
        views.top_up_webhook,
        name="wallet-top-up-webhook",
    ),
    path(
        "wallet/top-ups/<uuid:top_up_id>/",
        views.top_up_detail,
        name="wallet-top-up-detail",
    ),
    path(
        "wallet/top-ups/<uuid:top_up_id>/simulate/",
        views.simulate_top_up,
        name="wallet-top-up-simulate",
    ),
    # Saved destinations. Before the withdrawals block because a withdrawal
    # points at one of these, so it reads in the order it is used.
    path("wallet/bank-accounts/", views.bank_accounts, name="wallet-bank-accounts"),
    path(
        "wallet/bank-accounts/<uuid:account_id>/",
        views.bank_account_detail,
        name="wallet-bank-account-detail",
    ),
    # Withdrawals. One path for the collection: `GET` lists the caller's, `POST`
    # requests a payout. The retry a client makes after losing the first response
    # has to land on the same address as the list it polls afterwards.
    path(
        "wallet/withdrawals/",
        views.withdrawals,
        name="wallet-withdrawals",
    ),
    path(
        "wallet/withdrawals/webhook/",
        views.withdrawal_webhook,
        name="wallet-withdrawal-webhook",
    ),
    path(
        "wallet/withdrawals/<uuid:withdrawal_id>/",
        views.withdrawal_detail,
        name="wallet-withdrawal-detail",
    ),
    path(
        "wallet/withdrawals/<uuid:withdrawal_id>/simulate/",
        views.simulate_withdrawal,
        name="wallet-withdrawal-simulate",
    ),
    # Admin reads. Mounted beside the other admin surfaces, which live in their
    # own apps; the path is what keeps them unambiguous. Read-only: resolving an
    # unknown payout is a money movement with an evidence requirement, and no
    # route here performs one.
    path(
        "admin/withdrawals/",
        views.admin_withdrawals,
        name="admin-withdrawals",
    ),
]
