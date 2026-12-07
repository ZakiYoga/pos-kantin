from rest_framework import serializers

from .models import AuditLog
from .summaries import LABELS, summarize


class AuditLogSerializer(serializers.ModelSerializer):
    user_name = serializers.SerializerMethodField()
    action_label = serializers.SerializerMethodField()
    summary = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = ["id", "created_at", "user_name", "action", "action_label", "summary", "object_type", "object_id", "detail"]

    def get_user_name(self, obj):
        return obj.user.display_name if obj.user else "Sistem"

    def get_action_label(self, obj):
        return LABELS.get(obj.action, obj.action)

    def get_summary(self, obj):
        return summarize(obj.action, obj.detail or {})
