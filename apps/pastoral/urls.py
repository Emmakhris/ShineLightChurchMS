from django.urls import path

from . import views

app_name = "pastoral"

urlpatterns = [
    path("", views.CareListView.as_view(), name="care_list"),
    path("add/", views.CareCreateView.as_view(), name="care_add"),
    path("<int:pk>/", views.CareDetailView.as_view(), name="care_detail"),
    path("<int:pk>/edit/", views.CareUpdateView.as_view(), name="care_edit"),
    path("prayer/", views.PrayerListView.as_view(), name="prayer_list"),
    path("prayer/add/", views.PrayerCreateView.as_view(), name="prayer_add"),
    path("prayer/<int:pk>/", views.PrayerDetailView.as_view(), name="prayer_detail"),
]
