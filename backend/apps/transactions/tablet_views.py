from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.accounts.permissions import IsTablet
from apps.app_settings.services import single_tablet_mode

from . import services
from .models import Transaction, TransactionParticipant
from .serializers import SignSerializer, TabletQueueItemSerializer
from .views import _run


class CanSign(BasePermission):
    """Akun tablet selalu boleh. Petugas/super_admin hanya jika mode satu tablet aktif."""

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if user.role == Role.TABLET:
            return True
        return user.role in (Role.SUPER_ADMIN, Role.PETUGAS_KANTIN) and single_tablet_mode()


class TabletQueueView(APIView):
    """Antrean tanda tangan: pemilik barcode yang belum menandatangani, urut waktu transaksi."""

    permission_classes = [IsTablet]

    def get(self, request):
        services.expire_stale()
        queue = (
            TransactionParticipant.objects.filter(
                is_active=True, signed_at__isnull=True, transaction__status=Transaction.Status.MENUNGGU_TTD
            )
            .select_related("employee", "transaction")
            .prefetch_related("transaction__items", "transaction__participants__employee")
            .order_by("transaction__created_at", "id")
        )
        return Response({"results": TabletQueueItemSerializer(queue, many=True).data})


class TabletSignView(APIView):
    permission_classes = [CanSign]

    def post(self, request, pk):
        serializer = SignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tx = _run(services.sign_participant, pk, serializer.validated_data["signature"], request.user)
        return Response({"participant_id": pk, "transaction_id": tx.pk, "transaction_status": tx.status})
