from django.core.management.base import BaseCommand

from apps.app_settings.services import get_daily_allowance
from apps.menu.models import Category, MenuItem

# Harga hanya contoh, ubah lewat halaman Menu. Paket (nasi dan sayur) harga awalnya = jatah harian saat
# seeder dijalankan, setelah itu berdiri sendiri (tidak ikut berubah bila jatah diubah).
ITEMS = [
    ("Ayam goreng", Category.LAUK, 6000),
    ("Ikan goreng", Category.LAUK, 4000),
    ("Telur dadar", Category.LAUK, 3000),
    ("Tahu goreng", Category.GORENGAN, 1000),
    ("Tempe goreng", Category.GORENGAN, 1000),
    ("Bakwan", Category.GORENGAN, 1000),
    ("Pisang goreng", Category.GORENGAN, 2000),
    ("Teh manis", Category.MINUMAN, 2000),
    ("Kerupuk", Category.LAINNYA, 500),
]


class Command(BaseCommand):
    help = "Isi menu contoh. Item yang sudah ada (nama sama) dilewati, harga tidak ditimpa."

    def handle(self, *args, **options):
        created = 0
        allowance = get_daily_allowance()
        # Paket paling atas (urutan 0), lalu menu lain
        items = [("Prasmanan", Category.PAKET, allowance), ("Box Nasi", Category.PAKET, allowance)] + ITEMS
        for order, (name, category, price) in enumerate(items, start=-1):
            if MenuItem.objects.filter(name__iexact=name).exists():
                continue
            MenuItem.objects.create(name=name, category=category, price=price, sort_order=max(order, 0))
            created += 1
        self.stdout.write(self.style.SUCCESS(f"Menu dibuat: {created}, dilewati: {len(items) - created}"))
