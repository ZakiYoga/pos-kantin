from django.urls import path

from .views import AuditActionsView, AuditLogListView

urlpatterns = [
    path("", AuditLogListView.as_view(), name="audit-list"),
    path("actions/", AuditActionsView.as_view(), name="audit-actions"),
]
