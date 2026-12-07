from django.db import models
from django.db.models.functions import Lower


class Shift(models.Model):
    name = models.CharField(max_length=50, unique=True)
    start_time = models.TimeField()
    end_time = models.TimeField()
    # Hanya shift aktif yang dipakai fitur kantin (tahap awal: Pagi)
    is_active = models.BooleanField(default=False)

    class Meta:
        ordering = ["start_time"]

    def __str__(self):
        return self.name


class Position(models.Model):
    name = models.CharField(max_length=100)
    # Kosong = pakai jatah global. Belum ada UI; dipakai get_allowance().
    allowance_amount = models.PositiveIntegerField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(Lower("name"), name="position_name_ci_unique")]

    def __str__(self):
        return self.name


class Employee(models.Model):
    nik = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=150)
    position = models.ForeignKey(Position, on_delete=models.PROTECT, related_name="employees")
    shift = models.ForeignKey(Shift, on_delete=models.PROTECT, related_name="employees")
    department = models.CharField(max_length=100, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["name", "id"]

    def __str__(self):
        return f"{self.nik} - {self.name}"
