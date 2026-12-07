from io import BytesIO

from PIL import Image, ImageOps


def signature_thumb(path, max_size=(300, 100)):
    """Gambar tanda tangan yang diperkecil untuk laporan: (png_bytes, lebar_px, tinggi_px) atau None.

    Latar transparan diberi putih, dipotong rapat ke goresan, lalu diubah ke abu-abu agar file laporan kecil.
    """
    if not path:
        return None
    try:
        with Image.open(path) as source:
            rgba = source.convert("RGBA")
        flat = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        flat.alpha_composite(rgba)
        gray = flat.convert("L")
        box = ImageOps.invert(gray).getbbox()
        if box:
            pad = 4
            gray = gray.crop((max(box[0] - pad, 0), max(box[1] - pad, 0), min(box[2] + pad, gray.width), min(box[3] + pad, gray.height)))
        gray.thumbnail(max_size)
        buffer = BytesIO()
        gray.save(buffer, "PNG", optimize=True)
        return buffer.getvalue(), gray.width, gray.height
    except Exception:  # file hilang/rusak: laporan tetap jadi, kolom tanda tangan dikosongkan
        return None
