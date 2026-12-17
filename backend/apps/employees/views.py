from django.db.models import Q
from django.http import HttpResponse
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from apps.accounts.permissions import IsSuperAdmin, IsSuperAdminOrPetugas

from apps.audit import services as audit

from . import importer
from .models import Employee, Position, Shift
from .serializers import EmployeeSerializer, PositionSerializer, ShiftSerializer

MAX_UPLOAD_BYTES = 2 * 1024 * 1024


def _bool_param(request, name):
    value = request.query_params.get(name)
    return {"true": True, "false": False}.get(value)


class SoftDeleteMixin:
    """DELETE = nonaktifkan, data tidak dihapus permanen."""

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=["is_active"])


class EmployeePagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class ShiftViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """Daftar shift boleh dibaca petugas (filter laporan); hanya super_admin yang mengubah jam operasional."""

    serializer_class = ShiftSerializer
    queryset = Shift.objects.all()
    http_method_names = ["get", "patch", "head", "options"]

    def get_permissions(self):
        return [IsSuperAdmin()] if self.action == "partial_update" else [IsSuperAdminOrPetugas()]

def perform_update(self, serializer):
    shift = serializer.instance
    old = f"{shift.start_time:%H:%M}-{shift.end_time:%H:%M}"
    old_active = shift.is_active
    shift = serializer.save()
    new = f"{shift.start_time:%H:%M}-{shift.end_time:%H:%M}"
    detail = {"name": shift.name}
    if old != new:
        detail.update(old=old, new=new)
    if old_active != shift.is_active:
        detail.update(old_active=old_active, new_active=shift.is_active)
    if len(detail) > 1:
        audit.record(self.request.user, audit.SHIFT_UPDATE, obj=shift, detail=detail)


class PositionViewSet(SoftDeleteMixin, viewsets.ModelViewSet):
    permission_classes = [IsSuperAdmin]
    serializer_class = PositionSerializer

    def get_queryset(self):
        qs = Position.objects.all()
        is_active = _bool_param(self.request, "is_active")
        return qs if is_active is None else qs.filter(is_active=is_active)


class EmployeeViewSet(SoftDeleteMixin, viewsets.ModelViewSet):
    permission_classes = [IsSuperAdmin]
    serializer_class = EmployeeSerializer
    pagination_class = EmployeePagination

    def get_queryset(self):
        qs = Employee.objects.select_related("position", "shift")
        params = self.request.query_params
        search = params.get("search", "").strip()
        if search:
            qs = qs.filter(Q(name__icontains=search) | Q(nip__icontains=search))
        if params.get("shift", "").isdigit():
            qs = qs.filter(shift_id=int(params["shift"]))
        is_active = _bool_param(self.request, "is_active")
        if is_active is not None:
            qs = qs.filter(is_active=is_active)
        return qs

    @action(detail=False, methods=["get"], url_path="import-template")
    def import_template(self, request):
        response = HttpResponse(
            importer.build_template(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="template-karyawan.xlsx"'
        return response

    @action(detail=False, methods=["post"], url_path="import", parser_classes=[MultiPartParser])
    def import_excel(self, request):
        file = request.FILES.get("file")
        if not file:
            raise ValidationError({"file": "Pilih file Excel (.xlsx) terlebih dahulu."})
        if not file.name.lower().endswith(".xlsx"):
            raise ValidationError({"file": "Format file harus .xlsx."})
        if file.size > MAX_UPLOAD_BYTES:
            raise ValidationError({"file": "Ukuran file maksimal 2 MB."})
        try:
            result = importer.import_employees(file, request.user)
        except importer.ImportFileError as exc:
            raise ValidationError({"file": str(exc)})
        return Response(result)
