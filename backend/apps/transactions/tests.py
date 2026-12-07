from datetime import datetime, timezone as dt_tz
from unittest import mock

from django.db import IntegrityError, transaction as db_tx
from rest_framework.test import APITestCase

from apps.accounts.models import Role, User
from apps.app_settings.services import update_setting
from apps.audit.models import AuditLog
from apps.barcodes import services as barcode_services
from apps.employees.models import Employee, Position, Shift
from apps.menu.models import MenuItem

from . import services
from .models import Transaction, TransactionParticipant


class Base(APITestCase):
    def setUp(self):
        self.pagi = Shift.objects.create(name="Pagi", start_time="06:00", end_time="14:00", is_active=True)
        self.siang = Shift.objects.create(name="Siang", start_time="14:00", end_time="22:00", is_active=False)
        self.staff = Position.objects.create(name="Staff")
        self.admin = User.objects.create_user("admin", password="x", role=Role.SUPER_ADMIN)
        self.petugas = User.objects.create_user("petugas", password="x", role=Role.PETUGAS_KANTIN)
        self.tablet = User.objects.create_user("tablet", password="x", role=Role.TABLET)
        self.ayam = MenuItem.objects.create(name="Ayam", category="lauk", price=6000, sort_order=1)
        self.tahu = MenuItem.objects.create(name="Tahu", category="gorengan", price=1000, sort_order=2)
        self.ani = self.employee("1", "Ani")
        self.budi = self.employee("2", "Budi")
        self.client.force_authenticate(self.petugas)

    def employee(self, nik, name, shift=None, **kw):
        e = Employee.objects.create(nik=nik, name=name, position=self.staff, shift=shift or self.pagi, **kw)
        barcode_services.reissue(e.pk, "awal", None) if kw.get("is_active", True) else None
        return e

    def code(self, employee):
        return employee.barcodes.get(is_active=True).code

    def make(self, items, *employees, code_fn=None):
        body = {"items": [{"menu": m.pk, "qty": q} for m, q in items], "codes": [self.code(e) for e in employees]}
        if not items:
            body["staple_only"] = True  # konfirmasi eksplisit: hanya nasi dan sayur
        return self.client.post("/api/transactions/", body, format="json")


class CalculateTests(APITestCase):
    def test_total_di_bawah_jatah_sisa_hangus(self):
        self.assertEqual(services.calculate(6000, [8500]), (6000, 0, [6000]))

    def test_total_di_atas_jatah_ada_kekurangan(self):
        self.assertEqual(services.calculate(12000, [8500]), (8500, 3500, [8500]))

    def test_dua_barcode_jatah_digabung(self):
        self.assertEqual(services.calculate(12000, [8500, 8500]), (12000, 0, [8500, 3500]))
        self.assertEqual(services.calculate(20000, [8500, 8500]), (17000, 3000, [8500, 8500]))

    def test_total_nol(self):
        self.assertEqual(services.calculate(0, [8500]), (0, 0, [0]))


class ScanTests(Base):
    def test_scan_menampilkan_karyawan_dan_jatah(self):
        res = self.client.post("/api/transactions/scan/", {"code": self.code(self.ani).lower() + " "}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["employee"]["name"], "Ani")
        self.assertEqual(res.data["allowance"], 8500)

    def test_kode_tidak_dikenal(self):
        res = self.client.post("/api/transactions/scan/", {"code": "XXXX"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("tidak dikenal", res.data["detail"])

    def test_barcode_nonaktif(self):
        old = self.code(self.ani)
        barcode_services.reissue(self.ani.pk, "hilang", self.admin)
        res = self.client.post("/api/transactions/scan/", {"code": old}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("sudah diganti", res.data["detail"])

    def test_karyawan_nonaktif(self):
        code = self.code(self.ani)
        Employee.objects.filter(pk=self.ani.pk).update(is_active=False)
        res = self.client.post("/api/transactions/scan/", {"code": code}, format="json")
        self.assertIn("nonaktif", res.data["detail"])

    def test_shift_belum_dilayani(self):
        e = self.employee("9", "Citra", shift=self.siang)
        res = self.client.post("/api/transactions/scan/", {"code": self.code(e)}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("Siang", res.data["detail"])

    def test_jatah_jabatan_dipakai(self):
        self.staff.allowance_amount = 12000
        self.staff.save()
        res = self.client.post("/api/transactions/scan/", {"code": self.code(self.ani)}, format="json")
        self.assertEqual(res.data["allowance"], 12000)

    def test_role_tablet_ditolak(self):
        self.client.force_authenticate(self.tablet)
        self.assertEqual(self.client.post("/api/transactions/scan/", {"code": "A"}, format="json").status_code, 403)


class CreateTests(Base):
    def test_total_di_bawah_jatah(self):
        res = self.make([(self.ayam, 1)], self.ani)
        self.assertEqual(res.status_code, 201)
        d = res.data
        self.assertEqual((d["total"], d["jatah_dipakai"], d["kekurangan"], d["status"]), (6000, 6000, 0, "menunggu_ttd"))
        self.assertEqual(d["participants"][0]["name"], "Ani")
        self.assertFalse(d["participants"][0]["signed"])

    def test_total_di_atas_jatah(self):
        res = self.make([(self.ayam, 2)], self.ani)
        self.assertEqual((res.data["total"], res.data["jatah_dipakai"], res.data["kekurangan"]), (12000, 8500, 3500))

    def test_keranjang_kosong_wajib_konfirmasi_nasi_sayur_saja(self):
        body = {"items": [], "codes": [self.code(self.ani)]}
        res = self.client.post("/api/transactions/", body, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("nasi dan sayur", res.data["detail"])
        self.assertFalse(Transaction.objects.exists())
        res = self.client.post("/api/transactions/", {**body, "staple_only": True}, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual((res.data["total"], res.data["jatah_dipakai"], res.data["kekurangan"]), (0, 0, 0))

    def test_shift_disimpan_saat_transaksi_dibuat(self):
        res = self.make([(self.tahu, 1)], self.ani)
        self.pagi.name = "Pagi (ubah)"
        self.pagi.save()
        Employee.objects.filter(pk=self.ani.pk).update(shift=self.siang)
        self.assertEqual(Transaction.objects.get(pk=res.data["id"]).shift_id, self.pagi.pk)

    def test_scan_ganda_di_hari_yang_sama_ditolak(self):
        self.assertEqual(self.make([(self.tahu, 1)], self.ani).status_code, 201)
        again = self.make([(self.tahu, 1)], self.ani)
        self.assertEqual(again.status_code, 400)
        self.assertIn("sudah mengambil jatah", again.data["detail"])
        self.assertEqual(Transaction.objects.count(), 1)

    def test_dua_barcode_jatah_digabung_dan_tiap_pemilik_tercatat(self):
        res = self.make([(self.ayam, 2), (self.tahu, 1)], self.ani, self.budi)  # total 13000
        self.assertEqual((res.data["total"], res.data["jatah_dipakai"], res.data["kekurangan"]), (13000, 13000, 0))
        self.assertEqual([p["jatah_dipakai"] for p in res.data["participants"]], [8500, 4500])
        self.assertEqual(TransactionParticipant.objects.filter(is_active=True).count(), 2)

    def test_dua_barcode_salah_satu_sudah_pakai_jatah_ditolak_semua(self):
        self.make([(self.tahu, 1)], self.budi)
        res = self.make([(self.ayam, 1)], self.ani, self.budi)
        self.assertEqual(res.status_code, 400)
        self.assertEqual(Transaction.objects.count(), 1)  # tidak ada transaksi setengah jadi

    def test_barcode_sama_dua_kali_dan_lebih_dari_dua(self):
        body = {"items": [], "staple_only": True, "codes": [self.code(self.ani), self.code(self.ani)]}
        self.assertEqual(self.client.post("/api/transactions/", body, format="json").status_code, 400)
        c = self.employee("3", "Citra")
        body = {"items": [], "staple_only": True, "codes": [self.code(e) for e in (self.ani, self.budi, c)]}
        self.assertEqual(self.client.post("/api/transactions/", body, format="json").status_code, 400)

    def test_barcode_nonaktif_ditolak(self):
        old = self.code(self.ani)
        barcode_services.reissue(self.ani.pk, "hilang", self.admin)
        res = self.client.post("/api/transactions/", {"items": [], "staple_only": True, "codes": [old]}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertFalse(Transaction.objects.exists())

    def test_menu_nonaktif_atau_tidak_ada_ditolak(self):
        self.tahu.is_active = False
        self.tahu.save()
        self.assertEqual(self.make([(self.tahu, 1)], self.ani).status_code, 400)
        body = {"items": [{"menu": 9999, "qty": 1}], "codes": [self.code(self.ani)]}
        self.assertEqual(self.client.post("/api/transactions/", body, format="json").status_code, 400)

    def test_qty_tidak_valid(self):
        for qty in (0, -1, 100):
            body = {"items": [{"menu": self.tahu.pk, "qty": qty}], "codes": [self.code(self.ani)]}
            self.assertEqual(self.client.post("/api/transactions/", body, format="json").status_code, 400, qty)

    def test_item_duplikat_digabung(self):
        res = self.make([(self.tahu, 2), (self.tahu, 3)], self.ani)
        self.assertEqual(len(res.data["items"]), 1)
        self.assertEqual((res.data["items"][0]["qty"], res.data["total"]), (5, 5000))

    def test_harga_disalin_tidak_berubah_saat_harga_menu_berubah(self):
        res = self.make([(self.ayam, 1)], self.ani)
        self.ayam.price = 9000
        self.ayam.name = "Ayam geprek"
        self.ayam.save()
        detail = self.client.get(f"/api/transactions/{res.data['id']}/").data
        self.assertEqual((detail["total"], detail["items"][0]["price"], detail["items"][0]["name"]), (6000, 6000, "Ayam"))

    def test_jatah_dibaca_dari_setting(self):
        update_setting("DAILY_ALLOWANCE", 8000, self.admin)
        res = self.make([(self.ayam, 2)], self.ani)
        self.assertEqual((res.data["jatah_dipakai"], res.data["kekurangan"]), (8000, 4000))

    def test_tanggal_bisnis_memakai_zona_waktu_jakarta(self):
        # 18:00 UTC = 01:00 WIB hari berikutnya
        with mock.patch("django.utils.timezone.now", return_value=datetime(2026, 11, 27, 18, 0, tzinfo=dt_tz.utc)):
            self.assertEqual(str(services.get_business_date()), "2026-11-28")

    def test_hari_berikutnya_bisa_ambil_lagi(self):
        self.make([(self.tahu, 1)], self.ani)
        Transaction.objects.update(business_date="2020-01-01")
        TransactionParticipant.objects.update(business_date="2020-01-01")
        self.assertEqual(self.make([(self.tahu, 1)], self.ani).status_code, 201)

    def test_constraint_database_mencegah_dua_partisipasi_aktif(self):
        tx = Transaction.objects.get(pk=self.make([], self.ani).data["id"])
        with self.assertRaises(IntegrityError), db_tx.atomic():
            TransactionParticipant.objects.create(transaction=tx, employee=self.ani, business_date=tx.business_date)

    def test_tablet_dan_anonim_ditolak(self):
        self.client.force_authenticate(self.tablet)
        self.assertEqual(self.client.post("/api/transactions/", {"items": [], "staple_only": True, "codes": ["A"]}, format="json").status_code, 403)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.post("/api/transactions/", {}, format="json").status_code, 401)


class CancelAndVoidTests(Base):
    def setUp(self):
        super().setUp()
        self.tx_id = self.make([(self.ayam, 2)], self.ani).data["id"]

    def test_petugas_membatalkan_sebelum_tanda_tangan_jatah_kembali(self):
        res = self.client.post(f"/api/transactions/{self.tx_id}/cancel/")
        self.assertEqual((res.status_code, res.data["status"]), (200, "batal"))
        self.assertTrue(AuditLog.objects.filter(action="transaction.cancel").exists())
        self.assertEqual(self.make([(self.tahu, 1)], self.ani).status_code, 201)

    def test_cancel_ditolak_jika_sudah_ada_tanda_tangan_atau_bukan_menunggu(self):
        from django.utils import timezone
        TransactionParticipant.objects.update(signed_at=timezone.now())
        res = self.client.post(f"/api/transactions/{self.tx_id}/cancel/")
        self.assertEqual(res.status_code, 400)
        self.assertIn("void", res.data["detail"])
        Transaction.objects.update(status="selesai")
        self.assertEqual(self.client.post(f"/api/transactions/{self.tx_id}/cancel/").status_code, 400)

    def test_void_hanya_super_admin(self):
        res = self.client.post(f"/api/transactions/{self.tx_id}/void/", {"reason": "salah"}, format="json")
        self.assertEqual(res.status_code, 403)

    def test_void_alasan_wajib(self):
        self.client.force_authenticate(self.admin)
        for body in ({}, {"reason": "  "}):
            self.assertEqual(self.client.post(f"/api/transactions/{self.tx_id}/void/", body, format="json").status_code, 400)

    def test_void_transaksi_selesai_jatah_kembali_dan_audit(self):
        Transaction.objects.update(status="selesai")
        self.client.force_authenticate(self.admin)
        res = self.client.post(f"/api/transactions/{self.tx_id}/void/", {"reason": "Salah menu"}, format="json")
        self.assertEqual((res.status_code, res.data["status"]), (200, "batal"))
        tx = Transaction.objects.get(pk=self.tx_id)
        self.assertEqual((tx.voided_by, tx.void_reason), (self.admin, "Salah menu"))
        self.assertFalse(TransactionParticipant.objects.filter(is_active=True).exists())
        log = AuditLog.objects.get(action="transaction.void")
        self.assertEqual((log.user, log.detail["reason"], log.detail["previous_status"]), (self.admin, "Salah menu", "selesai"))
        self.assertEqual(self.make([(self.tahu, 1)], self.ani).status_code, 201)  # jatah tersedia lagi

    def test_void_dua_kali_ditolak_dan_id_tidak_ada(self):
        self.client.force_authenticate(self.admin)
        self.client.post(f"/api/transactions/{self.tx_id}/void/", {"reason": "x"}, format="json")
        again = self.client.post(f"/api/transactions/{self.tx_id}/void/", {"reason": "x"}, format="json")
        self.assertEqual(again.status_code, 400)
        self.assertEqual(self.client.post("/api/transactions/9999/void/", {"reason": "x"}, format="json").status_code, 404)
        self.assertEqual(self.client.get("/api/transactions/9999/").status_code, 404)


class CancelRulesTests(Base):
    def setUp(self):
        super().setUp()
        self.petugas2 = User.objects.create_user("petugas2", password="x", role=Role.PETUGAS_KANTIN)
        self.tx_id = self.make([(self.ayam, 1)], self.ani).data["id"]

    def test_petugas_lain_tidak_boleh_membatalkan(self):
        self.client.force_authenticate(self.petugas2)
        res = self.client.post(f"/api/transactions/{self.tx_id}/cancel/")
        self.assertEqual(res.status_code, 403)
        self.assertEqual(Transaction.objects.get(pk=self.tx_id).status, "menunggu_ttd")
        self.assertFalse(AuditLog.objects.filter(action="transaction.cancel").exists())

    def test_super_admin_boleh_membatalkan_transaksi_petugas(self):
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.post(f"/api/transactions/{self.tx_id}/cancel/").status_code, 200)

    def test_audit_cancel_mencatat_siapa_kapan_dan_alasan(self):
        self.client.post(f"/api/transactions/{self.tx_id}/cancel/", {"reason": "Salah scan"}, format="json")
        log = AuditLog.objects.get(action="transaction.cancel")
        self.assertEqual((log.user, log.detail["reason"], log.detail["created_by"]), (self.petugas, "Salah scan", self.petugas.pk))
        self.assertIsNotNone(log.created_at)
        tx = Transaction.objects.get(pk=self.tx_id)
        self.assertEqual((tx.voided_by, tx.void_reason), (self.petugas, "Salah scan"))
        self.assertIsNotNone(tx.voided_at)

    def test_alasan_default_jika_kosong(self):
        self.client.post(f"/api/transactions/{self.tx_id}/cancel/")
        self.assertEqual(AuditLog.objects.get(action="transaction.cancel").detail["reason"], "Dibatalkan sebelum tanda tangan")


class ExpiryTests(Base):
    def setUp(self):
        super().setUp()
        self.tx_id = self.make([(self.ayam, 1)], self.ani).data["id"]

    def age(self, minutes):
        from datetime import timedelta
        from django.utils import timezone
        Transaction.objects.update(created_at=timezone.now() - timedelta(minutes=minutes))

    def test_belum_lewat_batas_tidak_dibatalkan(self):
        self.age(services.PENDING_TIMEOUT_MINUTES - 2)
        self.assertEqual(services.expire_stale(), 0)
        self.assertEqual(Transaction.objects.get(pk=self.tx_id).status, "menunggu_ttd")

    def test_lewat_batas_dibatalkan_jatah_kembali_dan_audit(self):
        self.age(services.PENDING_TIMEOUT_MINUTES + 1)
        detail = self.client.get(f"/api/transactions/{self.tx_id}/")  # polling kasir memicu kedaluwarsa
        self.assertEqual(detail.data["status"], "batal")
        self.assertIn("Kedaluwarsa", detail.data["void_reason"])
        log = AuditLog.objects.get(action="transaction.expire")
        self.assertEqual((log.user, log.detail["timeout_minutes"]), (None, services.PENDING_TIMEOUT_MINUTES))
        self.assertEqual(self.make([(self.tahu, 1)], self.ani).status_code, 201)

    def test_scan_juga_memicu_kedaluwarsa(self):
        self.age(services.PENDING_TIMEOUT_MINUTES + 1)
        res = self.client.post("/api/transactions/scan/", {"code": self.code(self.ani)}, format="json")
        self.assertEqual(res.status_code, 200)  # jatah sudah tersedia lagi

    def test_kedaluwarsa_hanya_sekali(self):
        self.age(services.PENDING_TIMEOUT_MINUTES + 1)
        self.assertEqual(services.expire_stale(), 1)
        self.assertEqual(services.expire_stale(), 0)
        self.assertEqual(AuditLog.objects.filter(action="transaction.expire").count(), 1)
