from io import BytesIO

from reportlab.graphics import renderSVG
from reportlab.graphics.barcode import createBarcodeDrawing
from reportlab.graphics.barcode.code128 import Code128
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

# key -> (lebar mm, tinggi mm, margin mm, tinggi barcode mm, font nama, font NIK)
LAYOUTS = {
    "card": (85.6, 54, 6, 18, 12, 9),  # ukuran kartu ID standar
    "label_60x30": (60, 30, 4, 12, 9, 7),
    "label_50x25": (50, 25, 3, 10, 8, 6.5),
}
PAGE_MARGIN = 10 * mm
MAX_MODULE = 0.5 * mm  # lebar garis terkecil maksimum agar barcode tidak terlalu lebar


def render_svg(code):
    """Barcode Code128 sebagai SVG (skala bebas, ada zona tenang di kiri-kanan)."""
    drawing = createBarcodeDrawing("Code128", value=code, barWidth=2, barHeight=80, quiet=True, humanReadable=False)
    return renderSVG.drawToString(drawing)


def _fit(text, font, size, max_width):
    if stringWidth(text, font, size) <= max_width:
        return text
    while text and stringWidth(text + "...", font, size) > max_width:
        text = text[:-1]
    return text.rstrip() + "..."


def _draw_card(pdf, x, y, spec, name, nik, code):
    """Gambar satu kartu/label. (x, y) = pojok kiri bawah."""
    w, h, margin, bar_h, name_size, nik_size = (v * mm if i < 4 else v for i, v in enumerate(spec))
    pdf.setStrokeGray(0.6)
    pdf.setLineWidth(0.3)
    pdf.rect(x, y, w, h)  # garis potong

    inner = w - 2 * margin
    pdf.setFillGray(0)
    pdf.setFont("Helvetica-Bold", name_size)
    pdf.drawString(x + margin, y + h - margin - name_size * 0.8, _fit(name, "Helvetica-Bold", name_size, inner))
    pdf.setFont("Helvetica", nik_size)
    pdf.drawString(x + margin, y + h - margin - name_size * 0.8 - nik_size * 1.4, _fit(f"NIK {nik}", "Helvetica", nik_size, inner))

    # Lebar garis dihitung agar barcode pas di area dalam; zona tenang = margin kiri/kanan
    units = Code128(code, barWidth=1, quiet=False).width
    module = min(inner / units, MAX_MODULE)
    barcode = Code128(code, barWidth=module, barHeight=bar_h, quiet=False, humanReadable=False)
    barcode.drawOn(pdf, x + (w - barcode.width) / 2, y + margin)


def render_cards_pdf(items, layout):
    """items: list of (name, nik, code). Return bytes PDF A4 berisi grid kartu siap potong."""
    spec = LAYOUTS[layout]
    w, h = spec[0] * mm, spec[1] * mm
    page_w, page_h = A4
    cols = int((page_w - 2 * PAGE_MARGIN) // w)
    rows = int((page_h - 2 * PAGE_MARGIN) // h)
    per_page = cols * rows
    x0 = (page_w - cols * w) / 2
    y_top = page_h - (page_h - rows * h) / 2

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    pdf.setTitle("Kartu Barcode Karyawan")
    for i, (name, nik, code) in enumerate(items):
        if i and i % per_page == 0:
            pdf.showPage()
        slot = i % per_page
        col, row = slot % cols, slot // cols
        _draw_card(pdf, x0 + col * w, y_top - (row + 1) * h, spec, name, nik, code)
    pdf.save()
    return buffer.getvalue()
