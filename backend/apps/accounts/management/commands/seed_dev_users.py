from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import Role, User


class Command(BaseCommand):
    help = (
        "Buat akun uji: admin{N} (super_admin) dan petugas{N} (petugas_kantin) "
        "dengan password sama. HANYA untuk development."
    )

    def add_arguments(self, parser):
        parser.add_argument("--start", type=int, default=2, help="Nomor awal (default 2)")
        parser.add_argument("--count", type=int, default=3, help="Jumlah akun per peran (default 3)")
        parser.add_argument("--password", default="12345678", help="Password semua akun (default 12345678)")
        parser.add_argument("--force", action="store_true", help="Izinkan saat DEBUG=False (tidak disarankan)")

    def handle(self, *args, **options):
        if not settings.DEBUG and not options["force"]:
            raise CommandError(
                "DEBUG=False. Command ini membuat akun dengan password lemah, "
                "jadi ditolak. Pakai --force bila memang disengaja."
            )

        numbers = range(options["start"], options["start"] + options["count"])
        for n in numbers:
            self._seed(f"admin{n}", Role.SUPER_ADMIN, f"Super Admin {n}", options["password"])
            self._seed(f"petugas{n}", Role.PETUGAS_KANTIN, f"Petugas Kantin {n}", options["password"])

    def _seed(self, username, role, first_name, password):
        if User.objects.filter(username=username).exists():
            self.stdout.write(f"Lewati: {username} sudah ada.")
            return
        User.objects.create_user(
            username=username,
            password=password,
            role=role,
            first_name=first_name,
            is_staff=role == Role.SUPER_ADMIN,
        )
        self.stdout.write(self.style.SUCCESS(f"Dibuat: {username} ({role})"))