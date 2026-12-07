import calendar
from dataclasses import dataclass
from datetime import date, timedelta

DAYS = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
MONTHS = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]


class ReportError(Exception):
    """Pesan sudah siap ditampilkan ke pengguna."""


def rupiah(amount):
    return "Rp " + f"{int(amount):,}".replace(",", ".")


def long_date(d):
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def short_date(d):
    return f"{d.day:02d}/{d.month:02d}/{d.year}"


@dataclass(frozen=True)
class Period:
    kind: str
    start: date
    end: date
    label: str

    def as_dict(self):
        return {"kind": self.kind, "start": self.start.isoformat(), "end": self.end.isoformat(), "label": self.label}

    @property
    def file_part(self):
        end = "" if self.end == self.start else f"_sd_{self.end:%Y%m%d}"
        return f"{self.start:%Y%m%d}{end}"


def resolve_period(kind, anchor):
    """Harian = tanggal itu; Mingguan = Senin-Minggu yang memuat tanggal itu; Bulanan = bulan tanggal itu."""
    if kind == "daily":
        return Period(kind, anchor, anchor, f"Harian: {DAYS[anchor.weekday()]}, {long_date(anchor)}")
    if kind == "weekly":
        start = anchor - timedelta(days=anchor.weekday())
        end = start + timedelta(days=6)
        return Period(kind, start, end, f"Mingguan: {long_date(start)} - {long_date(end)}")
    if kind == "monthly":
        start = anchor.replace(day=1)
        end = anchor.replace(day=calendar.monthrange(anchor.year, anchor.month)[1])
        return Period(kind, start, end, f"Bulanan: {MONTHS[anchor.month - 1]} {anchor.year}")
    raise ReportError("Periode harus harian, mingguan, atau bulanan.")
