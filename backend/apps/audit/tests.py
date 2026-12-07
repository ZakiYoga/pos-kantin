from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Role, User

from . import services
from .models import AuditLog
from .summaries import summarize


class AuditApiTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user("admin", password="x", first_name="Admin", role=Role.SUPER_ADMIN)
        self.petugas = User.objects.create_user("petugas", password="x", role=Role.PETUGAS_KANTIN)
        services.record(self.admin, services.SETTING_UPDATE, detail={"key": "DAILY_ALLOWANCE", "old": 8500, "new": 8000})
        services.record(self.petugas, services.MENU_PRICE_CHANGE, detail={"name": "Tahu", "old": 1000, "new": 1500})
        services.record(None, services.TRANSACTION_EXPIRE, detail={"timeout_minutes": 15, "total": 6000})
        self.client.force_authenticate(self.admin)

    def test_hanya_super_admin(self):
        for user in (self.petugas, None):
            self.client.force_authenticate(user)
            self.assertIn(self.client.get("/api/audit/").status_code, (401, 403))
            self.assertIn(self.client.get("/api/audit/actions/").status_code, (401, 403))

    def test_daftar_terbaru_di_atas_dengan_ringkasan(self):
        res = self.client.get("/api/audit/")
        self.assertEqual(res.data["count"], 3)
        first = res.data["results"][0]
        self.assertEqual((first["action"], first["user_name"], first["action_label"]), ("transaction.expire", "Sistem", "Transaksi kedaluwarsa"))
        self.assertIn("15 menit", first["summary"])
        names = {r["action"]: r for r in res.data["results"]}
        self.assertEqual(names["setting.update"]["summary"], "DAILY_ALLOWANCE: 8500 → 8000")
        self.assertEqual(names["menu.price_change"]["summary"], "Tahu: Rp 1.000 → Rp 1.500")
        self.assertEqual(names["setting.update"]["user_name"], "Admin")

    def test_filter_aksi_pengguna_dan_tanggal(self):
        self.assertEqual(self.client.get("/api/audit/?action=setting.update").data["count"], 1)
        self.assertEqual(self.client.get("/api/audit/?action=bukan.aksi").data["count"], 3)  # aksi tak dikenal diabaikan
        self.assertEqual(self.client.get(f"/api/audit/?user={self.petugas.pk}").data["count"], 1)
        AuditLog.objects.filter(action="setting.update").update(created_at=timezone.now() - timedelta(days=10))
        today = timezone.localdate().isoformat()
        self.assertEqual(self.client.get(f"/api/audit/?date_from={today}").data["count"], 2)
        old = (timezone.localdate() - timedelta(days=5)).isoformat()
        self.assertEqual(self.client.get(f"/api/audit/?date_to={old}").data["count"], 1)
        self.assertEqual(self.client.get("/api/audit/?date_from=kemarin").status_code, 400)

    def test_pagination(self):
        for _ in range(30):
            services.record(self.admin, services.SETTING_UPDATE, detail={"key": "k", "old": 1, "new": 2})
        res = self.client.get("/api/audit/")
        self.assertEqual((res.data["count"], len(res.data["results"])), (33, 25))
        self.assertEqual(len(self.client.get("/api/audit/?page=2").data["results"]), 8)

    def test_daftar_aksi(self):
        values = [a["value"] for a in self.client.get("/api/audit/actions/").data]
        for action in ("setting.update", "barcode.reissue", "transaction.void", "transaction.cancel", "transaction.expire", "shift.update_hours", "employee.import"):
            self.assertIn(action, values)


class SummaryTests(APITestCase):
    def test_semua_aksi_punya_label_dan_ringkasan_tidak_error(self):
        samples = {
            "shift.update_hours": {"name": "Pagi", "old": "06:00-14:00", "new": "07:00-15:00"},
            "employee.import": {"total": 5, "created": 3, "updated": 1, "failed": 1, "new_positions": 0},
            "barcode.generate": {"count": 4},
            "barcode.reissue": {"nik": "1", "reason": "Hilang"},
            "transaction.cancel": {"reason": "Salah", "total": 6000},
            "transaction.void": {"reason": "Salah", "total": 6000},
        }
        for action, detail in samples.items():
            self.assertTrue(summarize(action, detail), action)
        self.assertEqual(summarize("setting.update", {}), "")  # detail tidak lengkap tidak membuat error
