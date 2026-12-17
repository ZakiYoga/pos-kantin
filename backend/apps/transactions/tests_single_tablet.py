from apps.accounts.models import Role, User
from apps.app_settings.services import update_setting

from .models import Transaction
from .tests_tablet import TabletBase


class SingleTabletTests(TabletBase):
    def setUp(self):
        super().setUp()
        self.petugas2 = User.objects.create_user("petugas2", password="x", role=Role.PETUGAS_KANTIN)
        self.tx = self.make(self.ani)  # dibuat oleh self.petugas
        self.pid = self.tx["participants"][0]["id"]

    def as_user(self, user):
        self.client.force_authenticate(user)

    def test_config_untuk_petugas_dan_admin_bukan_tablet(self):
        self.as_user(self.petugas)
        self.assertFalse(self.client.get("/api/transactions/config/").data["single_tablet_mode"])
        update_setting("mode_satu_tablet", True, self.admin)
        self.assertTrue(self.client.get("/api/transactions/config/").data["single_tablet_mode"])
        self.as_user(self.tablet)
        self.assertEqual(self.client.get("/api/transactions/config/").status_code, 403)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get("/api/transactions/config/").status_code, 401)

    def test_mode_mati_petugas_tidak_bisa_tanda_tangan(self):
        self.as_user(self.petugas)
        self.assertEqual(self.sign(self.pid).status_code, 403)
        self.assertEqual(Transaction.objects.get(pk=self.tx["id"]).status, "menunggu_ttd")

    def test_mode_nyala_petugas_pembuat_bisa_tanda_tangan(self):
        update_setting("mode_satu_tablet", True, self.admin)
        self.as_user(self.petugas)
        res = self.sign(self.pid)
        self.assertEqual((res.status_code, res.data["transaction_status"]), (200, "selesai"))

    def test_mode_nyala_petugas_lain_ditolak(self):
        update_setting("mode_satu_tablet", True, self.admin)
        self.as_user(self.petugas2)
        res = self.sign(self.pid)
        self.assertEqual(res.status_code, 403)
        self.assertEqual(Transaction.objects.get(pk=self.tx["id"]).status, "menunggu_ttd")

    def test_mode_nyala_layar_tablet_tetap_khusus_tablet(self):
        update_setting("mode_satu_tablet", True, self.admin)
        self.as_user(self.petugas)
        self.assertEqual(self.client.get("/api/tablet/state/").status_code, 403)

    def test_tablet_tetap_bisa_tanda_tangan_kapan_pun(self):
        for on in (False, True):
            update_setting("mode_satu_tablet", on, self.admin)
            self.as_user(self.tablet)
            self.assertEqual(self.sign(self.pid).status_code, 200)

    def test_transaksi_baru_juga_bisa_ditandatangani_petugas_pembuatnya(self):
        update_setting("mode_satu_tablet", True, self.admin)
        tx = self.make(self.budi)  # budi sendiri; transaksi baru
        self.as_user(self.petugas)
        self.assertEqual(self.sign(tx["participants"][0]["id"]).data["transaction_status"], "selesai")
