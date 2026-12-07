from datetime import timedelta

from django.utils import timezone

from apps.accounts.models import Role, User

from .models import Transaction, TransactionParticipant
from .tests_tablet import TabletBase
from . import services


class HistoryTests(TabletBase):
    def setUp(self):
        super().setUp()
        self.petugas2 = User.objects.create_user("petugas2", password="x", role=Role.PETUGAS_KANTIN)
        self.t1 = self.make(self.ani)
        self.t2 = self.make(self.budi)
        self.client.force_authenticate(self.petugas)
        self.client.post(f"/api/transactions/{self.t2['id']}/cancel/")

    def ids(self, res):
        return [r["id"] for r in res.data["results"]]

    def test_petugas_melihat_hari_ini_terbaru_di_atas(self):
        res = self.client.get("/api/transactions/history/")
        self.assertEqual((res.status_code, res.data["count"]), (200, 2))
        self.assertEqual(self.ids(res), [self.t2["id"], self.t1["id"]])
        self.assertEqual(res.data["results"][0]["petugas_id"], self.petugas.pk)

    def test_filter_status(self):
        res = self.client.get("/api/transactions/history/?status=batal")
        self.assertEqual(self.ids(res), [self.t2["id"]])
        self.assertEqual(self.client.get("/api/transactions/history/?status=ngawur").data["count"], 2)

    def test_petugas_tidak_bisa_melihat_tanggal_lain(self):
        Transaction.objects.filter(pk=self.t1["id"]).update(business_date="2020-01-01")
        res = self.client.get("/api/transactions/history/?date=2020-01-01")
        self.assertEqual(self.ids(res), [self.t2["id"]])  # parameter diabaikan, tetap hari ini

    def test_super_admin_memilih_tanggal(self):
        Transaction.objects.filter(pk=self.t1["id"]).update(business_date="2020-01-01")
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.ids(self.client.get("/api/transactions/history/?date=2020-01-01")), [self.t1["id"]])
        self.assertEqual(self.client.get("/api/transactions/history/?date=bukan").status_code, 400)

    def test_kedaluwarsa_diproses_saat_riwayat_dibuka(self):
        Transaction.objects.filter(pk=self.t1["id"]).update(created_at=timezone.now() - timedelta(minutes=services.PENDING_TIMEOUT_MINUTES + 1))
        res = self.client.get("/api/transactions/history/")
        row = next(r for r in res.data["results"] if r["id"] == self.t1["id"])
        self.assertEqual(row["status"], "batal")

    def test_tablet_dan_anonim_ditolak(self):
        self.client.force_authenticate(self.tablet)
        self.assertEqual(self.client.get("/api/transactions/history/").status_code, 403)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get("/api/transactions/history/").status_code, 401)

    def test_void_dari_riwayat_mengembalikan_jatah(self):
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.post(f"/api/transactions/{self.t1['id']}/void/", {"reason": "Salah"}, format="json").status_code, 200)
        self.assertFalse(TransactionParticipant.objects.filter(transaction_id=self.t1["id"], is_active=True).exists())
