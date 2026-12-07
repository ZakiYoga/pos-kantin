# Cadangan dan pemulihan

Yang perlu dicadangkan: **database PostgreSQL** (semua data) dan folder **media** (gambar tanda tangan di `media/signatures/`). Keduanya dicakup oleh `scripts/backup.sh`.

## Cadangan terjadwal (pg_dump)

```bash
./scripts/backup.sh
```

Hasil di `./backups/`: `db_YYYYMMDD_HHMMSS.sql.gz` (pg_dump) dan `media_YYYYMMDD_HHMMSS.tar.gz`. Cadangan lebih dari 14 hari dihapus otomatis (ubah dengan `KEEP_DAYS=30 ./scripts/backup.sh`; lokasi dengan `BACKUP_DIR=/mnt/backup`). Berkas yang gagal atau kosong tidak disimpan.

Jadwalkan dengan cron di server (`crontab -e`), misalnya tiap hari pukul 02:00:

```cron
0 2 * * * cd /opt/pos-kantin && ./scripts/backup.sh >> backups/backup.log 2>&1
```

Cron perlu bisa menjalankan `docker compose`; pakai pengguna yang ada di grup `docker`.

## Salin ke tempat lain

Cadangan di server yang sama tidak melindungi dari kerusakan disk. Salin keluar server secara berkala, misalnya:

```cron
30 2 * * * rsync -a /opt/pos-kantin/backups/ user@server-lain:/data/backup-pos-kantin/
```

atau ke penyimpanan cloud/NAS perusahaan.

## Memulihkan

Lakukan di server yang sama atau server baru (setelah `docker compose up -d`).

```bash
cd /opt/pos-kantin
docker compose stop web backend      # putuskan semua koneksi ke database

# Database: kosongkan lalu isi dari cadangan
docker compose exec -T db sh -c 'dropdb -U "$POSTGRES_USER" --if-exists "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
gunzip -c backups/db_YYYYMMDD_HHMMSS.sql.gz | docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" "$POSTGRES_DB"'

# Tanda tangan (backend dijalankan lagi agar bisa dipakai menulis ke folder media)
docker compose start backend
docker compose exec -T backend tar xzf - -C /app < backups/media_YYYYMMDD_HHMMSS.tar.gz
docker compose start web
```

Setelah itu login dan cek: data karyawan, laporan hari terakhir, dan gambar tanda tangan di PDF.

## Uji pemulihan

Cadangan yang belum pernah diuji belum bisa diandalkan. Setidaknya sebulan sekali, pulihkan cadangan terbaru ke server uji (atau laptop) dan pastikan aplikasi berjalan dan laporan bisa dibuat.
