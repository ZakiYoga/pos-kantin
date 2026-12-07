from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models


class Role(models.TextChoices):
    SUPER_ADMIN = "super_admin", "Super Admin"
    PETUGAS_KANTIN = "petugas_kantin", "Petugas Kantin"
    TABLET = "tablet", "Tablet"


class CustomUserManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("role", Role.SUPER_ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.PETUGAS_KANTIN)

    objects = CustomUserManager()

    @property
    def display_name(self):
        return self.get_full_name() or self.username
