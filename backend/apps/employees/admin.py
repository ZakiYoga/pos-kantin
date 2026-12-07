from django.contrib import admin

from .models import Employee, Position, Shift

admin.site.register(Shift)
admin.site.register(Position)


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ["nik", "name", "position", "shift", "is_active"]
    search_fields = ["nik", "name"]
    list_filter = ["shift", "is_active"]
