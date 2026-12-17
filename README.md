# POS Kantin Karyawan — Tahap 1: Fondasi

Monorepo:

```
pos-kantin/
├── backend/    Django + DRF + PostgreSQL
│   ├── config/         settings, urls, wsgi/asgi
│   └── apps/
│       ├── accounts/       User (role), JWT, permission berbasis role, command seed_users
│       ├── app_settings/   Setting (key-value) + endpoint khusus super_admin
│       └── audit/          AuditLog + helper audit.services.record()
└── frontend/   React + Vite (TypeScript) + Mantine
    └── src/
        ├── theme.ts        tema Mantine (satu tempat)
        ├── lib/            axios + refresh token, auth context, menu per role
        ├── components/     route guard (RequireAuth, RoleGuard)
        ├── layout/         AppShell + sidebar
        └── pages/          Login, Beranda, Pengaturan, placeholder tablet
```

## Prasyarat

Python 3.11+, Node 20+, PostgreSQL 14+.

## Menjalankan backend

```bash
# 1. Buat database PostgreSQL
psql -U postgres -c "CREATE USER pos_kantin WITH PASSWORD 'pos_kantin';"
psql -U postgres -c "CREATE DATABASE pos_kantin OWNER pos_kantin;"

# 2. Setup
cd backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # lalu isi DJANGO_SECRET_KEY dan kredensial DB

# 3. Migrasi dan akun awal
python manage.py migrate
python manage.py seed_users   # catat kata sandi yang dicetak (jika SEED_*_PASSWORD kosong)

# 4. Jalankan
python manage.py runserver    # http://localhost:8000
```

`seed_users` membuat `admin` (super_admin) dan `petugas` (petugas_kantin). Jika akun sudah ada, dilewati (kata sandi tidak ditimpa).

## Menjalankan frontend

```bash
cd frontend
npm install
npm run dev                   # http://localhost:5173 (request /api diteruskan ke :8000)
```

## Endpoint

| Method | URL | Akses |
|---|---|---|
| POST | `/api/auth/login/` | publik |
| POST | `/api/auth/refresh/` | publik (refresh token) |
| GET | `/api/auth/me/` | login |
| GET | `/api/settings/` | super_admin |
| PATCH | `/api/settings/<KEY>/` body `{"value": 8500}` | super_admin |

Permission class tersedia di `apps/accounts/permissions.py`: `IsSuperAdmin`, `IsPetugasKantin`, `IsTablet`, `IsSuperAdminOrPetugas`.

## Mencatat audit log dari tahap berikutnya

```python
from apps.audit import services as audit
audit.record(request.user, "transaction.void", obj=transaction, detail={"alasan": "..."})
```

## Membaca nilai setting

```python
from apps.app_settings.services import get_daily_allowance
get_daily_allowance()   # 8500 jika belum diubah
```

Setting baru ditambahkan di `DEFINITIONS` pada `apps/app_settings/services.py`.

## Menguji

```bash
cd backend && python manage.py test        # butuh PostgreSQL (user perlu hak CREATEDB)
cd frontend && npm run build               # cek tipe TypeScript + build
```

Uji manual: login sebagai `petugas` → menu hanya "Beranda"; login sebagai `admin` → ada "Pengaturan", ubah kuota makan lalu cek di `/admin/` → Audit logs.
