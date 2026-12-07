from django.db import connection
from django.http import JsonResponse


def health(request):
    """Cek sederhana untuk Docker/monitoring: aplikasi hidup dan database terjangkau."""
    try:
        connection.ensure_connection()
        ok = True
    except Exception:
        ok = False
    return JsonResponse({"status": "ok" if ok else "error", "database": ok}, status=200 if ok else 503)
