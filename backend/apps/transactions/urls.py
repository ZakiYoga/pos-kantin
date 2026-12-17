from django.urls import path

from .views import (
    KasirConfigView,
    LookupView,
    MergeView,
    NonKaryawanView,
    QueueView,
    ScanView,
    TambahanView,
    TransactionCancelView,
    TransactionCreateView,
    TransactionDetailView,
    TransactionHistoryView,
    TransactionItemsView,
    TransactionSendView,
    TransactionShowView,
    TransactionVoidView,
)

urlpatterns = [
    path("", TransactionCreateView.as_view(), name="transaction-create"),
    path("config/", KasirConfigView.as_view(), name="kasir-config"),
    path("scan/", ScanView.as_view(), name="transaction-scan"),
    path("queue/", QueueView.as_view(), name="transaction-queue"),
    path("merge/", MergeView.as_view(), name="transaction-merge"),
    path("tambahan/", TambahanView.as_view(), name="transaction-tambahan"),
    path("non-karyawan/", NonKaryawanView.as_view(), name="transaction-non-karyawan"),
    path("history/", TransactionHistoryView.as_view(), name="transaction-history"),
    path("<int:pk>/", TransactionDetailView.as_view(), name="transaction-detail"),
    path("<int:pk>/items/", TransactionItemsView.as_view(), name="transaction-items"),
    path("<int:pk>/send/", TransactionSendView.as_view(), name="transaction-send"),
    path("<int:pk>/show/", TransactionShowView.as_view(), name="transaction-show"),
    path("<int:pk>/cancel/", TransactionCancelView.as_view(), name="transaction-cancel"),
    path("<int:pk>/void/", TransactionVoidView.as_view(), name="transaction-void"),
    path("lookup/", LookupView.as_view(), name="transaction-lookup"),
]
