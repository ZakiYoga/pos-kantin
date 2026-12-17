from rest_framework.test import APITestCase

from apps.accounts.models import Role, User

from . import services


class AutoLogoutSettingTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user("admin", password="x", role=Role.SUPER_ADMIN)
        self.petugas = User.objects.create_user("petugas", password="x", role=Role.PETUGAS_KANTIN)
        self.tablet = User.objects.create_user("tablet", password="x", role=Role.TABLET)

    def patch(self, value):
        return self.client.patch("/api/settings/auto_logout_menit/", {"value": value}, format="json")

    def test_default_30_dan_boleh_nol(self):
        self.assertEqual(services.auto_logout_minutes(), 30)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.patch(0).status_code, 200)
        self.assertEqual(services.auto_logout_minutes(), 0)
        self.assertEqual(self.patch(45).data["value"], 45)

    def test_batas(self):
        self.client.force_authenticate(self.admin)
        for bad in (-1, 481, "abc", 1.5, None):
            self.assertEqual(self.patch(bad).status_code, 400, bad)

    def test_jatah_tetap_minimal_satu(self):
        self.client.force_authenticate(self.admin)
        res = self.client.patch("/api/settings/DAILY_ALLOWANCE/", {"value": 0}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["value"][0], "Nilai minimal 1.")

    def test_config_kasir_memuat_auto_logout(self):
        self.client.force_authenticate(self.petugas)
        self.assertEqual(self.client.get("/api/transactions/config/").data["auto_logout_minutes"], 30)
        self.client.force_authenticate(self.tablet)
        self.assertEqual(self.client.get("/api/transactions/config/").status_code, 403)


class ShiftHoursTests(APITestCase):
    def setUp(self):
        from apps.employees.models import Shift
        self.pagi = Shift.objects.create(name="Pagi", start_time="06:00", end_time="14:00", is_active=True)
        self.admin = User.objects.create_user("admin", password="x", role=Role.SUPER_ADMIN)
        self.petugas = User.objects.create_user("petugas", password="x", role=Role.PETUGAS_KANTIN)

    def test_super_admin_ubah_jam_dan_tercatat(self):
        from apps.audit.models import AuditLog
        self.client.force_authenticate(self.admin)
        res = self.client.patch(f"/api/shifts/{self.pagi.pk}/", {"start_time": "07:00", "end_time": "15:30"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.pagi.refresh_from_db()
        self.assertEqual((f"{self.pagi.start_time:%H:%M}", f"{self.pagi.end_time:%H:%M}"), ("07:00", "15:30"))
        self.assertEqual(AuditLog.objects.get(action="shift.update_hours").detail, {"name": "Pagi", "old": "06:00-14:00", "new": "07:00-15:30"})

    def test_nama_dan_status_aktif_tidak_bisa_diubah_dari_sini(self):
        self.client.force_authenticate(self.admin)
        self.client.patch(f"/api/shifts/{self.pagi.pk}/", {"name": "X", "is_active": False}, format="json")
        self.pagi.refresh_from_db()
        self.assertEqual((self.pagi.name, self.pagi.is_active), ("Pagi", True))

    def test_validasi_dan_izin(self):
        self.client.force_authenticate(self.admin)
        same = self.client.patch(f"/api/shifts/{self.pagi.pk}/", {"start_time": "06:00", "end_time": "06:00"}, format="json")
        self.assertEqual(same.status_code, 400)
        self.assertEqual(self.client.patch(f"/api/shifts/{self.pagi.pk}/", {"start_time": "25:00"}, format="json").status_code, 400)
        self.client.force_authenticate(self.petugas)
        self.assertEqual(self.client.patch(f"/api/shifts/{self.pagi.pk}/", {"start_time": "07:00"}, format="json").status_code, 403)
        self.assertEqual(self.client.get("/api/shifts/").status_code, 200)

    def test_jam_sama_tidak_dicatat(self):
        from apps.audit.models import AuditLog
        self.client.force_authenticate(self.admin)
        self.client.patch(f"/api/shifts/{self.pagi.pk}/", {"start_time": "06:00"}, format="json")
        self.assertFalse(AuditLog.objects.filter(action="shift.update_hours").exists())
