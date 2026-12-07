from django.db.models import Max

from apps.audit import services as audit

from .models import MenuItem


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
