# Pengembangan lanjutan

Skema data sudah disiapkan untuk poin-poin berikut, tetapi fiturnya belum dibangun.

## 1. Multi-shift penuh, termasuk shift malam lintas tengah malam

Kondisi sekarang: hanya shift Pagi yang dilayani (`Shift.is_active`). `Transaction.shift` disimpan saat transaksi dibuat dan laporan memfilter berdasarkan itu.

Yang perlu dikerjakan:
- **Tanggal bisnis shift malam.** Shift malam (mis. 22:00-06:00) memakai tanggal bisnis hari saat shift dimulai, sehingga scan pukul 01:00 tetap masuk tanggal bisnis kemarin. Satu-satunya tempat yang menghitung tanggal bisnis adalah `get_business_date()` di `apps/transactions/services.py` (sekarang memakai tanggal lokal Asia/Jakarta). Ubah fungsi ini agar menerima shift dan waktu, lalu panggil dari `scan`, `create_transaction`, dan dashboard.
- **Penentuan shift yang sedang berjalan.** Jam shift sudah bisa diatur (Pengaturan > Jam operasional shift) tetapi belum dipakai. Tentukan aturan: shift aktif berdasarkan jam sekarang, atau tetap berdasarkan `Shift.is_active` yang diatur admin. Tentukan juga perlakuan karyawan yang scan di luar jamnya.
- **Aktivasi shift Siang dan Malam**: UI untuk mengaktifkan shift (saat ini hanya lewat Django admin) dan filter shift di layar kasir bila perlu.
- **Laporan**: periksa ulang definisi "hari operasional" dan "tidak mengambil" per shift (`apps/reports/services.py`), serta batas hari pada laporan harian untuk shift malam.
- **Tes**: transaksi sebelum dan sesudah tengah malam, perpindahan jam shift, perubahan zona waktu.

## 2. Jatah berbeda per jabatan

Kondisi sekarang: `Position.allowance_amount` (nullable) dan fungsi `get_allowance(employee, date)` sudah ada dan dipakai oleh kasir. Jika kosong, dipakai setting `DAILY_ALLOWANCE`.

Yang perlu dikerjakan:
- UI pada halaman Jabatan untuk mengisi `allowance_amount` (serializer jabatan belum mengekspos field ini) dan mencatat perubahannya di audit log.
- **Riwayat jatah.** Laporan dan hitungan memakai nilai jatah saat ini, bukan nilai saat transaksi terjadi. Sebelum jatah per jabatan dipakai, simpan snapshot jatah (mis. `TransactionParticipant.allowance`) agar perubahan nominal tidak mengubah laporan lama.
- Perbarui Ringkasan (jatah hangus dalam rupiah) dan tampilan kasir (jatah gabungan dua jabatan berbeda).

## 3. Kemungkinan mode offline

Belum dikerjakan; pertimbangkan hanya jika koneksi kantin sering putus. Catatan desain:
- Cakupan: kasir tetap bisa memilih menu dan scan saat server tidak terjangkau, lalu sinkron saat tersambung.
- Risiko utama: **scan ganda** (aturan satu jatah per hari tidak bisa dijaga tanpa server) dan penolakan barcode yang sudah diganti. Perlu daftar barcode aktif dan status pemakaian hari ini yang disimpan di perangkat, serta aturan penyelesaian konflik saat sinkron.
- Tanda tangan tersimpan lokal lalu diunggah. Perlu antrean unggahan yang tahan penutupan browser (IndexedDB) dan service worker.
- Alternatif yang lebih murah: server di jaringan kantor (LAN) agar tidak bergantung internet, dan UPS untuk server dan router.

## Di luar cakupan lain

Printer struk thermal dan cash drawer. Cetak kartu/laporan tetap lewat PDF.
