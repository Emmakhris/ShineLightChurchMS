from datetime import date

from django.contrib import messages
from django.shortcuts import redirect, render
from django.views import View
from django.views.generic import DetailView, ListView

from apps.core.mixins import StaffPermissionMixin
from apps.core.templatetags.church_tags import money
from apps.members.models import LeadershipAssignment, Member
from apps.projects.views import PledgeListView

from .backends import normalise_phone
from .forms import ComposeForm, ReminderForm
from .models import Message
from .services import Target, email_targets, send_email, send_sms, sms_targets


def audience_members(data):
    members = Member.objects.active()
    a = data["audience"]
    if a == "group":
        return members.filter(group_memberships__group=data["group"]).distinct(), str(data["group"])
    if a == "men":
        return members.filter(gender="M").exclude(pk__in=members.age_group("children")), "Men"
    if a == "women":
        return members.filter(gender="F").exclude(pk__in=members.age_group("children")), "Women"
    if a == "youth":
        return members.age_group("youth"), "Youth"
    if a == "children_parents":
        return members.age_group("children"), "Children's households"
    if a == "leaders":
        ids = LeadershipAssignment.objects.current().values("member_id")
        return members.filter(pk__in=ids), "Current leaders"
    if a == "member":
        return Member.objects.filter(pk=data["member"].pk), str(data["member"])
    return members, "All active members"


def build_targets(data):
    members, label = audience_members(data)
    if data["channel"] == Message.Channel.EMAIL:
        return email_targets(members), label
    if data["audience"] == "children_parents":
        # Children rarely have phones: text the household phone once per household.
        seen, targets = set(), []
        for child in members.select_related("household"):
            phone = normalise_phone(child.household.phone) if child.household_id else None
            if phone and phone not in seen:
                seen.add(phone)
                targets.append(Target(name=f"{child.household}", to=phone, member=None))
        return targets, label
    return sms_targets(members), label


class ComposeView(StaffPermissionMixin, View):
    permission_required = "messaging.add_message"
    template_name = "messaging/compose.html"

    def get(self, request):
        initial = {}
        if m := request.GET.get("member"):
            initial = {"audience": "member", "member": m}
        if g := request.GET.get("group"):
            initial = {"audience": "group", "group": g}
        return render(request, self.template_name, {"form": ComposeForm(initial=initial)})

    def post(self, request):
        form = ComposeForm(request.POST)
        ctx = {"form": form}
        if form.is_valid():
            targets, label = build_targets(form.cleaned_data)
            if "preview" in request.POST or not targets:
                ctx.update(preview=True, targets=targets[:50], count=len(targets), label=label)
                if not targets:
                    messages.warning(request, "No one in this audience can receive it (no phone, no email, or SMS not agreed).")
                return render(request, self.template_name, ctx)
            d = form.cleaned_data
            if d["channel"] == Message.Channel.EMAIL:
                msg = send_email(targets, d["subject"], d["body"], audience=label, user=request.user)
            else:
                msg = send_sms(targets, d["body"], audience=label, user=request.user)
            messages.success(request, f"Sent to {msg.sent_count} people." + (f" {msg.failed_count} failed." if msg.failed_count else ""))
            return redirect(msg)
        return render(request, self.template_name, ctx)


class MessageListView(StaffPermissionMixin, ListView):
    permission_required = "messaging.view_message"
    template_name = "messaging/message_list.html"
    paginate_by = 30
    model = Message


class MessageDetailView(StaffPermissionMixin, DetailView):
    permission_required = "messaging.view_message"
    model = Message
    template_name = "messaging/message_detail.html"


class PledgeRemindersView(StaffPermissionMixin, View):
    """Texts everyone with an unpaid pledge balance, using the same filters as the pledge list."""

    permission_required = "messaging.add_message"
    template_name = "messaging/pledge_reminders.html"

    def pledges(self, request):
        view = PledgeListView()
        view.request = request
        return [p for p in view.get_queryset().filter(status="open") if p.balance > 0 and normalise_phone(p.phone)]

    def get(self, request):
        return render(request, self.template_name, {"form": ReminderForm(), "pledges": self.pledges(request),
                                                    "query": request.GET.urlencode()})

    def post(self, request):
        form = ReminderForm(request.POST)
        pledges = self.pledges(request)
        if not form.is_valid() or not pledges:
            messages.error(request, "Nothing to send.")
            return redirect("projects:pledge_list")
        targets = []
        for p in pledges:
            if p.member_id and not p.member.sms_opt_in:
                continue
            targets.append(Target(
                name=p.pledger, to=normalise_phone(p.phone), member=p.member,
                context={"amount": money(p.amount), "paid": money(p.paid), "balance": money(p.balance), "purpose": p.purpose},
            ))
        msg = send_sms(targets, form.cleaned_data["body"], kind=Message.Kind.REMINDER,
                       audience=f"Pledge reminders {date.today():%d %b %Y}", user=request.user)
        messages.success(request, f"Reminders sent to {msg.sent_count} people.")
        return redirect(msg)
