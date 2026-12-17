import tempfile

from django.test import override_settings
from rest_framework.test import APITestCase

from apps.accounts.models import Role, User
from apps.barcodes import services as barcode_services
from apps.employees.models import Employee, Position, Shift
from apps.menu.models import MenuItem
from apps.transactions import services as tx
from apps.transactions.tests_tablet import data_url, make_png


class DashboardTests(APITestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        override = override_settings(MEDIA_ROOT=media.name)
        override.enable()
        self.addCleanup(override.disable)
        pagi = Shift.objects.create(name="Pagi", start_time="06:00", end_time="14:00", is_active=True)
        malam = Shift.objects.create(name="Malam", start_time="22:00", end_time="06:00", is_active=False)
        staff = Position.objects.create(name="Staff")
        self.petugas = User.objects.create_user("petugas", password="x", role=Role.PETUGAS_KANTIN)
        self.tablet = User.objects.create_user("tablet", password="x", role=Role.TABLET)
        self.ayam = MenuItem.objects.create(name="Ayam", category="lauk", price=6000)
        self.people = []
        for i in range(4):
            e = Employee.objects.create(nip=str(i), name=f"Orang {i}", position=staff, shift=pagi)
            barcode_services.reissue(e.pk, "awal", None)
            self.people.append(e)
        off = Employee.objects.create(nip="9", name="Shift malam", position=staff, shift=malam)  # di luar cakupan
        barcode_services.reissue(off.pk, "awal", None)
        self.client.force_authenticate(self.petugas)

    def make(self, e, qty, sign):
        t = tx.create_transaction(self.petugas, [(self.ayam.pk, qty)], [e.barcodes.get(is_active=True).code])
        if sign:
            tx.sign_participant(t.participants.first().pk, data_url(make_png()))
        return t

    def test_kosong(self):
        data = self.client.get("/api/dashboard/today/").data
        self.assertEqual((data["employees_in_scope"], data["took"], data["pending"], data["not_yet"]), (4, 0, 0, 4))
        self.assertEqual((data["total_allowance_used"], data["total_kekurangan"], data["transactions"]), (0, 0, 0))

    def test_sudah_menunggu_belum_dan_tunai(self):
        self.make(self.people[0], 2, True)  # 12000: jatah 8500, kurang 3500
        self.make(self.people[1], 1, True)  # 6000
        self.make(self.people[2], 1, False)  # menunggu tanda tangan
        data = self.client.get("/api/dashboard/today/").data
        self.assertEqual((data["took"], data["pending"], data["not_yet"]), (2, 1, 1))
        self.assertEqual((data["total_allowance_used"], data["total_kekurangan"], data["transactions"]), (14500, 3500, 2))

    def test_batal_kembali_menjadi_belum(self):
        t = self.make(self.people[0], 1, False)
        tx.cancel_transaction(t.pk, self.petugas)
        data = self.client.get("/api/dashboard/today/").data
        self.assertEqual((data["pending"], data["not_yet"]), (0, 4))

    def test_akses(self):
        self.client.force_authenticate(self.tablet)
        self.assertEqual(self.client.get("/api/dashboard/today/").status_code, 403)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get("/api/dashboard/today/").status_code, 401)

    def test_health_tanpa_login(self):
        self.client.force_authenticate(None)
        res = self.client.get("/api/health/")
        self.assertEqual((res.status_code, res.json()), (200, {"status": "ok", "database": True}))
