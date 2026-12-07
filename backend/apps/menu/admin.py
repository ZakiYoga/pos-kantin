from django.contrib import admin

from .models import MenuItem


@admin.register(MenuItem)
class MenuItemAdmin(admin.ModelAdmin):
    list_display = ["name", "category", "price", "is_active", "sort_order"]
    list_filter = ["category", "is_active"]
    search_fields = ["name"]
