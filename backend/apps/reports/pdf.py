from io import BytesIO

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.platypus.flowables import HRFlowable

from .formats import long_date, rupiah, short_date
from .signatures import signature_thumb

ACCENT = colors.HexColor("#1C4D8D")
GRID = colors.HexColor("#C9CED6")
HEAD_BG = colors.HexColor("#EEF1F5")
CANCEL_BG = colors.HexColor("#F6F6F6")

BASE = ParagraphStyle("base", fontName="Helvetica", fontSize=9, leading=11)
SMALL = ParagraphStyle("small", parent=BASE, fontSize=8, leading=10)
BOLD = ParagraphStyle("bold", parent=BASE, fontName="Helvetica-Bold")
RIGHT = ParagraphStyle("right", parent=BASE, alignment=2)
TITLE = ParagraphStyle("title", parent=BASE, fontName="Helvetica-Bold", fontSize=15, leading=19)
META = ParagraphStyle("meta", parent=BASE, fontSize=10, leading=14)


def _numbered_canvas(printed_by):
    stamp = timezone.localtime().strftime("%d/%m/%Y %H:%M")

    class NumberedCanvas(canvas.Canvas):
        """Menambahkan 'Halaman x dari y' dan keterangan cetak di setiap halaman."""

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._pages = []

        def showPage(self):
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._pages)
            for state in self._pages:
                self.__dict__.update(state)
                width = self._pagesize[0]
                self.setFont("Helvetica", 8)
                self.setFillGray(0.4)
                self.drawString(10 * mm, 6 * mm, f"Dicetak {stamp} oleh {printed_by}")
                self.drawRightString(width - 10 * mm, 6 * mm, f"Halaman {self._pageNumber} dari {total}")
                super().showPage()
            super().save()

    return NumberedCanvas


def _header(title, report):
    return [
        Paragraph(title, TITLE),
        Spacer(1, 2 * mm),
        HRFlowable(width="100%", thickness=1.2, color=ACCENT, spaceAfter=3 * mm),
        Paragraph(f"Periode: {report['period'].label}", META),
        Paragraph(f"Shift: {report['shift'] or 'Semua shift'}", META),
        *([Paragraph(f"Jenis: {report['source_label']}", META)] if report.get("source_label") else []),
        Spacer(1, 4 * mm),
    ]


def _build(story, pagesize, printed_by):
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=pagesize, leftMargin=10 * mm, rightMargin=10 * mm, topMargin=12 * mm, bottomMargin=14 * mm, title="Laporan"
    )
    doc.build(story, canvasmaker=_numbered_canvas(printed_by))
    return buffer.getvalue()


def _table_style(extra=()):
    return TableStyle(
        [
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("BACKGROUND", (0, 0), (-1, 0), HEAD_BG),
            ("GRID", (0, 0), (-1, -1), 0.25, GRID),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            *extra,
        ]
    )


def allowance_pdf(report, printed_by):
    """Laporan A (A4 portrait): kolom tanda tangan berisi gambar tanda tangan karyawan."""
    story = _header("Laporan Kuota Makan Karyawan", report)
    rows = report["rows"]
    if not rows:
        story.append(Paragraph("Tidak ada data pada periode ini.", BASE))
        return _build(story, A4, printed_by)

    widths = [10 * mm, 22 * mm, 34 * mm, 46 * mm, 16 * mm, 24 * mm, 38 * mm]
    data = [["No", "Tanggal", "NIP", "Nama", "Shift", "Kuota terpakai", "Tanda tangan"]]
    for r in rows:
        thumb = signature_thumb(r["signature_path"])
        if thumb:
            png, w, h = thumb
            scale = min((widths[6] - 4 * mm) / w, (9.5 * mm) / h)
            sign = Image(BytesIO(png), width=w * scale, height=h * scale)
        else:
            sign = ""
        data.append([str(r["no"]), short_date(r["date"]), r["nip"], Paragraph(r["name"], BASE), r["shift"], rupiah(r["allowance_used"]), sign])
    n = len(data)
    data.append(["", "", "", "", "Total", rupiah(report["total_allowance_used"]), f"{len(rows)} baris"])
    heights = [8 * mm] + [11.5 * mm] * (n - 1) + [8 * mm]
    table = Table(data, colWidths=widths, rowHeights=heights, repeatRows=1)
    table.setStyle(
        _table_style(
            [
                ("ALIGN", (0, 0), (0, -1), "CENTER"),
                ("ALIGN", (5, 0), (5, -1), "RIGHT"),
                ("ALIGN", (6, 0), (6, -1), "CENTER"),
                ("FONTNAME", (4, -1), (-1, -1), "Helvetica-Bold"),
                ("BACKGROUND", (0, -1), (-1, -1), HEAD_BG),
            ]
        )
    )
    story.append(table)
    return _build(story, A4, printed_by)


def _menu_cell(items):
    if not items:
        return Paragraph("Hanya nasi dan sayur", SMALL)
    return Paragraph("<br/>".join(f"{i['name']} x{i['qty']} @{rupiah(i['price'])}" for i in items), SMALL)


def detail_pdf(report, printed_by):
    """Laporan B (A4 landscape): per transaksi, termasuk yang batal (diberi status)."""
    story = _header("Laporan Detail per Karyawan", report)
    rows = report["rows"]
    if not rows:
        story.append(Paragraph("Tidak ada data pada periode ini.", BASE))
        return _build(story, landscape(A4), printed_by)

    widths = [26 * mm, 50 * mm, 80 * mm, 24 * mm, 22 * mm, 24 * mm, 26 * mm, 25 * mm]
    data = [["Waktu", "Karyawan", "Menu", "Total", "Kuota", "Kekurangan", "Petugas", "Status"]]
    cancelled = []
    for i, r in enumerate(rows, start=1):
        people = "<br/>".join(f"{p['name']} <font size=7 color='#555555'>({p['nip']})</font>" for p in r["participants"])
        status = r["status_label"] + (f" ({r['kind_label']})" if r["kind"] != "allowance" else "") + (f"<br/><font size=7 color='#555555'>{r['void_reason']}</font>" if r["status"] == "batal" and r["void_reason"] else "")
        data.append(
            [
                Paragraph(f"{short_date(r['date'])}<br/>{r['time']}", SMALL),
                Paragraph(people, SMALL),
                _menu_cell(r["items"]),
                rupiah(r["total"]),
                rupiah(r["allowance_used"]),
                rupiah(r["kekurangan"]),
                Paragraph(r["petugas"], SMALL),
                Paragraph(status, SMALL),
            ]
        )
        if r["status"] == "batal":
            cancelled.append(("BACKGROUND", (0, i), (-1, i), CANCEL_BG))
            cancelled.append(("TEXTCOLOR", (3, i), (5, i), colors.HexColor("#888888")))
    t = report["totals"]
    data.append(["Total (transaksi selesai)", "", "", rupiah(t["total"]), rupiah(t["allowance_used"]), rupiah(t["kekurangan"]), "", f"{t['n']} transaksi"])
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(
        _table_style(
            [
                ("ALIGN", (3, 0), (5, -1), "RIGHT"),
                ("SPAN", (0, -1), (2, -1)),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("BACKGROUND", (0, -1), (-1, -1), HEAD_BG),
                *cancelled,
            ]
        )
    )
    story.append(table)
    counts = report["status_counts"]
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph("Jumlah transaksi: " + ", ".join(f"{k} {v}" for k, v in counts.items()) + ". Transaksi batal tidak dihitung dalam total.", SMALL))
    return _build(story, landscape(A4), printed_by)


def summary_pdf(report, printed_by):
    """Laporan C (A4 portrait): ringkasan dan menu terlaris."""
    story = _header("Laporan Ringkasan Kuota Makan", report)
    unit = "karyawan-hari" if report["days"] > 1 else "karyawan"
    figures = [
        ["Hari operasional (ada transaksi selesai)", str(report["days"])],
        ["Jumlah transaksi selesai", str(report["transactions"])],
        ["Karyawan aktif dalam cakupan", str(report["employees_in_scope"])],
        [f"Mengklaim kuota ({unit})", str(report["took"])],
        [f"Tidak mengklaim, kuota hangus ({unit})", str(report["not_took"])],
        ["Total kuota terpakai", rupiah(report["total_allowance_used"])],
        ["Kekurangan transaksi kuota makan", rupiah(report["total_kekurangan"])],
        ["Pendapatan tambahan", rupiah(report["total_tambahan"])],
        ["Pembelian langsung karyawan", rupiah(report["total_beli_karyawan"])],
        ["Pembelian langsung tamu", rupiah(report["total_beli_tamu"])],
        ["Total uang tunai yang harus disetor", rupiah(report["total_setoran"])],
    ]
    table = Table([[Paragraph(a, BASE), Paragraph(b, BOLD)] for a, b in figures], colWidths=[120 * mm, 70 * mm])
    table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, GRID), ("BACKGROUND", (0, 0), (0, -1), HEAD_BG), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    story.append(table)
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph("Menu terlaris", ParagraphStyle("h2", parent=BOLD, fontSize=11, leading=14, spaceAfter=2 * mm)))
    if report["top_menu"]:
        data = [["No", "Menu", "Jumlah terjual", "Nilai"]] + [[str(i), m["name"], str(m["qty"]), rupiah(m["value"])] for i, m in enumerate(report["top_menu"], start=1)]
        top = Table(data, colWidths=[12 * mm, 100 * mm, 36 * mm, 42 * mm], repeatRows=1)
        top.setStyle(_table_style([("ALIGN", (0, 0), (0, -1), "CENTER"), ("ALIGN", (2, 0), (3, -1), "RIGHT")]))
        story.append(top)
    else:
        story.append(Paragraph("Belum ada penjualan menu pada periode ini.", BASE))
    return _build(story, A4, printed_by)
