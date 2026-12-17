from rest_framework import serializers

from apps.app_settings.services import get_daily_allowance

from .models import Transaction, TransactionItem, TransactionParticipant
from .services import MAX_BARCODES, MAX_QTY


def _allowance_of(participants, context):
    """Jumlah jatah tersedia dari partisipan yang menghitung jatah (nominal jabatan jika ada, selain itu jatah global)."""
    if "daily_allowance" not in context:
        context["daily_allowance"] = get_daily_allowance()
    total = 0
    for p in participants:
        if p.counts_allowance:
            own = p.employee.position.allowance_amount
            total += own if own is not None else context["daily_allowance"]
    return total


class ScanSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=64, error_messages={"blank": "Kode barcode kosong.", "required": "Kode barcode kosong."})


class CartItemSerializer(serializers.Serializer):
    menu = serializers.IntegerField()
    qty = serializers.IntegerField(min_value=1, max_value=MAX_QTY)


class CreateTransactionSerializer(serializers.Serializer):
    items = CartItemSerializer(many=True, allow_empty=True)
    show = serializers.BooleanField(required=False, default=True)  # False: mode satu tablet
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


class ItemsSerializer(serializers.Serializer):
    items = CartItemSerializer(many=True, allow_empty=True)


class SendSerializer(serializers.Serializer):
    show = serializers.BooleanField(required=False, default=True)  # False: mode satu tablet


class MergeSerializer(serializers.Serializer):
    ids = serializers.ListField(
        child=serializers.IntegerField(),
        min_length=2,
        max_length=2,
        error_messages={"min_length": "Pilih tepat dua draft.", "max_length": "Pilih tepat dua draft."},
    )


class TambahanSerializer(serializers.Serializer):
    related = serializers.IntegerField()  # id transaksi jatah yang sudah selesai
    items = CartItemSerializer(many=True, allow_empty=True)


class NonKaryawanSerializer(serializers.Serializer):
    items = CartItemSerializer(many=True, allow_empty=True)


class CancelSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True)


class VoidSerializer(serializers.Serializer):
    reason = serializers.CharField(
        max_length=255, error_messages={"blank": "Alasan wajib diisi.", "required": "Alasan wajib diisi."}
    )


class ItemOutSerializer(serializers.ModelSerializer):
    menu = serializers.IntegerField(source="menu_id", read_only=True)
    name = serializers.CharField(source="name_snapshot")
    price = serializers.IntegerField(source="price_snapshot")
    subtotal = serializers.IntegerField(read_only=True)

    class Meta:
        model = TransactionItem
        fields = ["id", "menu", "name", "price", "qty", "subtotal"]


class ParticipantOutSerializer(serializers.ModelSerializer):
    employee_id = serializers.IntegerField()
    nip = serializers.CharField(source="employee.nip")
    name = serializers.CharField(source="employee.name")
    signed = serializers.SerializerMethodField()

    class Meta:
        model = TransactionParticipant
        fields = ["id", "employee_id", "nip", "name", "allowance_used", "signed"]

    def get_signed(self, obj):
        return obj.signed_at is not None


class TransactionSerializer(serializers.ModelSerializer):
    shift_name = serializers.SerializerMethodField()
    petugas_name = serializers.CharField(source="petugas.display_name")
    items = ItemOutSerializer(many=True)
    participants = ParticipantOutSerializer(many=True)
    tablet_shown = serializers.SerializerMethodField()
    allowance = serializers.SerializerMethodField()

    class Meta:
        model = Transaction
        fields = [
            "id", "kind", "related_transaction", "business_date", "status", "shift_name", "total", "allowance_used",
            "kekurangan", "allowance", "tablet_shown", "created_at", "petugas_id", "petugas_name", "void_reason",
            "items", "participants",
        ]

    def get_shift_name(self, obj):
        return obj.shift.name if obj.shift_id else None

    def get_tablet_shown(self, obj):
        return obj.tablet_shown_at is not None

    def get_allowance(self, obj):
        """Jatah tersedia (gabungan semua pemilik barcode) untuk ringkasan kasir; 0 untuk tambahan dan non-karyawan.

        Sama dengan get_allowance() per karyawan, tanpa query tambahan per baris.
        """
        return _allowance_of(obj.participants.all(), self.context)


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
    nip = serializers.CharField(source="employee.nip")
    total = serializers.IntegerField(source="transaction.total")
    allowance_used = serializers.IntegerField(source="transaction.allowance_used")
    kekurangan = serializers.IntegerField(source="transaction.kekurangan")
    items = ItemOutSerializer(source="transaction.items", many=True)
    shared_with = serializers.SerializerMethodField()
    allowance = serializers.SerializerMethodField()

    class Meta:
        model = TransactionParticipant
        fields = ["id", "transaction_id", "name", "nip", "shared_with", "items", "total", "allowance_used", "kekurangan", "allowance"]

    def get_allowance(self, obj):
        """Jatah tersedia gabungan transaksi ini (untuk baris "Jatah hangus" di layar tanda tangan)."""
        return _allowance_of(obj.transaction.participants.all(), self.context)

    def get_shared_with(self, obj):
        return [p.employee.name for p in obj.transaction.participants.all() if p.pk != obj.pk and p.is_active]


class NonKaryawanSerializer(serializers.Serializer):
    items = CartItemSerializer(many=True, allow_empty=True)
    buyer_type = serializers.ChoiceField(
        choices=Transaction.BuyerType.choices,
        error_messages={"required": "Pilih pembeli: karyawan atau tamu."},
    )