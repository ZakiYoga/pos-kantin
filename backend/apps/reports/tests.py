import tempfile
from datetime import date
from io import BytesIO
from unittest import mock

from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from openpyxl import load_workbook
from rest_framework.test import APITestCase

from apps.accounts.models import Role, User
from apps.barcodes import services as barcode_services
from apps.employees.models import Employee, Position, Shift
from apps.menu.models import MenuItem
from apps.transactions import services as tx_services
from apps.transactions.models import Transaction, TransactionParticipant
from apps.transactions.tests_tablet import data_url, make_png

from . import services, xlsx
from .formats import ReportError, resolve_period

FRI = "2026-11-27"  # Jumat


class ReportBase(APITestCase):
    def setUp(self):
        self.media = tempfile.TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        override = override_settings(MEDIA_ROOT=self.media.name)
        override.enable()
        self.addCleanup(override.disable)

        self.pagi = Shift.objects.create(name="Pagi", start_time="06:00", end_time="14:00", is_active=True)
        self.siang = Shift.objects.create(name="Siang", start_time="14:00", end_time="22:00", is_active=True)
        self.staff = Position.objects.create(name="Staff")
        self.spv = Position.objects.create(name="Supervisor")
        self.admin = User.objects.create_user("admin", password="x", first_name="Admin", role=Role.SUPER_ADMIN)
        self.petugas = User.objects.create_user("petugas", password="x", first_name="Petugas", role=Role.PETUGAS_KANTIN)
        self.tablet = User.objects.create_user("tablet", password="x", role=Role.TABLET)
        self.ayam = MenuItem.objects.create(name="Ayam", category="lauk", price=6000)
        self.tahu = MenuItem.objects.create(name="Tahu", category="gorengan", price=1000)
        self.ani = self.emp("1", "Ani", self.staff, self.pagi)
        self.budi = self.emp("2", "Budi", self.spv, self.pagi)
        self.citra = self.emp("3", "Citra", self.staff, self.siang)
        self.client.force_authenticate(self.admin)

    def emp(self, nik, name, position, shift):
        e = Employee.objects.create(nik=nik, name=name, position=position, shift=shift)
        barcode_services.reissue(e.pk, "awal", None)
        return e

    def code(self, e):
        return e.barcodes.get(is_active=True).code

    def tx(self, *people, items=((None, 1),), sign=True, day=FRI):
        """Buat transaksi lewat service; item default 1 ayam. day = tanggal bisnis."""
        cart = [((m or self.ayam).pk, q) for m, q in items]
        t = tx_services.create_transaction(self.petugas, cart, [self.code(p) for p in people], staple_only=not cart)
        if sign:
            for p in t.participants.all():
                tx_services.sign_participant(p.pk, data_url(make_png()))
        Transaction.objects.filter(pk=t.pk).update(business_date=day)
        TransactionParticipant.objects.filter(transaction=t).update(business_date=day)
        return Transaction.objects.get(pk=t.pk)

    def get(self, name, **params):
        return self.client.get(f"/api/reports/{name}/", params)


class PeriodTests(ReportBase):
    def test_periode(self):
        d = resolve_period("daily", date(2026, 11, 27))
        self.assertEqual((d.start, d.end), (date(2026, 11, 27), date(2026, 11, 27)))
        self.assertIn("Jumat, 27 November 2026", d.label)
        w = resolve_period("weekly", date(2026, 11, 27))  # Senin 23 - Minggu 29
        self.assertEqual((w.start, w.end), (date(2026, 11, 23), date(2026, 11, 29)))
        m = resolve_period("monthly", date(2026, 2, 10))
        self.assertEqual((m.start, m.end), (date(2026, 2, 1), date(2026, 2, 28)))
        self.assertEqual(resolve_period("monthly", date(2028, 2, 10)).end, date(2028, 2, 29))
        self.assertEqual(m.label, "Bulanan: Februari 2026")

    def test_periode_tidak_valid(self):
        with self.assertRaises(ReportError):
            resolve_period("tahunan", date(2026, 1, 1))
        self.assertEqual(self.get("jatah", period="tahunan").status_code, 400)
        self.assertEqual(self.get("jatah", date="27-11-2026").status_code, 400)
        self.assertEqual(self.get("jatah", output="csv").status_code, 400)
        self.assertEqual(self.get("jatah", shift="abc").status_code, 400)
        self.assertEqual(self.get("jatah", shift="999").status_code, 400)


class JatahReportTests(ReportBase):
    def test_hanya_transaksi_selesai_dan_total(self):
        self.tx(self.ani, items=((self.ayam, 1),))  # 6000
        self.tx(self.budi, items=((self.ayam, 2),))  # 12000, jatah 8500
        pending = self.tx(self.citra, sign=False)  # menunggu_ttd: belum masuk
        res = self.get("jatah", date=FRI)
        self.assertEqual(res.status_code, 200)
        self.assertEqual((res.data["total_rows"], res.data["total_jatah"]), (2, 14500))
        self.assertEqual([r["name"] for r in res.data["rows"]], ["Ani", "Budi"])
        self.assertTrue(all(r["signed"] for r in res.data["rows"]))
        self.assertEqual(pending.status, "menunggu_ttd")

    def test_transaksi_batal_tidak_masuk(self):
        t = self.tx(self.ani, sign=False)
        tx_services.cancel_transaction(t.pk, self.petugas)
        self.assertEqual(self.get("jatah", date=FRI).data["total_rows"], 0)

    def test_dua_barcode_dua_baris_dengan_jatah_masing_masing(self):
        self.tx(self.ani, self.budi, items=((self.ayam, 2), (self.tahu, 1)))  # total 13000 -> 8500 + 4500
        rows = self.get("jatah", date=FRI).data["rows"]
        self.assertEqual([(r["name"], r["jatah"]) for r in rows], [("Ani", 8500), ("Budi", 4500)])

    def test_transaksi_tanpa_menu_tetap_tercatat_nol(self):
        self.tx(self.ani, items=())
        data = self.get("jatah", date=FRI).data
        self.assertEqual((data["total_rows"], data["rows"][0]["jatah"]), (1, 0))

    def test_periode_mingguan_dan_bulanan_dan_filter_shift(self):
        self.tx(self.ani, day="2026-11-23")
        self.tx(self.budi, day="2026-11-29")
        self.tx(self.citra, day="2026-11-30")
        self.assertEqual(self.get("jatah", period="weekly", date=FRI).data["total_rows"], 2)
        self.assertEqual(self.get("jatah", period="monthly", date=FRI).data["total_rows"], 3)
        res = self.get("jatah", period="monthly", date=FRI, shift=self.siang.pk)
        self.assertEqual([r["name"] for r in res.data["rows"]], ["Citra"])
        self.assertEqual(res.data["shift"], "Siang")

    def test_pratinjau_dibatasi_20_baris(self):
        for i in range(25):
            e = self.emp(f"9{i}", f"Karyawan {i:02d}", self.staff, self.pagi)
            self.tx(e, items=((self.tahu, 1),))
        data = self.get("jatah", date=FRI).data
        self.assertEqual((data["total_rows"], len(data["rows"])), (25, 20))

    def test_akses_peran(self):
        self.client.force_authenticate(self.petugas)
        self.assertEqual(self.get("jatah").status_code, 200)
        self.client.force_authenticate(self.tablet)
        self.assertEqual(self.get("jatah").status_code, 403)
        self.client.force_authenticate(None)
        self.assertEqual(self.get("jatah").status_code, 401)

    def test_jumlah_query_tetap_tidak_n_plus_1(self):
        self.tx(self.ani)
        with CaptureQueriesContext(connection) as few:
            self.get("jatah", date=FRI)
        for i in range(6):
            self.tx(self.emp(f"8{i}", f"X{i}", self.staff, self.pagi))
        with CaptureQueriesContext(connection) as many:
            self.get("jatah", date=FRI)
        self.assertEqual(len(few), len(many))


class DetailReportTests(ReportBase):
    def test_hanya_super_admin(self):
        self.client.force_authenticate(self.petugas)
        self.assertEqual(self.get("detail").status_code, 403)
        self.assertEqual(self.get("detail", output="pdf").status_code, 403)

    def test_semua_status_muncul_total_hanya_selesai(self):
        self.tx(self.ani, items=((self.ayam, 2),))  # 12000, jatah 8500, kurang 3500
        pending = self.tx(self.budi, sign=False)
        batal = self.tx(self.citra, sign=False)
        tx_services.cancel_transaction(batal.pk, self.petugas, "Salah scan")
        data = self.get("detail", date=FRI).data
        self.assertEqual(data["total_rows"], 3)
        self.assertEqual({r["status"] for r in data["rows"]}, {"selesai", "menunggu_ttd", "batal"})
        self.assertEqual(data["totals"], {"total": 12000, "jatah": 8500, "kekurangan": 3500, "n": 1})
        self.assertEqual(data["status_counts"], {"Selesai": 1, "Menunggu tanda tangan": 1, "Batal": 1})
        row = next(r for r in data["rows"] if r["status"] == "selesai")
        self.assertEqual((row["items"], row["petugas"]), ([{"name": "Ayam", "qty": 2, "price": 6000}], "Petugas"))
        self.assertIsNotNone(pending)

    def test_filter_karyawan_dan_jabatan(self):
        self.tx(self.ani)
        self.tx(self.budi)
        self.tx(self.ani, self.citra, day="2026-11-26")  # dua barcode pada hari lain
        month = dict(period="monthly", date=FRI)
        self.assertEqual(self.get("detail", employee=self.ani.pk, **month).data["total_rows"], 2)
        self.assertEqual(self.get("detail", employee=self.citra.pk, **month).data["total_rows"], 1)
        self.assertEqual(self.get("detail", position=self.spv.pk, **month).data["total_rows"], 1)
        self.assertEqual(self.get("detail", position=self.staff.pk, **month).data["total_rows"], 2)  # tanpa duplikat

    def test_transaksi_dua_barcode_satu_baris(self):
        self.tx(self.ani, self.budi)
        rows = self.get("detail", date=FRI).data["rows"]
        self.assertEqual([p["name"] for p in rows[0]["participants"]], ["Ani", "Budi"])
        self.assertEqual(len(rows), 1)

    def test_transaksi_tanpa_menu(self):
        self.tx(self.ani, items=())
        self.assertEqual(self.get("detail", date=FRI).data["rows"][0]["items"], [])


class SummaryReportTests(ReportBase):
    def test_ambil_vs_tidak_ambil_dan_total(self):
        # Scope tanpa filter: karyawan aktif di shift yang dilayani (Pagi dan Siang) = 3 orang
        self.tx(self.ani, items=((self.ayam, 2),), day="2026-11-26")  # 12000 -> jatah 8500, kurang 3500
        self.tx(self.budi, items=((self.tahu, 1),), day="2026-11-26")  # 1000
        self.tx(self.ani, items=((self.ayam, 1),), day="2026-11-27")  # 6000
        data = self.get("ringkasan", period="weekly", date=FRI).data
        self.assertEqual(data["days"], 2)
        self.assertEqual((data["took"], data["not_took"]), (3, (3 - 2) + (3 - 1)))
        self.assertEqual((data["total_jatah"], data["total_kekurangan"], data["transactions"]), (8500 + 1000 + 6000, 3500, 3))
        self.assertEqual(data["employees_in_scope"], 3)

    def test_hari_tanpa_transaksi_tidak_dihitung_tidak_ambil(self):
        self.tx(self.ani, day="2026-11-26")
        data = self.get("ringkasan", period="weekly", date=FRI).data
        self.assertEqual((data["days"], data["took"], data["not_took"]), (1, 1, 2))

    def test_filter_shift_membatasi_cakupan(self):
        self.tx(self.ani)
        self.tx(self.citra)
        data = self.get("ringkasan", date=FRI, shift=self.pagi.pk).data
        self.assertEqual((data["employees_in_scope"], data["took"], data["not_took"]), (2, 1, 1))

    def test_menu_terlaris_urut_jumlah(self):
        self.tx(self.ani, items=((self.tahu, 3), (self.ayam, 1)))
        self.tx(self.budi, items=((self.tahu, 2),))
        top = self.get("ringkasan", date=FRI).data["top_menu"]
        self.assertEqual([(m["name"], m["qty"], m["value"]) for m in top], [("Tahu", 5, 5000), ("Ayam", 1, 6000)])

    def test_transaksi_batal_dan_pending_tidak_dihitung(self):
        batal = self.tx(self.ani, sign=False)
        tx_services.cancel_transaction(batal.pk, self.petugas)
        self.tx(self.budi, sign=False)
        data = self.get("ringkasan", date=FRI).data
        self.assertEqual((data["days"], data["took"], data["total_jatah"], data["top_menu"]), (0, 0, 0, []))

    def test_peran_petugas_boleh(self):
        self.client.force_authenticate(self.petugas)
        self.assertEqual(self.get("ringkasan").status_code, 200)


class ExportTests(ReportBase):
    def setUp(self):
        super().setUp()
        self.tx(self.ani, items=((self.ayam, 2),))
        self.tx(self.budi, self.citra, items=((self.tahu, 1),))
        cancel = self.tx(self.citra if False else self.emp("4", "Dewi", self.staff, self.pagi), sign=False)
        tx_services.cancel_transaction(cancel.pk, self.petugas, "Salah menu")

    def test_pdf_semua_laporan(self):
        for name in ("jatah", "detail", "ringkasan"):
            res = self.get(name, date=FRI, output="pdf")
            self.assertEqual(res.status_code, 200, name)
            self.assertEqual(res["Content-Type"], "application/pdf")
            self.assertTrue(res.content.startswith(b"%PDF"))
            self.assertIn(f"laporan-{name}-20261127.pdf", res["Content-Disposition"])

    def test_pdf_jatah_memuat_gambar_tanda_tangan(self):
        res = self.get("jatah", date=FRI, output="pdf")
        # Gambar identik dipakai bersama oleh reportlab, jadi cukup pastikan gambar tertanam
        self.assertGreaterEqual(res.content.count(b"/Subtype /Image"), 1)

    def test_pdf_kosong_tetap_jadi(self):
        res = self.get("jatah", date="2020-01-01", output="pdf")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.content.startswith(b"%PDF"))

    def test_pdf_banyak_halaman_dan_nomor_halaman(self):
        for i in range(30):
            self.tx(self.emp(f"7{i}", f"Orang {i:02d}", self.staff, self.pagi), items=((self.tahu, 1),))
        res = self.get("jatah", date=FRI, output="pdf")
        import re
        pages = re.findall(rb"/Type /Page\b(?!s)", res.content)
        self.assertGreaterEqual(len(pages), 2)

    def test_nama_file_mingguan(self):
        res = self.get("jatah", period="weekly", date=FRI, output="xlsx")
        self.assertIn("laporan-jatah-20261123_sd_20261129.xlsx", res["Content-Disposition"])

    def test_xlsx_jatah(self):
        res = self.get("jatah", date=FRI, output="xlsx")
        self.assertIn("spreadsheetml", res["Content-Type"])
        ws = load_workbook(BytesIO(res.content)).active
        header = [c.value for c in ws[6]]
        self.assertEqual(header, ["No", "Tanggal", "NIK", "Nama", "Shift", "Jatah terpakai", "Tanda tangan"])
        names = [ws.cell(row=r, column=4).value for r in (7, 8, 9)]
        self.assertEqual(names, ["Ani", "Budi", "Citra"])
        self.assertEqual(ws.cell(row=7, column=6).value, 8500)
        self.assertEqual(ws.cell(row=10, column=6).value, 8500 + 1000)  # total: Ani 8500, Budi 1000 (Citra 0)
        self.assertEqual(len(ws._images), 3)

    def test_xlsx_jatah_batas_gambar(self):
        with mock.patch.object(xlsx, "MAX_EXCEL_IMAGES", 1):
            ws = load_workbook(BytesIO(self.get("jatah", date=FRI, output="xlsx").content)).active
        self.assertEqual(len(ws._images), 1)
        self.assertEqual(ws.cell(row=8, column=7).value, "Sudah")

    def test_xlsx_detail_memuat_batal_dan_keterangan(self):
        ws = load_workbook(BytesIO(self.get("detail", date=FRI, output="xlsx").content)).active
        statuses = [ws.cell(row=r, column=12).value for r in (7, 8, 9)]
        self.assertEqual(statuses, ["Selesai", "Selesai", "Batal"])
        self.assertEqual(ws.cell(row=9, column=13).value, "Salah menu")
        self.assertEqual(ws.cell(row=10, column=8).value, 12000 + 1000)

    def test_xlsx_ringkasan_dua_sheet(self):
        wb = load_workbook(BytesIO(self.get("ringkasan", date=FRI, output="xlsx").content))
        self.assertEqual(wb.sheetnames, ["Ringkasan", "Menu Terlaris"])
        self.assertEqual(wb["Menu Terlaris"].cell(row=7, column=2).value, "Ayam")

    def test_tanda_tangan_hilang_tidak_menggagalkan_laporan(self):
        p = TransactionParticipant.objects.get(employee=self.ani)
        import os
        os.remove(p.signature.path)
        for output in ("pdf", "xlsx"):
            self.assertEqual(self.get("jatah", date=FRI, output=output).status_code, 200)

    def test_petugas_boleh_unduh_jatah_tetapi_bukan_detail(self):
        self.client.force_authenticate(self.petugas)
        self.assertEqual(self.get("jatah", date=FRI, output="pdf").status_code, 200)
        self.assertEqual(self.get("detail", date=FRI, output="xlsx").status_code, 403)
