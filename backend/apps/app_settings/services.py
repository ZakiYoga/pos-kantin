from django.db import transaction

from apps.audit import services as audit

from .models import Setting

# Daftar setting yang dikenal. Tambah key baru di sini. Nilai disimpan sebagai teks dan di-cast
# sesuai "type": "int" (default), "bool" ("true"/"false"), atau "ids" (daftar ID dipisah koma).
DEFINITIONS = {
    "DAILY_ALLOWANCE": {
        "default": 8500,
        "label": "Kuota makan per hari",
        "description": "Nominal kuota makan per karyawan per hari, dalam rupiah.",
    },
    "auto_logout_menit": {
        "default": 30,
        "min": 0,
        "max": 480,
        "label": "Keluar otomatis (menit)",
        "description": "Petugas dan admin keluar otomatis jika tidak ada aktivitas selama waktu ini. Isi 0 untuk menonaktifkan. Tidak berlaku untuk tablet tanda tangan.",
    },
    "mode_satu_tablet": {
        "type": "bool",
        "default": False,
        "label": "Mode satu tablet",
        "description": "Karyawan tanda tangan di tablet kasir yang sama. Matikan jika kantin memakai tablet tanda tangan terpisah.",
    },
    "menu_box_makan": {
        "default": 0,
        "label": "Menu box makan",
        "description": "Menu yang otomatis diberikan ke shift dengan box makan.",
    },
    "shift_box_ids": {
        "type": "ids",
        "default": [],
        "label": "Shift dengan box makan otomatis",
        "description": "Karyawan shift ini otomatis mendapat satu box makan saat scan.",
    },
    "wajib_tanda_tangan": {
        "type": "bool",
        "default": True,
        "label": "Wajib tanda tangan",
        "description": "Jika nonaktif, transaksi kuota makan langsung selesai tanpa tanda tangan karyawan.",
    },
}


class UnknownSetting(KeyError):
    pass


def definition(key):
    if key not in DEFINITIONS:
        raise UnknownSetting(key)
    return DEFINITIONS[key]


def _cast(d, raw):
    kind = d.get("type")
    if kind == "bool":
        return raw == "true"
    if kind == "ids":
        return [int(x) for x in raw.split(",") if x.strip()]
    return int(raw)


def _store(d, value):
    kind = d.get("type")
    if kind == "bool":
        return "true" if value else "false"
    if kind == "ids":
        return ",".join(str(int(v)) for v in sorted(set(value)))
    return str(value)


def get_setting(key):
    d = definition(key)
    row = Setting.objects.filter(key=key).first()
    return _cast(d, row.value) if row else d["default"]


def get_daily_allowance():
    return get_setting("DAILY_ALLOWANCE")


def single_tablet_mode():
    return get_setting("mode_satu_tablet")


def auto_logout_minutes():
    return get_setting("auto_logout_menit")


def box_shift_ids():
    """ID shift yang jatahnya berupa box makan otomatis."""
    return set(get_setting("shift_box_ids"))


def signature_required():
    return get_setting("wajib_tanda_tangan")


def list_settings():
    stored = {s.key: s.value for s in Setting.objects.all()}
    return [
        {
            "key": key,
            "type": d.get("type", "int"),
            "label": d["label"],
            "description": d["description"],
            "value": _cast(d, stored[key]) if key in stored else d["default"],
        }
        for key, d in DEFINITIONS.items()
    ]


@transaction.atomic
def update_setting(key, value, user):
    d = definition(key)
    old = get_setting(key)
    Setting.objects.update_or_create(key=key, defaults={"value": _store(d, value), "updated_by": user})
    audit.record(user, audit.SETTING_UPDATE, detail={"key": key, "old": old, "new": value})
    return value