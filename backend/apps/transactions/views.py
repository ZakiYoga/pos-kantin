from datetime import date

from django.core.exceptions import ObjectDoesNotExist
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsSuperAdmin, IsSuperAdminOrPetugas
from apps.accounts.models import Role
from apps.app_settings.services import auto_logout_minutes, single_tablet_mode

from . import services
from .models import Transaction
from .serializers import (
    CancelSerializer,
    CreateTransactionSerializer,
    ScanSerializer,
    TransactionSerializer,
    VoidSerializer,
)


def _fetch(pk):
    qs = Transaction.objects.select_related("shift", "petugas").prefetch_related("items", "participants__employee")
    try:
        return qs.get(pk=pk)
    except Transaction.DoesNotExist:
        raise NotFound("Transaksi tidak ditemukan.")


def _run(func, *args):
    """Jalankan service dan ubah TransactionError menjadi respons 400 dengan pesan yang jelas."""
    try:
        return func(*args)
    except services.TransactionForbidden as exc:
        raise PermissionDenied(str(exc))
    except services.TransactionError as exc:
        raise ValidationError({"detail": str(exc)})
    except ObjectDoesNotExist:
        raise NotFound("Data tidak ditemukan.")


class KasirConfigView(APIView):
    """Pengaturan yang dibutuhkan layar kasir (petugas tidak boleh membaca /api/settings/)."""

    permission_classes = [IsSuperAdminOrPetugas]

    def get(self, request):
        return Response({"single_tablet_mode": single_tablet_mode(), "auto_logout_minutes": auto_logout_minutes()})


class ScanView(APIView):
    permission_classes = [IsSuperAdminOrPetugas]

    def post(self, request):
        serializer = ScanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        employee, allowance = _run(services.scan, serializer.validated_data["code"])
        return Response(
            {
                "employee": {
                    "id": employee.pk,
                    "nik": employee.nik,
                    "name": employee.name,
                    "position_name": employee.position.name,
                    "shift_name": employee.shift.name,
                },
                "allowance": allowance,
            }
        )


class TransactionCreateView(APIView):
    permission_classes = [IsSuperAdminOrPetugas]

    def post(self, request):
        serializer = CreateTransactionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        tx = _run(
            services.create_transaction,
            request.user,
            [(i["menu"], i["qty"]) for i in data["items"]],
            data["codes"],
            data["staple_only"],
        )
        return Response(TransactionSerializer(_fetch(tx.pk)).data, status=status.HTTP_201_CREATED)


class TransactionDetailView(APIView):
    permission_classes = [IsSuperAdminOrPetugas]

    def get(self, request, pk):
        services.expire_stale()
        return Response(TransactionSerializer(_fetch(pk)).data)


class TransactionCancelView(APIView):
    permission_classes = [IsSuperAdminOrPetugas]

    def post(self, request, pk):
        serializer = CancelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        _run(services.cancel_transaction, pk, request.user, serializer.validated_data.get("reason", ""))
        return Response(TransactionSerializer(_fetch(pk)).data)


class TransactionVoidView(APIView):
    permission_classes = [IsSuperAdmin]

    def post(self, request, pk):
        serializer = VoidSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        _run(services.void_transaction, pk, serializer.validated_data["reason"], request.user)
        return Response(TransactionSerializer(_fetch(pk)).data)


class HistoryPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class TransactionHistoryView(ListAPIView):
    """Riwayat transaksi satu tanggal bisnis. Petugas hanya hari ini; super_admin boleh memilih tanggal (?date=)."""

    permission_classes = [IsSuperAdminOrPetugas]
    serializer_class = TransactionSerializer
    pagination_class = HistoryPagination

    def get_queryset(self):
        services.expire_stale()
        today = services.get_business_date()
        day = today
        raw = self.request.query_params.get("date")
        if raw and self.request.user.role == Role.SUPER_ADMIN:
            try:
                day = date.fromisoformat(raw)
            except ValueError:
                raise ValidationError({"detail": "Tanggal tidak valid. Gunakan format YYYY-MM-DD."})
        qs = (
            Transaction.objects.filter(business_date=day)
            .select_related("shift", "petugas")
            .prefetch_related("items", "participants__employee")
        )
        if self.request.query_params.get("status") in Transaction.Status.values:
            qs = qs.filter(status=self.request.query_params["status"])
        return qs
