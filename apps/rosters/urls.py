from django.urls import path

from . import views

app_name = "rosters"

urlpatterns = [
    path("", views.TeamListView.as_view(), name="team_list"),
    path("teams/add/", views.TeamCreateView.as_view(), name="team_add"),
    path("teams/<int:pk>/", views.TeamDetailView.as_view(), name="team_detail"),
    path("teams/<int:pk>/edit/", views.TeamUpdateView.as_view(), name="team_edit"),
    path("teams/<int:pk>/positions/", views.PositionAddView.as_view(), name="position_add"),
    path("teams/<int:pk>/auto-fill/", views.AutoFillView.as_view(), name="auto_fill"),
    path("services/add/", views.ServicesAddView.as_view(), name="services_add"),
    path("duties/add/", views.DutyAddView.as_view(), name="duty_add"),
    path("duties/<int:pk>/remove/", views.DutyRemoveView.as_view(), name="duty_remove"),
]
