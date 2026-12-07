from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsSuperAdminOrPetugas

from .services import today_summary


class TodayView(APIView):
    permission_classes = [IsSuperAdminOrPetugas]

    def get(self, request):
        return Response(today_summary())
