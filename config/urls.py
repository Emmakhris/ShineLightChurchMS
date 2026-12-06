from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from apps.accounts.views import PasswordChangeView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("login/", auth_views.LoginView.as_view(template_name="accounts/login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path(
        "password/change/",
        PasswordChangeView.as_view(),
        name="password_change",
    ),
    path("", include("apps.core.urls")),
    path("accounts/", include("apps.accounts.urls")),
    path("members/", include("apps.members.urls")),
    path("attendance/", include("apps.attendance.urls")),
    path("finance/", include("apps.finance.urls")),
    path("welfare/", include("apps.welfare.urls")),
    path("projects/", include("apps.projects.urls")),
    path("messages/", include("apps.messaging.urls")),
    path("give/", include("apps.giving.urls")),
    path("me/", include("apps.portal.urls")),
    path("calendar/", include("apps.events.urls")),
    path("care/", include("apps.pastoral.urls")),
    path("rosters/", include("apps.rosters.urls")),
    path("checkin/", include("apps.checkin.urls")),
    path("assets/", include("apps.assets.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
