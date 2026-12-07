# Pengaturan perangkat tablet

## Akun per perangkat

| Perangkat | Akun | Catatan |
|---|---|---|
| Tablet kasir | petugas | keluar otomatis jika diam (lihat bawah) |
| Tablet tanda tangan | tablet | hanya bisa membuka layar tanda tangan; tetap masuk |
| Mode satu tablet | petugas | aktifkan di Pengaturan; tanda tangan di tablet kasir |

## Keluar otomatis (auto-logout)

Admin mengatur di Pengaturan > "Keluar otomatis (menit)" (default 30, isi 0 untuk mati). Berlaku untuk petugas dan admin; sentuhan, keyboard, dan scan dihitung sebagai aktivitas. Tablet tanda tangan sengaja tidak dikeluarkan otomatis karena harus siaga seharian; risikonya diperkecil dengan mode kiosk di bawah dan akun `tablet` yang hanya bisa mengakses layar tanda tangan.

## Mode kiosk / pinned screen

Tujuannya: karyawan tidak bisa keluar dari aplikasi, membuka aplikasi lain, atau mematikan layar.

**Android (screen pinning)**
1. Pengaturan > Keamanan (atau Layar kunci) > Sematkan layar / Screen pinning: aktifkan, dan nyalakan "Minta PIN sebelum melepas".
2. Buka aplikasi dari ikon layar utama (hasil "Instal aplikasi" di Chrome, tampil fullscreen).
3. Buka tampilan Recent, ketuk ikon aplikasi di atas kartu, pilih "Sematkan".
4. Lepas: tahan tombol Kembali + Recent (atau geser sesuai versi) lalu masukkan PIN.
5. Pengaturan layar: waktu tunggu layar terpanjang, atau Opsi pengembang > "Tetap aktif" saat mengisi daya. Tablet dicolok charger terus.

**iPad (Guided Access)**
1. Pengaturan > Aksesibilitas > Guided Access: aktifkan, atur kode sandi.
2. Buka aplikasi (dari ikon layar utama), klik tombol samping/Home tiga kali, mulai Guided Access.
3. Pengaturan > Tampilan & Kecerahan > Kunci Otomatis: Tidak Pernah.

Untuk perangkat yang dikelola banyak (lebih dari 3 tablet), pertimbangkan MDM dengan mode kiosk bawaan.

## Scanner Bluetooth / 2.4G

Scanner harus mode **HID (keyboard)**, Code128 aktif, dan mengirim **Enter** di akhir kode (lihat buku panduan scanner untuk barcode konfigurasi).

### SOP menyambungkan ulang scanner Bluetooth

Gejala: scan tidak mengisi kolom scan di kasir, atau bunyi bip tetapi tidak ada teks.

1. Pastikan scanner menyala dan baterai cukup; isi daya bila perlu.
2. Di tablet: Pengaturan > Bluetooth. Jika scanner tercantum "Tersambung", lanjut ke langkah 5.
3. Jika tercantum tetapi tidak tersambung: ketuk namanya untuk menyambung. Gagal: pilih "Lupakan perangkat".
4. Pindai barcode "Pairing/Bluetooth HID" di buku panduan scanner (atau tahan tombol sampai lampu berkedip), lalu di tablet cari perangkat baru dan pilih scanner tersebut.
5. Uji: di kasir tekan "Scan kartu" lalu scan satu kartu. Nama karyawan harus muncul.
6. Jika keyboard layar muncul saat scanner tersambung, ketuk kolom scan sekali; keyboard layar seharusnya tidak muncul (aplikasi mematikannya). Jika muncul, scanner belum terdeteksi sebagai keyboard hardware: ulangi langkah 3-4.
7. Tetap gagal: pakai tombol "Pakai kamera" di kotak scan (hanya jika aplikasi dibuka lewat HTTPS), lalu hubungi admin/IT.

Scanner 2.4G (dongle USB): cabut dan colok ulang dongle ke tablet (perlu adaptor OTG), lalu ulangi langkah 5.

## Layar menyala dan PWA

Buka aplikasi dari ikon layar utama (Chrome > "Instal aplikasi") agar tampil fullscreen. Penahan layar menyala bekerja otomatis, tetapi andal hanya di HTTPS; pengaturan perangkat di atas tetap perlu.
