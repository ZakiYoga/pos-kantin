from django.urls import path

from .tablet_views import TabletQueueView, TabletSignView

urlpatterns = [
    path("queue/", TabletQueueView.as_view(), name="tablet-queue"),
    path("participants/<int:pk>/sign/", TabletSignView.as_view(), name="tablet-sign"),
]
