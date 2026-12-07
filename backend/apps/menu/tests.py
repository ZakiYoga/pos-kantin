from django.core.management import call_command
from rest_framework.test import APITestCase

from apps.accounts.models import Role, User
from apps.audit.models import AuditLog

from .models import MenuItem


class MenuApiTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user("admin", password="x", role=Role.SUPER_ADMIN)
        self.petugas = User.objects.create_user("petugas", password="x", role=Role.PETUGAS_KANTIN)
        self.tablet = User.objects.create_user("tablet", password="x", role=Role.TABLET)
        self.client.force_authenticate(self.petugas)
        self.tahu = MenuItem.objects.create(name="Tahu", category="gorengan", price=1000, sort_order=1)
        self.ayam = MenuItem.objects.create(name="Ayam", category="lauk", price=6000, sort_order=2, is_active=False)

    def test_akses_per_role(self):
        for user in (self.admin, self.petugas):
            self.client.force_authenticate(user)
            self.assertEqual(self.client.get("/api/menu/").status_code, 200)
        self.client.force_authenticate(self.tablet)
        self.assertEqual(self.client.get("/api/menu/").status_code, 403)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get("/api/menu/").status_code, 401)

    def test_list_urut_dan_filter(self):
        res = self.client.get("/api/menu/")
        self.assertEqual([m["name"] for m in res.data], ["Tahu", "Ayam"])
        self.assertEqual(len(self.client.get("/api/menu/?category=lauk").data), 1)
        self.assertEqual([m["name"] for m in self.client.get("/api/menu/?is_active=true").data], ["Tahu"])
        self.assertEqual([m["name"] for m in self.client.get("/api/menu/?search=aya").data], ["Ayam"])

    def test_buat_menu_urutan_otomatis_dan_harga_integer(self):
        res = self.client.post("/api/menu/", {"name": " Tempe ", "category": "gorengan", "price": 1500}, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual((res.data["name"], res.data["sort_order"], res.data["is_active"]), ("Tempe", 3, True))
        self.assertIsInstance(res.data["price"], int)

    def test_validasi(self):
        post = lambda body: self.client.post("/api/menu/", {"name": "Baru", "category": "lauk", "price": 1000, **body}, format="json")
        self.assertEqual(post({"name": "tahu"}).status_code, 400)  # duplikat tanpa beda huruf
        for bad in (0, -5, 1500.5, "abc", None, 1_000_001):
            self.assertEqual(post({"price": bad}).status_code, 400, bad)
        self.assertEqual(post({"category": "nasi"}).status_code, 400)
        self.assertEqual(post({"name": "  "}).status_code, 400)

    def test_ubah_harga_tercatat_di_audit(self):
        res = self.client.patch(f"/api/menu/{self.tahu.pk}/", {"price": 1500}, format="json")
        self.assertEqual(res.status_code, 200)
        log = AuditLog.objects.get(action="menu.price_change")
        self.assertEqual(log.detail, {"name": "Tahu", "old": 1000, "new": 1500})
        self.assertEqual(log.user, self.petugas)

    def test_perubahan_tanpa_harga_tidak_dicatat(self):
        self.client.patch(f"/api/menu/{self.tahu.pk}/", {"name": "Tahu goreng"}, format="json")
        self.client.patch(f"/api/menu/{self.tahu.pk}/", {"price": 1000}, format="json")
        self.assertFalse(AuditLog.objects.filter(action="menu.price_change").exists())

    def test_delete_hanya_menonaktifkan_dan_bisa_diaktifkan_lagi(self):
        self.assertEqual(self.client.delete(f"/api/menu/{self.tahu.pk}/").status_code, 204)
        self.tahu.refresh_from_db()
        self.assertFalse(self.tahu.is_active)
        self.client.patch(f"/api/menu/{self.tahu.pk}/", {"is_active": True}, format="json")
        self.tahu.refresh_from_db()
        self.assertTrue(self.tahu.is_active)


class SeedMenuTests(APITestCase):
    def test_seed_idempoten_dan_tidak_menimpa_harga(self):
        call_command("seed_menu", verbosity=0)
        total = MenuItem.objects.count()
        self.assertGreaterEqual(total, 8)
        MenuItem.objects.filter(name="Bakwan").update(price=2500)
        call_command("seed_menu", verbosity=0)
        self.assertEqual(MenuItem.objects.count(), total)
        self.assertEqual(MenuItem.objects.get(name="Bakwan").price, 2500)
        self.assertFalse(MenuItem.objects.filter(name__iregex=r"^(nasi|sayur)").exists())
