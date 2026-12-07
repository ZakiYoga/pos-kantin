from datetime import date
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook
from rest_framework.test import APITestCase

from apps.accounts.models import Role, User
from apps.app_settings.services import update_setting
from apps.audit.models import AuditLog

from . import importer
from .models import Employee, Position, Shift
from .services import get_allowance


def make_xlsx(rows, header=("NIK", "Nama", "Jabatan", "Shift", "Departemen")):
    wb = Workbook()
    ws = wb.active
    if header:
        ws.append(list(header))
    for row in rows:
        ws.append(list(row))
    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


def setUpMaster(test):
    test.pagi = Shift.objects.create(name="Pagi", start_time="06:00", end_time="14:00", is_active=True)
    test.siang = Shift.objects.create(name="Siang", start_time="14:00", end_time="22:00")
    test.staff = Position.objects.create(name="Staff")


class GetAllowanceTests(APITestCase):
    def setUp(self):
        setUpMaster(self)
        self.admin = User.objects.create_user("admin", password="x", role=Role.SUPER_ADMIN)
        self.emp = Employee.objects.create(nik="1", name="A", position=self.staff, shift=self.pagi)

    def test_pakai_setting_global_jika_jabatan_kosong(self):
        self.assertEqual(get_allowance(self.emp, date(2026, 11, 26)), 8500)

    def test_setting_global_berubah(self):
        update_setting("DAILY_ALLOWANCE", 8000, self.admin)
        self.assertEqual(get_allowance(self.emp, date(2026, 11, 26)), 8000)

    def test_jatah_jabatan_menimpa_global(self):
        self.staff.allowance_amount = 12000
        self.staff.save()
        self.emp.refresh_from_db()
        self.assertEqual(get_allowance(self.emp, date(2026, 11, 26)), 12000)


class ImportTests(APITestCase):
    def setUp(self):
        setUpMaster(self)
        self.admin = User.objects.create_user("admin", password="x", role=Role.SUPER_ADMIN)

    def run_import(self, rows, **kwargs):
        return importer.import_employees(make_xlsx(rows, **kwargs), self.admin)

    def test_baris_valid_dibuat_dan_jabatan_baru_otomatis(self):
        res = self.run_import([("001", "Budi", "Operator", "Pagi", "Produksi"), ("002", "Sari", "Staff", "shift siang", "")])
        self.assertEqual((res["created"], res["updated"], res["failed"], res["new_positions"]), (2, 0, 0, 1))
        self.assertEqual(Employee.objects.get(nik="002").shift, self.siang)
        self.assertTrue(Position.objects.filter(name="Operator").exists())

    def test_nik_duplikat_di_database_diperbarui(self):
        Employee.objects.create(nik="001", name="Lama", position=self.staff, shift=self.pagi)
        res = self.run_import([("001", "Baru", "Staff", "Siang", "HRD")])
        self.assertEqual((res["created"], res["updated"], res["failed"]), (0, 1, 0))
        emp = Employee.objects.get(nik="001")
        self.assertEqual((emp.name, emp.shift, emp.department), ("Baru", self.siang, "HRD"))
        self.assertEqual(Employee.objects.count(), 1)

    def test_validasi_per_baris(self):
        res = self.run_import([
            ("", "Tanpa NIK", "Staff", "Pagi", ""),
            ("003", "", "Staff", "Pagi", ""),
            ("004", "Salah Shift", "Staff", "Sore", ""),
            ("005", "Ok", "Staff", "Pagi", ""),
            ("005", "Dobel", "Staff", "Pagi", ""),
            (None, None, None, None, None),
        ])
        self.assertEqual((res["total"], res["created"], res["failed"]), (5, 1, 4))
        rows = {e["row"]: e["message"] for e in res["errors"]}
        self.assertIn("NIK kosong", rows[2])
        self.assertIn("Nama kosong", rows[3])
        self.assertIn("Shift 'Sore' tidak dikenal", rows[4])
        self.assertIn("dobel", rows[6])

    def test_baris_gagal_tidak_membuat_jabatan_baru(self):
        self.run_import([("009", "", "Jabatan Fiktif", "Pagi", "")])
        self.assertFalse(Position.objects.filter(name="Jabatan Fiktif").exists())

    def test_jabatan_nonaktif_ditolak(self):
        Position.objects.create(name="Lama", is_active=False)
        res = self.run_import([("010", "X", "lama", "Pagi", "")])
        self.assertEqual(res["failed"], 1)
        self.assertIn("nonaktif", res["errors"][0]["message"])

    def test_nik_numerik_excel(self):
        self.run_import([(12345.0, "Angka", "Staff", "Pagi", "")])
        self.assertTrue(Employee.objects.filter(nik="12345").exists())

    def test_kolom_wajib_hilang(self):
        with self.assertRaisesMessage(importer.ImportFileError, "Kolom tidak ditemukan: Shift"):
            self.run_import([("1", "A", "Staff")], header=("NIK", "Nama", "Jabatan"))

    def test_file_bukan_excel(self):
        with self.assertRaises(importer.ImportFileError):
            importer.import_employees(BytesIO(b"bukan excel"), self.admin)

    def test_import_dicatat_di_audit_log(self):
        self.run_import([("001", "A", "Staff", "Pagi", "")])
        self.assertEqual(AuditLog.objects.get(action="employee.import").detail["created"], 1)


class EmployeeApiTests(APITestCase):
    def setUp(self):
        setUpMaster(self)
        self.admin = User.objects.create_user("admin", password="x", role=Role.SUPER_ADMIN)
        self.petugas = User.objects.create_user("petugas", password="x", role=Role.PETUGAS_KANTIN)
        self.client.force_authenticate(self.admin)
        self.budi = Employee.objects.create(nik="001", name="Budi", position=self.staff, shift=self.pagi)
        Employee.objects.create(nik="002", name="Sari", position=self.staff, shift=self.siang)

    def payload(self, **over):
        data = {"nik": "100", "name": "Baru", "position": self.staff.pk, "shift": self.pagi.pk, "department": ""}
        return {**data, **over}

    def test_hanya_super_admin(self):
        self.client.force_authenticate(self.petugas)
        for url in ("/api/employees/", "/api/positions/"):
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_shift_bisa_dibaca_petugas_bukan_tablet_dan_tidak_bisa_diubah(self):
        self.client.force_authenticate(self.petugas)
        self.assertEqual(self.client.get("/api/shifts/").status_code, 200)
        self.assertEqual(self.client.post("/api/shifts/", {"name": "X"}, format="json").status_code, 405)
        tablet = User.objects.create_user("tablet", password="x", role=Role.TABLET)
        self.client.force_authenticate(tablet)
        self.assertEqual(self.client.get("/api/shifts/").status_code, 403)

    def test_list_pencarian_filter_dan_pagination(self):
        res = self.client.get("/api/employees/")
        self.assertEqual(res.data["count"], 2)
        self.assertEqual(self.client.get("/api/employees/?search=sari").data["count"], 1)
        self.assertEqual(self.client.get("/api/employees/?search=001").data["count"], 1)
        self.assertEqual(self.client.get(f"/api/employees/?shift={self.siang.pk}").data["count"], 1)
        self.assertEqual(self.client.get("/api/employees/?page_size=1").data["results"][0]["name"], "Budi")

    def test_buat_dan_nik_unik(self):
        self.assertEqual(self.client.post("/api/employees/", self.payload(), format="json").status_code, 201)
        dup = self.client.post("/api/employees/", self.payload(), format="json")
        self.assertEqual(dup.status_code, 400)
        self.assertEqual(dup.data["nik"][0], "NIK sudah dipakai karyawan lain.")

    def test_delete_hanya_menonaktifkan(self):
        res = self.client.delete(f"/api/employees/{self.budi.pk}/")
        self.assertEqual(res.status_code, 204)
        self.budi.refresh_from_db()
        self.assertFalse(self.budi.is_active)
        self.assertEqual(self.client.get("/api/employees/?is_active=false").data["count"], 1)
        self.client.patch(f"/api/employees/{self.budi.pk}/", {"is_active": True}, format="json")
        self.budi.refresh_from_db()
        self.assertTrue(self.budi.is_active)

    def test_jabatan_nonaktif_tidak_bisa_dipilih(self):
        old = Position.objects.create(name="Lama", is_active=False)
        res = self.client.post("/api/employees/", self.payload(position=old.pk), format="json")
        self.assertEqual(res.status_code, 400)

    def test_jabatan_nama_unik_tanpa_beda_huruf(self):
        self.assertEqual(self.client.post("/api/positions/", {"name": "staff"}, format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/positions/", {"name": "Supervisor"}, format="json").status_code, 201)

    def test_jabatan_delete_menonaktifkan(self):
        self.client.delete(f"/api/positions/{self.staff.pk}/")
        self.staff.refresh_from_db()
        self.assertFalse(self.staff.is_active)

    def test_upload_import_dan_template(self):
        file = SimpleUploadedFile("k.xlsx", make_xlsx([("200", "Upload", "Staff", "Pagi", "")]).read())
        res = self.client.post("/api/employees/import/", {"file": file}, format="multipart")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["created"], 1)
        bad = self.client.post("/api/employees/import/", {"file": SimpleUploadedFile("k.csv", b"a")}, format="multipart")
        self.assertEqual(bad.status_code, 400)
        tpl = self.client.get("/api/employees/import-template/")
        self.assertEqual(tpl.status_code, 200)
        self.assertIn("spreadsheetml", tpl["Content-Type"])
