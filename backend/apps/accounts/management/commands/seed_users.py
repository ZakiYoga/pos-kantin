import os
import secrets

from django.core.management.base import BaseCommand

from apps.accounts.models import Role, User


class Command(BaseCommand):
    help = "Buat 1 super_admin dan 1 petugas_kantin jika belum ada (tidak menimpa akun yang sudah ada)."

    def handle(self, *args, **options):
        self._seed("SEED_ADMIN", "admin", Role.SUPER_ADMIN, "Super Admin")
        self._seed("SEED_PETUGAS", "petugas", Role.PETUGAS_KANTIN, "Petugas Kantin")

    def _seed(self, prefix, default_username, role, first_name):
        username = os.environ.get(f"{prefix}_USERNAME") or default_username
        if User.objects.filter(username=username).exists():
            self.stdout.write(f"Lewati: {username} sudah ada.")
            return
        password = os.environ.get(f"{prefix}_PASSWORD")
        generated = not password
        if generated:
            password = secrets.token_urlsafe(9)
        User.objects.create_user(
            username=username,
            password=password,
            role=role,
            first_name=first_name,
            is_staff=role == Role.SUPER_ADMIN,
        )
        msg = f"Dibuat: {username} ({role})"
        if generated:
            msg += f" | kata sandi: {password} (catat sekarang, tidak ditampilkan lagi)"
        self.stdout.write(self.style.SUCCESS(msg))
