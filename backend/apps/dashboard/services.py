from django.db.models import Count, Sum

from apps.employees.models import Employee
from apps.transactions import services as tx_services
from apps.transactions.models import Transaction, TransactionParticipant


def today_summary():
    """Ringkasan hari ini: sudah ambil, menunggu tanda tangan, belum ambil, uang tunai yang harus terkumpul."""
    tx_services.expire_stale()
    today = tx_services.get_business_date()
    scope = set(Employee.objects.filter(is_active=True, shift__is_active=True).values_list("id", flat=True))

    def employees(statuses):
        return set(
            TransactionParticipant.objects.filter(
                is_active=True,
                counts_allowance=True,
                business_date=today,
                transaction__kind=Transaction.Kind.ALLOWANCE,
                transaction__status__in=statuses,
            ).values_list("employee_id", flat=True)
        )

    took = employees([Transaction.Status.SELESAI])
    pending = employees([Transaction.Status.DRAFT, Transaction.Status.MENUNGGU_TTD]) - took
    done = Transaction.objects.filter(business_date=today, status=Transaction.Status.SELESAI)
    allowance = done.filter(kind=Transaction.Kind.ALLOWANCE).aggregate(
        allowance_used=Sum("allowance_used"), kekurangan=Sum("kekurangan"), n=Count("id")
    )
    tambahan = done.filter(kind=Transaction.Kind.TAMBAHAN).aggregate(total=Sum("total"))
    kekurangan, tambahan_total = allowance["kekurangan"] or 0, tambahan["total"] or 0
    return {
        "business_date": today.isoformat(),
        "employees_in_scope": len(scope),
        "took": len(took),
        "pending": len(pending),
        "not_yet": len(scope - took - pending),
        "transactions": allowance["n"] or 0,
        "total_allowance_used": allowance["allowance_used"] or 0,
        "total_kekurangan": kekurangan,  # kekurangan transaksi jatah
        "total_tambahan": tambahan_total,  # pendapatan transaksi tambahan
        "total_tunai": kekurangan + tambahan_total,  # uang tunai yang harus disetor (tanpa non-karyawan)
    }
