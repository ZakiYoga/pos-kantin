from rest_framework import serializers

from .models import Transaction, TransactionItem, TransactionParticipant
from .services import MAX_BARCODES, MAX_QTY


class ScanSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=64, error_messages={"blank": "Kode barcode kosong.", "required": "Kode barcode kosong."})


class CartItemSerializer(serializers.Serializer):
    menu = serializers.IntegerField()
    qty = serializers.IntegerField(min_value=1, max_value=MAX_QTY)


class CreateTransactionSerializer(serializers.Serializer):
    items = CartItemSerializer(many=True, allow_empty=True)
    # Wajib true jika items kosong: petugas sudah mengonfirmasi karyawan hanya mengambil nasi dan sayur
    staple_only = serializers.BooleanField(required=False, default=False)
    codes = serializers.ListField(
        child=serializers.CharField(max_length=64),
        min_length=1,
        max_length=MAX_BARCODES,
        error_messages={
            "empty": "Scan kartu karyawan terlebih dahulu.",
            "min_length": "Scan kartu karyawan terlebih dahulu.",
            "max_length": f"Maksimal {MAX_BARCODES} barcode per transaksi.",
        },
    )


class CancelSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True)


class VoidSerializer(serializers.Serializer):
    reason = serializers.CharField(
        max_length=255, error_messages={"blank": "Alasan wajib diisi.", "required": "Alasan wajib diisi."}
    )


class ItemOutSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="name_snapshot")
    price = serializers.IntegerField(source="price_snapshot")
    subtotal = serializers.IntegerField(read_only=True)

    class Meta:
        model = TransactionItem
        fields = ["id", "name", "price", "qty", "subtotal"]


class ParticipantOutSerializer(serializers.ModelSerializer):
    employee_id = serializers.IntegerField()
    nik = serializers.CharField(source="employee.nik")
    name = serializers.CharField(source="employee.name")
    signed = serializers.SerializerMethodField()

    class Meta:
        model = TransactionParticipant
        fields = ["id", "employee_id", "nik", "name", "jatah_dipakai", "signed"]

    def get_signed(self, obj):
        return obj.signed_at is not None


class TransactionSerializer(serializers.ModelSerializer):
    shift_name = serializers.CharField(source="shift.name")
    petugas_name = serializers.CharField(source="petugas.display_name")
    items = ItemOutSerializer(many=True)
    participants = ParticipantOutSerializer(many=True)

    class Meta:
        model = Transaction
        fields = [
            "id", "business_date", "status", "shift_name", "total", "jatah_dipakai", "kekurangan",
            "created_at", "petugas_id", "petugas_name", "void_reason", "items", "participants",
        ]


class SignSerializer(serializers.Serializer):
    signature = serializers.CharField(
        max_length=450_000,
        error_messages={
            "blank": "Tanda tangan kosong.",
            "required": "Tanda tangan kosong.",
            "max_length": "Gambar tanda tangan terlalu besar.",
        },
    )


class TabletQueueItemSerializer(serializers.ModelSerializer):
    """Satu pemilik barcode yang menunggu tanda tangan beserta ringkasan transaksinya."""

    transaction_id = serializers.IntegerField()
    name = serializers.CharField(source="employee.name")
    nik = serializers.CharField(source="employee.nik")
    total = serializers.IntegerField(source="transaction.total")
    jatah = serializers.IntegerField(source="transaction.jatah_dipakai")
    kekurangan = serializers.IntegerField(source="transaction.kekurangan")
    items = ItemOutSerializer(source="transaction.items", many=True)
    shared_with = serializers.SerializerMethodField()

    class Meta:
        model = TransactionParticipant
        fields = ["id", "transaction_id", "name", "nik", "shared_with", "items", "total", "jatah", "kekurangan"]

    def get_shared_with(self, obj):
        return [p.employee.name for p in obj.transaction.participants.all() if p.pk != obj.pk and p.is_active]
