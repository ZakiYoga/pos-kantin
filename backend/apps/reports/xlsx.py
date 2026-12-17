from io import BytesIO

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.properties import PageSetupProperties

from .signatures import signature_thumb

# Gambar tertanam membuat file besar; di atas batas ini kolom diisi teks "Sudah" (gambar tetap ada di PDF)
MAX_EXCEL_IMAGES = 1500
HEAD_FILL = PatternFill("solid", fgColor="EEF1F5")
RUPIAH = "#,##0"


def _sheet(wb, title, report, heading, landscape=False, first=True):
    ws = wb.active if first else wb.create_sheet()
    ws.title = title
    ws["A1"] = heading
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = f"Periode: {report['period'].label}"
    ws["A3"] = f"Shift: {report['shift'] or 'Semua shift'}"
    ws["A4"] = f"Dicetak: {timezone.localtime():%d/%m/%Y %H:%M}"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = "landscape" if landscape else "portrait"
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    return ws


def _header_row(ws, row, labels, widths):
    for col, (label, width) in enumerate(zip(labels, widths), start=1):
        cell = ws.cell(row=row, column=col, value=label)
        cell.font = Font(bold=True)
        cell.fill = HEAD_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[cell.column_letter].width = width
    ws.freeze_panes = ws.cell(row=row + 1, column=1)
    ws.print_title_rows = f"{row}:{row}"


def _non_karyawan_sheet(wb, report):
    """Sheet khusus pembelian langsung (karyawan dan tamu)."""
    if "non_karyawan" not in report:
        return
    ws = _sheet(wb, "Pembelian Langsung", report, "Pembelian Langsung", first=False)
    ws["A3"] = "Semua shift (pembelian langsung tidak punya shift)."
    _header_row(ws, 6, ["Tanggal", "Jam", "Pembeli", "Item", "Total", "Petugas", "Status"], [13, 7, 12, 52, 14, 20, 12])
    for i, r in enumerate(report["non_karyawan"], start=7):
        ws.cell(row=i, column=1, value=r["date"]).number_format = "dd/mm/yyyy"
        for col, key in enumerate(("time", "buyer", "items", "total", "petugas", "status"), start=2):
            ws.cell(row=i, column=col, value=r[key])
        ws.cell(row=i, column=5).number_format = RUPIAH
        if r["status"] == "Batal":
            for col in range(1, 8):
                ws.cell(row=i, column=col).font = Font(color="888888")


def _save(wb):
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def allowance_xlsx(report):
    wb = Workbook()
    ws = _sheet(wb, "Kuota Makan", report, "Laporan Kuota Makan Karyawan")
    _header_row(ws, 6, ["No", "Tanggal", "NIP", "Nama", "Shift", "Kuota terpakai", "Tanda tangan"], [6, 13, 16, 34, 10, 16, 26])
    images = 0
    row = 7
    for r in report["rows"]:
        ws.cell(row=row, column=1, value=r["no"])
        ws.cell(row=row, column=2, value=r["date"]).number_format = "dd/mm/yyyy"
        ws.cell(row=row, column=3, value=r["nip"])
        ws.cell(row=row, column=4, value=r["name"])
        ws.cell(row=row, column=5, value=r["shift"])
        ws.cell(row=row, column=6, value=r["allowance_used"]).number_format = RUPIAH
        thumb = signature_thumb(r["signature_path"], max_size=(150, 46)) if images < MAX_EXCEL_IMAGES else None
        if thumb:
            png, w, h = thumb
            image = XLImage(BytesIO(png))
            image.width, image.height = w, h
            ws.add_image(image, f"G{row}")
            ws.row_dimensions[row].height = max(h * 0.75 + 4, 18)  # piksel -> poin
            images += 1
        else:
            ws.cell(row=row, column=7, value="Sudah")
        for col in (1, 6, 7):
            ws.cell(row=row, column=col).alignment = Alignment(horizontal="center" if col != 6 else "right", vertical="center")
        row += 1
    ws.cell(row=row, column=5, value="Total").font = Font(bold=True)
    total = ws.cell(row=row, column=6, value=report["total_allowance_used"])
    total.font, total.number_format = Font(bold=True), RUPIAH
    ws.cell(row=row, column=7, value=f"{len(report['rows'])} baris").font = Font(bold=True)
    _non_karyawan_sheet(wb, report)
    return _save(wb)


def detail_xlsx(report):
    wb = Workbook()
    ws = _sheet(wb, "Detail", report, "Laporan Detail per Karyawan", landscape=True)
    if report.get("source_label"):
        ws["A5"] = f"Jenis: {report['source_label']}"
    _header_row(
        ws, 6,
        ["Tanggal", "Jam", "NIP", "Karyawan", "Jabatan", "Shift", "Menu", "Total", "Kuota terpakai", "Kekurangan", "Petugas", "Status", "Keterangan", "Jenis"],
        [12, 7, 16, 28, 20, 9, 46, 13, 14, 13, 18, 20, 30, 11],
    )
    row = 7
    for r in report["rows"]:
        menu = "\n".join(f"{i['name']} x{i['qty']} @{i['price']:,}".replace(",", ".") for i in r["items"]) or "Hanya nasi dan sayur"
        values = [
            r["date"], r["time"],
            "\n".join(p["nip"] for p in r["participants"]),
            "\n".join(p["name"] for p in r["participants"]),
            "\n".join(p["position"] for p in r["participants"]),
            r["shift"], menu, r["total"], r["allowance_used"], r["kekurangan"], r["petugas"], r["status_label"], r["void_reason"], r["kind_label"],
        ]
        for col, value in enumerate(values, start=1):
            cell = ws.cell(row=row, column=col, value=value)
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if col in (8, 9, 10):
                cell.number_format = RUPIAH
            if r["status"] == "batal":
                cell.font = Font(color="888888")
        ws.cell(row=row, column=1).number_format = "dd/mm/yyyy"
        row += 1
    t = report["totals"]
    ws.cell(row=row, column=7, value="Total (transaksi selesai)").font = Font(bold=True)
    for col, key in ((8, "total"), (9, "allowance_used"), (10, "kekurangan")):
        cell = ws.cell(row=row, column=col, value=t[key])
        cell.font, cell.number_format = Font(bold=True), RUPIAH
    ws.cell(row=row + 2, column=1, value="Jumlah transaksi: " + ", ".join(f"{k} {v}" for k, v in report["status_counts"].items()) + ". Transaksi batal tidak dihitung dalam total.")
    _non_karyawan_sheet(wb, report)
    return _save(wb)


def summary_xlsx(report):
    wb = Workbook()
    ws = _sheet(wb, "Ringkasan", report, "Laporan Ringkasan Kuota Makan")
    unit = "karyawan-hari" if report["days"] > 1 else "karyawan"
    _header_row(ws, 6, ["Keterangan", "Nilai"], [48, 20])
    figures = [
        ("Hari operasional (ada transaksi selesai)", report["days"], None),
        ("Jumlah transaksi selesai", report["transactions"], None),
        ("Karyawan aktif dalam cakupan", report["employees_in_scope"], None),
        (f"Mengklaim kuota ({unit})", report["took"], None),
        (f"Tidak mengklaim, kuota hangus ({unit})", report["not_took"], None),
        ("Total kuota terpakai", report["total_allowance_used"], RUPIAH),
        ("Kekurangan transaksi kuota makan", report["total_kekurangan"], RUPIAH),
        ("Pendapatan tambahan", report["total_tambahan"], RUPIAH),
        ("Pembelian langsung karyawan", report["total_beli_karyawan"], RUPIAH),
        ("Pembelian langsung tamu", report["total_beli_tamu"], RUPIAH),
        ("Total uang tunai yang harus disetor", report["total_setoran"], RUPIAH),
    ]
    for i, (label, value, fmt) in enumerate(figures, start=7):
        ws.cell(row=i, column=1, value=label)
        cell = ws.cell(row=i, column=2, value=value)
        if fmt:
            cell.number_format = fmt

    top = _sheet(wb, "Menu Terlaris", report, "Menu Terlaris", first=False)
    _header_row(top, 6, ["No", "Menu", "Jumlah terjual", "Nilai"], [6, 36, 16, 16])
    for i, m in enumerate(report["top_menu"], start=1):
        top.cell(row=6 + i, column=1, value=i)
        top.cell(row=6 + i, column=2, value=m["name"])
        top.cell(row=6 + i, column=3, value=m["qty"])
        top.cell(row=6 + i, column=4, value=m["value"]).number_format = RUPIAH
    _non_karyawan_sheet(wb, report)
    return _save(wb)
