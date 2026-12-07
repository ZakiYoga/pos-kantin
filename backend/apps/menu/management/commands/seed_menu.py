from django.core.management.base import BaseCommand

from apps.menu.models import Category, MenuItem

# Harga hanya contoh, ubah lewat halaman Menu. Nasi dan sayur prasmanan tidak dimasukkan.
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
        for order, (name, category, price) in enumerate(ITEMS, start=1):
            if MenuItem.objects.filter(name__iexact=name).exists():
                continue
            MenuItem.objects.create(name=name, category=category, price=price, sort_order=order)
            created += 1
        self.stdout.write(self.style.SUCCESS(f"Menu dibuat: {created}, dilewati: {len(ITEMS) - created}"))
