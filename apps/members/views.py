from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from apps.core.exports import excel_response
from apps.core.mixins import StaffPermissionMixin, leader_group_scope

from .forms import AddGroupMemberForm, GroupForm, HouseholdForm, LeadershipForm, MemberForm
from .models import Group, GroupMembership, Household, LeadershipAssignment, Member, Position


def filtered_members(request):
    qs = Member.objects.select_related("household").prefetch_related("church_groups")
    scope = leader_group_scope(request.user)
    if scope is not None:
        qs = qs.filter(group_memberships__group_id__in=scope).distinct()
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(
            Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(middle_name__icontains=q)
            | Q(phone__icontains=q) | Q(member_no__icontains=q) | Q(email__icontains=q)
        )
    if status := request.GET.get("status"):
        qs = qs.filter(status=status)
    if gender := request.GET.get("gender"):
        qs = qs.filter(gender=gender)
    if age := request.GET.get("age_group"):
        qs = qs.age_group(age)
    if group := request.GET.get("group"):
        qs = qs.filter(group_memberships__group_id=group)
    return qs


class MemberListView(StaffPermissionMixin, ListView):
    permission_required = "members.view_member"
    template_name = "members/member_list.html"
    paginate_by = 25

    def get_queryset(self):
        return filtered_members(self.request)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(
            statuses=Member.Status.choices,
            genders=Member.Gender.choices,
            groups=Group.objects.filter(is_active=True),
            age_groups=[("children", "Children"), ("youth", "Youth"), ("adults", "Adults"), ("unknown", "Unknown age")],
            total=self.object_list.count(),
        )
        return ctx


class MemberExportView(StaffPermissionMixin, View):
    permission_required = "members.export_member"

    def get(self, request):
        rows = [
            [m.member_no, m.full_name, m.get_gender_display(), m.age_group, m.phone, m.email,
             m.get_status_display(), ", ".join(g.name for g in m.church_groups.all()), m.date_joined]
            for m in filtered_members(request)
        ]
        headers = ["Member ID", "Name", "Gender", "Age group", "Phone", "Email", "Status", "Groups", "Date joined"]
        return excel_response("members", headers, rows)


class MemberDetailView(StaffPermissionMixin, DetailView):
    permission_required = "members.view_member"
    model = Member
    template_name = "members/member_detail.html"

    def get_queryset(self):
        qs = Member.objects.all()
        scope = leader_group_scope(self.request.user)
        if scope is not None:
            qs = qs.filter(group_memberships__group_id__in=scope).distinct()
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        m = self.object
        ctx["memberships"] = m.group_memberships.select_related("group")
        ctx["positions"] = m.leadership_assignments.select_related("position", "group")
        ctx["recent_attendance"] = m.attendance_records.select_related("meeting").order_by("-meeting__date")[:10]
        if self.request.user.has_perm("finance.view_giving"):
            from apps.finance.models import IncomeEntry

            ctx["giving"] = IncomeEntry.objects.valid().filter(member=m).select_related("income_type")[:15]
        return ctx


class MemberCreateView(StaffPermissionMixin, CreateView):
    permission_required = "members.add_member"
    model = Member
    form_class = MemberForm
    template_name = "members/member_form.html"

    def form_valid(self, form):
        messages.success(self.request, "Member added.")
        return super().form_valid(form)


class MemberUpdateView(StaffPermissionMixin, UpdateView):
    permission_required = "members.change_member"
    model = Member
    form_class = MemberForm
    template_name = "members/member_form.html"

    def get_queryset(self):
        qs = Member.objects.all()
        scope = leader_group_scope(self.request.user)
        if scope is not None:
            qs = qs.filter(group_memberships__group_id__in=scope).distinct()
        return qs

    def form_valid(self, form):
        messages.success(self.request, "Member updated.")
        return super().form_valid(form)


# Households
class HouseholdListView(StaffPermissionMixin, ListView):
    permission_required = "members.view_household"
    template_name = "members/household_list.html"
    paginate_by = 30

    def get_queryset(self):
        qs = Household.objects.annotate(size=Count("members")).order_by("name")
        if q := self.request.GET.get("q"):
            qs = qs.filter(name__icontains=q)
        return qs


class HouseholdDetailView(StaffPermissionMixin, DetailView):
    permission_required = "members.view_household"
    model = Household
    template_name = "members/household_detail.html"


class HouseholdCreateView(StaffPermissionMixin, CreateView):
    permission_required = "members.add_household"
    model = Household
    form_class = HouseholdForm
    template_name = "form.html"
    extra_context = {"title": "Add household"}


class HouseholdUpdateView(StaffPermissionMixin, UpdateView):
    permission_required = "members.change_household"
    model = Household
    form_class = HouseholdForm
    template_name = "form.html"
    extra_context = {"title": "Edit household"}


# Groups
class GroupListView(StaffPermissionMixin, ListView):
    permission_required = "members.view_group"
    template_name = "members/group_list.html"

    def get_queryset(self):
        qs = Group.objects.annotate(size=Count("memberships"))
        scope = leader_group_scope(self.request.user)
        if scope is not None:
            qs = qs.filter(pk__in=scope)
        return qs


class GroupDetailView(StaffPermissionMixin, DetailView):
    permission_required = "members.view_group"
    model = Group
    template_name = "members/group_detail.html"

    def get_queryset(self):
        qs = Group.objects.all()
        scope = leader_group_scope(self.request.user)
        if scope is not None:
            qs = qs.filter(pk__in=scope)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["memberships"] = self.object.memberships.select_related("member").order_by("member__last_name")
        ctx["leaders"] = self.object.leaders.current().select_related("member", "position")
        ctx["add_form"] = AddGroupMemberForm()
        return ctx


class GroupCreateView(StaffPermissionMixin, CreateView):
    permission_required = "members.add_group"
    model = Group
    form_class = GroupForm
    template_name = "form.html"
    extra_context = {"title": "Add group"}


class GroupUpdateView(StaffPermissionMixin, UpdateView):
    permission_required = "members.change_group"
    model = Group
    form_class = GroupForm
    template_name = "form.html"
    extra_context = {"title": "Edit group"}


class GroupMemberAddView(StaffPermissionMixin, View):
    permission_required = "members.add_groupmembership"

    def post(self, request, pk):
        group = get_object_or_404(Group, pk=pk)
        form = AddGroupMemberForm(request.POST)
        if form.is_valid():
            GroupMembership.objects.get_or_create(group=group, member=form.cleaned_data["member"])
            messages.success(request, f"{form.cleaned_data['member']} added to {group}.")
        return redirect(group)


class GroupMemberRemoveView(StaffPermissionMixin, View):
    permission_required = "members.delete_groupmembership"

    def post(self, request, pk, member_pk):
        gm = get_object_or_404(GroupMembership, group_id=pk, member_id=member_pk)
        gm.delete()
        messages.success(request, "Removed from group.")
        return redirect(reverse("members:group_detail", args=[pk]))


# Leadership
class LeadershipListView(StaffPermissionMixin, ListView):
    permission_required = "members.view_leadershipassignment"
    template_name = "members/leadership_list.html"

    def get_queryset(self):
        qs = LeadershipAssignment.objects.select_related("member", "position", "group")
        if self.request.GET.get("show") != "all":
            qs = qs.current()
        return qs.order_by("group__name", "position__rank")


class LeadershipCreateView(StaffPermissionMixin, CreateView):
    permission_required = "members.add_leadershipassignment"
    model = LeadershipAssignment
    form_class = LeadershipForm
    template_name = "form.html"
    success_url = reverse_lazy("members:leadership_list")
    extra_context = {"title": "Assign leadership position"}

    def get_initial(self):
        initial = super().get_initial()
        for key in ("member", "group"):
            if key in self.request.GET:
                initial[key] = self.request.GET[key]
        return initial


class LeadershipUpdateView(StaffPermissionMixin, UpdateView):
    permission_required = "members.change_leadershipassignment"
    model = LeadershipAssignment
    form_class = LeadershipForm
    template_name = "form.html"
    success_url = reverse_lazy("members:leadership_list")
    extra_context = {"title": "Edit leadership position"}


class PositionCreateView(StaffPermissionMixin, CreateView):
    permission_required = "members.add_position"
    model = Position
    fields = ["name", "scope", "rank"]
    template_name = "form.html"
    success_url = reverse_lazy("members:leadership_list")
    extra_context = {"title": "Add position"}
