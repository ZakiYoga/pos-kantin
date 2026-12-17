from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsSuperAdmin

from . import services
from .serializers import BoolSettingUpdateSerializer, IdsSettingUpdateSerializer, int_serializer


class SettingListView(APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        return Response(services.list_settings())


class SettingDetailView(APIView):
    permission_classes = [IsSuperAdmin]

    def patch(self, request, key):
        try:
            definition = services.definition(key)
        except services.UnknownSetting:
            raise NotFound("Pengaturan tidak ditemukan.")
        kind = definition.get("type")
        if kind == "bool":
            serializer_class = BoolSettingUpdateSerializer
        elif kind == "ids":
            serializer_class = IdsSettingUpdateSerializer
        else:
            serializer_class = int_serializer(definition)
        serializer = serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.update_setting(key, serializer.validated_data["value"], request.user)
        item = next(s for s in services.list_settings() if s["key"] == key)
        return Response(item)