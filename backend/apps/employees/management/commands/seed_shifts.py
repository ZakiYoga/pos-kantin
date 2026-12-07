from datetime import time

from django.core.management.base import BaseCommand

from apps.employees.models import Shift

# Jam bersifat contoh dan bisa diubah lewat Django admin. Hanya Pagi yang aktif.
SHIFTS = [
    ("Pagi", time(6, 0), time(14, 0), True),
    ("Siang", time(14, 0), time(22, 0), False),
    ("Malam", time(22, 0), time(6, 0), False),
]


class Command(BaseCommand):
    help = "Buat shift Pagi, Siang, Malam jika belum ada (tidak menimpa yang sudah ada)."

    def handle(self, *args, **options):
        for name, start, end, active in SHIFTS:
            _, created = Shift.objects.get_or_create(
                name=name, defaults={"start_time": start, "end_time": end, "is_active": active}
            )
            self.stdout.write(f"{'Dibuat' if created else 'Lewati'}: Shift {name}")
