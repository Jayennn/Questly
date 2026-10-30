"""Wallet and payment gateway callback URL routes.

The project URL configuration mounts this module under the shared `/api/`
prefix, so the paths here are relative to it. All paths are published without
a trailing slash.
"""

from django.urls import path

from apps.wallet.views import (
    AdminWithdrawalQueueView,
    AdminWithdrawalReconcileView,
    PayoutWebhookView,
    TopUpCreateView,
    TopUpDetailView,
    TopUpWebhookView,
    WalletDetailView,
    WalletTransactionsView,
    WithdrawalListView,
    WithdrawCreateView,
)

app_name = "wallet"

urlpatterns = [
    path("wallet", WalletDetailView.as_view(), name="wallet-detail"),
    path("wallet/transactions", WalletTransactionsView.as_view(), name="wallet-transactions"),
    path("wallet/topup", TopUpCreateView.as_view(), name="wallet-topup-create"),
    path("wallet/topup/<str:payment_id>", TopUpDetailView.as_view(), name="wallet-topup-detail"),
    path("wallet/withdraw", WithdrawCreateView.as_view(), name="wallet-withdraw-create"),
    path("wallet/withdrawals", WithdrawalListView.as_view(), name="wallet-withdrawal-list"),
    path(
        "admin/withdrawals",
        AdminWithdrawalQueueView.as_view(),
        name="admin-withdrawal-queue",
    ),
    path(
        "admin/withdrawals/<uuid:withdrawal_id>/reconcile",
        AdminWithdrawalReconcileView.as_view(),
        name="admin-withdrawal-reconcile",
    ),
    path("payments/webhook", TopUpWebhookView.as_view(), name="top-up-webhook"),
    path("payments/payout-webhook", PayoutWebhookView.as_view(), name="payout-webhook"),
]
