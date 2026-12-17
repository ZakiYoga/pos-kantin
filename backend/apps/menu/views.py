from django.db import transaction
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.accounts.permissions import IsSuperAdminOrPetugas

from . import services
from .models import Category, MenuItem
from .serializers import MenuItemSerializer


class MenuItemViewSet(viewsets.ModelViewSet):
    permission_classes = [IsSuperAdminOrPetugas]
    serializer_class = MenuItemSerializer

    def get_queryset(self):
        qs = MenuItem.objects.all()
        params = self.request.query_params
        search = params.get("search", "").strip()
        if search:
            qs = qs.filter(name__icontains=search)
        if params.get("category") in Category.values:
            qs = qs.filter(category=params["category"])
        is_active = {"true": True, "false": False}.get(params.get("is_active"))
        if is_active is not None:
            qs = qs.filter(is_active=is_active)
        return qs

    @action(detail=False, methods=["post"])
    def reorder(self, request):
        ids = request.data.get("ids")
        if not isinstance(ids, list) or not all(type(i) is int for i in ids):
            raise ValidationError({"detail": "Daftar urutan tidak valid."})
        services.reorder_menu(ids)
        return Response(status=204)

    def perform_update(self, serializer):
        with transaction.atomic():
            old_price = serializer.instance.price
            item = serializer.save()
            services.record_price_change(item, old_price, self.request.user)

    def perform_destroy(self, instance):
        # Tidak dihapus permanen agar riwayat transaksi tetap utuh
        instance.is_active = False
        instance.save(update_fields=["is_active"])