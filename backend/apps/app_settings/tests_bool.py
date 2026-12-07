from rest_framework.test import APITestCase

from apps.accounts.models import Role, User
from apps.audit.models import AuditLog

from . import services


class BoolSettingTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user("admin", password="x", role=Role.SUPER_ADMIN)
        self.client.force_authenticate(self.admin)

    def test_default_mati(self):
        self.assertFalse(services.single_tablet_mode())

    def test_daftar_memuat_tipe_dan_nilai(self):
        items = {s["key"]: s for s in self.client.get("/api/settings/").data}
        self.assertEqual((items["mode_satu_tablet"]["type"], items["mode_satu_tablet"]["value"]), ("bool", False))
        self.assertEqual((items["DAILY_ALLOWANCE"]["type"], items["DAILY_ALLOWANCE"]["value"]), ("int", 8500))

    def test_aktifkan_dan_matikan_tercatat_di_audit(self):
        res = self.client.patch("/api/settings/mode_satu_tablet/", {"value": True}, format="json")
        self.assertEqual((res.status_code, res.data["value"]), (200, True))
        self.assertTrue(services.single_tablet_mode())
        self.client.patch("/api/settings/mode_satu_tablet/", {"value": False}, format="json")
        self.assertFalse(services.single_tablet_mode())
        log = AuditLog.objects.filter(action="setting.update").first()  # terbaru
        self.assertEqual(log.detail, {"key": "mode_satu_tablet", "old": True, "new": False})

    def test_nilai_tidak_valid_ditolak(self):
        for bad in ("abc", None, 5, [], {}):
            res = self.client.patch("/api/settings/mode_satu_tablet/", {"value": bad}, format="json")
            self.assertEqual(res.status_code, 400, bad)
        self.assertEqual(self.client.patch("/api/settings/mode_satu_tablet/", {}, format="json").status_code, 400)

    def test_setting_angka_tidak_menerima_boolean(self):
        res = self.client.patch("/api/settings/DAILY_ALLOWANCE/", {"value": True}, format="json")
        self.assertEqual(res.status_code, 400)
