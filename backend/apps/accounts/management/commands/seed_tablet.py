import os
import secrets

from django.core.management.base import BaseCommand

from apps.accounts.models import Role, User


class Command(BaseCommand):
    help = "Buat akun khusus perangkat tanda tangan (role tablet) jika belum ada."

    def handle(self, *args, **options):
        username = os.environ.get("SEED_TABLET_USERNAME") or "tablet"
        if User.objects.filter(username=username).exists():
            self.stdout.write(f"Lewati: {username} sudah ada.")
            return
        password = os.environ.get("SEED_TABLET_PASSWORD")
        generated = not password
        if generated:
            password = secrets.token_urlsafe(9)
        User.objects.create_user(username=username, password=password, role=Role.TABLET, first_name="Tablet")
        msg = f"Dibuat: {username} (tablet)"
        if generated:
            msg += f" | kata sandi: {password} (catat sekarang, tidak ditampilkan lagi)"
        self.stdout.write(self.style.SUCCESS(msg))
