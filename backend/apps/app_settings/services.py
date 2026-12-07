from django.db import transaction

from apps.audit import services as audit

from .models import Setting

# Daftar setting yang dikenal. Tambah key baru di sini. Nilai disimpan sebagai teks dan di-cast
# sesuai "type" (default int; "bool" disimpan sebagai "true"/"false").
DEFINITIONS = {
    "DAILY_ALLOWANCE": {
        "default": 8500,
        "label": "Jatah makan per hari",
        "description": "Nominal jatah makan per karyawan per hari, dalam rupiah.",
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
}


class UnknownSetting(KeyError):
    pass


def definition(key):
    if key not in DEFINITIONS:
        raise UnknownSetting(key)
    return DEFINITIONS[key]


def _cast(d, raw):
    return raw == "true" if d.get("type") == "bool" else int(raw)


def _store(d, value):
    return ("true" if value else "false") if d.get("type") == "bool" else str(value)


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
