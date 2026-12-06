from django.urls import path

from . import views

app_name = "members"

urlpatterns = [
    path("", views.MemberListView.as_view(), name="member_list"),
    path("export/", views.MemberExportView.as_view(), name="member_export"),
    path("add/", views.MemberCreateView.as_view(), name="member_add"),
    path("<int:pk>/", views.MemberDetailView.as_view(), name="member_detail"),
    path("<int:pk>/edit/", views.MemberUpdateView.as_view(), name="member_edit"),
    path("households/", views.HouseholdListView.as_view(), name="household_list"),
    path("households/add/", views.HouseholdCreateView.as_view(), name="household_add"),
    path("households/<int:pk>/", views.HouseholdDetailView.as_view(), name="household_detail"),
    path("households/<int:pk>/edit/", views.HouseholdUpdateView.as_view(), name="household_edit"),
    path("groups/", views.GroupListView.as_view(), name="group_list"),
    path("groups/add/", views.GroupCreateView.as_view(), name="group_add"),
    path("groups/<int:pk>/", views.GroupDetailView.as_view(), name="group_detail"),
    path("groups/<int:pk>/edit/", views.GroupUpdateView.as_view(), name="group_edit"),
    path("groups/<int:pk>/members/add/", views.GroupMemberAddView.as_view(), name="group_member_add"),
    path(
        "groups/<int:pk>/members/<int:member_pk>/remove/",
        views.GroupMemberRemoveView.as_view(),
        name="group_member_remove",
    ),
    path("leadership/", views.LeadershipListView.as_view(), name="leadership_list"),
    path("leadership/assign/", views.LeadershipCreateView.as_view(), name="leadership_add"),
    path("leadership/<int:pk>/edit/", views.LeadershipUpdateView.as_view(), name="leadership_edit"),
    path("positions/add/", views.PositionCreateView.as_view(), name="position_add"),
]
