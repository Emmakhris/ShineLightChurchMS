from django.urls import path

from . import views

app_name = "checkin"

urlpatterns = [
    path("", views.SessionListView.as_view(), name="session_list"),
    path("<int:pk>/", views.SessionDeskView.as_view(), name="session"),
    path("<int:pk>/tags/<str:code>/", views.LabelsView.as_view(), name="labels"),
    path("child/<int:member_pk>/", views.ChildProfileView.as_view(), name="child_profile"),
]
