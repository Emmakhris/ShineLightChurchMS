from django.urls import path

from . import views

app_name = "portal"

urlpatterns = [
    path("", views.HomeView.as_view(), name="home"),
    path("giving/", views.GivingView.as_view(), name="giving"),
    path("details/", views.ProfileView.as_view(), name="profile"),
    path("events/", views.EventsView.as_view(), name="events"),
    path("prayer/", views.PrayerView.as_view(), name="prayer"),
    path("serving/", views.DutiesView.as_view(), name="duties"),
]
