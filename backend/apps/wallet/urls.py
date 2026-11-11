from django.urls import path

from apps.wallet import views

urlpatterns = [
    path("wallet/", views.index, name="wallet"),
    path("wallet/transactions/", views.transactions, name="wallet-statement"),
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
]
