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
SOURCES = {"allowance": "Klaim kuota", "karyawan": "Pembelian karyawan", "tamu": "Pembelian tamu"}


def _kind_label(tx):
    if tx.kind == Transaction.Kind.NON_KARYAWAN:
        return SOURCES["karyawan" if tx.buyer_type == "karyawan" else "tamu"]
    return "Tambahan" if tx.kind == Transaction.Kind.TAMBAHAN else "Kuota"


def get_shift(shift_id):
    if shift_id is None:
        return None
    try:
        return Shift.objects.get(pk=shift_id)
    except Shift.DoesNotExist:
        raise ReportError("Shift tidak ditemukan.")


def _transactions(period, shift):
    """Transaksi karyawan (jatah dan tambahan), tanpa pembelian langsung."""
    qs = Transaction.objects.filter(
        business_date__range=(period.start, period.end),
        kind__in=[Transaction.Kind.ALLOWANCE, Transaction.Kind.TAMBAHAN],
    )
    return qs.filter(shift=shift) if shift else qs


def build_allowance(period, shift_id):
    """Laporan A: daftar karyawan yang mengambil jatah (hanya transaksi selesai), satu baris per pemilik barcode."""
    shift = get_shift(shift_id)
    qs = TransactionParticipant.objects.filter(
        transaction__status=DONE,
        transaction__kind=Transaction.Kind.ALLOWANCE,
        transaction__business_date__range=(period.start, period.end),
    )
    if shift:
        qs = qs.filter(transaction__shift=shift)
    if qs.count() > MAX_ROWS:
        raise ReportError("Data terlalu banyak. Persempit periode atau pilih satu shift.")
    rows = []
    for no, p in enumerate(
qs.select_related("employee", "transaction__shift").order_by("-transaction__business_date", "-transaction__created_at", "-id"),
        start=1,
    ):
        rows.append(
            {
                "no": no,
                "date": p.transaction.business_date,
                "nip": p.employee.nip,
                "name": p.employee.name,
                "shift": p.transaction.shift.name,
                "allowance_used": p.allowance_used,
                "signature_path": p.signature.path if p.signature else None,
            }
        )
    return {"period": period, "shift": shift.name if shift else None, "rows": rows, "total_allowance_used": sum(r["allowance_used"] for r in rows)}


def build_detail(period, shift_id, employee_id=None, position_id=None, source=None):
    """Laporan B: per transaksi (semua status, termasuk batal). Total hanya menghitung transaksi selesai."""
    shift = get_shift(shift_id)
    if source and source not in SOURCES:
        raise ReportError("Parameter source tidak valid.")
    # Pembelian langsung tidak punya shift, jadi otomatis hilang bila filter shift dipakai
    qs = Transaction.objects.filter(business_date__range=(period.start, period.end))
    if shift:
        qs = qs.filter(shift=shift)
    if source == "allowance_used":
        qs = qs.filter(kind=Transaction.Kind.ALLOWANCE)
    elif source:
        direct = qs.filter(kind=Transaction.Kind.NON_KARYAWAN)
        # Data lama tanpa penanda dihitung sebagai tamu
        qs = direct.filter(buyer_type="karyawan") if source == "karyawan" else direct.exclude(buyer_type="karyawan")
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
        .order_by("-business_date", "-created_at", "-id")
    ):
        local = timezone.localtime(tx.created_at)
        rows.append(
            {
                "date": tx.business_date,
                "time": local.strftime("%H:%M"),
                "participants": [
                    {"nip": p.employee.nip, "name": p.employee.name, "position": p.employee.position.name}
                    for p in tx.participants.all()
                ],
                "items": [{"name": i.name_snapshot, "qty": i.qty, "price": i.price_snapshot} for i in tx.items.all()],
                "shift": tx.shift.name if tx.shift_id else "",
                "kind": tx.kind,
                "kind_label": _kind_label(tx),
                "total": tx.total,
                "allowance_used": tx.allowance_used,
                "kekurangan": tx.kekurangan,
                "petugas": tx.petugas.display_name,
                "status": tx.status,
                "status_label": STATUS_LABEL.get(tx.status, tx.status),
                "void_reason": tx.void_reason,
            }
        )
    done = qs.filter(status=DONE).aggregate(total=Sum("total"), allowance_used=Sum("allowance_used"), kekurangan=Sum("kekurangan"), n=Count("id"))
    counts = {r["status"]: r["n"] for r in qs.values("status").annotate(n=Count("id"))}
    return {
        "period": period,
        "shift": shift.name if shift else None,
        "source_label": SOURCES.get(source),
        "rows": rows,
        "totals": {k: done[k] or 0 for k in ("total", "allowance_used", "kekurangan", "n")},
        "status_counts": {STATUS_LABEL[s]: counts.get(s, 0) for s in (DONE, Transaction.Status.MENUNGGU_TTD, Transaction.Status.BATAL)},
    }


def build_summary(period, shift_id):
    """Laporan C: ambil vs tidak ambil (jatah hangus), total jatah, kekurangan tunai, menu terlaris."""
    shift = get_shift(shift_id)
    employee_tx = _transactions(period, shift).filter(status=DONE)
    done_tx = employee_tx.filter(kind=Transaction.Kind.ALLOWANCE)  # dasar ambil vs tidak ambil dan jatah
    tambahan_tx = employee_tx.filter(kind=Transaction.Kind.TAMBAHAN)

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

    totals = done_tx.aggregate(allowance_used=Sum("allowance_used"), kekurangan=Sum("kekurangan"), n=Count("id"))
    extra = tambahan_tx.aggregate(total=Sum("total"), n=Count("id"))
    total_tambahan = extra["total"] or 0
    # Pembelian langsung tidak punya shift: hanya dihitung bila laporan mencakup semua shift
    direct = Transaction.objects.filter(
        kind=Transaction.Kind.NON_KARYAWAN, status=DONE, business_date__range=(period.start, period.end)
    )
    if shift:
        direct = direct.none()
    total_karyawan = direct.filter(buyer_type="karyawan").aggregate(t=Sum("total"))["t"] or 0
    total_tamu = direct.exclude(buyer_type="karyawan").aggregate(t=Sum("total"))["t"] or 0
    revenue = ExpressionWrapper(F("price_snapshot") * F("qty"), output_field=IntegerField())
    top = (
        TransactionItem.objects.filter(transaction__in=employee_tx)  # jatah dan tambahan; tanpa non-karyawan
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
        "total_allowance_used": totals["allowance_used"] or 0,
        "tambahan_transactions": extra["n"] or 0,
        "total_kekurangan": totals["kekurangan"] or 0,  # kekurangan transaksi jatah
        "total_tambahan": total_tambahan,  # pendapatan transaksi tambahan
        "total_beli_karyawan": total_karyawan,
        "total_beli_tamu": total_tamu,
        "total_setoran": (totals["kekurangan"] or 0) + total_tambahan + total_karyawan + total_tamu,  # uang tunai yang harus disetor
        "top_menu": [{"name": t["label"], "qty": t["sold"], "value": t["value"]} for t in top],
    }


def non_karyawan_rows(period):
    """Pembelian langsung untuk sheet khusus Excel (selesai dan batal). Tidak dipengaruhi filter shift."""
    rows = []
    qs = (
        Transaction.objects.filter(
            kind=Transaction.Kind.NON_KARYAWAN,
            business_date__range=(period.start, period.end),
            status__in=[Transaction.Status.SELESAI, Transaction.Status.BATAL],
        )
        .select_related("petugas")
        .prefetch_related("items")
        .order_by("-business_date", "-created_at", "-id")
    )
    for tx in qs:
        rows.append(
            {
                "date": tx.business_date,
                "time": timezone.localtime(tx.created_at).strftime("%H:%M"),
                "buyer": "Karyawan" if tx.buyer_type == "karyawan" else "Tamu",
                "items": ", ".join(f"{i.name_snapshot} x{i.qty}" for i in tx.items.all()),
                "total": tx.total,
                "petugas": tx.petugas.display_name,
                "status": STATUS_LABEL[tx.status],
            }
        )
    return rows
