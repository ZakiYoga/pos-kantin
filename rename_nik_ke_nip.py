"""Ganti nik -> nip di kode proyek. Jalankan dari folder pos-kantin.

python3 rename_nik_ke_nip.py          # hanya tampilkan perubahan
python3 rename_nik_ke_nip.py --apply  # tulis perubahan
"""
import re
import sys
from pathlib import Path

SKIP = {"node_modules", "venv", ".git", "dist", "__pycache__", "migrations", "media"}
EXTENSIONS = {".py", ".ts", ".tsx"}

# Hanya kata nik/niks, bagian nama seperti employee__nik, atau camelCase seperti employeeNik
RULES = [
    (re.compile(r"(?<![a-zA-Z])nik(?=s?(?![a-z]))"), "nip"),
    (re.compile(r"(?<![a-zA-Z])NIK(?![A-Z])"), "NIP"),
    (re.compile(r"Nik(?=s?(?![a-z]))"), "Nip"),
]


def convert(path, text):
    for pattern, replacement in RULES:
        text = pattern.sub(replacement, text)
    # Audit log lama tersimpan dengan key "nik", jadi tetap harus bisa dibaca
    if path.as_posix().endswith("apps/audit/summaries.py"):
        text = text.replace("{d['nip']}", "{d.get('nip') or d['nik']}")
    return text


apply = "--apply" in sys.argv
changed = 0
for path in Path(".").rglob("*"):
    if path.suffix not in EXTENSIONS or SKIP & set(path.parts) or path.name == Path(__file__).name:
        continue
    old = path.read_bytes().decode("utf-8")
    new = convert(path, old)
    if new == old:
        continue
    changed += 1
    print(f"\n== {path}")
    for number, (a, b) in enumerate(zip(old.splitlines(), new.splitlines()), 1):
        if a != b:
            print(f"  {number}: {b.strip()}")
    if apply:
        path.write_bytes(new.encode("utf-8"))

print(f"\n{changed} file {'diubah' if apply else 'akan diubah (tambahkan --apply)'}")
