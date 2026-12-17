from apps.reports.formats import rupiah

LABELS = {
    "setting.update": "Ubah pengaturan",
    "shift.update_hours": "Ubah jam shift",
    "employee.import": "Import karyawan",
    "barcode.generate": "Buat barcode",
    "barcode.reissue": "Terbitkan kode baru",
    "menu.price_change": "Ubah harga menu",
    "transaction.cancel": "Batalkan transaksi",
    "transaction.void": "Void transaksi",
    "transaction.expire": "Transaksi kedaluwarsa",
    "transaction.revise": "Ubah pesanan",
    "transaction.merge": "Gabung transaksi",
}


def summarize(action, d):
    """Ringkasan satu baris berbahasa Indonesia dari detail audit log."""
    try:
        if action == "setting.update":
            return f"{d['key']}: {d['old']} → {d['new']}"
        if action == "shift.update_hours":
            return f"Shift {d['name']}: {d['old']} → {d['new']}"
        if action == "employee.import":
            return f"{d['created']} baru, {d['updated']} diperbarui, {d['failed']} gagal (dari {d['total']} baris)"
        if action == "barcode.generate":
            return f"{d['count']} barcode dibuat"
        if action == "barcode.reissue":
            return f"NIP {d.get('nip') or d['nik']}. Alasan: {d['reason']}"
        if action == "menu.price_change":
            return f"{d['name']}: {rupiah(d['old'])} → {rupiah(d['new'])}"
        if action == "transaction.cancel":
            return f"Total {rupiah(d['total'])}. Alasan: {d['reason']}"
        if action == "transaction.void":
            return f"Total {rupiah(d['total'])}. Alasan: {d['reason']}"
        if action == "transaction.revise":
            return f"Total {rupiah(d['old_total'])} → {rupiah(d['new_total'])}; {d['cleared_signatures']} tanda tangan dihapus"
        if action == "transaction.merge":
            return f"Transaksi #{d['merged_id']} digabung ke #{d['into_id']}"
        if action == "transaction.expire":
            return f"Tidak ditandatangani dalam {d['timeout_minutes']} menit (total {rupiah(d['total'])})"
    except (KeyError, TypeError):
        pass
    return ""
