import base64
import os
import struct
import tempfile
import zlib
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Role, User
from apps.audit.models import AuditLog
from apps.barcodes import services as barcode_services
from apps.employees.models import Employee, Position, Shift
from apps.menu.models import MenuItem

from . import services, signature
from .models import Transaction, TransactionParticipant


def make_png(width=300, height=120, ink=True, color_type=6):
    """PNG RGBA 8-bit buatan sendiri; ink=True menaruh satu goresan piksel hitam."""
    rows = []
    for y in range(height):
        row = bytearray(width * 4)
        if ink and y == height // 2:
            for x in range(20, 120):
                row[x * 4 : x * 4 + 4] = b"\x00\x00\x00\xff"
        rows.append(b"\x00" + bytes(row))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b"")


def data_url(png):
    return "data:image/png;base64," + base64.b64encode(png).decode()


class SignatureValidationTests(APITestCase):
    def test_png_valid(self):
        self.assertTrue(signature.decode_signature(data_url(make_png())).startswith(b"\x89PNG"))
        base64_only = base64.b64encode(make_png()).decode()
        self.assertTrue(signature.decode_signature(base64_only))

    def test_ditolak(self):
        bad = {
            "kosong": "",
            "bukan_base64": "data:image/png;base64,@@@",
            "header_salah": "data:image/jpeg;base64," + base64.b64encode(make_png()).decode(),
            "bukan_png": "data:image/png;base64," + base64.b64encode(b"GIF89a" + b"x" * 100).decode(),
            "kanvas_kosong": data_url(make_png(ink=False)),
            "terlalu_kecil": data_url(make_png(20, 10)),
            "terlalu_besar_dimensi": data_url(make_png(3000, 200)),
            "terlalu_besar_bytes": "data:image/png;base64," + base64.b64encode(make_png() + b"\x00" * 310_000).decode(),
        }
        for name, value in bad.items():
            with self.assertRaises(signature.SignatureError, msg=name):
                signature.decode_signature(value)


class TabletBase(APITestCase):
    def setUp(self):
        self.media = tempfile.TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        override = override_settings(MEDIA_ROOT=self.media.name)
        override.enable()
        self.addCleanup(override.disable)

        pagi = Shift.objects.create(name="Pagi", start_time="06:00", end_time="14:00", is_active=True)
        staff = Position.objects.create(name="Staff")
        self.admin = User.objects.create_user("admin", password="x", role=Role.SUPER_ADMIN)
        self.petugas = User.objects.create_user("petugas", password="x", role=Role.PETUGAS_KANTIN)
        self.tablet = User.objects.create_user("tablet", password="x", role=Role.TABLET)
        self.ayam = MenuItem.objects.create(name="Ayam", category="lauk", price=6000)
        self.ani = Employee.objects.create(nik="1", name="Ani", position=staff, shift=pagi)
        self.budi = Employee.objects.create(nik="2", name="Budi", position=staff, shift=pagi)
        for e in (self.ani, self.budi):
            barcode_services.reissue(e.pk, "awal", None)
        self.png = data_url(make_png())

    def make(self, *employees, items=1):
        self.client.force_authenticate(self.petugas)
        body = {"items": [{"menu": self.ayam.pk, "qty": items}], "codes": [e.barcodes.get(is_active=True).code for e in employees]}
        res = self.client.post("/api/transactions/", body, format="json")
        self.client.force_authenticate(self.tablet)
        return res.data

    def sign(self, participant_id, png=None):
        return self.client.post(f"/api/tablet/participants/{participant_id}/sign/", {"signature": self.png if png is None else png}, format="json")


class QueueTests(TabletBase):
    def test_hanya_role_tablet(self):
        for user in (self.petugas, self.admin):
            self.client.force_authenticate(user)
            self.assertEqual(self.client.get("/api/tablet/queue/").status_code, 403, user.username)
            self.assertEqual(self.client.post("/api/tablet/participants/1/sign/", {"signature": self.png}, format="json").status_code, 403)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get("/api/tablet/queue/").status_code, 401)

    def test_antrean_kosong(self):
        self.client.force_authenticate(self.tablet)
        self.assertEqual(self.client.get("/api/tablet/queue/").data["results"], [])

    def test_antrean_berisi_ringkasan_dan_urut_waktu(self):
        first = self.make(self.ani, items=2)
        second = self.make(self.budi)
        res = self.client.get("/api/tablet/queue/")
        names = [r["name"] for r in res.data["results"]]
        self.assertEqual(names, ["Ani", "Budi"])
        head = res.data["results"][0]
        self.assertEqual((head["transaction_id"], head["total"], head["jatah"], head["kekurangan"]), (first["id"], 12000, 8500, 3500))
        self.assertEqual(head["items"][0]["name"], "Ayam")
        self.assertEqual(head["shared_with"], [])
        self.assertEqual(res.data["results"][1]["transaction_id"], second["id"])

    def test_dua_barcode_dua_entri_dengan_nama_pasangan(self):
        self.make(self.ani, self.budi)
        res = self.client.get("/api/tablet/queue/").data["results"]
        self.assertEqual([(r["name"], r["shared_with"]) for r in res], [("Ani", ["Budi"]), ("Budi", ["Ani"])])

    def test_transaksi_batal_hilang_dari_antrean(self):
        tx = self.make(self.ani)
        self.client.force_authenticate(self.petugas)
        self.client.post(f"/api/transactions/{tx['id']}/cancel/")
        self.client.force_authenticate(self.tablet)
        self.assertEqual(self.client.get("/api/tablet/queue/").data["results"], [])

    def test_kedaluwarsa_hilang_dari_antrean(self):
        self.make(self.ani)
        Transaction.objects.update(created_at=timezone.now() - timedelta(minutes=services.PENDING_TIMEOUT_MINUTES + 1))
        self.assertEqual(self.client.get("/api/tablet/queue/").data["results"], [])
        self.assertTrue(AuditLog.objects.filter(action="transaction.expire").exists())


class SignTests(TabletBase):
    def test_satu_pemilik_langsung_selesai_dan_file_tersimpan(self):
        tx = self.make(self.ani)
        pid = tx["participants"][0]["id"]
        res = self.sign(pid)
        self.assertEqual((res.status_code, res.data["transaction_status"]), (200, "selesai"))
        p = TransactionParticipant.objects.get(pk=pid)
        self.assertIsNotNone(p.signed_at)
        self.assertTrue(p.signature.name.endswith(".png"))
        with p.signature.open("rb") as f:
            self.assertTrue(f.read().startswith(b"\x89PNG"))
        self.assertEqual(self.client.get("/api/tablet/queue/").data["results"], [])

    def test_dua_pemilik_selesai_setelah_keduanya_tanda_tangan(self):
        tx = self.make(self.ani, self.budi)
        a, b = [p["id"] for p in tx["participants"]]
        self.assertEqual(self.sign(a).data["transaction_status"], "menunggu_ttd")
        self.assertEqual([r["name"] for r in self.client.get("/api/tablet/queue/").data["results"]], ["Budi"])
        self.assertEqual(self.sign(b).data["transaction_status"], "selesai")
        self.assertEqual(Transaction.objects.get(pk=tx["id"]).status, "selesai")

    def test_kasir_melihat_status_selesai(self):
        tx = self.make(self.ani)
        self.sign(tx["participants"][0]["id"])
        self.client.force_authenticate(self.petugas)
        detail = self.client.get(f"/api/transactions/{tx['id']}/").data
        self.assertEqual(detail["status"], "selesai")
        self.assertTrue(detail["participants"][0]["signed"])

    def test_tanda_tangan_kosong_atau_rusak_ditolak(self):
        pid = self.make(self.ani)["participants"][0]["id"]
        for bad in (data_url(make_png(ink=False)), "abc", "", "data:image/png;base64,@@"):
            res = self.sign(pid, bad)
            self.assertEqual(res.status_code, 400, bad[:20])
        self.assertIsNone(TransactionParticipant.objects.get(pk=pid).signed_at)
        self.assertEqual(self.client.post(f"/api/tablet/participants/{pid}/sign/", {}, format="json").status_code, 400)

    def test_transaksi_dibatalkan_saat_menunggu(self):
        tx = self.make(self.ani)
        self.client.force_authenticate(self.petugas)
        self.client.post(f"/api/transactions/{tx['id']}/cancel/")
        self.client.force_authenticate(self.tablet)
        res = self.sign(tx["participants"][0]["id"])
        self.assertEqual(res.status_code, 400)
        self.assertIn("dibatalkan", res.data["detail"])

    def test_kedaluwarsa_saat_menunggu_ditolak(self):
        tx = self.make(self.ani)
        Transaction.objects.update(created_at=timezone.now() - timedelta(minutes=services.PENDING_TIMEOUT_MINUTES + 1))
        self.assertEqual(self.sign(tx["participants"][0]["id"]).status_code, 400)

    def test_kirim_ulang_idempoten_tidak_menimpa(self):
        pid = self.make(self.ani)["participants"][0]["id"]
        self.sign(pid)
        first = TransactionParticipant.objects.get(pk=pid)
        name, at = first.signature.name, first.signed_at
        again = self.sign(pid, data_url(make_png(400, 150)))
        self.assertEqual(again.status_code, 200)
        second = TransactionParticipant.objects.get(pk=pid)
        self.assertEqual((second.signature.name, second.signed_at), (name, at))

    def test_peserta_tidak_ada(self):
        self.client.force_authenticate(self.tablet)
        self.assertEqual(self.sign(9999).status_code, 404)

    def test_tidak_bisa_void_atau_batal_cancel_setelah_selesai(self):
        tx = self.make(self.ani)
        self.sign(tx["participants"][0]["id"])
        self.client.force_authenticate(self.petugas)
        self.assertEqual(self.client.post(f"/api/transactions/{tx['id']}/cancel/").status_code, 400)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.post(f"/api/transactions/{tx['id']}/void/", {"reason": "salah"}, format="json").status_code, 200)


class TabletAccessTests(TabletBase):
    def test_tablet_ditolak_di_endpoint_lain(self):
        self.client.force_authenticate(self.tablet)
        for url in ("/api/settings/", "/api/employees/", "/api/positions/", "/api/shifts/", "/api/barcodes/", "/api/menu/"):
            self.assertEqual(self.client.get(url).status_code, 403, url)
        tx = self.make(self.ani)
        self.client.force_authenticate(self.tablet)
        self.assertEqual(self.client.get(f"/api/transactions/{tx['id']}/").status_code, 403)
        self.assertEqual(self.client.post("/api/transactions/scan/", {"code": "A"}, format="json").status_code, 403)
        self.assertEqual(self.client.get("/api/auth/me/").data["role"], "tablet")  # tetap boleh cek sesi

    def test_seed_tablet_idempoten(self):
        out = StringIO()
        with mock.patch.dict(os.environ, {"SEED_TABLET_USERNAME": "tablet-kantin"}):
            call_command("seed_tablet", stdout=out)
            call_command("seed_tablet", stdout=out)
        self.assertEqual(User.objects.filter(username="tablet-kantin", role="tablet").count(), 1)
        self.assertIn("kata sandi", out.getvalue())
