from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.urls import reverse_lazy
from django.views.generic import CreateView, ListView, UpdateView

from .forms import UserCreateForm, UserUpdateForm
from .models import User


class SuperAdminRequired(LoginRequiredMixin, UserPassesTestMixin):
    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            raise PermissionDenied
        return super().handle_no_permission()

    def test_func(self):
        return self.request.user.is_superuser


class UserListView(SuperAdminRequired, ListView):
    model = User
    template_name = "accounts/user_list.html"
    queryset = User.objects.prefetch_related("groups").select_related("member")


class UserCreateView(SuperAdminRequired, CreateView):
    model = User
    form_class = UserCreateForm
    template_name = "form.html"
    success_url = reverse_lazy("accounts:user_list")
    extra_context = {"title": "Add user"}

    def form_valid(self, form):
        messages.success(self.request, "User created.")
        return super().form_valid(form)


class UserUpdateView(SuperAdminRequired, UpdateView):
    model = User
    form_class = UserUpdateForm
    template_name = "form.html"
    success_url = reverse_lazy("accounts:user_list")
    extra_context = {"title": "Edit user"}

    def form_valid(self, form):
        messages.success(self.request, "User updated.")
        return super().form_valid(form)
