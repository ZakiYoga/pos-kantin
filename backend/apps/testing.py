from datetime import datetime
from unittest import mock

from django.test.runner import DiscoverRunner
from django.utils import timezone

from apps.transactions import services


class FixedShiftTimeRunner(DiscoverRunner):
    """Pemeriksaan jam shift memakai pukul 08:00 agar tes tidak bergantung pada jam dijalankan."""

    def run_suite(self, suite, **kwargs):
        original = services._within_shift

        def within_shift(shift, now=None):
            return original(shift, now or timezone.make_aware(datetime.combine(datetime(2026, 1, 5), shift.start_time if hasattr(shift.start_time, "hour") else datetime.strptime(shift.start_time, "%H:%M").time())))

        with mock.patch.object(services, "_within_shift", within_shift):
            return super().run_suite(suite, **kwargs)
