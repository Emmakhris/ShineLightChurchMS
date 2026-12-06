from django.urls import path

from . import views

app_name = "giving"

urlpatterns = [
    path("", views.GiveView.as_view(), name="give"),
    path("callback/", views.CallbackView.as_view(), name="callback"),
    path("done/<str:reference>/", views.ReturnView.as_view(), name="return"),
    path("cancelled/<str:reference>/", views.CancelView.as_view(), name="cancel"),
    path("test-checkout/<str:reference>/", views.FakeCheckoutView.as_view(), name="fake_checkout"),
    path("payments/", views.PaymentListView.as_view(), name="payment_list"),
    path("payments/<int:pk>/", views.PaymentDetailView.as_view(), name="payment_detail"),
]
