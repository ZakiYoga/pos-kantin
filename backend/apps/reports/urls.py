from django.urls import path

from .views import DetailReportView, AllowanceReportView, SummaryReportView

urlpatterns = [
    path("allowance/", AllowanceReportView.as_view(), name="report-allowance"),
    path("detail/", DetailReportView.as_view(), name="report-detail"),
    path("ringkasan/", SummaryReportView.as_view(), name="report-summary"),
]
