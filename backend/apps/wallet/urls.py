from django.urls import path

from apps.wallet import views

urlpatterns = [
    path("wallet/", views.index, name="wallet"),
    path("wallet/transactions/", views.transactions, name="wallet-statement"),
]
