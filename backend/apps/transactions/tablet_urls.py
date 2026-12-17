from django.urls import path

from .tablet_views import TabletScanView, TabletSignView, TabletStateView

urlpatterns = [
    path("scan/", TabletScanView.as_view(), name="tablet-scan"),
    path("state/", TabletStateView.as_view(), name="tablet-state"),
    path("participants/<int:pk>/sign/", TabletSignView.as_view(), name="tablet-sign"),
]
