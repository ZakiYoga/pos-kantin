from django.db.models import Prefetch, Q
from django.http import HttpResponse
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsSuperAdmin
from apps.employees.models import Employee

from . import rendering, services
from .models import EmployeeBarcode
from .serializers import BarcodeEmployeeSerializer, PdfSerializer, ReissueSerializer


class BarcodePagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 500  # dipakai "pilih semua hasil" (maks. sama dengan batas cetak)


class BarcodeEmployeeList(ListAPIView):
    """Karyawan aktif beserta status barcode-nya."""

    permission_classes = [IsSuperAdmin]
    serializer_class = BarcodeEmployeeSerializer
    pagination_class = BarcodePagination

    def get_queryset(self):
        qs = (
            Employee.objects.filter(is_active=True)
            .select_related("position", "shift")
            .prefetch_related(
                Prefetch("barcodes", queryset=EmployeeBarcode.objects.filter(is_active=True), to_attr="active_barcodes")
            )
        )
        params = self.request.query_params
        search = params.get("search", "").strip()
        if search:
            qs = qs.filter(
                Q(name__icontains=search) | Q(nip__icontains=search) | Q(department__icontains=search)
            )
        if params.get("shift", "").isdigit():
            qs = qs.filter(shift_id=int(params["shift"]))
        if params.get("missing") == "true":
            qs = qs.exclude(barcodes__is_active=True)
        return qs


class GenerateMissingView(APIView):
    permission_classes = [IsSuperAdmin]

    def post(self, request):
        return Response({"created": services.generate_missing(request.user)})


class BarcodeSvgView(APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request, employee_id):
        barcode = services.active_barcode(employee_id)
        if not barcode:
            raise NotFound("Karyawan ini belum punya barcode.")
        response = HttpResponse(rendering.render_svg(barcode.code), content_type="image/svg+xml")
        response["Cache-Control"] = "no-store"
        return response


class ReissueView(APIView):
    permission_classes = [IsSuperAdmin]

    def post(self, request, employee_id):
        serializer = ReissueSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            barcode = services.reissue(employee_id, serializer.validated_data["reason"], request.user)
        except Employee.DoesNotExist:
            raise NotFound("Karyawan tidak ditemukan.")
        except services.BarcodeError as exc:
            raise ValidationError({"detail": str(exc)})
        return Response({"employee_id": employee_id, "issued_at": barcode.issued_at})


class PdfView(APIView):
    permission_classes = [IsSuperAdmin]

    def post(self, request):
        serializer = PdfSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ids = set(serializer.validated_data["employee_ids"])
        employees = Employee.objects.filter(pk__in=ids)
        barcodes = {
            b.employee_id: b.code for b in EmployeeBarcode.objects.filter(employee__in=employees, is_active=True)
        }
        if employees.count() != len(ids):
            raise ValidationError({"detail": "Sebagian karyawan tidak ditemukan."})
        without = [e for e in employees if e.pk not in barcodes]
        if without:
            names = ", ".join(e.name for e in without[:3]) + (" dan lainnya" if len(without) > 3 else "")
            raise ValidationError(
                {"detail": f"{len(without)} karyawan belum punya barcode ({names}). Buat barcode terlebih dahulu."}
            )
        items = [(e.name, e.nip, e.department, barcodes[e.pk]) for e in employees.order_by("name", "id")]
        pdf = rendering.render_cards_pdf(items, serializer.validated_data["layout"])
        response = HttpResponse(pdf, content_type="application/pdf")
        response["Content-Disposition"] = 'attachment; filename="kartu-barcode.pdf"'
        return response
