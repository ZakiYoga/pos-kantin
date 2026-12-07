"""Validasi gambar tanda tangan (PNG base64 dari kanvas) tanpa library gambar tambahan."""
import base64
import binascii
import struct
import zlib

MAX_BYTES = 300 * 1024
MIN_SIZE = (100, 40)
MAX_SIZE = (2000, 1000)
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class SignatureError(Exception):
    """Pesan sudah siap ditampilkan ke karyawan/petugas."""


def _chunks(raw):
    pos = 8
    while pos + 8 <= len(raw):
        length, kind = struct.unpack(">I4s", raw[pos : pos + 8])
        yield kind, raw[pos + 8 : pos + 8 + length]
        pos += 12 + length


def _is_blank(raw, width, height):
    """Kanvas kosong = seluruh piksel nol (transparan). Hanya untuk PNG RGBA 8-bit tanpa interlace."""
    stride = width * 4 + 1
    try:
        pixels = zlib.decompressobj().decompress(b"".join(d for k, d in _chunks(raw) if k == b"IDAT"), stride * height + 1)
    except zlib.error:
        raise SignatureError("Gambar tanda tangan rusak. Silakan ulangi.")
    if len(pixels) != stride * height:
        raise SignatureError("Gambar tanda tangan rusak. Silakan ulangi.")
    return not any(pixels[r * stride + 1 : (r + 1) * stride].strip(b"\x00") for r in range(height))


def decode_signature(data):
    """Terima data URL atau base64 mentah PNG. Return bytes PNG yang valid dan tidak kosong."""
    if not isinstance(data, str) or not data:
        raise SignatureError("Tanda tangan kosong.")
    if data.startswith("data:"):
        header, _, data = data.partition(",")
        if header != "data:image/png;base64":
            raise SignatureError("Format tanda tangan harus PNG.")
    try:
        raw = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError):
        raise SignatureError("Data tanda tangan tidak valid.")
    if len(raw) > MAX_BYTES:
        raise SignatureError("Gambar tanda tangan terlalu besar.")
    if not raw.startswith(PNG_MAGIC) or len(raw) < 33:
        raise SignatureError("Format tanda tangan harus PNG.")
    width, height, depth, color, _, _, interlace = struct.unpack(">IIBBBBB", raw[16:29])
    if not (MIN_SIZE[0] <= width <= MAX_SIZE[0] and MIN_SIZE[1] <= height <= MAX_SIZE[1]):
        raise SignatureError("Ukuran gambar tanda tangan tidak sesuai.")
    if depth == 8 and color == 6 and interlace == 0 and _is_blank(raw, width, height):
        raise SignatureError("Tanda tangan masih kosong.")
    return raw
