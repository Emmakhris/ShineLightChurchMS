from django.urls import path

from . import views

app_name = "messaging"

urlpatterns = [
    path("", views.MessageListView.as_view(), name="message_list"),
    path("new/", views.ComposeView.as_view(), name="compose"),
    path("<int:pk>/", views.MessageDetailView.as_view(), name="message_detail"),
    path("pledge-reminders/", views.PledgeRemindersView.as_view(), name="pledge_reminders"),
]
