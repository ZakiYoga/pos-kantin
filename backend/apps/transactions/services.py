from datetime import timedelta

from django.core.files.base import ContentFile
from django.db import IntegrityError
from django.db import transaction as db_tx
from django.utils import timezone

from apps.accounts.models import Role
from apps.audit import services as audit
from apps.barcodes.models import EmployeeBarcode
from apps.employees.models import Employee
from apps.employees.services import get_allowance
from apps.menu.models import MenuItem

from . import signature as signature_utils
from .models import Transaction, TransactionItem, TransactionParticipant

MAX_BARCODES = 2
MAX_QTY = 99
# Transaksi yang tidak ditandatangani selama ini dibatalkan otomatis agar jatah tidak tertahan
PENDING_TIMEOUT_MINUTES = 15


class TransactionError(Exception):
    """Pesan sudah siap ditampilkan ke petugas."""


class TransactionForbidden(TransactionError):
    """Aksi tidak diizinkan untuk pengguna ini (dipetakan ke 403)."""


def get_business_date(now=None):
    """Tanggal bisnis. Sekarang = tanggal lokal (Asia/Jakarta).

    Dipisahkan agar shift malam yang melewati tengah malam bisa ditangani di sini nanti (roadmap).
    """
    return timezone.localdate(now)


def normalize_code(code):
    return (code or "").strip().upper()


def calculate(total, allowances):
    """Hitung jatah terpakai dan kekurangan.

    allowances: jatah tiap pemilik barcode (urut). Jatah digabung; jatah terpakai dialokasikan
    berurutan per orang. Return (jatah_dipakai, kekurangan, [terpakai per orang]).
    Sisa jatah yang tidak terpakai hangus (tidak ada kembalian).
    """
    remaining = total
    used = []
    for allowance in allowances:
        portion = min(remaining, allowance)
        used.append(portion)
        remaining -= portion
    return sum(used), remaining, used


def _find_employee(code, business_date):
    code = normalize_code(code)
    if not code:
        raise TransactionError("Kode barcode kosong.")
    barcode = (
        EmployeeBarcode.objects.select_related("employee__shift", "employee__position").filter(code=code).first()
    )
    if barcode is None:
        raise TransactionError("Kartu tidak dikenal. Scan ulang; jika tetap gagal, hubungi admin.")
    if not barcode.is_active:
        raise TransactionError("Kartu ini sudah diganti atau tidak berlaku. Minta karyawan memakai kartu terbaru, atau hubungi admin.")
    employee = barcode.employee
    if not employee.is_active:
        raise TransactionError(f"{employee.name} sudah nonaktif. Hubungi admin jika ini keliru.")
    if not employee.shift.is_active:
        raise TransactionError(f"{employee.name} berada di shift {employee.shift.name}, yang belum dilayani kantin.")
    used = (
        TransactionParticipant.objects.filter(employee=employee, business_date=business_date, is_active=True)
        .select_related("transaction")
        .first()
    )
    if used:
        at = timezone.localtime(used.transaction.created_at).strftime("%H:%M")
        raise TransactionError(f"{employee.name} sudah mengambil jatah hari ini (pukul {at}).")
    return employee


def scan(code):
    """Validasi satu barcode untuk ditampilkan di kasir. Return (employee, jatah)."""
    expire_stale()
    business_date = get_business_date()
    employee = _find_employee(code, business_date)
    return employee, get_allowance(employee, business_date)


def create_transaction(petugas, items, codes, staple_only=False):
    """Buat transaksi (status menunggu_ttd) dari item menu dan 1-2 barcode.

    items: [(menu_id, qty)]. Boleh kosong (total 0) hanya jika staple_only=True, yaitu petugas
    sudah mengonfirmasi bahwa karyawan hanya mengambil nasi dan sayur prasmanan.
    """
    expire_stale()
    if not items and not staple_only:
        raise TransactionError("Pilih menu dulu, atau konfirmasi bahwa karyawan hanya mengambil nasi dan sayur.")
    codes = [normalize_code(c) for c in codes]
    if not codes:
        raise TransactionError("Scan kartu karyawan terlebih dahulu.")
    if len(codes) > MAX_BARCODES:
        raise TransactionError(f"Maksimal {MAX_BARCODES} barcode per transaksi.")
    if len(set(codes)) != len(codes):
        raise TransactionError("Kartu yang sama dipindai dua kali.")

    merged = {}
    for menu_id, qty in items:
        merged[menu_id] = merged.get(menu_id, 0) + qty
        if merged[menu_id] > MAX_QTY:
            raise TransactionError(f"Jumlah per menu maksimal {MAX_QTY}.")

    business_date = get_business_date()
    with db_tx.atomic():
        menus = {m.pk: m for m in MenuItem.objects.filter(pk__in=merged)}
        if any(mid not in menus or not menus[mid].is_active for mid in merged):
            raise TransactionError("Ada menu yang sudah tidak tersedia. Muat ulang halaman kasir.")

        # Kunci baris karyawan lalu validasi ulang, agar scan ganda bersamaan tidak lolos
        first_pass = [_find_employee(c, business_date) for c in codes]
        list(Employee.objects.select_for_update().filter(pk__in=[e.pk for e in first_pass]).order_by("pk"))
        employees = [_find_employee(c, business_date) for c in codes]
        if len({e.pk for e in employees}) != len(employees):
            raise TransactionError("Kartu yang sama dipindai dua kali.")

        total = sum(menus[mid].price * qty for mid, qty in merged.items())
        jatah_dipakai, kekurangan, used_each = calculate(
            total, [get_allowance(e, business_date) for e in employees]
        )
        try:
            with db_tx.atomic():
                tx = Transaction.objects.create(
                    business_date=business_date,
                    shift=employees[0].shift,
                    total=total,
                    jatah_dipakai=jatah_dipakai,
                    kekurangan=kekurangan,
                    status=Transaction.Status.MENUNGGU_TTD,
                    petugas=petugas,
                )
                TransactionItem.objects.bulk_create(
                    [
                        TransactionItem(
                            transaction=tx,
                            menu=menus[mid],
                            name_snapshot=menus[mid].name,
                            price_snapshot=menus[mid].price,
                            qty=qty,
                        )
                        for mid, qty in merged.items()
                    ]
                )
                TransactionParticipant.objects.bulk_create(
                    [
                        TransactionParticipant(
                            transaction=tx, employee=e, business_date=business_date, jatah_dipakai=used
                        )
                        for e, used in zip(employees, used_each)
                    ]
                )
        except IntegrityError:
            raise TransactionError("Karyawan sudah mengambil jatah hari ini.")
    return tx


def _mark_voided(tx, user, reason):
    tx.status = Transaction.Status.BATAL
    tx.voided_by = user
    tx.voided_at = timezone.now()
    tx.void_reason = reason[:255]
    tx.save(update_fields=["status", "voided_by", "voided_at", "void_reason"])
    tx.participants.update(is_active=False)  # jatah kembali tersedia


def expire_stale(now=None):
    """Batalkan otomatis transaksi menunggu_ttd yang melewati batas waktu. Return jumlah yang dibatalkan.

    Dipanggil saat scan, kirim transaksi, cek status, dan antrean tablet (tanpa scheduler terpisah).
    """
    now = now or timezone.now()
    cutoff = now - timedelta(minutes=PENDING_TIMEOUT_MINUTES)
    stale_ids = list(
        Transaction.objects.filter(status=Transaction.Status.MENUNGGU_TTD, created_at__lt=cutoff).values_list("pk", flat=True)
    )
    expired = 0
    for pk in stale_ids:
        with db_tx.atomic():
            tx = Transaction.objects.select_for_update().get(pk=pk)
            if tx.status != Transaction.Status.MENUNGGU_TTD:
                continue
            _mark_voided(tx, None, f"Kedaluwarsa: tidak ditandatangani dalam {PENDING_TIMEOUT_MINUTES} menit")
            audit.record(
                None,
                audit.TRANSACTION_EXPIRE,
                obj=tx,
                detail={
                    "timeout_minutes": PENDING_TIMEOUT_MINUTES,
                    "total": tx.total,
                    "created_by": tx.petugas_id,
                    "signed": tx.participants.filter(signed_at__isnull=False).count(),
                },
            )
            expired += 1
    return expired


def cancel_transaction(tx_id, user, reason=""):
    """Batalkan transaksi yang masih menunggu tanda tangan dan belum ada yang menandatangani.

    Petugas hanya boleh membatalkan transaksi buatannya sendiri; super_admin boleh semua.
    """
    with db_tx.atomic():
        tx = Transaction.objects.select_for_update().get(pk=tx_id)
        if tx.status != Transaction.Status.MENUNGGU_TTD:
            raise TransactionError("Hanya transaksi yang menunggu tanda tangan yang bisa dibatalkan.")
        if user.role != Role.SUPER_ADMIN and tx.petugas_id != user.pk:
            raise TransactionForbidden("Transaksi ini dibuat petugas lain. Hanya pembuatnya atau super admin yang bisa membatalkan.")
        if tx.participants.filter(signed_at__isnull=False).exists():
            raise TransactionError("Transaksi sudah ada tanda tangan. Pembatalan hanya bisa oleh super admin (void).")
        reason = (reason or "").strip() or "Dibatalkan sebelum tanda tangan"
        _mark_voided(tx, user, reason)
        audit.record(
            user,
            audit.TRANSACTION_CANCEL,
            obj=tx,
            detail={"reason": reason[:255], "total": tx.total, "created_by": tx.petugas_id},
        )
    return tx


def void_transaction(tx_id, reason, user):
    """Void oleh super_admin: alasan wajib, jatah kembali tersedia, dicatat di audit log."""
    reason = (reason or "").strip()
    if not reason:
        raise TransactionError("Alasan wajib diisi.")
    with db_tx.atomic():
        tx = Transaction.objects.select_for_update().get(pk=tx_id)
        if tx.status == Transaction.Status.BATAL:
            raise TransactionError("Transaksi ini sudah dibatalkan.")
        previous = tx.status
        _mark_voided(tx, user, reason)
        audit.record(
            user,
            audit.TRANSACTION_VOID,
            obj=tx,
            detail={
                "reason": reason,
                "previous_status": previous,
                "total": tx.total,
                "jatah_dipakai": tx.jatah_dipakai,
                "kekurangan": tx.kekurangan,
                "niks": list(tx.participants.values_list("employee__nik", flat=True)),
            },
        )
    return tx


def sign_participant(participant_id, signature_data, actor=None):
    """Simpan tanda tangan satu pemilik barcode. Jika semua sudah tanda tangan, transaksi selesai.

    Idempoten: tanda tangan yang sudah tersimpan tidak ditimpa (aman untuk kirim ulang saat koneksi putus).
    actor: pengguna yang mengirim. Akun tablet bebas; petugas/super_admin (mode satu tablet) hanya untuk
    transaksi yang ia buat sendiri.
    """
    expire_stale()
    try:
        raw = signature_utils.decode_signature(signature_data)
    except signature_utils.SignatureError as exc:
        raise TransactionError(str(exc))

    tx_id = TransactionParticipant.objects.values_list("transaction_id", flat=True).get(pk=participant_id)
    with db_tx.atomic():
        tx = Transaction.objects.select_for_update().get(pk=tx_id)
        participant = tx.participants.select_for_update().get(pk=participant_id)
        if actor is not None and actor.role != Role.TABLET and tx.petugas_id != actor.pk:
            raise TransactionForbidden("Layar tanda tangan hanya bisa dibuka oleh petugas yang membuat transaksi ini.")
        if participant.signed_at is not None:
            return tx  # sudah tersimpan
        if tx.status != Transaction.Status.MENUNGGU_TTD or not participant.is_active:
            raise TransactionError("Transaksi sudah dibatalkan atau kedaluwarsa. Minta petugas membuat transaksi baru.")
        participant.signature.save(f"trx{tx.pk}-p{participant.pk}.png", ContentFile(raw), save=False)
        participant.signed_at = timezone.now()
        participant.save(update_fields=["signature", "signed_at"])
        if not tx.participants.filter(signed_at__isnull=True).exists():
            tx.status = Transaction.Status.SELESAI
            tx.save(update_fields=["status"])
    return tx
