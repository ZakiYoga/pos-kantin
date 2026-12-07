from datetime import date

from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsSuperAdmin

from .models import AuditLog
from .serializers import AuditLogSerializer
from .summaries import LABELS


class AuditPagination(PageNumberPagination):
    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100


def _date(params, name):
    value = params.get(name)
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValidationError({"detail": "Tanggal tidak valid. Gunakan format YYYY-MM-DD."})


class AuditLogListView(ListAPIView):
    """Log aktivitas, terbaru di atas. Hanya super_admin."""

    permission_classes = [IsSuperAdmin]
    serializer_class = AuditLogSerializer
    pagination_class = AuditPagination

    def get_queryset(self):
        qs = AuditLog.objects.select_related("user")
        params = self.request.query_params
        if params.get("action") in LABELS:
            qs = qs.filter(action=params["action"])
        if params.get("user", "").isdigit():
            qs = qs.filter(user_id=int(params["user"]))
        start, end = _date(params, "date_from"), _date(params, "date_to")
        if start:
            qs = qs.filter(created_at__date__gte=start)  # tanggal lokal Asia/Jakarta
        if end:
            qs = qs.filter(created_at__date__lte=end)
        return qs


class AuditActionsView(APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        return Response([{"value": k, "label": v} for k, v in LABELS.items()])
