from collections import defaultdict

from django.db.models import Count, ExpressionWrapper, F, IntegerField, Max, Sum
from django.utils import timezone

from apps.employees.models import Employee, Shift
from apps.transactions.models import Transaction, TransactionItem, TransactionParticipant

from .formats import ReportError

DONE = Transaction.Status.SELESAI
STATUS_LABEL = {
    Transaction.Status.SELESAI: "Selesai",
    Transaction.Status.MENUNGGU_TTD: "Menunggu tanda tangan",
    Transaction.Status.BATAL: "Batal",
    Transaction.Status.DRAFT: "Draft",
}
MAX_ROWS = 20000


def get_shift(shift_id):
    if shift_id is None:
        return None
    try:
        return Shift.objects.get(pk=shift_id)
    except Shift.DoesNotExist:
        raise ReportError("Shift tidak ditemukan.")


def _transactions(period, shift):
    qs = Transaction.objects.filter(business_date__range=(period.start, period.end))
    return qs.filter(shift=shift) if shift else qs


def build_jatah(period, shift_id):
    """Laporan A: daftar karyawan yang mengambil jatah (hanya transaksi selesai), satu baris per pemilik barcode."""
    shift = get_shift(shift_id)
    qs = TransactionParticipant.objects.filter(
        transaction__status=DONE, transaction__business_date__range=(period.start, period.end)
    )
    if shift:
        qs = qs.filter(transaction__shift=shift)
    if qs.count() > MAX_ROWS:
        raise ReportError("Data terlalu banyak. Persempit periode atau pilih satu shift.")
    rows = []
    for no, p in enumerate(
        qs.select_related("employee", "transaction__shift").order_by("transaction__business_date", "transaction__created_at", "id"),
        start=1,
    ):
        rows.append(
            {
                "no": no,
                "date": p.transaction.business_date,
                "nik": p.employee.nik,
                "name": p.employee.name,
                "shift": p.transaction.shift.name,
                "jatah": p.jatah_dipakai,
                "signature_path": p.signature.path if p.signature else None,
            }
        )
    return {"period": period, "shift": shift.name if shift else None, "rows": rows, "total_jatah": sum(r["jatah"] for r in rows)}


def build_detail(period, shift_id, employee_id=None, position_id=None):
    """Laporan B: per transaksi (semua status, termasuk batal). Total hanya menghitung transaksi selesai."""
    shift = get_shift(shift_id)
    qs = _transactions(period, shift)
    if employee_id:
        qs = qs.filter(id__in=TransactionParticipant.objects.filter(employee_id=employee_id).values("transaction_id"))
    if position_id:
        qs = qs.filter(id__in=TransactionParticipant.objects.filter(employee__position_id=position_id).values("transaction_id"))
    if qs.count() > MAX_ROWS:
        raise ReportError("Data terlalu banyak. Persempit periode atau pilih satu shift.")

    rows = []
    for tx in (
        qs.select_related("shift", "petugas")
        .prefetch_related("items", "participants__employee__position")
        .order_by("business_date", "created_at", "id")
    ):
        local = timezone.localtime(tx.created_at)
        rows.append(
            {
                "date": tx.business_date,
                "time": local.strftime("%H:%M"),
                "participants": [
                    {"nik": p.employee.nik, "name": p.employee.name, "position": p.employee.position.name}
                    for p in tx.participants.all()
                ],
                "items": [{"name": i.name_snapshot, "qty": i.qty, "price": i.price_snapshot} for i in tx.items.all()],
                "shift": tx.shift.name,
                "total": tx.total,
                "jatah": tx.jatah_dipakai,
                "kekurangan": tx.kekurangan,
                "petugas": tx.petugas.display_name,
                "status": tx.status,
                "status_label": STATUS_LABEL.get(tx.status, tx.status),
                "void_reason": tx.void_reason,
            }
        )
    done = qs.filter(status=DONE).aggregate(total=Sum("total"), jatah=Sum("jatah_dipakai"), kekurangan=Sum("kekurangan"), n=Count("id"))
    counts = {r["status"]: r["n"] for r in qs.values("status").annotate(n=Count("id"))}
    return {
        "period": period,
        "shift": shift.name if shift else None,
        "rows": rows,
        "totals": {k: done[k] or 0 for k in ("total", "jatah", "kekurangan", "n")},
        "status_counts": {STATUS_LABEL[s]: counts.get(s, 0) for s in (DONE, Transaction.Status.MENUNGGU_TTD, Transaction.Status.BATAL)},
    }


def build_summary(period, shift_id):
    """Laporan C: ambil vs tidak ambil (jatah hangus), total jatah, kekurangan tunai, menu terlaris."""
    shift = get_shift(shift_id)
    done_tx = _transactions(period, shift).filter(status=DONE)

    # Karyawan yang diperhitungkan: karyawan aktif (di shift terpilih, atau di semua shift yang dilayani kantin)
    scope = Employee.objects.filter(is_active=True)
    scope = scope.filter(shift=shift) if shift else scope.filter(shift__is_active=True)
    scope_ids = set(scope.values_list("id", flat=True))

    took_by_day = defaultdict(set)
    for day, employee_id in TransactionParticipant.objects.filter(transaction__in=done_tx).values_list("transaction__business_date", "employee_id"):
        took_by_day[day].add(employee_id)
    # Hari tanpa transaksi selesai dianggap kantin tutup, bukan "tidak ambil"
    took = sum(len(ids) for ids in took_by_day.values())
    not_took = sum(len(scope_ids - ids) for ids in took_by_day.values())

    totals = done_tx.aggregate(jatah=Sum("jatah_dipakai"), kekurangan=Sum("kekurangan"), n=Count("id"))
    revenue = ExpressionWrapper(F("price_snapshot") * F("qty"), output_field=IntegerField())
    top = (
        TransactionItem.objects.filter(transaction__in=done_tx)
        .values("menu_id")
        .annotate(label=Max("name_snapshot"), sold=Sum("qty"), value=Sum(revenue))
        .order_by("-sold", "label")[:10]
    )
    return {
        "period": period,
        "shift": shift.name if shift else None,
        "days": len(took_by_day),
        "transactions": totals["n"] or 0,
        "employees_in_scope": len(scope_ids),
        "took": took,
        "not_took": not_took,
        "total_jatah": totals["jatah"] or 0,
        "total_kekurangan": totals["kekurangan"] or 0,
        "top_menu": [{"name": t["label"], "qty": t["sold"], "value": t["value"]} for t in top],
    }
