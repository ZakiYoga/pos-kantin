import secrets

from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.employees.models import Employee

from .models import EmployeeBarcode

# Tanpa karakter mirip (0/O, 1/I) dan hanya huruf besar + angka agar aman dibaca scanner HID.
# 12 karakter = ~60 bit acak. Makin panjang kode, makin rapat garis barcode di kartu kecil.
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 12


class BarcodeError(Exception):
    pass


def generate_code():
    while True:
        code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
        if not EmployeeBarcode.objects.filter(code=code).exists():
            return code


def generate_missing(user=None):
    """Buat barcode untuk semua karyawan aktif yang belum punya barcode aktif. Return jumlah dibuat."""
    with transaction.atomic():
        missing = list(Employee.objects.filter(is_active=True).exclude(barcodes__is_active=True))
        EmployeeBarcode.objects.bulk_create(
            [EmployeeBarcode(employee=e, code=generate_code()) for e in missing]
        )
    if missing:
        audit.record(user, audit.BARCODE_GENERATE, detail={"count": len(missing)})
    return len(missing)


def reissue(employee_id, reason, user):
    """Terbitkan kode baru: kode lama dinonaktifkan (alasan wajib) dan dicatat di audit log."""
    reason = (reason or "").strip()
    if not reason:
        raise BarcodeError("Alasan wajib diisi.")
    with transaction.atomic():
        # Kunci baris karyawan agar dua permintaan bersamaan tidak membuat dua barcode aktif
        employee = Employee.objects.select_for_update().get(pk=employee_id)
        if not employee.is_active:
            raise BarcodeError("Karyawan nonaktif. Aktifkan dulu sebelum menerbitkan barcode.")
        old = EmployeeBarcode.objects.filter(employee=employee, is_active=True).first()
        if old:
            old.is_active = False
            old.revoked_at = timezone.now()
            old.revoke_reason = reason[:255]
            old.save(update_fields=["is_active", "revoked_at", "revoke_reason"])
        new = EmployeeBarcode.objects.create(employee=employee, code=generate_code())
        audit.record(
            user,
            audit.BARCODE_REISSUE,
            obj=employee,
            detail={"nik": employee.nik, "reason": reason, "old_barcode_id": old.pk if old else None, "new_barcode_id": new.pk},
        )
    return new


def active_barcode(employee_id):
    return EmployeeBarcode.objects.filter(employee_id=employee_id, is_active=True).first()
