# SOP harian

## Petugas kantin

### Sebelum jam makan
1. Pastikan tablet kasir dan tablet tanda tangan menyala, tersambung ke jaringan, dan dicolok charger.
2. Tablet kasir: buka aplikasi dari ikon, login sebagai `petugas`. Tablet tanda tangan: login `tablet`; layar harus menampilkan "Silakan scan barcode".
3. Cek scanner: di Kasir tekan "Scan kartu" dan scan satu kartu uji. Jika tidak merespons, ikuti [SOP scanner](PERANGKAT.md).
4. Buka halaman Menu: nonaktifkan menu yang habis atau tidak dimasak hari ini (Switch), cek harga.

### Melayani karyawan
1. Pilih menu yang diambil karyawan (ketuk kartu menu; tombol - dan + untuk jumlah). Nasi dan sayur tidak dipilih.
2. Tekan "Scan kartu", scan kartu karyawan. Pastikan nama di layar sesuai orangnya.
3. Sebutkan kekurangan (angka besar "Bayar tunai") dan terima uangnya. Jika total di bawah kuota, tidak ada kembalian.
4. Tekan "Kirim ke tanda tangan". Karyawan menandatangani di tablet tanda tangan (atau di tablet kasir bila mode satu tablet aktif).
5. Layar kasir otomatis menampilkan "Transaksi selesai". Tekan "Transaksi baru".

Kasus khusus:
- **Hanya nasi dan sayur**: tanpa memilih menu, tekan Scan kartu, lalu konfirmasi "Ya, hanya nasi dan sayur". Kuota makan hari itu tetap terpakai.
- **Dua kartu**: setelah scan kartu pertama tekan "Tambah barcode kedua". Kuota digabung dan masing-masing pemilik menandatangani sendiri.
- **Salah memilih menu atau salah scan sebelum tanda tangan**: tekan "Batalkan transaksi" (di kasir atau halaman Riwayat), lalu ulangi. Hanya transaksi buatan sendiri yang bisa dibatalkan.
- **Transaksi tidak ditandatangani 15 menit**: dibatalkan otomatis; kuota makan karyawan kembali tersedia.
- **Sudah ada tanda tangan tetapi salah**: hubungi admin untuk void.

### Pesan error saat scan
| Pesan | Tindakan |
|---|---|
| Kartu tidak dikenal | Scan ulang. Jika tetap, kartu mungkin bukan kartu kantin; hubungi admin. |
| Kartu sudah diganti atau tidak berlaku | Minta karyawan memakai kartu terbaru; jika tidak punya, hubungi admin. |
| Karyawan nonaktif | Hubungi admin (mungkin sudah resign atau data keliru). |
| Karyawan berada di shift yang belum dilayani | Karyawan beda shift; hubungi admin bila seharusnya dilayani. |
| Sudah mengklaim kuota makan hari ini | Kuota makan hanya satu kali per hari. Cek halaman Riwayat bila ada dugaan salah. |

### Setelah jam makan
1. Buka Riwayat: pastikan tidak ada transaksi "Menunggu tanda tangan" yang tersisa.
2. Cocokkan uang tunai dengan "Kekurangan tunai hari ini" di Beranda.
3. Keluar dari akun (menu kiri > Keluar). Biarkan tablet tanda tangan tetap menyala dan dicolok charger.

## Admin

- **Kartu hilang**: Barcode > cari karyawan > "Kode baru" (alasan wajib) > Unduh kartu baru > cetak.
- **Karyawan baru/keluar**: Karyawan > tambah, atau Nonaktifkan. Buat barcode untuk karyawan baru lewat halaman Barcode.
- **Salah transaksi yang sudah selesai**: Riwayat > pilih tanggal > Void (alasan wajib). Kuota makan karyawan kembali tersedia.
- **Laporan bulanan**: Laporan > Kuota makan > Bulanan > Unduh PDF, cetak A4. Laporan Detail dan Log aktivitas hanya untuk admin.
- **Mingguan**: cek cadangan di `backups/` terbaru dan ukurannya wajar ([BACKUP.md](BACKUP.md)).
- **Bulanan**: ganti kata sandi akun bila ada pergantian petugas; uji pemulihan cadangan.

## Pemecahan masalah

| Gejala | Kemungkinan penyebab dan tindakan |
|---|---|
| Layar kasir "tidak dapat terhubung ke server" | Cek Wi-Fi tablet dan apakah server hidup (`/api/health/`). Data yang sudah tersimpan aman. |
| Tablet tanda tangan menampilkan banner "Koneksi terputus" | Menyambung ulang otomatis. Jika lama, cek Wi-Fi tablet. |
| Karyawan tidak muncul di layar tanda tangan | Tablet tanda tangan salah akun (harus `tablet`) atau transaksi sudah dibatalkan/kedaluwarsa. |
| Scan tidak mengisi kolom | Lihat SOP scanner di [PERANGKAT.md](PERANGKAT.md). |
| Keluar sendiri dari aplikasi | Keluar otomatis karena tidak ada aktivitas (diatur admin di Pengaturan). |
| Layar tablet mati sendiri | Pengaturan layar/kiosk belum benar ([PERANGKAT.md](PERANGKAT.md)). |
