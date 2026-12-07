from django.urls import path

from .views import DetailReportView, JatahReportView, SummaryReportView

urlpatterns = [
    path("jatah/", JatahReportView.as_view(), name="report-jatah"),
    path("detail/", DetailReportView.as_view(), name="report-detail"),
    path("ringkasan/", SummaryReportView.as_view(), name="report-summary"),
]
