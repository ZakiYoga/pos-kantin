# Deploy dengan Docker Compose

Tiga container: `db` (PostgreSQL), `backend` (Django + gunicorn), `web` (nginx: menyajikan frontend dan meneruskan `/api`, `/admin` ke backend). Semua lewat satu alamat, jadi tidak perlu pengaturan CORS khusus.

## 1. Persiapan

Di server (Linux dengan Docker dan Docker Compose v2):

```bash
git clone <repo> pos-kantin && cd pos-kantin
cp .env.example .env
```

Edit `.env`:
- `POSTGRES_PASSWORD`: kata sandi kuat.
- `DJANGO_SECRET_KEY`: `python3 -c "import secrets; print(secrets.token_urlsafe(50))"`.
- `DJANGO_ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `CORS_ALLOWED_ORIGINS`: alamat yang dipakai membuka aplikasi (contoh `kantin.perusahaan.co.id`; untuk LAN `192.168.1.10`, dan CSRF origin `http://192.168.1.10`).
- `DJANGO_HTTPS`: `True` jika diakses lewat HTTPS, `False` untuk http biasa.
- `DJANGO_DEBUG` harus `False`.

## 2. Menjalankan pertama kali

```bash
docker compose up -d --build
docker compose ps                                   # tunggu semua healthy
docker compose exec backend python manage.py seed_users
docker compose exec backend python manage.py seed_tablet
docker compose exec backend python manage.py seed_shifts
docker compose exec backend python manage.py seed_menu
```

Migrasi database dan collectstatic berjalan otomatis saat backend start. Catat kata sandi yang dicetak `seed_users` dan `seed_tablet` (atau isi `SEED_*_PASSWORD` di `.env` sebelumnya). Buka alamat server di browser dan login.

Cek kesehatan: `curl http://localhost/api/health/` harus mengembalikan `{"status": "ok", "database": true}`.

## 3. HTTPS

Kamera (scan cadangan) dan penahan layar menyala yang andal di tablet hanya bekerja di HTTPS. Pilih satu:

### A. Server di VPS dengan nginx di host (reverse proxy)

Di `.env`: `HTTP_BIND=127.0.0.1`, `HTTP_PORT=8080`, `DJANGO_HTTPS=True`. Di nginx host (sertifikat dari certbot):

```nginx
server {
    listen 443 ssl;
    server_name kantin.perusahaan.co.id;
    # ssl_certificate ... (dikelola certbot)

    client_max_body_size 5m;
    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
        proxy_read_timeout 120s;
    }
}
```

### B. Server di kantor (LAN, mini PC)

1. Buat sertifikat untuk nama/IP server. Paling mudah dengan [mkcert](https://github.com/FiloSottile/mkcert): `mkcert -install` lalu `mkcert -cert-file deploy/certs/fullchain.pem -key-file deploy/certs/privkey.pem 192.168.1.10 kantin.local`.
2. Pasang sertifikat root (`rootCA.pem` dari `mkcert -CAROOT`) di setiap tablet agar dipercaya (Android: Pengaturan > Keamanan > Enkripsi & kredensial > Instal sertifikat CA; iPad: kirim file, Pengaturan > Umum > VPN & Manajemen Perangkat, lalu Pengaturan > Umum > Tentang > Pengaturan Kepercayaan Sertifikat).
3. Jalankan dengan tambahan HTTPS: `docker compose -f docker-compose.yml -f docker-compose.https.yml up -d --build`, dan set `DJANGO_HTTPS=True` di `.env`.

Jika tetap memakai http di LAN: set `DJANGO_HTTPS=False`. Aplikasi berjalan, tetapi scan kamera tidak berfungsi dan penahan layar memakai cadangan yang kurang andal.

## 4. Memperbarui versi

```bash
git pull
docker compose up -d --build        # migrasi berjalan otomatis
docker compose logs -f backend      # pantau jika ada error
```

Lakukan di luar jam makan. Cadangan dulu: `./scripts/backup.sh`.

## 5. Operasional

- Log: `docker compose logs -f backend` (log gunicorn dan Django).
- Restart: `docker compose restart backend`.
- Buat super admin tambahan: `docker compose exec backend python manage.py createsuperuser` (role otomatis super_admin).
- Transaksi yang tidak ditandatangani dibatalkan otomatis setelah 15 menit saat ada aktivitas; opsional cron `docker compose exec -T backend python manage.py expire_transactions`.

## 6. Daftar periksa sebelum dipakai sungguhan

- [ ] `DJANGO_DEBUG=False`, `DJANGO_SECRET_KEY` dan `POSTGRES_PASSWORD` unik dan kuat
- [ ] `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` sesuai alamat sebenarnya
- [ ] HTTPS aktif (atau keputusan sadar memakai http di LAN)
- [ ] Kata sandi akun awal sudah diganti
- [ ] Cadangan terjadwal berjalan dan pernah diuji dipulihkan ([BACKUP.md](BACKUP.md))
- [ ] Nominal kuota makan, jam shift, dan menu sudah benar
- [ ] Tablet kiosk dan scanner sudah diuji ([PERANGKAT.md](PERANGKAT.md))
- [ ] Port database tidak dibuka ke luar (compose tidak mempublikasikannya)
