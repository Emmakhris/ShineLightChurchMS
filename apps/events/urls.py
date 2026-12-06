from django.urls import path

from . import views

app_name = "events"

urlpatterns = [
    path("", views.CalendarView.as_view(), name="calendar"),
    path("events/add/", views.EventCreateView.as_view(), name="event_add"),
    path("events/<int:pk>/", views.EventDetailView.as_view(), name="event_detail"),
    path("events/<int:pk>/edit/", views.EventUpdateView.as_view(), name="event_edit"),
    path("events/<int:pk>/cancel/", views.EventCancelView.as_view(), name="event_cancel"),
    path("events/<int:pk>/register/", views.RegistrationAddView.as_view(), name="registration_add"),
    path("registrations/<int:pk>/remove/", views.RegistrationRemoveView.as_view(), name="registration_remove"),
    path("facilities/", views.FacilityListView.as_view(), name="facility_list"),
    path("facilities/add/", views.FacilityCreateView.as_view(), name="facility_add"),
    path("facilities/<int:pk>/edit/", views.FacilityUpdateView.as_view(), name="facility_edit"),
]
