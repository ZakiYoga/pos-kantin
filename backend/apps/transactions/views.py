from datetime import date

from django.core.exceptions import ObjectDoesNotExist
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.accounts.permissions import IsSuperAdmin, IsSuperAdminOrPetugas
from apps.app_settings.services import auto_logout_minutes, box_shift_ids, get_daily_allowance, single_tablet_mode, signature_required

from . import services
from .models import Transaction
from .serializers import (
    CancelSerializer,
    CreateTransactionSerializer,
    ItemsSerializer,
    MergeSerializer,
    NonKaryawanSerializer,
    ScanSerializer,
    SendSerializer,
    TambahanSerializer,
    TransactionSerializer,
    VoidSerializer,
)


def _qs():
    return Transaction.objects.select_related("shift", "petugas").prefetch_related(
        "items", "participants__employee__position"
    )


def _fetch(pk):
    try:
        return _qs().get(pk=pk)
    except Transaction.DoesNotExist:
        raise NotFound("Transaksi tidak ditemukan.")


def _out(pk):
    return TransactionSerializer(_fetch(pk), context={}).data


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


def _items(data):
    return [(i["menu"], i["qty"]) for i in data["items"]]


class KasirConfigView(APIView):
    """Pengaturan yang dibutuhkan layar kasir (petugas tidak boleh membaca /api/settings/)."""

    permission_classes = [IsSuperAdminOrPetugas]

    def get(self, request):
        return Response(
            {
                "single_tablet_mode": single_tablet_mode(),
                "auto_logout_minutes": auto_logout_minutes(),
                "daily_allowance": get_daily_allowance(),  # perkiraan jatah sebelum kartu dipindai
                "require_signature": signature_required(),
            }
        )


class ScanView(APIView):
    """Scan di kasir: jenis transaksi ditentukan otomatis (draft baru, revisi yang ada, atau tambahan)."""

    permission_classes = [IsSuperAdminOrPetugas]

    def post(self, request):
        serializer = ScanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        kind, employee, tx, created = _run(services.kasir_scan, serializer.validated_data["code"], request.user)
        return Response(
            {
                "kind": kind,
                "created": created,
                "employee": {
                    "id": employee.pk,
                    "nip": employee.nip,
                    "name": employee.name,
                    "position_name": employee.position.name,
                    "shift_name": employee.shift.name,
                    "is_box_shift": employee.shift_id in box_shift_ids(),
                },
                "transaction": _out(tx.pk),
            }
        )


class TransactionCreateView(APIView):
    """Pintasan satu langkah (alur lama) untuk karyawan yang belum punya transaksi jatah hari ini."""

    permission_classes = [IsSuperAdminOrPetugas]

    def post(self, request):
        serializer = CreateTransactionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        tx = _run(services.create_transaction, request.user, _items(data), data["codes"], data["show"])
        return Response(_out(tx.pk), status=status.HTTP_201_CREATED)


class QueueView(APIView):
    """Antrean kasir: draft, daftar tunggu, dan yang sedang tampil di tablet."""

    permission_classes = [IsSuperAdminOrPetugas]

    def get(self, request):
        services.expire_stale()
        queue = services.kasir_queue()
        ctx = {"daily_allowance": get_daily_allowance()}

        def one(tx):
            return TransactionSerializer(tx, context=ctx).data

        return Response(
            {
                "drafts": [one(t) for t in queue["drafts"]],
                "waiting": [one(t) for t in queue["waiting"]],
                "shown": one(queue["shown"]) if queue["shown"] else None,
                "waiting_people": sum(len(t.participants.all()) for t in queue["drafts"]),
            }
        )


class TransactionDetailView(APIView):
    permission_classes = [IsSuperAdminOrPetugas]

    def get(self, request, pk):
        services.expire_stale()
        return Response(_out(pk))


class TransactionItemsView(APIView):
    permission_classes = [IsSuperAdminOrPetugas]

    def put(self, request, pk):
        serializer = ItemsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        _run(services.set_items, pk, _items(serializer.validated_data), request.user)
        return Response(_out(pk))


class TransactionSendView(APIView):
    permission_classes = [IsSuperAdminOrPetugas]

    def post(self, request, pk):
        serializer = SendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        _run(services.send_to_sign, pk, request.user, serializer.validated_data["show"])
        return Response(_out(pk))


class TransactionShowView(APIView):
    permission_classes = [IsSuperAdminOrPetugas]

    def post(self, request, pk):
        _run(services.show_on_tablet, pk, request.user)
        return Response(_out(pk))


class MergeView(APIView):
    permission_classes = [IsSuperAdminOrPetugas]

    def post(self, request):
        serializer = MergeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tx = _run(services.merge_drafts, serializer.validated_data["ids"], request.user)
        return Response(_out(tx.pk))


class TambahanView(APIView):
    permission_classes = [IsSuperAdminOrPetugas]

    def post(self, request):
        serializer = TambahanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        tx = _run(services.create_tambahan, request.user, data["related"], _items(data))
        return Response(_out(tx.pk), status=status.HTTP_201_CREATED)


class NonKaryawanView(APIView):
    permission_classes = [IsSuperAdminOrPetugas]

    def post(self, request):
        serializer = NonKaryawanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        tx = _run(services.create_non_karyawan, request.user, _items(data), data["buyer_type"])
        return Response(_out(tx.pk), status=status.HTTP_201_CREATED)


class TransactionCancelView(APIView):
    permission_classes = [IsSuperAdminOrPetugas]

    def post(self, request, pk):
        serializer = CancelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        _run(services.cancel_transaction, pk, request.user, serializer.validated_data.get("reason", ""))
        return Response(_out(pk))


class TransactionVoidView(APIView):
    permission_classes = [IsSuperAdmin]

    def post(self, request, pk):
        serializer = VoidSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        _run(services.void_transaction, pk, serializer.validated_data["reason"], request.user)
        return Response(_out(pk))


class HistoryPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class TransactionHistoryView(ListAPIView):
    """Riwayat transaksi satu tanggal bisnis. Petugas hanya hari ini; super_admin boleh memilih tanggal (?date=)."""

    permission_classes = [IsSuperAdminOrPetugas]
    serializer_class = TransactionSerializer
    pagination_class = HistoryPagination

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "daily_allowance": get_daily_allowance()}

    def get_queryset(self):
        services.expire_stale()
        day = services.get_business_date()
        raw = self.request.query_params.get("date")
        if raw and self.request.user.role == Role.SUPER_ADMIN:
            try:
                day = date.fromisoformat(raw)
            except ValueError:
                raise ValidationError({"detail": "Tanggal tidak valid. Gunakan format YYYY-MM-DD."})
        qs = _qs().filter(business_date=day)
        if self.request.query_params.get("status") in Transaction.Status.values:
            qs = qs.filter(status=self.request.query_params["status"])
        if self.request.query_params.get("kind") in Transaction.Kind.values:
            qs = qs.filter(kind=self.request.query_params["kind"])
        return qs


class LookupView(APIView):
    permission_classes = [IsSuperAdminOrPetugas]

    def post(self, request):
        serializer = ScanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        employee, allowance = _run(services.kasir_lookup, serializer.validated_data["code"])
        return Response({
            "employee": {
                "id": employee.pk,
                "nip": employee.nip,
                "name": employee.name,
                "position_name": employee.position.name,
                "shift_name": employee.shift.name,
            },
            "allowance": allowance,
        })