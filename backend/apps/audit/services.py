from .models import AuditLog

# Daftar aksi dipakai tahap berikutnya (void, ganti harga, barcode baru, dst.)
SETTING_UPDATE = "setting.update"
EMPLOYEE_IMPORT = "employee.import"
BARCODE_GENERATE = "barcode.generate"
BARCODE_REISSUE = "barcode.reissue"
MENU_PRICE_CHANGE = "menu.price_change"
TRANSACTION_CANCEL = "transaction.cancel"
TRANSACTION_VOID = "transaction.void"
TRANSACTION_EXPIRE = "transaction.expire"
SHIFT_UPDATE = "shift.update_hours"
TRANSACTION_REVISE = "transaction.revise"
TRANSACTION_MERGE = "transaction.merge"


def record(user, action, obj=None, detail=None):
    """Catat aksi penting. `obj` opsional (model instance)."""
    return AuditLog.objects.create(
        user=user if getattr(user, "is_authenticated", False) else None,
        action=action,
        object_type=obj._meta.model_name if obj is not None else "",
        object_id=str(obj.pk) if obj is not None else "",
        detail=detail or {},
    )
