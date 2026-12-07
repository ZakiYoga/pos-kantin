from django.urls import path

from .views import (
    KasirConfigView,
    ScanView,
    TransactionCancelView,
    TransactionCreateView,
    TransactionDetailView,
    TransactionHistoryView,
    TransactionVoidView,
)

urlpatterns = [
    path("", TransactionCreateView.as_view(), name="transaction-create"),
    path("config/", KasirConfigView.as_view(), name="kasir-config"),
    path("scan/", ScanView.as_view(), name="transaction-scan"),
    path("history/", TransactionHistoryView.as_view(), name="transaction-history"),
    path("<int:pk>/", TransactionDetailView.as_view(), name="transaction-detail"),
    path("<int:pk>/cancel/", TransactionCancelView.as_view(), name="transaction-cancel"),
    path("<int:pk>/void/", TransactionVoidView.as_view(), name="transaction-void"),
]
