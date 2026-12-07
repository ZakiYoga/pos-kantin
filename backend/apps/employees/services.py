from apps.app_settings.services import get_daily_allowance


def get_allowance(employee, date):
    """Jatah makan karyawan pada tanggal tertentu (integer rupiah).

    Saat ini: nominal jabatan jika diisi, selain itu setting global DAILY_ALLOWANCE.
    `date` disiapkan untuk jatah yang berbeda per tanggal di masa depan.
    """
    amount = employee.position.allowance_amount
    return amount if amount is not None else get_daily_allowance()
