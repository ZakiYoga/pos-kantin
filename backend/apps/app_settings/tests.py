from rest_framework.test import APITestCase

from apps.accounts.models import Role, User
from apps.audit.models import AuditLog

from . import services


class AuthAndSettingTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user("admin", password="rahasia123", role=Role.SUPER_ADMIN)
        self.petugas = User.objects.create_user("petugas", password="rahasia123", role=Role.PETUGAS_KANTIN)

    def login(self, username):
        res = self.client.post("/api/auth/login/", {"username": username, "password": "rahasia123"})
        self.assertEqual(res.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")

    def test_login_gagal_pesan_indonesia(self):
        res = self.client.post("/api/auth/login/", {"username": "admin", "password": "salah"})
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.data["detail"], "Username atau kata sandi salah.")

    def test_me_dan_refresh(self):
        res = self.client.post("/api/auth/login/", {"username": "petugas", "password": "rahasia123"})
        refreshed = self.client.post("/api/auth/refresh/", {"refresh": res.data["refresh"]})
        self.assertEqual(refreshed.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")
        me = self.client.get("/api/auth/me/")
        self.assertEqual(me.data["role"], Role.PETUGAS_KANTIN)

    def test_default_jatah(self):
        self.assertEqual(services.get_daily_allowance(), 8500)

    def test_super_admin_ubah_jatah_dan_tercatat(self):
        self.login("admin")
        res = self.client.patch("/api/settings/DAILY_ALLOWANCE/", {"value": 8000}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(services.get_daily_allowance(), 8000)
        log = AuditLog.objects.get(action="setting.update")
        self.assertEqual(log.detail, {"key": "DAILY_ALLOWANCE", "old": 8500, "new": 8000})
        self.assertEqual(log.user, self.admin)

    def test_nilai_tidak_valid_ditolak(self):
        self.login("admin")
        for bad in ["abc", 8500.5, 0, -1, None]:
            res = self.client.patch("/api/settings/DAILY_ALLOWANCE/", {"value": bad}, format="json")
            self.assertEqual(res.status_code, 400, bad)

    def test_petugas_tidak_boleh_akses_setting(self):
        self.login("petugas")
        self.assertEqual(self.client.get("/api/settings/").status_code, 403)
        res = self.client.patch("/api/settings/DAILY_ALLOWANCE/", {"value": 1000}, format="json")
        self.assertEqual(res.status_code, 403)

    def test_tanpa_login_ditolak(self):
        self.assertEqual(self.client.get("/api/settings/").status_code, 401)

    def test_key_tidak_dikenal(self):
        self.login("admin")
        res = self.client.patch("/api/settings/LAIN/", {"value": 1}, format="json")
        self.assertEqual(res.status_code, 404)
