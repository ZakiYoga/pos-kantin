from django.urls import path

from .views import SettingDetailView, SettingListView

urlpatterns = [
    path("", SettingListView.as_view(), name="setting-list"),
    path("<str:key>/", SettingDetailView.as_view(), name="setting-detail"),
]
