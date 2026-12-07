from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import Role, User


class Command(BaseCommand):
    help = (
        "Buat akun uji perangkat tanda tangan: tablet{N} (role tablet) "
        "dengan password sama. HANYA untuk development."
    )

    def add_arguments(self, parser):
        parser.add_argument("--start", type=int, default=2, help="Nomor awal (default 2)")
        parser.add_argument("--count", type=int, default=3, help="Jumlah akun (default 3)")
        parser.add_argument("--password", default="12345678", help="Password semua akun (default 12345678)")
        parser.add_argument("--force", action="store_true", help="Izinkan saat DEBUG=False (tidak disarankan)")

    def handle(self, *args, **options):
        if not settings.DEBUG and not options["force"]:
            raise CommandError(
                "DEBUG=False. Command ini membuat akun dengan password lemah, "
                "jadi ditolak. Pakai --force bila memang disengaja."
            )

        for n in range(options["start"], options["start"] + options["count"]):
            self._seed(f"tablet{n}", f"Tablet {n}", options["password"])

    def _seed(self, username, first_name, password):
        if User.objects.filter(username=username).exists():
            self.stdout.write(f"Lewati: {username} sudah ada.")
            return
        User.objects.create_user(
            username=username,
            password=password,
            role=Role.TABLET,
            first_name=first_name,
        )
        self.stdout.write(self.style.SUCCESS(f"Dibuat: {username} (tablet)"))