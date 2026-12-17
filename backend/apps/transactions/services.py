import math
from datetime import timedelta

from django.core.files.base import ContentFile
from django.db import IntegrityError
from django.db import transaction as db_tx
from django.utils import timezone

from apps.accounts.models import Role
from apps.app_settings.services import box_shift_ids, get_setting, single_tablet_mode, signature_required
from apps.audit import services as audit
from apps.barcodes.models import EmployeeBarcode
from apps.employees.models import Employee
from apps.employees.services import get_allowance
from apps.menu.models import MenuItem

from . import signature as signature_utils
from .models import ScanThrottle, Transaction, TransactionItem, TransactionParticipant

KIND = Transaction.Kind
STATUS = Transaction.Status
OPEN = (STATUS.DRAFT, STATUS.MENUNGGU_TTD)  # status yang masih bisa diubah dan menahan jatah

MAX_BARCODES = 2
MAX_QTY = 99
# Draft dan transaksi menunggu tanda tangan (termasuk yang di daftar tunggu) dibatalkan otomatis
# setelah ini agar jatah tidak tertahan
PENDING_TIMEOUT_MINUTES = 20
# Pembatasan scan tablet self-service
SCAN_LIMIT_PER_MINUTE = 10
SCAN_INVALID_LIMIT = 5
SCAN_LOCK_SECONDS = 30
TABLET_GENERIC_ERROR = "Kartu tidak dikenal atau tidak berlaku. Silakan hubungi petugas."


class TransactionError(Exception):
    """Pesan sudah siap ditampilkan ke petugas. `tablet_message` = versi untuk tablet (tanpa nama/rincian)."""

    def __init__(self, message, tablet_message=None):
        super().__init__(message)
        self.tablet_message = tablet_message or message


class TransactionForbidden(TransactionError):
    """Aksi tidak diizinkan untuk pengguna ini (dipetakan ke 403)."""


class InvalidCard(TransactionError):
    """Kode tidak dikenal atau barcode sudah tidak berlaku. Dihitung untuk pembatasan scan."""


class ScanThrottled(TransactionError):
    """Scan dibatasi (terlalu cepat atau terkunci)."""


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
    berurutan per orang. Return (allowance_used, kekurangan, [terpakai per orang]).
    Sisa jatah yang tidak terpakai hangus (tidak ada kembalian).
    """
    remaining = total
    used = []
    for allowance in allowances:
        portion = min(remaining, allowance)
        used.append(portion)
        remaining -= portion
    return sum(used), remaining, used


# ---------------------------------------------------------------- pencarian karyawan dan jenis transaksi

def _within_shift(shift, now=None):
    """True jika jam lokal berada dalam jam shift (mendukung shift yang melewati tengah malam)."""
    current = timezone.localtime(now).time().replace(second=0, microsecond=0)
    if shift.start_time <= shift.end_time:
        return shift.start_time <= current <= shift.end_time
    return current >= shift.start_time or current <= shift.end_time


def _find_employee(code):
    """Validasi kartu: dikenal, barcode aktif, karyawan aktif, shift dilayani. Belum memeriksa pemakaian jatah."""
    code = normalize_code(code)
    if not code:
        raise InvalidCard("Kode barcode kosong.", TABLET_GENERIC_ERROR)
    barcode = EmployeeBarcode.objects.select_related("employee__shift", "employee__position").filter(code=code).first()
    if barcode is None:
        raise InvalidCard("Kartu tidak dikenal. Scan ulang; jika tetap gagal, hubungi admin.", TABLET_GENERIC_ERROR)
    if not barcode.is_active:
        raise InvalidCard(
            "Kartu ini sudah diganti atau tidak berlaku. Minta karyawan memakai kartu terbaru, atau hubungi admin.",
            TABLET_GENERIC_ERROR,
        )
    employee = barcode.employee
    if not employee.is_active:
        raise TransactionError(
            f"{employee.name} sudah nonaktif. Hubungi admin jika ini keliru.",
            "Kartu Anda tidak dapat dipakai. Silakan hubungi petugas.",
        )
    shift = employee.shift
    box_ids = box_shift_ids()
    if not shift.is_active and shift.pk not in box_ids:
        raise TransactionError(
            f"{employee.name} berada di shift {shift.name}, yang belum dilayani kantin.",
            "Shift Anda belum dilayani kantin. Silakan hubungi petugas.",
        )
    if not _within_shift(shift):
        hours = f"{shift.start_time:%H:%M}-{shift.end_time:%H:%M}"
        raise TransactionError(
            f"{employee.name} (shift {shift.name}) hanya bisa scan pukul {hours}.",
            f"Di luar jam shift Anda ({hours}).",
        )
    return employee


def _allowance_participant(employee, business_date):
    """Partisipan transaksi jatah aktif karyawan pada tanggal bisnis (draft, menunggu tanda tangan, atau selesai)."""
    return (
        TransactionParticipant.objects.filter(
            employee=employee, business_date=business_date, is_active=True, counts_allowance=True
        )
        .select_related("transaction")
        .first()
    )


def resolve_kind(employee, business_date):
    """Jenis transaksi untuk karyawan yang scan: ("new", None), ("revise", tx) atau ("tambahan", tx jatah selesai)."""
    participant = _allowance_participant(employee, business_date)
    if participant is None:
        return "new", None
    tx = participant.transaction
    return ("revise", tx) if tx.status in OPEN else ("tambahan", tx)


# ---------------------------------------------------------------- pesanan

def _merge_items(items):
    merged = {}
    for menu_id, qty in items:
        merged[menu_id] = merged.get(menu_id, 0) + qty
        if merged[menu_id] > MAX_QTY:
            raise TransactionError(f"Jumlah per menu maksimal {MAX_QTY}.")
    return merged


def _load_menus(merged):
    menus = {m.pk: m for m in MenuItem.objects.filter(pk__in=merged)}
    if any(mid not in menus or not menus[mid].is_active for mid in merged):
        raise TransactionError("Ada menu yang sudah tidak tersedia. Muat ulang halaman kasir.")
    return menus


def _replace_items(tx, merged, menus):
    tx.items.all().delete()
    TransactionItem.objects.bulk_create(
        [
            TransactionItem(
                transaction=tx, menu=menus[mid], name_snapshot=menus[mid].name, price_snapshot=menus[mid].price, qty=qty
            )
            for mid, qty in merged.items()
        ]
    )
    return sum(menus[mid].price * qty for mid, qty in merged.items())


def _recalculate(tx, total):
    """Hitung ulang total, jatah, kekurangan, dan jatah per pemilik barcode."""
    participants = list(tx.participants.select_related("employee__position").order_by("id"))
    allowance, kekurangan, used_each = calculate(total, [get_allowance(p.employee, tx.business_date) for p in participants])
    for participant, used in zip(participants, used_each):
        participant.allowance_used = used
        participant.save(update_fields=["allowance_used"])
    tx.total, tx.allowance_used, tx.kekurangan = total, allowance, kekurangan


def _claim(tx, actor):
    """Transaksi yang dibuat tablet dipegang petugas pertama yang mengubah atau mengirimnya."""
    if actor is not None and actor.role != Role.TABLET:
        tx.petugas = actor


# ---------------------------------------------------------------- jatah box makan (shift yang ditandai di Pengaturan)

def _box_items(employees, box_ids=None):
    """Pesanan wajib {menu_id: qty}: satu box per karyawan yang shift-nya ada di daftar box."""
    box_ids = box_shift_ids() if box_ids is None else box_ids
    count = sum(1 for e in employees if e.shift_id in box_ids)
    if not count:
        return {}
    box = MenuItem.objects.filter(pk=get_setting("menu_box_makan"), is_active=True).first()
    if box is None:
        raise TransactionError("Menu box makan belum diatur atau tidak aktif. Hubungi admin.")
    return {box.pk: count}


def _enforce_box(employees, merged):
    """Semua shift box: pesanan harus persis box. Campuran: box tidak boleh berkurang."""
    box_ids = box_shift_ids()
    required = _box_items(employees, box_ids)
    if not required:
        return
    if all(e.shift_id in box_ids for e in employees):
        if merged != required:
            raise TransactionError("Karyawan shift siang/malam hanya mendapat box makan.")
    elif any(merged.get(mid, 0) < qty for mid, qty in required.items()):
        raise TransactionError("Box makan karyawan shift siang/malam tidak boleh dihapus.")


def _auto_send_if_box(tx, actor, show):
    """Draft yang isinya hanya box langsung dikirim ke tanda tangan: petugas tidak perlu memilih apa pun."""
    box_ids = box_shift_ids()
    employees = [p.employee for p in tx.participants.select_related("employee")]
    if employees and all(e.shift_id in box_ids for e in employees):
        return send_to_sign(tx.pk, actor, show)
    return tx


def _create_draft(employees, creator, business_date):
    required = _box_items(employees)  # dicek dulu agar galat tidak meninggalkan draft
    try:
        with db_tx.atomic():
            tx = Transaction.objects.create(
                kind=KIND.ALLOWANCE,
                status=STATUS.DRAFT,
                business_date=business_date,
                shift=employees[0].shift,
                petugas=creator,
            )
            TransactionParticipant.objects.bulk_create(
                [TransactionParticipant(transaction=tx, employee=e, business_date=business_date) for e in employees]
            )
            if required:
                _recalculate(tx, _replace_items(tx, required, _load_menus(required)))
                tx.save()
    except IntegrityError:
        raise TransactionError("Karyawan sudah mengklaim kuota makan hari ini.")
    return tx


def _clear_signatures(tx):
    """Hapus tanda tangan yang sudah masuk (mis. pesanan diubah). Return jumlah yang dihapus."""
    cleared = 0
    for participant in tx.participants.all():
        if participant.signed_at or participant.signature:
            if participant.signature:
                participant.signature.delete(save=False)
            participant.signed_at = None
            participant.save(update_fields=["signature", "signed_at"])
            cleared += 1
    return cleared


def _try_show(tx):
    """Tampilkan di tablet jika kosong. Constraint database menjaga maksimal satu transaksi tampil."""
    try:
        with db_tx.atomic():
            tx.tablet_shown_at = timezone.now()
            tx.save(update_fields=["tablet_shown_at"])
        return True
    except IntegrityError:
        tx.tablet_shown_at = None
        return False


def _tablet_busy(business_date=None):
    return Transaction.objects.filter(status=STATUS.MENUNGGU_TTD, tablet_shown_at__isnull=False).exists()


def _promote_next(business_date):
    """Tablet kosong -> tampilkan transaksi tertua yang menunggu tanda tangan."""
    if single_tablet_mode() or _tablet_busy(business_date):
        return
    nxt = (
        Transaction.objects.select_for_update()
        .filter(kind=KIND.ALLOWANCE, status=STATUS.MENUNGGU_TTD, tablet_shown_at__isnull=True)
        .order_by("created_at", "id")
        .first()
    )
    if nxt:
        _try_show(nxt)


# ---------------------------------------------------------------- scan

def _throttle_row(user):
    ScanThrottle.objects.get_or_create(user=user)
    return ScanThrottle.objects.select_for_update().get(user=user)


def _throttle_enter(user):
    now = timezone.now()
    with db_tx.atomic():
        row = _throttle_row(user)
        if row.locked_until and row.locked_until > now:
            seconds = max(1, math.ceil((row.locked_until - now).total_seconds()))
            raise ScanThrottled(f"Terlalu banyak percobaan. Coba lagi dalam {seconds} detik.")
        if row.window_start is None or (now - row.window_start).total_seconds() >= 60:
            row.window_start, row.window_count = now, 0
        if row.window_count >= SCAN_LIMIT_PER_MINUTE:
            raise ScanThrottled("Scan terlalu cepat. Tunggu sebentar lalu coba lagi.")
        row.window_count += 1
        row.save()


def _throttle_result(user, valid):
    with db_tx.atomic():
        row = _throttle_row(user)
        if valid:
            row.consecutive_invalid = 0
        else:
            row.consecutive_invalid += 1
            if row.consecutive_invalid >= SCAN_INVALID_LIMIT:
                row.locked_until = timezone.now() + timedelta(seconds=SCAN_LOCK_SECONDS)
                row.consecutive_invalid = 0
        row.save()


def tablet_scan(code, user):
    expire_stale()
    business_date = get_business_date()
    _throttle_enter(user)
    try:
        employee = _find_employee(code)
    except InvalidCard:
        _throttle_result(user, valid=False)
        raise
    except TransactionError:
        _throttle_result(user, valid=True)
        raise
    _throttle_result(user, valid=True)

    with db_tx.atomic():
        Employee.objects.select_for_update().get(pk=employee.pk)
        kind, _ = resolve_kind(employee, business_date)
        if kind == "revise":
            raise TransactionError("Anda sudah dalam antrean.")
        if kind == "tambahan":
            if employee.shift_id in box_shift_ids():
                raise TransactionError("Kuota makan Anda hari ini sudah diklaim.")
            raise TransactionError("Kuota makan hari ini sudah diklaim. Untuk tambahan, silakan ke petugas.")
        tx = _create_draft([employee], user, business_date)
        return _auto_send_if_box(tx, user, show=True)


def kasir_scan(code, actor):
    """Scan di kasir (petugas). Jenis ditentukan otomatis: draft baru, revisi transaksi yang ada, atau tambahan.

    Return (kind, employee, transaction, created) dengan kind "allowance" atau "tambahan".
    Karyawan shift box langsung masuk ke tanda tangan (tanpa pilih menu).
    """
    expire_stale()
    business_date = get_business_date()
    employee = _find_employee(code)
    with db_tx.atomic():
        Employee.objects.select_for_update().get(pk=employee.pk)
        kind, tx = resolve_kind(employee, business_date)
        if kind == "new":
            tx = _create_draft([employee], actor, business_date)
            tx = _auto_send_if_box(tx, actor, show=not single_tablet_mode())
            return "allowance", employee, tx, True
        return ("allowance" if kind == "revise" else "tambahan"), employee, tx, False


def kasir_lookup(code):
    """Cek kartu dan jatah tanpa membuat draft."""
    expire_stale()
    business_date = get_business_date()
    employee = _find_employee(code)
    kind, _ = resolve_kind(employee, business_date)
    if kind == "revise":
        raise TransactionError(f"{employee.name} masih punya transaksi yang belum selesai.")
    if kind == "tambahan":
        raise TransactionError(f"{employee.name} sudah mengklaim kuota makan hari ini.")
    return employee, get_allowance(employee, business_date)


# ---------------------------------------------------------------- transaksi jatah: ubah, kirim, tampilkan, gabung

def set_items(tx_id, items, actor):
    """Ganti seluruh pesanan selama draft atau menunggu tanda tangan. Mengubah pesanan menunggu_ttd mengembalikannya ke draft."""
    merged = _merge_items(items)
    with db_tx.atomic():
        tx = Transaction.objects.select_for_update().get(pk=tx_id)
        if tx.kind != KIND.ALLOWANCE or tx.status not in OPEN:
            raise TransactionError("Pesanan hanya bisa diubah selama draft atau menunggu tanda tangan.")
        _enforce_box([p.employee for p in tx.participants.select_related("employee")], merged)
        menus = _load_menus(merged)
        existing = {i.menu_id: i.qty for i in tx.items.all()}
        if tx.status == STATUS.MENUNGGU_TTD and existing == merged:
            return tx  # tidak ada perubahan: jangan mengulang tanda tangan
        old_total, cleared = tx.total, 0
        was_shown = tx.tablet_shown_at is not None
        if tx.status == STATUS.MENUNGGU_TTD:
            cleared = _clear_signatures(tx)
            tx.status, tx.tablet_shown_at = STATUS.DRAFT, None  # tablet kembali ke layar scan
        _recalculate(tx, _replace_items(tx, merged, menus))
        _claim(tx, actor)
        tx.save()
        if was_shown and tx.status == STATUS.DRAFT:
            _promote_next(tx.business_date)
    return tx


def send_to_sign(tx_id, actor, show=True):
    """Draft -> menunggu_ttd. Tampil langsung di tablet jika kosong, selain itu masuk daftar tunggu di kasir.

    show=False untuk mode satu tablet (tanda tangan di tablet kasir, bukan tablet self-service).
    """
    with db_tx.atomic():
        tx = Transaction.objects.select_for_update().get(pk=tx_id)
        if tx.kind != KIND.ALLOWANCE or tx.status != STATUS.DRAFT:
            raise TransactionError("Hanya draft yang bisa dikirim ke tanda tangan.")
        if not tx.items.exists():
            raise TransactionError("Pilih minimal satu menu terlebih dahulu.")
        tx.status = STATUS.MENUNGGU_TTD if signature_required() else STATUS.SELESAI
        _claim(tx, actor)
        tx.save()
        if show and tx.status == STATUS.MENUNGGU_TTD:
            _try_show(tx)
    return tx


def show_on_tablet(tx_id, actor):
    """Petugas memilih transaksi dari daftar tunggu untuk ditampilkan di tablet."""
    with db_tx.atomic():
        tx = Transaction.objects.select_for_update().get(pk=tx_id)
        if tx.kind != KIND.ALLOWANCE or tx.status != STATUS.MENUNGGU_TTD:
            raise TransactionError("Hanya transaksi yang menunggu tanda tangan yang bisa ditampilkan di tablet.")
        if tx.tablet_shown_at:
            raise TransactionError("Transaksi ini sudah tampil di tablet.")
        if not _try_show(tx):
            raise TransactionError("Tablet sedang menampilkan transaksi lain. Tunggu sampai selesai.")
    return tx


def merge_drafts(ids, actor):
    """Gabungkan dua draft (satu pemilik barcode masing-masing) menjadi satu transaksi dengan dua partisipan."""
    if len(set(ids)) != 2:
        raise TransactionError("Pilih tepat dua draft untuk digabungkan.")
    with db_tx.atomic():
        txs = list(Transaction.objects.select_for_update().filter(pk__in=ids).order_by("created_at", "id"))
        if len(txs) != 2:
            raise TransactionError("Draft tidak ditemukan.")
        first, second = txs
        for tx in txs:
            if tx.kind != KIND.ALLOWANCE or tx.status != STATUS.DRAFT or tx.participants.count() != 1:
                raise TransactionError("Hanya dua draft dengan satu karyawan masing-masing yang bisa digabungkan.")
        if first.business_date != second.business_date:
            raise TransactionError("Draft harus berasal dari tanggal bisnis yang sama.")

        combined = {i.menu_id: i.qty for i in first.items.all()}
        for item in second.items.all():
            combined[item.menu_id] = combined.get(item.menu_id, 0) + item.qty
        menus = _load_menus(_merge_items(combined.items()))

        second.participants.update(transaction=first)  # pemilik kedua pindah ke transaksi pertama
        _replace_items(first, combined, menus)
        _recalculate(first, sum(menus[m].price * q for m, q in combined.items()))
        _claim(first, actor)
        first.save()
        _mark_voided(second, actor, "Digabung dengan transaksi lain")
        audit.record(actor, audit.TRANSACTION_MERGE, obj=first, detail={"into_id": first.pk, "merged_id": second.pk})
    return first


def create_transaction(petugas, items, codes, show=True):
    """Pintasan satu langkah (alur lama): draft + pesanan + kirim ke tanda tangan untuk 1-2 karyawan yang belum punya transaksi jatah.

    Untuk karyawan yang sudah punya transaksi (antrean, selesai), pakai alur scan kasir (revisi atau tambahan).
    Karyawan shift box: pesanan otomatis berupa box makan (items diabaikan).
    """
    expire_stale()
    codes = [normalize_code(c) for c in codes]
    if not codes:
        raise TransactionError("Scan kartu karyawan terlebih dahulu.")
    if len(codes) > MAX_BARCODES:
        raise TransactionError(f"Maksimal {MAX_BARCODES} barcode per transaksi.")
    if len(set(codes)) != len(codes):
        raise TransactionError("Kartu yang sama dipindai dua kali.")
    merged = _merge_items(items)
    business_date = get_business_date()

    with db_tx.atomic():
        first_pass = [_find_employee(c) for c in codes]
        list(Employee.objects.select_for_update().filter(pk__in=[e.pk for e in first_pass]).order_by("pk"))
        employees = [_find_employee(c) for c in codes]
        if len({e.pk for e in employees}) != len(employees):
            raise TransactionError("Kartu yang sama dipindai dua kali.")
        for employee in employees:
            kind, existing = resolve_kind(employee, business_date)
            if kind != "new":
                at = timezone.localtime(existing.created_at).strftime("%H:%M")
                raise TransactionError(f"{employee.name} sudah mengklaim kuota makan hari ini (pukul {at}).")
        box_ids = box_shift_ids()
        required = _box_items(employees, box_ids)
        if required and all(e.shift_id in box_ids for e in employees):
            merged = dict(required)
        else:
            _enforce_box(employees, merged)
        if not merged:
            raise TransactionError("Pilih minimal satu menu terlebih dahulu.")
        menus = _load_menus(merged)
        tx = _create_draft(employees, petugas, business_date)
        _recalculate(tx, _replace_items(tx, merged, menus))
        tx.status = STATUS.MENUNGGU_TTD if signature_required() else STATUS.SELESAI
        tx.save()
        if show and tx.status == STATUS.MENUNGGU_TTD:
            _try_show(tx)
    return tx


# ---------------------------------------------------------------- tambahan dan non-karyawan

def create_tambahan(actor, related_id, items):
    """Pesanan setelah transaksi jatah selesai: jatah 0, tunai penuh, tanpa tanda tangan, langsung selesai.

    Dicatat atas nama semua pemilik barcode transaksi jatah (dua barcode = dua partisipan).
    Tidak berlaku untuk karyawan shift box (hanya mendapat box makan).
    """
    if not items:
        raise TransactionError("Pilih minimal satu menu terlebih dahulu.")
    merged = _merge_items(items)
    with db_tx.atomic():
        related = Transaction.objects.select_for_update().get(pk=related_id)
        if related.kind != KIND.ALLOWANCE or related.status != STATUS.SELESAI or related.business_date != get_business_date():
            raise TransactionError("Tambahan hanya untuk karyawan yang transaksi kuota makannya sudah selesai hari ini.")
        box_ids = box_shift_ids()
        if any(p.employee.shift_id in box_ids for p in related.participants.select_related("employee")):
            raise TransactionError("Karyawan shift siang/malam hanya mendapat box makan; tidak ada tambahan.")
        menus = _load_menus(merged)
        tx = Transaction.objects.create(
            kind=KIND.TAMBAHAN,
            status=STATUS.SELESAI,
            related_transaction=related,
            business_date=related.business_date,
            shift=related.shift,
            petugas=actor,
        )
        total = _replace_items(tx, merged, menus)
        tx.total, tx.allowance_used, tx.kekurangan = total, 0, total
        tx.save()
        TransactionParticipant.objects.bulk_create(
            [
                TransactionParticipant(
                    transaction=tx, employee_id=p.employee_id, business_date=tx.business_date, counts_allowance=False
                )
                for p in related.participants.order_by("id")
            ]
        )
    return tx


def create_non_karyawan(actor, items, buyer_type="tamu"):
    """Penjualan anonim untuk non-karyawan: tanpa karyawan, jatah, atau tanda tangan; tunai penuh, langsung selesai."""
    if not items:
        raise TransactionError("Pilih minimal satu menu terlebih dahulu.")
    merged = _merge_items(items)
    with db_tx.atomic():
        menus = _load_menus(merged)
        tx = Transaction.objects.create(
            kind=KIND.NON_KARYAWAN, status=STATUS.SELESAI, business_date=get_business_date(),
            petugas=actor, buyer_type=buyer_type,
        )
        total = _replace_items(tx, merged, menus)
        tx.total, tx.allowance_used, tx.kekurangan = total, 0, total
        tx.save()
    return tx


# ---------------------------------------------------------------- batal, void, kedaluwarsa

def _mark_voided(tx, user, reason):
    tx.status = STATUS.BATAL
    tx.tablet_shown_at = None
    tx.voided_by = user if user is not None and user.role != Role.TABLET else None
    tx.voided_at = timezone.now()
    tx.void_reason = reason[:255]
    tx.save(update_fields=["status", "tablet_shown_at", "voided_by", "voided_at", "void_reason"])
    tx.participants.update(is_active=False)  # jatah kembali tersedia


def expire_stale(now=None):
    """Batalkan otomatis draft dan transaksi menunggu_ttd yang melewati batas waktu. Return jumlah yang dibatalkan.

    Dipanggil saat scan, kirim transaksi, cek status, dan polling kasir/tablet (tanpa scheduler terpisah).
    """
    now = now or timezone.now()
    cutoff = now - timedelta(minutes=PENDING_TIMEOUT_MINUTES)
    stale_ids = list(Transaction.objects.filter(status__in=OPEN, created_at__lt=cutoff).values_list("pk", flat=True))
    expired = 0
    for pk in stale_ids:
        with db_tx.atomic():
            tx = Transaction.objects.select_for_update().get(pk=pk)
            if tx.status not in OPEN:
                continue
            previous = tx.status
            _mark_voided(tx, None, f"Kedaluwarsa: tidak diselesaikan dalam {PENDING_TIMEOUT_MINUTES} menit")
            audit.record(
                None,
                audit.TRANSACTION_EXPIRE,
                obj=tx,
                detail={
                    "timeout_minutes": PENDING_TIMEOUT_MINUTES,
                    "total": tx.total,
                    "created_by": tx.petugas_id,
                    "previous_status": previous,
                    "signed": tx.participants.filter(signed_at__isnull=False).count(),
                },
            )
            _promote_next(tx.business_date)
            expired += 1
    return expired


def cancel_transaction(tx_id, user, reason=""):
    """Batalkan draft, atau transaksi menunggu tanda tangan yang belum ada tanda tangan.

    Draft boleh dibatalkan petugas mana pun (antrean bersama). Transaksi menunggu_ttd hanya oleh petugas yang
    memegangnya atau super_admin.
    """
    with db_tx.atomic():
        tx = Transaction.objects.select_for_update().get(pk=tx_id)
        if tx.kind != KIND.ALLOWANCE or tx.status not in OPEN:
            raise TransactionError("Hanya draft atau transaksi yang menunggu tanda tangan yang bisa dibatalkan.")
        if tx.status == STATUS.MENUNGGU_TTD:
            if user.role != Role.SUPER_ADMIN and tx.petugas_id != user.pk:
                raise TransactionForbidden(
                    "Transaksi ini dipegang petugas lain. Hanya petugas tersebut atau super admin yang bisa membatalkan."
                )
            if tx.participants.filter(signed_at__isnull=False).exists():
                raise TransactionError("Transaksi sudah ada tanda tangan. Pembatalan hanya bisa oleh super admin (void).")
        reason = (reason or "").strip() or (
            "Draft dibatalkan petugas" if tx.status == STATUS.DRAFT else "Dibatalkan sebelum tanda tangan"
        )
        previous = tx.status
        _mark_voided(tx, user, reason)
        audit.record(
            user,
            audit.TRANSACTION_CANCEL,
            obj=tx,
            detail={"reason": reason[:255], "total": tx.total, "created_by": tx.petugas_id, "previous_status": previous},
        )
        _promote_next(tx.business_date)
    return tx


def void_transaction(tx_id, reason, user):
    """Void oleh super_admin: alasan wajib, jatah kembali tersedia, dicatat di audit log.

    Void transaksi jatah tidak membatalkan tambahannya; void tambahan tidak mengubah jatah.
    """
    reason = (reason or "").strip()
    if not reason:
        raise TransactionError("Alasan wajib diisi.")
    with db_tx.atomic():
        tx = Transaction.objects.select_for_update().get(pk=tx_id)
        if tx.status == STATUS.BATAL:
            raise TransactionError("Transaksi ini sudah dibatalkan.")
        previous = tx.status
        _mark_voided(tx, user, reason)
        audit.record(
            user,
            audit.TRANSACTION_VOID,
            obj=tx,
            detail={
                "reason": reason,
                "kind": tx.kind,
                "previous_status": previous,
                "total": tx.total,
                "allowance_used": tx.allowance_used,
                "kekurangan": tx.kekurangan,
                "nips": list(tx.participants.values_list("employee__nip", flat=True)),
            },
        )
    return tx


# ---------------------------------------------------------------- tanda tangan

def sign_participant(participant_id, signature_data, actor=None):
    """Simpan tanda tangan satu pemilik barcode. Jika semua sudah tanda tangan, transaksi selesai dan tablet kembali ke layar scan.

    Idempoten: tanda tangan yang sudah tersimpan tidak ditimpa (aman untuk kirim ulang saat koneksi putus).
    actor: akun tablet hanya untuk transaksi yang sedang tampil di tablet; petugas/super_admin (mode satu tablet)
    hanya untuk transaksi yang dipegangnya.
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
            raise TransactionForbidden("Layar tanda tangan hanya bisa dibuka oleh petugas yang memegang transaksi ini.")
        if participant.signed_at is not None:
            return tx  # sudah tersimpan
        if tx.status != STATUS.MENUNGGU_TTD or not participant.is_active:
            raise TransactionError("Transaksi sudah dibatalkan, kedaluwarsa, atau pesanannya sedang diubah. Minta petugas.")
        if actor is not None and actor.role == Role.TABLET and tx.tablet_shown_at is None:
            raise TransactionError("Transaksi ini belum ditampilkan di tablet.")
        participant.signature.save(f"trx{tx.pk}-p{participant.pk}.png", ContentFile(raw), save=False)
        participant.signed_at = timezone.now()
        participant.save(update_fields=["signature", "signed_at"])
        if not tx.participants.filter(signed_at__isnull=True).exists():
            tx.status, tx.tablet_shown_at = STATUS.SELESAI, None
            tx.save(update_fields=["status", "tablet_shown_at"])
            _promote_next(tx.business_date)
    return tx


# ---------------------------------------------------------------- antrean (kasir dan tablet)

def kasir_queue():
    """Antrean hari ini: draft (menunggu petugas), daftar tunggu (menunggu_ttd belum tampil), dan yang sedang tampil di tablet."""
    today = get_business_date()
    rows = list(
        Transaction.objects.filter(kind=KIND.ALLOWANCE, status__in=OPEN)
        .select_related("shift", "petugas", "related_transaction")
        .prefetch_related("items", "participants__employee__position")
        .order_by("created_at", "id")
    )
    shown = next((t for t in rows if t.tablet_shown_at), None)
    return {
        "drafts": [t for t in rows if t.status == STATUS.DRAFT],
        "waiting": [t for t in rows if t.status == STATUS.MENUNGGU_TTD and not t.tablet_shown_at],
        "shown": shown,
    }


def tablet_state():
    """Yang tampil di tablet: transaksi yang dipilih dan pemilik barcode berikutnya yang harus menandatangani."""
    expire_stale()
    today = get_business_date()
    tx = (
        Transaction.objects.filter(status=STATUS.MENUNGGU_TTD, tablet_shown_at__isnull=False)
        .prefetch_related("items", "participants__employee__position")
        .order_by("tablet_shown_at", "id")
        .first()
    )
    if tx is None:
        return None, None
    participant = next((p for p in tx.participants.all() if p.is_active and p.signed_at is None), None)
    return tx, participant