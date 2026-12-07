from django.urls import path

from . import views

app_name = "attendance"

urlpatterns = [
    path("", views.MeetingListView.as_view(), name="meeting_list"),
    path("new/", views.MeetingCreateView.as_view(), name="meeting_add"),
    path("<int:pk>/", views.MeetingDetailView.as_view(), name="meeting_detail"),
    path("<int:pk>/edit/", views.MeetingUpdateView.as_view(), name="meeting_edit"),
    path("<int:pk>/headcount/", views.HeadCountSaveView.as_view(), name="headcount_save"),
    path("<int:pk>/mark/", views.MarkAttendanceView.as_view(), name="mark"),
    path("visitors/", views.VisitorListView.as_view(), name="visitor_list"),
    path("visitors/add/", views.VisitorCreateView.as_view(), name="visitor_add"),
    path("visitors/<int:pk>/", views.VisitorDetailView.as_view(), name="visitor_detail"),
    path("visitors/<int:pk>/edit/", views.VisitorUpdateView.as_view(), name="visitor_edit"),
    path("visitors/<int:pk>/note/", views.FollowUpNoteView.as_view(), name="visitor_note"),
    path("visitors/<int:pk>/convert/", views.VisitorConvertView.as_view(), name="visitor_convert"),
    path("report/", views.AttendanceReportView.as_view(), name="report"),
]
