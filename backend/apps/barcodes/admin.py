from django.contrib import admin

from .models import EmployeeBarcode


@admin.register(EmployeeBarcode)
class EmployeeBarcodeAdmin(admin.ModelAdmin):
    list_display = ["employee", "is_active", "issued_at", "revoked_at", "revoke_reason"]
    list_filter = ["is_active"]
    search_fields = ["employee__nik", "employee__name"]
    exclude = ["code"]  # token tidak ditampilkan di admin
    readonly_fields = ["employee", "issued_at", "revoked_at", "revoke_reason"]

    def has_add_permission(self, request):
        return False
