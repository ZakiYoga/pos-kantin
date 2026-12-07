import re

from django.db import IntegrityError, transaction
from rest_framework.test import APITestCase

from apps.accounts.models import Role, User
from apps.audit.models import AuditLog
from apps.employees.models import Employee, Position, Shift

from . import services
from .models import EmployeeBarcode


class BarcodeBase(APITestCase):
    def setUp(self):
        self.pagi = Shift.objects.create(name="Pagi", start_time="06:00", end_time="14:00", is_active=True)
        self.staff = Position.objects.create(name="Staff")
        self.admin = User.objects.create_user("admin", password="x", role=Role.SUPER_ADMIN)
        self.petugas = User.objects.create_user("petugas", password="x", role=Role.PETUGAS_KANTIN)
        self.client.force_authenticate(self.admin)

    def employee(self, nik, name=None, **kw):
        return Employee.objects.create(nik=nik, name=name or f"Karyawan {nik}", position=self.staff, shift=self.pagi, **kw)


class ServiceTests(BarcodeBase):
    def test_format_kode(self):
        code = services.generate_code()
        self.assertEqual(len(code), services.CODE_LENGTH)
        self.assertTrue(set(code) <= set(services.ALPHABET))

    def test_generate_missing_hanya_karyawan_aktif_tanpa_barcode(self):
        a, b = self.employee("1"), self.employee("2")
        self.employee("3", is_active=False)
        services.reissue(b.pk, "awal", self.admin)  # b sudah punya barcode
        self.assertEqual(services.generate_missing(self.admin), 1)
        self.assertEqual(services.generate_missing(self.admin), 0)  # idempoten
        self.assertTrue(EmployeeBarcode.objects.filter(employee=a, is_active=True).exists())
        self.assertEqual(EmployeeBarcode.objects.count(), 2)

    def test_satu_barcode_aktif_per_karyawan_di_database(self):
        e = self.employee("1")
        EmployeeBarcode.objects.create(employee=e, code="AAAAAAAAAAAA")
        with self.assertRaises(IntegrityError), transaction.atomic():
            EmployeeBarcode.objects.create(employee=e, code="BBBBBBBBBBBB")

    def test_reissue_menonaktifkan_kode_lama_dan_dicatat(self):
        e = self.employee("1")
        services.generate_missing(self.admin)
        old = EmployeeBarcode.objects.get(employee=e)
        new = services.reissue(e.pk, "Kartu hilang", self.admin)
        old.refresh_from_db()
        self.assertFalse(old.is_active)
        self.assertEqual(old.revoke_reason, "Kartu hilang")
        self.assertIsNotNone(old.revoked_at)
        self.assertTrue(new.is_active)
        self.assertNotEqual(old.code, new.code)
        self.assertEqual(EmployeeBarcode.objects.filter(employee=e, is_active=True).count(), 1)
        log = AuditLog.objects.get(action="barcode.reissue")
        self.assertEqual(log.detail["reason"], "Kartu hilang")
        self.assertNotIn(new.code, str(log.detail))  # token tidak masuk audit log

    def test_reissue_alasan_wajib_dan_karyawan_nonaktif_ditolak(self):
        e = self.employee("1")
        with self.assertRaises(services.BarcodeError):
            services.reissue(e.pk, "  ", self.admin)
        off = self.employee("2", is_active=False)
        with self.assertRaises(services.BarcodeError):
            services.reissue(off.pk, "x", self.admin)


class ApiTests(BarcodeBase):
    def setUp(self):
        super().setUp()
        self.a, self.b = self.employee("1", "Ani"), self.employee("2", "Budi")
        services.generate_missing(self.admin)

    def test_hanya_super_admin(self):
        self.client.force_authenticate(self.petugas)
        self.assertEqual(self.client.get("/api/barcodes/").status_code, 403)
        self.assertEqual(self.client.post("/api/barcodes/generate-missing/").status_code, 403)
        self.assertEqual(self.client.post("/api/barcodes/pdf/", {"employee_ids": [self.a.pk]}, format="json").status_code, 403)

    def test_daftar_tidak_membocorkan_kode_dan_filter_missing(self):
        c = self.employee("3", "Citra")
        res = self.client.get("/api/barcodes/")
        self.assertEqual(res.data["count"], 3)
        self.assertNotIn("code", res.data["results"][0])
        missing = self.client.get("/api/barcodes/?missing=true")
        self.assertEqual([r["id"] for r in missing.data["results"]], [c.pk])
        self.assertEqual(self.client.post("/api/barcodes/generate-missing/").data["created"], 1)

    def test_svg(self):
        res = self.client.get(f"/api/barcodes/{self.a.pk}/svg/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res["Content-Type"], "image/svg+xml")
        self.assertIn(b"<svg", res.content)
        c = self.employee("3")
        self.assertEqual(self.client.get(f"/api/barcodes/{c.pk}/svg/").status_code, 404)

    def test_reissue_api(self):
        before = self.client.get(f"/api/barcodes/{self.a.pk}/svg/").content
        self.assertEqual(self.client.post(f"/api/barcodes/{self.a.pk}/reissue/", {}, format="json").status_code, 400)
        ok = self.client.post(f"/api/barcodes/{self.a.pk}/reissue/", {"reason": "Rusak"}, format="json")
        self.assertEqual(ok.status_code, 200)
        self.assertNotEqual(before, self.client.get(f"/api/barcodes/{self.a.pk}/svg/").content)
        self.assertEqual(self.client.post("/api/barcodes/9999/reissue/", {"reason": "x"}, format="json").status_code, 404)

    def test_pdf_satu_dan_banyak(self):
        res = self.client.post("/api/barcodes/pdf/", {"employee_ids": [self.a.pk, self.b.pk], "layout": "label_60x30"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.content.startswith(b"%PDF"))
        self.assertIn("attachment", res["Content-Disposition"])

    def test_pdf_banyak_halaman(self):
        ids = [self.employee(str(100 + i)).pk for i in range(11)]
        services.generate_missing(self.admin)
        res = self.client.post("/api/barcodes/pdf/", {"employee_ids": ids, "layout": "card"}, format="json")
        pages = re.findall(rb"/Type /Page\b(?!s)", res.content)
        self.assertEqual(len(pages), 2)  # 10 kartu per halaman A4

    def test_pdf_validasi(self):
        c = self.employee("3", "Citra")
        post = lambda body: self.client.post("/api/barcodes/pdf/", body, format="json")
        self.assertEqual(post({"employee_ids": []}).status_code, 400)
        self.assertEqual(post({"employee_ids": [self.a.pk], "layout": "besar"}).status_code, 400)
        self.assertEqual(post({"employee_ids": [self.a.pk, 9999]}).status_code, 400)
        self.assertEqual(post({"employee_ids": list(range(1, 502))}).status_code, 400)
        belum = post({"employee_ids": [self.a.pk, c.pk]})
        self.assertEqual(belum.status_code, 400)
        self.assertIn("Citra", belum.data["detail"])
