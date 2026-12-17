from django.contrib import admin

from .models import Transaction, TransactionItem, TransactionParticipant


class ItemInline(admin.TabularInline):
    model = TransactionItem
    extra = 0
    can_delete = False
    readonly_fields = ["menu", "name_snapshot", "price_snapshot", "qty"]


class ParticipantInline(admin.TabularInline):
    model = TransactionParticipant
    extra = 0
    can_delete = False
    exclude = ["signature"]
    readonly_fields = ["employee", "business_date", "is_active", "allowance_used", "signed_at"]


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ["id", "business_date", "status", "total", "allowance_used", "kekurangan", "petugas"]
    list_filter = ["status", "business_date"]
    inlines = [ItemInline, ParticipantInline]
    readonly_fields = [f.name for f in Transaction._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
