from datetime import date

from django.http import HttpResponse
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsSuperAdmin, IsSuperAdminOrPetugas
from apps.transactions.services import get_business_date

from . import pdf, services, xlsx
from .formats import ReportError, resolve_period, short_date

PREVIEW_ROWS = 20
CONTENT_TYPES = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def _int(params, name):
    value = params.get(name)
    if value in (None, ""):
        return None
    if not str(value).isdigit():
        raise ReportError(f"Parameter {name} tidak valid.")
    return int(value)


def _parse(request):
    params = request.query_params
    try:
        anchor = date.fromisoformat(params["date"]) if params.get("date") else get_business_date()
    except ValueError:
        raise ReportError("Tanggal tidak valid. Gunakan format YYYY-MM-DD.")
    output = params.get("output", "json")
    if output not in ("json", "pdf", "xlsx"):
        raise ReportError("Output harus json, pdf, atau xlsx.")
    return resolve_period(params.get("period", "daily"), anchor), _int(params, "shift"), output


class ReportView(APIView):
    """Dasar tiga laporan: hitung data sekali, lalu keluarkan sebagai JSON (pratinjau), PDF, atau Excel."""

    name = ""
    title = ""

    def build(self, request, period, shift_id):
        raise NotImplementedError

    def preview(self, report):
        raise NotImplementedError

    def render(self, output, report, user):
        raise NotImplementedError

    def get(self, request):
        try:
            period, shift_id, output = _parse(request)
            report = self.build(request, period, shift_id)
        except ReportError as exc:
            raise ValidationError({"detail": str(exc)})
        if output == "json":
            return Response(self.preview(report))
        if output == "xlsx":
            report["non_karyawan"] = services.non_karyawan_rows(period)  # sheet khusus; PDF tidak memuatnya
        body = self.render(output, report, request.user.display_name)
        response = HttpResponse(body, content_type=CONTENT_TYPES[output])
        response["Content-Disposition"] = f'attachment; filename="laporan-{getattr(self, 'file_stem', self.name)}-{period.file_part}.{output}"'
        return response


def _head(report):
    return {"period": report["period"].as_dict(), "shift": report["shift"]}


class AllowanceReportView(ReportView):
    permission_classes = [IsSuperAdminOrPetugas]
    name = "allowance"
    file_stem = "kuota"

    def build(self, request, period, shift_id):
        return services.build_allowance(period, shift_id)

    def preview(self, report):
        rows = [
            {"no": r["no"], "date": r["date"].isoformat(), "nip": r["nip"], "name": r["name"], "shift": r["shift"], "allowance_used": r["allowance_used"], "signed": bool(r["signature_path"])}
            for r in report["rows"][:PREVIEW_ROWS]
        ]
        return {**_head(report), "total_rows": len(report["rows"]), "total_allowance_used": report["total_allowance_used"], "rows": rows}

    def render(self, output, report, user):
        return pdf.allowance_pdf(report, user) if output == "pdf" else xlsx.allowance_xlsx(report)


class DetailReportView(ReportView):
    permission_classes = [IsSuperAdmin]  # memuat rincian per karyawan
    name = "detail"

    def build(self, request, period, shift_id):
        return services.build_detail(
            period, shift_id, _int(request.query_params, "employee"), _int(request.query_params, "position"), request.query_params.get("source") or None
        )

    def preview(self, report):
        rows = [
            {
                "date": r["date"].isoformat(),
                "time": r["time"],
                "participants": r["participants"],
                "items": r["items"],
                "total": r["total"],
                "allowance_used": r["allowance_used"],
                "kekurangan": r["kekurangan"],
                "petugas": r["petugas"],
                "status": r["status"],
                "status_label": r["status_label"],
                "kind": r["kind"],
                "kind_label": r["kind_label"],
            }
            for r in report["rows"][:PREVIEW_ROWS]
        ]
        return {**_head(report), "total_rows": len(report["rows"]), "totals": report["totals"], "status_counts": report["status_counts"], "rows": rows}

    def render(self, output, report, user):
        return pdf.detail_pdf(report, user) if output == "pdf" else xlsx.detail_xlsx(report)


class SummaryReportView(ReportView):
    permission_classes = [IsSuperAdminOrPetugas]
    name = "ringkasan"

    def build(self, request, period, shift_id):
        return services.build_summary(period, shift_id)

    def preview(self, report):
        return {**_head(report), **{k: v for k, v in report.items() if k not in ("period", "shift")}}

    def render(self, output, report, user):
        return pdf.summary_pdf(report, user) if output == "pdf" else xlsx.summary_xlsx(report)
