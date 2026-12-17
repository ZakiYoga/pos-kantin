"""Alur dua tablet: jenis transaksi, draft, ubah pesanan, tablet, tambahan, non-karyawan, antrean, throttle."""
import os
from datetime import timedelta
from unittest import mock

from django.core.management import call_command
from django.db import IntegrityError
from django.db import transaction as db_tx
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.app_settings.services import update_setting
from apps.audit.models import AuditLog
from apps.barcodes import services as barcode_services
from apps.employees.models import Employee
from apps.menu.models import MenuItem

from . import services
from .models import ScanThrottle, Transaction, TransactionParticipant
from .tests_tablet import TabletBase

UNKNOWN = "ZZZZZZZZZZZZ"


class FlowBase(TabletBase):
    def setUp(self):
        super().setUp()
        self.paket = MenuItem.objects.create(name="Prasmanan", category="paket", price=8500, sort_order=0)
        self.tahu = MenuItem.objects.create(name="Tahu", category="gorengan", price=1000)
        self.petugas2 = User.objects.create_user("petugas2", password="x", role=Role.PETUGAS_KANTIN)
        self.citra = Employee.objects.create(nip="3", name="Citra", position=self.ani.position, shift=self.ani.shift)
        barcode_services.reissue(self.citra.pk, "awal", None)

    def as_(self, user):
        self.client.force_authenticate(user)

    def code_of(self, e):
        return e.barcodes.get(is_active=True).code

    def kasir_scan(self, e, user=None):
        self.as_(user or self.petugas)
        return self.client.post("/api/transactions/scan/", {"code": self.code_of(e)}, format="json")

    def tablet_scan(self, e_or_code):
        self.as_(self.tablet)
        code = e_or_code if isinstance(e_or_code, str) else self.code_of(e_or_code)
        return self.client.post("/api/tablet/scan/", {"code": code}, format="json")

    def api_items(self, tx_id, *pairs, user=None):
        self.as_(user or self.petugas)
        body = {"items": [{"menu": m.pk, "qty": q} for m, q in pairs]}
        return self.client.put(f"/api/transactions/{tx_id}/items/", body, format="json")

    def api_send(self, tx_id, user=None, **body):
        self.as_(user or self.petugas)
        return self.client.post(f"/api/transactions/{tx_id}/send/", body, format="json")

    def api_show(self, tx_id):
        self.as_(self.petugas)
        return self.client.post(f"/api/transactions/{tx_id}/show/")

    def draft_for(self, e, *pairs):
        """Draft lewat scan tablet, lalu petugas mengisi pesanan. Return id transaksi."""
        res = self.tablet_scan(e)
        assert res.status_code == 200, res.data
        tx = Transaction.objects.get(participants__employee=e, status="draft")
        if pairs:
            assert self.api_items(tx.pk, *pairs).status_code == 200
        return tx.pk

    def finish(self, tx_id):
        """Tanda tangan semua partisipan di tablet (transaksi harus sedang tampil)."""
        self.as_(self.tablet)
        for p in TransactionParticipant.objects.filter(transaction_id=tx_id).order_by("id"):
            res = self.client.post(f"/api/tablet/participants/{p.pk}/sign/", {"signature": self.png}, format="json")
            assert res.status_code == 200, res.data
        return Transaction.objects.get(pk=tx_id)

    def completed(self, e, *pairs):
        tx_id = self.draft_for(e, *pairs)
        assert self.api_send(tx_id).status_code == 200
        return self.finish(tx_id)


class KindResolutionTests(FlowBase):
    def test_belum_ada_membuat_draft_di_kasir(self):
        res = self.kasir_scan(self.ani)
        self.assertEqual((res.status_code, res.data["kind"], res.data["created"]), (200, "allowance", True))
        tx = Transaction.objects.get()
        self.assertEqual((tx.kind, tx.status, tx.petugas), ("allowance", "draft", self.petugas))
        self.assertEqual(tx.participants.get().employee, self.ani)

    def test_draft_atau_menunggu_ttd_dipakai_ulang_sebagai_revisi(self):
        first = self.kasir_scan(self.ani).data["transaction"]["id"]
        again = self.kasir_scan(self.ani)
        self.assertEqual((again.data["kind"], again.data["created"], again.data["transaction"]["id"]), ("allowance", False, first))
        self.api_items(first, (self.paket, 1))
        self.api_send(first)
        again = self.kasir_scan(self.ani)
        self.assertEqual((again.data["created"], again.data["transaction"]["id"], again.data["transaction"]["status"]), (False, first, "menunggu_ttd"))
        self.assertEqual(Transaction.objects.count(), 1)

    def test_selesai_menjadi_tambahan_tanpa_membuat_draft(self):
        done = self.completed(self.ani, (self.paket, 1))
        res = self.kasir_scan(self.ani)
        self.assertEqual((res.data["kind"], res.data["created"], res.data["transaction"]["id"]), ("tambahan", False, done.pk))
        self.assertEqual(Transaction.objects.count(), 1)

    def test_hanya_batal_membuat_draft_baru(self):
        first = self.kasir_scan(self.ani).data["transaction"]["id"]
        self.as_(self.petugas)
        self.client.post(f"/api/transactions/{first}/cancel/")
        res = self.kasir_scan(self.ani)
        self.assertEqual((res.data["created"], res.data["transaction"]["id"] != first), (True, True))

    def test_scan_ganda_berturut_hanya_satu_transaksi_kuota(self):
        for _ in range(3):
            self.kasir_scan(self.ani)
            self.tablet_scan(self.ani)
        self.assertEqual(Transaction.objects.filter(kind="allowance").count(), 1)

    def test_constraint_database_hanya_untuk_kuota(self):
        tx_id = self.kasir_scan(self.ani).data["transaction"]["id"]
        tx = Transaction.objects.get(pk=tx_id)
        with self.assertRaises(IntegrityError), db_tx.atomic():
            TransactionParticipant.objects.create(transaction=tx, employee=self.ani, business_date=tx.business_date)
        TransactionParticipant.objects.create(transaction=tx, employee=self.ani, business_date=tx.business_date, counts_allowance=False)  # tambahan: boleh


class TabletScanTests(FlowBase):
    def test_scan_membuat_draft_dipegang_akun_tablet(self):
        res = self.tablet_scan(self.ani)
        self.assertEqual((res.status_code, res.data), (200, {"name": "Ani", "status": "menunggu_petugas"}))
        tx = Transaction.objects.get()
        self.assertEqual((tx.status, tx.petugas, tx.total), ("draft", self.tablet, 0))

    def test_sudah_dalam_antrean(self):
        self.tablet_scan(self.ani)
        res = self.tablet_scan(self.ani)
        self.assertEqual((res.status_code, res.data["detail"]), (400, "Anda sudah dalam antrean."))
        self.assertEqual(Transaction.objects.count(), 1)

    def test_kuota_selesai_tidak_membuat_tambahan(self):
        self.completed(self.ani, (self.paket, 1))
        res = self.tablet_scan(self.ani)
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["detail"], "Kuota makan hari ini sudah diklaim. Untuk tambahan, silakan ke petugas.")
        self.assertEqual(Transaction.objects.count(), 1)

    def test_pesan_galat_tidak_membocorkan_nama_atau_keberadaan_kode(self):
        old = self.code_of(self.budi)
        barcode_services.reissue(self.budi.pk, "hilang", self.admin)
        unknown = self.tablet_scan(UNKNOWN).data["detail"]
        revoked = self.tablet_scan(old).data["detail"]
        self.assertEqual(unknown, revoked)
        self.assertEqual(unknown, services.TABLET_GENERIC_ERROR)
        Employee.objects.filter(pk=self.ani.pk).update(is_active=False)
        res = self.tablet_scan(self.ani)
        self.assertEqual(res.status_code, 400)
        self.assertNotIn("Ani", res.data["detail"])

    def test_tidak_menerima_scan_saat_layar_tanda_tangan_tampil(self):
        tx_id = self.draft_for(self.ani, (self.paket, 1))
        self.api_send(tx_id)  # tablet kosong: langsung tampil
        res = self.tablet_scan(self.budi)
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["detail"], "Tablet sedang dipakai. Tunggu giliran Anda.")
        self.assertFalse(Transaction.objects.filter(participants__employee=self.budi).exists())

    def test_tablet_menerima_scan_lagi_setelah_selesai(self):
        self.completed(self.ani, (self.paket, 1))
        self.assertEqual(self.tablet_scan(self.budi).status_code, 200)


class ReviseAndSendTests(FlowBase):
    def test_hitung_total_kuota_kekurangan_dan_harga_paket_berdiri_sendiri(self):
        tx_id = self.draft_for(self.ani)
        d = self.api_items(tx_id, (self.paket, 1), (self.ayam, 1)).data  # 8500 + 6000
        self.assertEqual((d["total"], d["allowance_used"], d["kekurangan"], d["allowance"]), (14500, 8500, 6000, 8500))
        self.assertEqual(self.api_items(tx_id, (self.tahu, 3)).data["allowance_used"], 3000)  # total di bawah jatah: sisa hangus
        self.paket.price = 10000  # harga paket berdiri sendiri dari jatah
        self.paket.save()
        d = self.api_items(tx_id, (self.paket, 1)).data
        self.assertEqual((d["total"], d["allowance_used"], d["kekurangan"], d["allowance"]), (10000, 8500, 1500, 8500))

    def test_petugas_pertama_yang_mengubah_memegang_transaksi(self):
        tx_id = self.draft_for(self.ani)
        self.api_items(tx_id, (self.paket, 1), user=self.petugas2)
        self.assertEqual(Transaction.objects.get(pk=tx_id).petugas, self.petugas2)

    def test_kirim_tanpa_menu_ditolak(self):
        tx_id = self.draft_for(self.ani)
        res = self.api_send(tx_id)
        self.assertEqual(res.status_code, 400)
        self.assertIn("minimal satu menu", res.data["detail"])

    def test_kirim_tampil_langsung_jika_tablet_kosong_selain_itu_menunggu(self):
        a, b = self.draft_for(self.ani, (self.paket, 1)), self.draft_for(self.budi, (self.paket, 1))
        self.assertTrue(self.api_send(a).data["tablet_shown"])
        self.assertFalse(self.api_send(b).data["tablet_shown"])
        self.assertEqual(Transaction.objects.get(pk=b).status, "menunggu_ttd")
        self.assertEqual(self.api_show(b).status_code, 400)  # tablet sedang dipakai
        self.finish(a)
        self.as_(self.tablet)
        self.assertEqual(self.client.get("/api/tablet/state/").data["mode"], "scan")
        self.assertFalse(Transaction.objects.get(pk=b).tablet_shown_at)  # tidak tampil otomatis
        self.assertEqual(self.api_show(b).status_code, 200)
        self.assertTrue(Transaction.objects.get(pk=b).tablet_shown_at)

    def test_maksimal_satu_tampil_di_database(self):
        a, b = self.draft_for(self.ani, (self.paket, 1)), self.draft_for(self.budi, (self.paket, 1))
        self.api_send(a)
        self.api_send(b, show=False)
        with self.assertRaises(IntegrityError), db_tx.atomic():
            Transaction.objects.filter(pk=b).update(tablet_shown_at=timezone.now())

    def test_ubah_pesanan_menunggu_ttd_kembali_ke_draft_dan_tablet_ke_scan(self):
        tx_id = self.draft_for(self.ani, (self.paket, 1))
        self.api_send(tx_id)
        res = self.api_items(tx_id, (self.paket, 1), (self.tahu, 1))
        self.assertEqual((res.data["status"], res.data["tablet_shown"], res.data["total"]), ("draft", False, 9500))
        self.as_(self.tablet)
        self.assertEqual(self.client.get("/api/tablet/state/").data, {"mode": "scan"})

    def test_pesanan_sama_tidak_mengulang_tanda_tangan(self):
        tx_id = self.draft_for(self.ani, (self.paket, 1))
        self.api_send(tx_id)
        res = self.api_items(tx_id, (self.paket, 1))
        self.assertEqual((res.data["status"], res.data["tablet_shown"]), ("menunggu_ttd", True))

    def test_dua_barcode_ubah_pesanan_menghapus_semua_tanda_tangan(self):
        a, b = self.draft_for(self.ani, (self.paket, 1)), self.draft_for(self.budi)
        self.as_(self.petugas)
        merged = self.client.post("/api/transactions/merge/", {"ids": [a, b]}, format="json").data
        self.api_send(merged["id"])
        first = TransactionParticipant.objects.filter(transaction_id=merged["id"]).order_by("id").first()
        self.as_(self.tablet)
        self.client.post(f"/api/tablet/participants/{first.pk}/sign/", {"signature": self.png}, format="json")
        first.refresh_from_db()
        path = first.signature.path
        res = self.api_items(merged["id"], (self.paket, 1), (self.tahu, 2))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["status"], "draft")
        self.assertFalse(any(p["signed"] for p in res.data["participants"]))
        first.refresh_from_db()
        self.assertFalse(first.signature)
        self.assertFalse(os.path.exists(path))
        log = AuditLog.objects.get(action="transaction.revise")
        self.assertEqual((log.detail["cleared_signatures"], log.detail["old_total"], log.detail["new_total"]), (1, 8500, 10500))

    def test_selesai_tidak_bisa_diubah(self):
        done = self.completed(self.ani, (self.paket, 1))
        self.assertEqual(self.api_items(done.pk, (self.tahu, 1)).status_code, 400)


class QueueMergeCancelExpireTests(FlowBase):
    def test_antrean_kasir(self):
        a = self.draft_for(self.ani, (self.paket, 1))
        b = self.draft_for(self.budi, (self.paket, 1))
        c = self.draft_for(self.citra)
        self.api_send(a)
        self.api_send(b)
        self.as_(self.petugas)
        q = self.client.get("/api/transactions/queue/").data
        self.assertEqual([t["id"] for t in q["drafts"]], [c])
        self.assertEqual([t["id"] for t in q["waiting"]], [b])
        self.assertEqual(q["shown"]["id"], a)
        self.assertEqual(q["waiting_people"], 1)

    def test_gabung_dua_draft(self):
        a, b = self.draft_for(self.ani, (self.paket, 1)), self.draft_for(self.budi, (self.ayam, 1))
        self.as_(self.petugas)
        res = self.client.post("/api/transactions/merge/", {"ids": [a, b]}, format="json")
        self.assertEqual(res.status_code, 200)
        d = res.data
        self.assertEqual((d["total"], d["allowance_used"], d["kekurangan"], d["allowance"]), (14500, 14500, 0, 17000))
        self.assertEqual([p["name"] for p in d["participants"]], ["Ani", "Budi"])
        second = Transaction.objects.get(pk=b)
        self.assertEqual((second.status, second.void_reason), ("batal", "Digabung dengan transaksi lain"))
        self.assertEqual(AuditLog.objects.get(action="transaction.merge").detail, {"into_id": a, "merged_id": b})
        self.assertEqual(TransactionParticipant.objects.filter(is_active=True).count(), 2)

    def test_gabung_menolak_selain_dua_draft(self):
        a, b = self.draft_for(self.ani, (self.paket, 1)), self.draft_for(self.budi, (self.paket, 1))
        self.api_send(a)
        self.as_(self.petugas)
        self.assertEqual(self.client.post("/api/transactions/merge/", {"ids": [a, b]}, format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/transactions/merge/", {"ids": [b]}, format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/transactions/merge/", {"ids": [b, b]}, format="json").status_code, 400)

    def test_draft_boleh_dibatalkan_petugas_mana_pun_dan_tercatat(self):
        tx_id = self.draft_for(self.ani)
        self.as_(self.petugas2)
        res = self.client.post(f"/api/transactions/{tx_id}/cancel/", {"reason": "Salah scan"}, format="json")
        self.assertEqual((res.status_code, res.data["status"]), (200, "batal"))
        log = AuditLog.objects.get(action="transaction.cancel")
        self.assertEqual((log.user, log.detail["reason"], log.detail["previous_status"]), (self.petugas2, "Salah scan", "draft"))
        self.assertEqual(self.tablet_scan(self.ani).status_code, 200)  # jatah kembali tersedia

    def test_menunggu_ttd_hanya_pemegang_atau_admin(self):
        tx_id = self.draft_for(self.ani, (self.paket, 1))
        self.api_send(tx_id)  # dipegang self.petugas
        self.as_(self.petugas2)
        self.assertEqual(self.client.post(f"/api/transactions/{tx_id}/cancel/").status_code, 403)
        self.as_(self.admin)
        self.assertEqual(self.client.post(f"/api/transactions/{tx_id}/cancel/").status_code, 200)

    def test_draft_dan_daftar_tunggu_kedaluwarsa_mengembalikan_kuota(self):
        self.draft_for(self.ani, (self.paket, 1))
        b = self.draft_for(self.budi, (self.paket, 1))
        self.api_send(b, show=False)  # menunggu_ttd di daftar tunggu
        Transaction.objects.update(created_at=timezone.now() - timedelta(minutes=services.PENDING_TIMEOUT_MINUTES + 1))
        self.assertEqual(services.expire_stale(), 2)
        self.assertEqual({t.status for t in Transaction.objects.all()}, {"batal"})
        logs = {log.detail["previous_status"] for log in AuditLog.objects.filter(action="transaction.expire")}
        self.assertEqual(logs, {"draft", "menunggu_ttd"})
        self.assertEqual(self.tablet_scan(self.ani).status_code, 200)


class SigningOnTabletTests(FlowBase):
    def test_tablet_hanya_boleh_menandatangani_transaksi_yang_tampil(self):
        a, b = self.draft_for(self.ani, (self.paket, 1)), self.draft_for(self.budi, (self.paket, 1))
        self.api_send(a)
        self.api_send(b)  # menunggu di daftar tunggu
        waiting = TransactionParticipant.objects.get(transaction_id=b)
        self.as_(self.tablet)
        res = self.client.post(f"/api/tablet/participants/{waiting.pk}/sign/", {"signature": self.png}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("belum ditampilkan", res.data["detail"])

    def test_selesai_mengosongkan_tablet(self):
        tx_id = self.draft_for(self.ani, (self.paket, 1))
        self.api_send(tx_id)
        done = self.finish(tx_id)
        self.assertEqual((done.status, done.tablet_shown_at), ("selesai", None))

    def test_draft_tidak_bisa_ditandatangani(self):
        tx_id = self.draft_for(self.ani, (self.paket, 1))
        p = TransactionParticipant.objects.get(transaction_id=tx_id)
        self.as_(self.tablet)
        self.assertEqual(self.client.post(f"/api/tablet/participants/{p.pk}/sign/", {"signature": self.png}, format="json").status_code, 400)


class TambahanTests(FlowBase):
    def create(self, related, *pairs, user=None):
        self.as_(user or self.petugas)
        return self.client.post("/api/transactions/tambahan/", {"related": related, "items": [{"menu": m.pk, "qty": q} for m, q in pairs]}, format="json")

    def test_tambahan_kuota_nol_tunai_penuh_langsung_selesai_dan_berkali_kali(self):
        done = self.completed(self.ani, (self.paket, 1))
        for _ in range(2):
            res = self.create(done.pk, (self.tahu, 2), (self.ayam, 1))
            self.assertEqual(res.status_code, 201)
            d = res.data
            self.assertEqual((d["kind"], d["status"], d["total"], d["allowance_used"], d["kekurangan"], d["allowance"]), ("tambahan", "selesai", 8000, 0, 8000, 0))
            self.assertEqual(d["related_transaction"], done.pk)
            self.assertFalse(any(p["signed"] for p in d["participants"]))
        part = TransactionParticipant.objects.filter(transaction__kind="tambahan")
        self.assertEqual((part.count(), set(part.values_list("counts_allowance", flat=True))), (2, {False}))

    def test_dua_barcode_dicatat_atas_nama_kedua_pemilik(self):
        a, b = self.draft_for(self.ani, (self.paket, 1)), self.draft_for(self.budi)
        self.as_(self.petugas)
        merged = self.client.post("/api/transactions/merge/", {"ids": [a, b]}, format="json").data["id"]
        self.api_send(merged)
        done = self.finish(merged)
        d = self.create(done.pk, (self.tahu, 1)).data
        self.assertEqual(sorted(p["name"] for p in d["participants"]), ["Ani", "Budi"])
        self.assertEqual({p["allowance_used"] for p in d["participants"]}, {0})

    def test_hanya_untuk_transaksi_kuota_selesai_hari_ini(self):
        draft = self.draft_for(self.ani, (self.paket, 1))
        self.assertEqual(self.create(draft, (self.tahu, 1)).status_code, 400)
        done = self.completed(self.budi, (self.paket, 1))
        self.assertEqual(self.create(done.pk).status_code, 400)  # tanpa item
        Transaction.objects.filter(pk=done.pk).update(business_date="2020-01-01")
        self.assertEqual(self.create(done.pk, (self.tahu, 1)).status_code, 400)

    def test_tablet_tidak_bisa_membuat_tambahan(self):
        done = self.completed(self.ani, (self.paket, 1))
        self.assertEqual(self.create(done.pk, (self.tahu, 1), user=self.tablet).status_code, 403)

    def test_void_tambahan_tidak_mengubah_kuota_dan_sebaliknya(self):
        done = self.completed(self.ani, (self.paket, 1))
        extra = self.create(done.pk, (self.tahu, 1)).data["id"]
        self.as_(self.admin)
        self.assertEqual(self.client.post(f"/api/transactions/{extra}/void/", {"reason": "Salah"}, format="json").status_code, 200)
        self.assertTrue(TransactionParticipant.objects.get(transaction=done).is_active)
        self.assertEqual(self.kasir_scan(self.ani).data["kind"], "tambahan")  # jatah tetap terpakai
        extra2 = self.create(done.pk, (self.tahu, 1)).data["id"]
        self.as_(self.admin)
        self.client.post(f"/api/transactions/{done.pk}/void/", {"reason": "Salah"}, format="json")
        self.assertEqual(Transaction.objects.get(pk=extra2).status, "selesai")  # tambahan tidak ikut batal
        self.assertEqual(self.kasir_scan(self.ani).data["kind"], "allowance")  # jatah tersedia lagi
        voids = AuditLog.objects.filter(action="transaction.void")
        self.assertEqual({v.detail["kind"] for v in voids}, {"tambahan", "allowance"})


class NonKaryawanTests(FlowBase):
    def create(self, *pairs, user=None):
        self.as_(user or self.petugas)
        return self.client.post("/api/transactions/non-karyawan/", {"items": [{"menu": m.pk, "qty": q} for m, q in pairs]}, format="json")

    def test_anonim_tunai_penuh_langsung_selesai_berkali_kali(self):
        for _ in range(3):
            res = self.create((self.paket, 1), (self.ayam, 1))
            self.assertEqual(res.status_code, 201)
            d = res.data
            self.assertEqual((d["kind"], d["status"], d["total"], d["allowance_used"], d["kekurangan"], d["allowance"]), ("non_karyawan", "selesai", 14500, 0, 14500, 0))
            self.assertEqual((d["participants"], d["shift_name"], d["related_transaction"]), ([], None, None))
        self.assertEqual(Transaction.objects.filter(kind="non_karyawan").count(), 3)
        self.assertFalse(TransactionParticipant.objects.exists())

    def test_harga_sama_dengan_menu_dan_tanpa_menu_ditolak(self):
        self.assertEqual(self.create((self.paket, 1)).data["items"][0]["price"], 8500)
        self.assertEqual(self.create().status_code, 400)

    def test_tidak_muncul_di_antrean_dan_tidak_menahan_kuota_siapa_pun(self):
        self.create((self.paket, 1))
        self.as_(self.petugas)
        q = self.client.get("/api/transactions/queue/").data
        self.assertEqual((q["drafts"], q["waiting"], q["shown"]), ([], [], None))
        self.as_(self.tablet)
        self.assertEqual(self.client.get("/api/tablet/state/").data, {"mode": "scan"})

    def test_tampil_di_riwayat_dengan_jenis_untuk_void(self):
        tx_id = self.create((self.paket, 1)).data["id"]
        self.as_(self.petugas)
        rows = self.client.get("/api/transactions/history/").data["results"]
        self.assertEqual([(r["id"], r["kind"]) for r in rows], [(tx_id, "non_karyawan")])
        self.assertEqual(self.client.post(f"/api/transactions/{tx_id}/void/", {"reason": "x"}, format="json").status_code, 403)
        self.as_(self.admin)
        self.assertEqual(self.client.post(f"/api/transactions/{tx_id}/void/", {"reason": "Salah"}, format="json").status_code, 200)
        log = AuditLog.objects.get(action="transaction.void")
        self.assertEqual((log.user, log.detail["kind"], log.detail["reason"]), (self.admin, "non_karyawan", "Salah"))

    def test_tablet_tidak_terlibat(self):
        self.assertEqual(self.create((self.paket, 1), user=self.tablet).status_code, 403)


class DashboardKindsTests(FlowBase):
    def test_tunai_menghitung_kuota_dan_tambahan_bukan_non_karyawan(self):
        done = self.completed(self.ani, (self.paket, 1), (self.ayam, 1))  # kekurangan 6000
        self.as_(self.petugas)
        self.client.post("/api/transactions/tambahan/", {"related": done.pk, "items": [{"menu": self.tahu.pk, "qty": 2}]}, format="json")  # 2000
        self.client.post("/api/transactions/non-karyawan/", {"items": [{"menu": self.paket.pk, "qty": 1}]}, format="json")  # tidak dihitung
        self.draft_for(self.budi)
        self.as_(self.petugas)
        d = self.client.get("/api/dashboard/today/").data
        self.assertEqual((d["total_kekurangan"], d["total_tambahan"], d["total_tunai"]), (6000, 2000, 8000))
        self.assertEqual((d["took"], d["pending"], d["transactions"]), (1, 1, 1))


class ScanThrottleTests(FlowBase):
    def setUp(self):
        super().setUp()
        # Waktu dasar = sekarang (bukan tanggal tetap) agar tanggal bisnis transaksi pada tes tetap sama
        self.T0 = timezone.now().replace(microsecond=0)

    def at(self, seconds=0):
        return mock.patch("django.utils.timezone.now", return_value=self.T0 + timedelta(seconds=seconds))

    def test_maksimal_10_scan_per_menit(self):
        self.completed(self.ani, (self.paket, 1))  # kartu valid yang ditolak, tidak dihitung "tidak valid"
        ScanThrottle.objects.all().delete()  # mulai dari jendela kosong (scan pada completed() ikut terhitung)
        with self.at(0):
            results = [self.tablet_scan(self.ani) for _ in range(11)]
        self.assertTrue(all(r.status_code == 400 for r in results))
        self.assertEqual(results[9].data["detail"], "Kuota makan hari ini sudah diklaim. Untuk tambahan, silakan ke petugas.")
        self.assertEqual(results[10].data["detail"], "Scan terlalu cepat. Tunggu sebentar lalu coba lagi.")
        with self.at(61):
            self.assertEqual(self.tablet_scan(self.ani).data["detail"], "Kuota makan hari ini sudah diklaim. Untuk tambahan, silakan ke petugas.")

    def test_kunci_30_detik_setelah_5_kode_tidak_valid_berturut(self):
        with self.at(0):
            first5 = [self.tablet_scan(UNKNOWN).data["detail"] for _ in range(5)]
            self.assertEqual(set(first5), {services.TABLET_GENERIC_ERROR})
            locked = self.tablet_scan(self.ani)  # kartu valid pun ditolak selama terkunci
            self.assertEqual(locked.data["detail"], "Terlalu banyak percobaan. Coba lagi dalam 30 detik.")
        with self.at(29):
            self.assertIn("Terlalu banyak percobaan", self.tablet_scan(self.ani).data["detail"])
        with self.at(31):
            self.assertEqual(self.tablet_scan(self.ani).status_code, 200)

    def test_scan_valid_mereset_hitungan_tidak_valid(self):
        with self.at(0):
            for _ in range(4):
                self.tablet_scan(UNKNOWN)
            self.assertEqual(self.tablet_scan(self.ani).status_code, 200)  # valid: hitungan nol
            self.assertEqual(ScanThrottle.objects.get(user=self.tablet).consecutive_invalid, 0)
            self.client.post(f"/api/transactions/{Transaction.objects.get().pk}/cancel/")
            for _ in range(4):
                self.tablet_scan(UNKNOWN)
            self.assertNotIn("Terlalu banyak", self.tablet_scan(UNKNOWN).data["detail"])  # baru kelima berturut


class RoleBoundaryTests(FlowBase):
    def test_tablet_hanya_tiga_endpoint(self):
        self.as_(self.tablet)
        gets = ["/api/transactions/queue/", "/api/transactions/history/", "/api/transactions/config/", "/api/menu/", "/api/settings/",
                "/api/dashboard/today/", "/api/reports/allowance/", "/api/barcodes/", "/api/employees/", "/api/audit/"]
        for url in gets:
            self.assertEqual(self.client.get(url).status_code, 403, url)
        posts = ["/api/transactions/scan/", "/api/transactions/merge/", "/api/transactions/tambahan/", "/api/transactions/non-karyawan/",
                 "/api/transactions/1/send/", "/api/transactions/1/show/", "/api/transactions/1/cancel/"]
        for url in posts:
            self.assertEqual(self.client.post(url, {}, format="json").status_code, 403, url)
        self.assertEqual(self.client.put("/api/transactions/1/items/", {"items": []}, format="json").status_code, 403)
        self.assertEqual(self.client.get("/api/tablet/state/").status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 200)

    def test_petugas_tidak_bisa_memakai_endpoint_tablet(self):
        self.as_(self.petugas)
        self.assertEqual(self.client.post("/api/tablet/scan/", {"code": "A"}, format="json").status_code, 403)


class SeedMenuPaketTests(FlowBase):
    def test_seed_membuat_paket_dengan_harga_awal_sama_kuota_lalu_berdiri_sendiri(self):
        MenuItem.objects.all().delete()
        call_command("seed_menu", verbosity=0)
        prasmanan, box = MenuItem.objects.get(name="Prasmanan"), MenuItem.objects.get(name="Box Nasi")
        self.assertEqual((prasmanan.category, prasmanan.price, box.price), ("paket", 8500, 8500))
        update_setting("DAILY_ALLOWANCE", 9000, self.admin)
        call_command("seed_menu", verbosity=0)
        prasmanan.refresh_from_db()
        self.assertEqual(prasmanan.price, 8500)  # tidak ikut jatah
