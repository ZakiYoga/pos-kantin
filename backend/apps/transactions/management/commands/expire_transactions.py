from django.core.management.base import BaseCommand

from apps.transactions.services import PENDING_TIMEOUT_MINUTES, expire_stale


class Command(BaseCommand):
    help = f"Batalkan transaksi menunggu_ttd yang lewat {PENDING_TIMEOUT_MINUTES} menit (opsional untuk cron; juga berjalan otomatis saat ada aktivitas)."

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS(f"Transaksi dibatalkan otomatis: {expire_stale()}"))
