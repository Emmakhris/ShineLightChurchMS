from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("audit/", views.AuditLogView.as_view(), name="audit_log"),
    path("settings/", views.SettingsView.as_view(), name="settings"),
]
