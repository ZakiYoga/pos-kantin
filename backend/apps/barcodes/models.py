from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.employees.models import Employee


class EmployeeBarcode(models.Model):
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="barcodes")
    code = models.CharField(max_length=32, unique=True)  # token acak, bukan NIK
    is_active = models.BooleanField(default=True)
    issued_at = models.DateTimeField(default=timezone.now)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoke_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        constraints = [
            # Satu karyawan hanya boleh punya satu barcode aktif
            models.UniqueConstraint(
                fields=["employee"], condition=Q(is_active=True), name="one_active_barcode_per_employee"
            ),
        ]

    def __str__(self):
        return f"{self.employee_id} ({'aktif' if self.is_active else 'nonaktif'})"
