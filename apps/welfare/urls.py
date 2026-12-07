from django.urls import path

from . import views

app_name = "welfare"

urlpatterns = [
    path("", views.WelfareListView.as_view(), name="member_list"),
    path("enrol/", views.EnrolView.as_view(), name="enrol"),
    path("enrol-all/", views.EnrolAllView.as_view(), name="enrol_all"),
    path("members/<int:pk>/", views.WelfareMemberDetailView.as_view(), name="member_detail"),
    path("members/<int:pk>/pay/", views.PayDuesView.as_view(), name="pay"),
    path("members/<int:pk>/toggle/", views.ToggleActiveView.as_view(), name="toggle"),
    path("claims/", views.ClaimListView.as_view(), name="claim_list"),
    path("claims/add/", views.ClaimCreateView.as_view(), name="claim_add"),
    path("claims/<int:pk>/", views.ClaimDetailView.as_view(), name="claim_detail"),
    path("claims/<int:pk>/<str:action>/", views.ClaimActionView.as_view(), name="claim_action"),
]
