from rest_framework import serializers

from apps.employees.models import Employee

from .rendering import LAYOUTS

MAX_PRINT = 500


class BarcodeEmployeeSerializer(serializers.ModelSerializer):
    position_name = serializers.CharField(source="position.name", read_only=True)
    shift_name = serializers.CharField(source="shift.name", read_only=True)
    has_barcode = serializers.SerializerMethodField()
    issued_at = serializers.SerializerMethodField()

    class Meta:
        model = Employee
        fields = ["id", "nip", "name", "position_name", "department", "shift_name", "has_barcode", "issued_at"]

    # active_barcodes di-prefetch di view; kode barcode sengaja tidak ikut dikirim di daftar
    def get_has_barcode(self, obj):
        return bool(obj.active_barcodes)

    def get_issued_at(self, obj):
        return obj.active_barcodes[0].issued_at if obj.active_barcodes else None


class ReissueSerializer(serializers.Serializer):
    reason = serializers.CharField(
        max_length=255,
        error_messages={"required": "Alasan wajib diisi.", "blank": "Alasan wajib diisi."},
    )


class PdfSerializer(serializers.Serializer):
    employee_ids = serializers.ListField(
        child=serializers.IntegerField(),
        min_length=1,
        max_length=MAX_PRINT,
        error_messages={
            "empty": "Pilih minimal satu karyawan.",
            "min_length": "Pilih minimal satu karyawan.",
            "max_length": f"Maksimal {MAX_PRINT} karyawan per cetak.",
        },
    )
    layout = serializers.ChoiceField(choices=list(LAYOUTS), default="card")
