from django.contrib import admin

from .models import Employee, Position, Shift

admin.site.register(Shift)
admin.site.register(Position)


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ["nip", "name", "position", "shift", "is_active"]
    search_fields = ["nip", "name"]
    list_filter = ["shift", "is_active"]
