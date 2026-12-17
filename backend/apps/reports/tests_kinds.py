"""Laporan dengan transaksi tambahan dan non-karyawan."""
from io import BytesIO
from unittest import mock

from django.utils import timezone
from openpyxl import load_workbook

from apps.transactions import services as tx_services
from apps.transactions.models import Transaction, TransactionParticipant

from . import pdf
from .tests import FRI, ReportBase


class KindsReportBase(ReportBase):
    def setUp(self):
        super().setUp()
        today = timezone.localdate()  # tambahan hanya untuk transaksi jatah hari ini; tanggal dipindah setelahnya
        self.allowance = self.tx(self.ani, items=((self.ayam, 2),), day=today)  # 12000: jatah 8500, kekurangan 3500
        self.tambahan = tx_services.create_tambahan(self.petugas, self.allowance.pk, [(self.tahu.pk, 2)])  # 2000 tunai
        self.nk_done = tx_services.create_non_karyawan(self.petugas, [(self.ayam.pk, 1)])  # 6000
        self.nk_void = tx_services.create_non_karyawan(self.petugas, [(self.tahu.pk, 3)])  # 3000
        tx_services.void_transaction(self.nk_void.pk, "Salah", self.admin)
        ids = [self.allowance.pk, self.tambahan.pk, self.nk_done.pk, self.nk_void.pk]
        Transaction.objects.filter(pk__in=ids).update(business_date=FRI)
        TransactionParticipant.objects.filter(transaction_id__in=ids).update(business_date=FRI)


class KindsDataTests(KindsReportBase):
    def test_laporan_a_hanya_transaksi_kuota(self):
        data = self.get("allowance", date=FRI).data
        self.assertEqual((data["total_rows"], data["total_allowance_used"]), (1, 8500))
        self.assertEqual([r["name"] for r in data["rows"]], ["Ani"])

    def test_laporan_b_memuat_tambahan_dan_pembelian_langsung(self):
        data = self.get("detail", date=FRI).data
        self.assertEqual(data["total_rows"], 4)
        self.assertEqual([r["status"] for r in data["rows"]], ["selesai", "selesai", "selesai", "batal"])
        self.assertEqual([r["kind_label"] for r in data["rows"]], ["Kuota", "Tambahan", "Pembelian tamu", "Pembelian tamu"])
        self.assertEqual(data["totals"], {"total": 20000, "allowance_used": 8500, "kekurangan": 11500, "n": 3})

    def test_laporan_c_memisahkan_kekurangan_kuota_dan_tambahan(self):
        data = self.get("ringkasan", date=FRI).data
        self.assertEqual((data["total_kekurangan"], data["total_tambahan"], data["total_setoran"]), (3500, 2000, 11500))
        self.assertEqual((data["took"], data["transactions"], data["tambahan_transactions"]), (1, 1, 1))
        # menu terlaris: jatah dan tambahan, tanpa penjualan non-karyawan
        self.assertEqual([(m["name"], m["qty"], m["value"]) for m in data["top_menu"]], [("Ayam", 2, 12000), ("Tahu", 2, 2000)])

    def test_pembelian_langsung_tidak_ikut_total_bila_filter_shift(self):
        data = self.get("ringkasan", date=FRI, shift=self.pagi.pk).data
        self.assertEqual(data["total_setoran"], 5500)


class KindsExportTests(KindsReportBase):
    def sheet(self, name, **params):
        res = self.get(name, date=FRI, output="xlsx", **params)
        self.assertEqual(res.status_code, 200)
        return load_workbook(BytesIO(res.content))

    def test_sheet_non_karyawan_ada_di_ketiga_file_excel(self):
        for name in ("allowance", "detail", "ringkasan"):
            wb = self.sheet(name)
            self.assertIn("Pembelian Langsung", wb.sheetnames, name)
            ws = wb["Pembelian Langsung"]
            self.assertEqual([c.value for c in ws[6]], ["Tanggal", "Jam", "Pembeli", "Item", "Total", "Petugas", "Status"])
            rows = [[c.value for c in ws[r]] for r in (7, 8)]
            self.assertEqual({r[6] for r in rows}, {"Selesai", "Batal"})  # yang di-void tetap tampil dengan status batal
            self.assertEqual({r[4] for r in rows}, {6000, 3000})
            self.assertIsNone(ws.cell(row=9, column=1).value)

    def test_sheet_non_karyawan_tidak_terpengaruh_filter_shift(self):
        ws = self.sheet("allowance", shift=self.pagi.pk)["Pembelian Langsung"]
        self.assertIn(ws.cell(row=8, column=7).value, ("Selesai", "Batal"))

    def test_excel_detail_kolom_jenis(self):
        ws = self.sheet("detail")["Detail"]
        self.assertEqual(ws.cell(row=6, column=14).value, "Jenis")
        self.assertEqual([ws.cell(row=r, column=14).value for r in (7, 8)], ["Kuota", "Tambahan"])

    def test_excel_ringkasan_memuat_setoran(self):
        ws = self.sheet("ringkasan")["Ringkasan"]
        labels = {ws.cell(row=r, column=1).value: ws.cell(row=r, column=2).value for r in range(7, 18)}
        self.assertEqual(labels["Kekurangan transaksi kuota makan"], 3500)
        self.assertEqual(labels["Pendapatan tambahan"], 2000)
        self.assertEqual(labels["Total uang tunai yang harus disetor"], 11500)

    def test_pdf_tidak_menerima_data_non_karyawan(self):
        seen = {}
        for name, func in (("allowance", "allowance_pdf"), ("detail", "detail_pdf"), ("ringkasan", "summary_pdf")):
            original = getattr(pdf, func)

            def spy(report, user, _o=original, _n=name):
                seen[_n] = set(report)
                return _o(report, user)

            with mock.patch.object(pdf, func, spy):
                res = self.get(name, date=FRI, output="pdf")
            self.assertEqual(res.status_code, 200)
            self.assertNotIn("non_karyawan", seen[name], name)
