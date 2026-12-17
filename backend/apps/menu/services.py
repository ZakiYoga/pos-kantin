from django.db.models import Max

from apps.audit import services as audit
from django.db import transaction
from rest_framework.exceptions import ValidationError
from .models import MenuItem


@transaction.atomic
def reorder_menu(ids):
    items = {m.id: m for m in MenuItem.objects.select_for_update()}
    # Harus memuat semua menu tepat sekali, agar tidak ada nomor kembar
    if len(ids) != len(items) or set(ids) != set(items):
        raise ValidationError({"detail": "Daftar menu sudah berubah. Muat ulang lalu coba lagi."})
    for order, pk in enumerate(ids, start=1):
        items[pk].sort_order = order
    MenuItem.objects.bulk_update(items.values(), ["sort_order"])


def next_sort_order():
    return (MenuItem.objects.aggregate(m=Max("sort_order"))["m"] or 0) + 1


def record_price_change(item, old_price, user):
    """Catat perubahan harga ke audit log (riwayat transaksi tidak terpengaruh karena harga di-snapshot)."""
    if item.price != old_price:
        audit.record(
            user,
            audit.MENU_PRICE_CHANGE,
            obj=item,
            detail={"name": item.name, "old": old_price, "new": item.price},
        )

