from django.urls import path

from .views import BarcodeEmployeeList, BarcodeSvgView, GenerateMissingView, PdfView, ReissueView

urlpatterns = [
    path("", BarcodeEmployeeList.as_view(), name="barcode-list"),
    path("generate-missing/", GenerateMissingView.as_view(), name="barcode-generate-missing"),
    path("pdf/", PdfView.as_view(), name="barcode-pdf"),
    path("<int:employee_id>/svg/", BarcodeSvgView.as_view(), name="barcode-svg"),
    path("<int:employee_id>/reissue/", ReissueView.as_view(), name="barcode-reissue"),
]
