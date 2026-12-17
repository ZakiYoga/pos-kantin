from rest_framework.exceptions import ValidationError
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.accounts.permissions import IsTablet
from apps.app_settings.services import single_tablet_mode

from . import services
from .serializers import ScanSerializer, SignSerializer, TabletQueueItemSerializer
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


class TabletScanView(APIView):
    permission_classes = [IsTablet]

    def post(self, request):
        serializer = ScanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            tx = services.tablet_scan(serializer.validated_data["code"], request.user)
        except services.TransactionError as exc:
            raise ValidationError({"detail": exc.tablet_message})
        participant = tx.participants.select_related("employee").first()
        return Response(
            {
                "name": participant.employee.name,
                "status": tx.status,
                "shown": tx.tablet_shown_at is not None,
            }
        )


class TabletStateView(APIView):
    permission_classes = [IsTablet]

    def get(self, request):
        tx, participant = services.tablet_state()
        if tx is None or participant is None:
            return Response({"mode": "scan"})
        return Response(
            {"mode": "sign", "participant": TabletQueueItemSerializer(participant, context={}).data}
        )


class TabletSignView(APIView):
    permission_classes = [CanSign]

    def post(self, request, pk):
        serializer = SignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tx = _run(services.sign_participant, pk, serializer.validated_data["signature"], request.user)
        return Response({"participant_id": pk, "transaction_id": tx.pk, "transaction_status": tx.status})
