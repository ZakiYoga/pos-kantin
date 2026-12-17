from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from .health import health

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health, name="health"),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/settings/", include("apps.app_settings.urls")),
    path("api/audit/", include("apps.audit.urls")),
    path("api/dashboard/", include("apps.dashboard.urls")),
    path("api/reports/", include("apps.reports.urls")),
    path("api/tablet/", include("apps.transactions.tablet_urls")),
    path("api/transactions/", include("apps.transactions.urls")),
    path("api/barcodes/", include("apps.barcodes.urls")),
    path("api/", include("apps.employees.urls")),
    path("api/", include("apps.menu.urls")),
]

urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)