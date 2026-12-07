from django.db.models import Count, Sum

from apps.employees.models import Employee
from apps.transactions import services as tx_services
from apps.transactions.models import Transaction, TransactionParticipant


def today_summary():
    """Ringkasan hari ini: sudah ambil, menunggu tanda tangan, belum ambil, uang tunai yang harus terkumpul."""
    tx_services.expire_stale()
    today = tx_services.get_business_date()
    scope = set(Employee.objects.filter(is_active=True, shift__is_active=True).values_list("id", flat=True))

    def employees(status):
        return set(
            TransactionParticipant.objects.filter(is_active=True, business_date=today, transaction__status=status)
            .values_list("employee_id", flat=True)
        )

    took = employees(Transaction.Status.SELESAI)
    pending = employees(Transaction.Status.MENUNGGU_TTD) - took
    totals = Transaction.objects.filter(business_date=today, status=Transaction.Status.SELESAI).aggregate(
        jatah=Sum("jatah_dipakai"), kekurangan=Sum("kekurangan"), n=Count("id")
    )
    return {
        "business_date": today.isoformat(),
        "employees_in_scope": len(scope),
        "took": len(took),
        "pending": len(pending),
        "not_yet": len(scope - took - pending),
        "transactions": totals["n"] or 0,
        "total_jatah": totals["jatah"] or 0,
        "total_kekurangan": totals["kekurangan"] or 0,
    }
