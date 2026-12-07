from django.core.management.base import BaseCommand

from apps.barcodes.services import generate_missing


class Command(BaseCommand):
    help = "Buat barcode untuk semua karyawan aktif yang belum punya barcode aktif."

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS(f"Barcode dibuat: {generate_missing()}"))
