from django.db import models
from django.db.models.functions import Lower
from django.core.exceptions import ValidationError


class Category(models.TextChoices):
    PAKET = "paket", "Paket"
    LAUK = "lauk", "Lauk"
    GORENGAN = "gorengan", "Gorengan"
    MINUMAN = "minuman", "Minuman"
    LAINNYA = "lainnya", "Lainnya"


def validate_image_size(file):
    if file.size > 2 * 1024 * 1024:
        raise ValidationError("Ukuran gambar maksimal 2 MB.")
    
    
class MenuItem(models.Model):
    # Nasi dan sayur dijual sebagai item kategori paket (Prasmanan, Box Nasi); harganya berdiri sendiri.
    name = models.CharField(max_length=100)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.LAUK)
    price = models.PositiveIntegerField()  # integer rupiah
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    image = models.ImageField(upload_to="menu/", blank=True, null=True, validators=[validate_image_size])

    class Meta:
        ordering = ["sort_order", "name", "id"]
        constraints = [models.UniqueConstraint(Lower("name"), name="menuitem_name_ci_unique")]

    def __str__(self):
        return self.name
