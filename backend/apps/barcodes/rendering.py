from io import BytesIO

from reportlab.graphics import renderPDF, renderSVG
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

# key -> (lebar mm, tinggi mm, margin mm, sisi QR mm, font nama, font NIP)
# Sisi QR sudah termasuk zona tenang (area putih wajib di sekeliling QR)
LAYOUTS = {
    "card": (85.6, 54, 5, 36, 12, 9),  # ukuran kartu ID standar
    "label_60x30": (60, 30, 2, 25, 9, 7),
    "label_50x25": (50, 25, 1.5, 22, 8, 6.5),
}
PAGE_MARGIN = 10 * mm
# Koreksi error Q (~25%): tetap terbaca bila kartu sedikit tergores, dan muat untuk kode 12 karakter
QR_LEVEL = "Q"


def _qr_drawing(code, size):
    drawing = Drawing(size, size)
    drawing.add(QrCodeWidget(code, barLevel=QR_LEVEL, barWidth=size, barHeight=size, barBorder=4))
    return drawing


def render_svg(code):
    """QR Code sebagai SVG (skala bebas)."""
    return renderSVG.drawToString(_qr_drawing(code, 400))


def _fit(text, font, size, max_width):
    if stringWidth(text, font, size) <= max_width:
        return text
    while text and stringWidth(text + "...", font, size) > max_width:
        text = text[:-1]
    return text.rstrip() + "..."


def _draw_card(pdf, x, y, spec, name, nip, department, code):
    """Gambar satu kartu/label: teks di kiri, QR di kanan. (x, y) = pojok kiri bawah."""
    w, h, margin, qr, name_size, nip_size = (v * mm if i < 4 else v for i, v in enumerate(spec))
    pdf.setStrokeGray(0.6)
    pdf.setLineWidth(0.3)
    pdf.rect(x, y, w, h)  # garis potong

    text_width = w - 2 * margin - qr
    lines = simpleSplit(name, "Helvetica-Bold", name_size, text_width) or [""]
    if len(lines) > 2:  # maksimal dua baris, sisanya dipotong
        lines = [lines[0], " ".join(lines[1:])]
    department = (department or "").strip()

    # Tinggi blok teks: baris nama + baris NIP (+ baris departemen bila ada), ditengahkan vertikal
    extra_lines = 2 if department else 1
    block_height = len(lines) * name_size * 1.2 + extra_lines * nip_size * 1.2

    pdf.setFillGray(0)
    pdf.setFont("Helvetica-Bold", name_size)
    text_y = y + h / 2 + block_height / 2 - name_size
    for line in lines:
        pdf.drawString(x + margin, text_y, _fit(line, "Helvetica-Bold", name_size, text_width))
        text_y -= name_size * 1.2
    pdf.setFont("Helvetica", nip_size)
    pdf.drawString(x + margin, text_y, _fit(f"NIP {nip}", "Helvetica", nip_size, text_width))
    if department:
        text_y -= nip_size * 1.2
        pdf.drawString(x + margin, text_y, _fit(department, "Helvetica", nip_size, text_width))

    renderPDF.draw(_qr_drawing(code, qr), pdf, x + w - margin - qr, y + (h - qr) / 2)


def render_cards_pdf(items, layout):
    """items: list of (name, nip, department, code). Return bytes PDF A4 berisi grid kartu siap potong."""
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
    for i, (name, nip, department, code) in enumerate(items):
        if i and i % per_page == 0:
            pdf.showPage()
        slot = i % per_page
        col, row = slot % cols, slot // cols
        _draw_card(pdf, x0 + col * w, y_top - (row + 1) * h, spec, name, nip, department, code)
    pdf.save()
    return buffer.getvalue()