from rest_framework import serializers


def int_serializer(definition):
    """Serializer untuk setting bilangan bulat; batas diambil dari definisi (default minimal 1)."""
    low, high = definition.get("min", 1), definition.get("max")
    messages = {"invalid": "Isi dengan angka bulat.", "min_value": f"Nilai minimal {low}.", "required": "Nilai wajib diisi."}
    if high is not None:
        messages["max_value"] = f"Nilai maksimal {high}."

    class IntSettingUpdateSerializer(serializers.Serializer):
        value = serializers.IntegerField(min_value=low, max_value=high, error_messages=messages)

    return IntSettingUpdateSerializer


class BoolSettingUpdateSerializer(serializers.Serializer):
    value = serializers.BooleanField(
        error_messages={"invalid": "Nilai harus aktif atau nonaktif.", "required": "Nilai wajib diisi."}
    )


class IdsSettingUpdateSerializer(serializers.Serializer):
    value = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=True,
        error_messages={"not_a_list": "Nilai harus berupa daftar ID.", "required": "Nilai wajib diisi."},
    )