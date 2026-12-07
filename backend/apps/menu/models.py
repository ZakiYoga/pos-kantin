from django.db import models
from django.db.models.functions import Lower


class Category(models.TextChoices):
    LAUK = "lauk", "Lauk"
    GORENGAN = "gorengan", "Gorengan"
    MINUMAN = "minuman", "Minuman"
    LAINNYA = "lainnya", "Lainnya"


class MenuItem(models.Model):
    # Nasi dan sayur prasmanan BUKAN item menu. Hanya lauk/item tambahan.
    name = models.CharField(max_length=100)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.LAUK)
    price = models.PositiveIntegerField()  # integer rupiah
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name", "id"]
        constraints = [models.UniqueConstraint(Lower("name"), name="menuitem_name_ci_unique")]

    def __str__(self):
        return self.name
