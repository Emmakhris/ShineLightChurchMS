from datetime import date

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.urls import reverse_lazy
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from apps.core.mixins import StaffPermissionMixin

from .forms import CareRecordForm, PrayerRequestForm, PrayerUpdateForm
from .models import CONFIDENTIAL_PERM, CareRecord, PrayerRequest


class CareListView(StaffPermissionMixin, ListView):
    permission_required = "pastoral.view_carerecord"
    template_name = "pastoral/care_list.html"
    paginate_by = 30

    def get_queryset(self):
        qs = CareRecord.objects.visible_to(self.request.user).select_related("member", "assigned_to")
        g = self.request.GET
        if g.get("show") == "mine":
            qs = qs.filter(assigned_to=self.request.user)
        elif g.get("show") == "due":
            qs = qs.filter(status=CareRecord.Status.OPEN, follow_up_date__lte=date.today())
        if g.get("status"):
            qs = qs.filter(status=g["status"])
        if g.get("kind"):
            qs = qs.filter(kind=g["kind"])
        if g.get("member"):
            qs = qs.filter(member_id=g["member"])
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["kinds"] = CareRecord.Kind.choices
        visible = CareRecord.objects.visible_to(self.request.user)
        ctx["due_count"] = visible.filter(status=CareRecord.Status.OPEN, follow_up_date__lte=date.today()).count()
        ctx["open_count"] = visible.filter(status=CareRecord.Status.OPEN).count()
        return ctx


class CareCreateView(StaffPermissionMixin, CreateView):
    permission_required = "pastoral.add_carerecord"
    form_class = CareRecordForm
    template_name = "form.html"
    extra_context = {"title": "Record pastoral care"}

    def get_initial(self):
        return {"member": self.request.GET.get("member"), "assigned_to": self.request.user.pk}

    def form_valid(self, form):
        messages.success(self.request, "Pastoral care recorded.")
        return super().form_valid(form)


class VisibleCareMixin:
    def get_queryset(self):
        return CareRecord.objects.visible_to(self.request.user).select_related("member", "assigned_to", "created_by")


class CareDetailView(StaffPermissionMixin, VisibleCareMixin, DetailView):
    permission_required = "pastoral.view_carerecord"
    template_name = "pastoral/care_detail.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["history"] = (
            CareRecord.objects.visible_to(self.request.user).filter(member=self.object.member)
            .exclude(pk=self.object.pk)[:10]
        )
        return ctx


class CareUpdateView(StaffPermissionMixin, VisibleCareMixin, UpdateView):
    permission_required = "pastoral.change_carerecord"
    form_class = CareRecordForm
    template_name = "form.html"
    extra_context = {"title": "Edit pastoral care record"}

    def form_valid(self, form):
        if form.instance.is_confidential is False and "is_confidential" in form.changed_data \
                and not self.request.user.has_perm(CONFIDENTIAL_PERM) and form.instance.created_by_id != self.request.user.pk:
            raise PermissionDenied("Only a pastor or the author can make a confidential record visible to others.")
        return super().form_valid(form)


class PrayerListView(StaffPermissionMixin, ListView):
    permission_required = "pastoral.view_prayerrequest"
    template_name = "pastoral/prayer_list.html"
    paginate_by = 30

    def get_queryset(self):
        qs = PrayerRequest.objects.visible_to(self.request.user).select_related("member")
        status = self.request.GET.get("status", "open")
        if status == "open":
            qs = qs.filter(status__in=[PrayerRequest.Status.NEW, PrayerRequest.Status.PRAYING])
        elif status:
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["statuses"] = PrayerRequest.Status.choices
        ctx["status"] = self.request.GET.get("status", "open")
        return ctx


class PrayerCreateView(StaffPermissionMixin, CreateView):
    permission_required = "pastoral.add_prayerrequest"
    form_class = PrayerRequestForm
    template_name = "form.html"
    success_url = reverse_lazy("pastoral:prayer_list")
    extra_context = {"title": "Add prayer request"}


class PrayerDetailView(StaffPermissionMixin, UpdateView):
    permission_required = "pastoral.view_prayerrequest"
    form_class = PrayerUpdateForm
    template_name = "pastoral/prayer_detail.html"

    def get_queryset(self):
        return PrayerRequest.objects.visible_to(self.request.user).select_related("member")

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        if not self.request.user.has_perm(CONFIDENTIAL_PERM):
            del form.fields["is_private"]
        return form

    def post(self, request, *args, **kwargs):
        if not request.user.has_perm("pastoral.change_prayerrequest"):
            raise PermissionDenied
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        messages.success(self.request, "Prayer request updated.")
        return super().form_valid(form)

    def get_success_url(self):
        return reverse_lazy("pastoral:prayer_list")
