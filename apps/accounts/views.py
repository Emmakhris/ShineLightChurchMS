from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import CreateView, ListView, UpdateView

from apps.core.mixins import StaffPermissionMixin
from apps.core.models import ChurchSettings
from apps.members.models import Member
from apps.messaging.backends import get_backend, normalise_phone

from . import services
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


class PasswordChangeView(auth_views.PasswordChangeView):
    template_name = "accounts/password_change.html"

    def get_success_url(self):
        return reverse("portal:home") if self.request.user.is_portal_only else reverse("core:dashboard")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["base_template"] = "portal/base.html" if self.request.user.is_portal_only else "base.html"
        ctx["forced"] = self.request.user.must_change_password
        return ctx

    def form_valid(self, form):
        response = super().form_valid(form)
        if self.request.user.must_change_password:
            self.request.user.must_change_password = False
            self.request.user.save(update_fields=["must_change_password"])
        messages.success(self.request, "Your password has been changed.")
        return response


class PortalAccessView(StaffPermissionMixin, View):
    """Gives a member a portal login (or a fresh temporary password), or turns it off."""

    permission_required = "accounts.invite_portal_user"

    def post(self, request, member_pk):
        member = get_object_or_404(Member, pk=member_pk)
        action = request.POST.get("action", "give")
        try:
            if action == "revoke":
                services.revoke_portal_access(member, request.user)
                messages.success(request, f"Portal access for {member} turned off.")
                return redirect(member)
            user, password = services.give_portal_access(member, request.user)
        except (ValidationError, PermissionDenied) as e:
            messages.error(request, " ".join(getattr(e, "messages", [str(e)])))
            return redirect(member)
        sent = False
        number = normalise_phone(member.phone)
        if request.POST.get("send_sms") and number:
            # Sent straight to the provider: the password must not be kept in the message log.
            church = ChurchSettings.load()
            text = (
                f"Dear {member.first_name}, your {church.short_name} member portal login: "
                f"username {user.username}, temporary password {password}. "
                f"Sign in at {request.build_absolute_uri(reverse('login'))} and choose a new password."
            )
            [(_, sent, _)] = get_backend().send(church.sms_sender_id, [number], text)
        return render(request, "accounts/portal_access.html", {
            "member": member, "portal_user": user, "password": password, "sms_sent": sent,
            "login_url": request.build_absolute_uri(reverse("login")),
        })
