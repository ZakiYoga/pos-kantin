from decimal import Decimal
from io import BytesIO

from django.db import transaction
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font

from apps.audit import services as audit

from .models import Employee, Position, Shift

MAX_ROWS = 5000
COLUMNS = {"nik": "NIK", "nama": "Nama", "jabatan": "Jabatan", "shift": "Shift", "departemen": "Departemen"}
REQUIRED = ("nik", "nama", "jabatan", "shift")


class ImportFileError(Exception):
    """File tidak bisa diproses sama sekali (bukan error per baris)."""


def _text(value):
    if value is None:
        return ""
    if isinstance(value, (int, Decimal)) or (isinstance(value, float) and value.is_integer()):
        return str(int(value))  # NIK numerik di Excel: 12345.0 -> "12345"
    return str(value).strip()


def _shift_key(name):
    key = name.strip().lower()
    return key[6:].strip() if key.startswith("shift ") else key


def build_template():
    wb = Workbook()
    ws = wb.active
    ws.title = "Karyawan"
    ws.append([COLUMNS[k] for k in ("nik", "nama", "jabatan", "shift", "departemen")])
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for col, width in zip("ABCDE", (18, 32, 24, 12, 24)):
        ws.column_dimensions[col].width = width
    # Kolom NIK diformat teks agar angka 0 di depan tidak hilang
    for row in range(2, 1002):
        ws.cell(row=row, column=1).number_format = "@"

    guide = wb.create_sheet("Petunjuk")
    for line in [
        "Isi data mulai baris 2 di sheet Karyawan. Jangan ubah nama kolom.",
        "NIK, Nama, Jabatan, Shift wajib diisi. Departemen boleh kosong.",
        "Shift diisi Pagi, Siang, atau Malam.",
        "Jabatan yang belum ada akan dibuat otomatis.",
        "NIK yang sudah terdaftar akan diperbarui datanya (tidak dianggap error).",
        f"Maksimal {MAX_ROWS} baris per file.",
    ]:
        guide.append([line])
    guide.column_dimensions["A"].width = 80

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def import_employees(file_obj, user):
    try:
        wb = load_workbook(file_obj, read_only=True, data_only=True)
    except Exception:
        raise ImportFileError("File bukan Excel (.xlsx) yang valid.")

    rows = wb.active.iter_rows(values_only=True)
    header = next(rows, None)
    if not header or not any(h is not None for h in header):
        raise ImportFileError("File kosong.")
    index = {str(h).strip().lower(): i for i, h in enumerate(header) if h is not None}
    missing = [COLUMNS[k] for k in REQUIRED if k not in index]
    if missing:
        raise ImportFileError(f"Kolom tidak ditemukan: {', '.join(missing)}.")

    def cell(row, key):
        i = index.get(key)
        return _text(row[i]) if i is not None and i < len(row) else ""

    shifts = {_shift_key(s.name): s for s in Shift.objects.all()}
    positions = {p.name.lower(): p for p in Position.objects.all()}
    existing = {e.nik: e for e in Employee.objects.all()}
    seen = set()
    result = {"total": 0, "created": 0, "updated": 0, "new_positions": 0, "errors": []}

    with transaction.atomic():
        for number, row in enumerate(rows, start=2):
            nik, name, pos_name = cell(row, "nik"), cell(row, "nama"), cell(row, "jabatan")
            shift_name, department = cell(row, "shift"), cell(row, "departemen")
            if not any((nik, name, pos_name, shift_name, department)):
                continue  # baris kosong
            result["total"] += 1
            if result["total"] > MAX_ROWS:
                raise ImportFileError(f"Maksimal {MAX_ROWS} baris per file.")

            problems = []
            if not nik:
                problems.append("NIK kosong")
            elif len(nik) > 30:
                problems.append("NIK maksimal 30 karakter")
            elif nik in seen:
                problems.append("NIK dobel di dalam file")
            if not name:
                problems.append("Nama kosong")
            elif len(name) > 150:
                problems.append("Nama maksimal 150 karakter")
            if not pos_name:
                problems.append("Jabatan kosong")
            elif len(pos_name) > 100:
                problems.append("Jabatan maksimal 100 karakter")
            if len(department) > 100:
                problems.append("Departemen maksimal 100 karakter")

            shift = None
            if not shift_name:
                problems.append("Shift kosong")
            else:
                shift = shifts.get(_shift_key(shift_name))
                if shift is None:
                    problems.append(f"Shift '{shift_name}' tidak dikenal")

            position = positions.get(pos_name.lower()) if pos_name else None
            if position is not None and not position.is_active:
                problems.append(f"Jabatan '{position.name}' nonaktif")

            if problems:
                result["errors"].append({"row": number, "nik": nik, "message": "; ".join(problems)})
                continue

            if position is None:
                position = Position.objects.create(name=pos_name)
                positions[pos_name.lower()] = position
                result["new_positions"] += 1

            seen.add(nik)
            employee = existing.get(nik)
            if employee:
                employee.name, employee.position, employee.shift = name, position, shift
                employee.department = department
                employee.save(update_fields=["name", "position", "shift", "department"])
                result["updated"] += 1
            else:
                existing[nik] = Employee.objects.create(
                    nik=nik, name=name, position=position, shift=shift, department=department
                )
                result["created"] += 1

    result["failed"] = len(result["errors"])
    audit.record(
        user,
        audit.EMPLOYEE_IMPORT,
        detail={k: result[k] for k in ("total", "created", "updated", "failed", "new_positions")},
    )
    return result
