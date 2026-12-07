from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.employees.models import Employee, Shift
from apps.menu.models import MenuItem


class Transaction(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"  # disiapkan sesuai spesifikasi; kasir langsung membuat menunggu_ttd
        MENUNGGU_TTD = "menunggu_ttd", "Menunggu tanda tangan"
        SELESAI = "selesai", "Selesai"
        BATAL = "batal", "Batal"

    business_date = models.DateField(db_index=True)  # tanggal bisnis, terpisah dari timestamp
    shift = models.ForeignKey(Shift, on_delete=models.PROTECT, related_name="+")
    total = models.PositiveIntegerField(default=0)
    jatah_dipakai = models.PositiveIntegerField(default=0)
    kekurangan = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.MENUNGGU_TTD, db_index=True)
    petugas = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)
    # Diisi saat transaksi dibatalkan (cancel sebelum tanda tangan atau void oleh super_admin)
    voided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"#{self.pk} {self.business_date} {self.status}"


class TransactionItem(models.Model):
    transaction = models.ForeignKey(Transaction, on_delete=models.CASCADE, related_name="items")
    menu = models.ForeignKey(MenuItem, on_delete=models.PROTECT, related_name="+")
    # Snapshot: perubahan nama/harga menu tidak mengubah riwayat
    name_snapshot = models.CharField(max_length=100)
    price_snapshot = models.PositiveIntegerField()
    qty = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["id"]

    @property
    def subtotal(self):
        return self.price_snapshot * self.qty


class TransactionParticipant(models.Model):
    transaction = models.ForeignKey(Transaction, on_delete=models.CASCADE, related_name="participants")
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="+")
    business_date = models.DateField()  # salinan Transaction.business_date untuk constraint database
    # False setelah transaksi batal: jatah karyawan kembali tersedia
    is_active = models.BooleanField(default=True)
    jatah_dipakai = models.PositiveIntegerField(default=0)
    signature = models.FileField(upload_to="signatures/%Y/%m/", blank=True)  # diisi di Tahap 6
    signed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            # Satu karyawan hanya boleh memakai jatah satu kali per tanggal bisnis
            models.UniqueConstraint(
                fields=["employee", "business_date"],
                condition=Q(is_active=True),
                name="one_allowance_per_employee_per_day",
            ),
        ]
