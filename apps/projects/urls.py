from django.urls import path

from . import views

app_name = "projects"

urlpatterns = [
    path("", views.ProjectListView.as_view(), name="project_list"),
    path("add/", views.ProjectCreateView.as_view(), name="project_add"),
    path("<int:pk>/", views.ProjectDetailView.as_view(), name="project_detail"),
    path("<int:pk>/edit/", views.ProjectUpdateView.as_view(), name="project_edit"),
    path("<int:pk>/contribute/", views.ContributeView.as_view(), name="contribute"),
    path("pledges/", views.PledgeListView.as_view(), name="pledge_list"),
    path("pledges/add/", views.PledgeCreateView.as_view(), name="pledge_add"),
    path("pledges/<int:pk>/", views.PledgeDetailView.as_view(), name="pledge_detail"),
    path("pledges/<int:pk>/edit/", views.PledgeUpdateView.as_view(), name="pledge_edit"),
    path("pledges/<int:pk>/pay/", views.PledgePayView.as_view(), name="pledge_pay"),
    path("pledges/<int:pk>/cancel/", views.PledgeCancelView.as_view(), name="pledge_cancel"),
]
