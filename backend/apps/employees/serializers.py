from rest_framework import serializers

from .models import Employee, Position, Shift


class ShiftSerializer(serializers.ModelSerializer):
    class Meta:
        model = Shift
        fields = ["id", "name", "start_time", "end_time", "is_active"]
        read_only_fields = ["name"]  # jam operasional dan status aktif bisa diubah super_admin

    def validate_is_active(self, value):
        if not value and self.instance and self.instance.is_active:
            if not Shift.objects.filter(is_active=True).exclude(pk=self.instance.pk).exists():
                raise serializers.ValidationError("Minimal satu shift harus aktif.")
        return value

    def validate(self, attrs):
        start = attrs.get("start_time", getattr(self.instance, "start_time", None))
        end = attrs.get("end_time", getattr(self.instance, "end_time", None))
        if start is not None and start == end:
            raise serializers.ValidationError({"end_time": "Jam selesai tidak boleh sama dengan jam mulai."})
        return attrs


class PositionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Position
        fields = ["id", "name", "is_active"]  # allowance_amount belum diekspos (roadmap)

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Nama jabatan wajib diisi.")
        clash = Position.objects.filter(name__iexact=value)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError("Nama jabatan sudah ada.")
        return value


class EmployeeSerializer(serializers.ModelSerializer):
    # Dideklarasikan manual agar pesan duplikat berbahasa Indonesia (validator unik bawaan dimatikan)
    nip = serializers.CharField(max_length=30)
    position_name = serializers.CharField(source="position.name", read_only=True)
    shift_name = serializers.CharField(source="shift.name", read_only=True)

    class Meta:
        model = Employee
        fields = [
            "id", "nip", "name", "department", "position", "position_name",
            "shift", "shift_name", "is_active",
        ]

    def validate_nip(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("NIP wajib diisi.")
        clash = Employee.objects.filter(nip=value)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError("NIP sudah dipakai karyawan lain.")
        return value

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Nama wajib diisi.")
        return value

    def validate_position(self, value):
        unchanged = self.instance and self.instance.position_id == value.pk
        if not value.is_active and not unchanged:
            raise serializers.ValidationError("Jabatan ini sudah nonaktif.")
        return value
