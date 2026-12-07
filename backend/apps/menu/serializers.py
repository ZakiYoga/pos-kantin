from rest_framework import serializers

from .models import MenuItem
from .services import next_sort_order

MAX_PRICE = 1_000_000  # batas wajar agar salah ketik nol tidak lolos


class MenuItemSerializer(serializers.ModelSerializer):
    price = serializers.IntegerField(
        min_value=1,
        max_value=MAX_PRICE,
        error_messages={
            "invalid": "Harga harus berupa angka bulat.",
            "required": "Harga wajib diisi.",
            "min_value": "Harga minimal Rp 1.",
            "max_value": "Harga maksimal Rp 1.000.000.",
        },
    )
    sort_order = serializers.IntegerField(min_value=0, required=False)

    class Meta:
        model = MenuItem
        fields = ["id", "name", "category", "price", "is_active", "sort_order"]
        extra_kwargs = {"category": {"error_messages": {"invalid_choice": "Kategori tidak valid."}}}

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Nama menu wajib diisi.")
        clash = MenuItem.objects.filter(name__iexact=value)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError("Nama menu sudah ada.")
        return value

    def create(self, validated_data):
        validated_data.setdefault("sort_order", next_sort_order())
        return super().create(validated_data)
