from datetime import date, timedelta
from decimal import Decimal

from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from apps.core.exports import excel_response
from apps.core.mixins import StaffPermissionMixin
from apps.events.models import Facility

from .forms import AssetForm, MaintenanceForm
from .models import Asset, Category, Maintenance


class AssetListView(StaffPermissionMixin, ListView):
    """The asset register, with totals and an Excel export."""

    permission_required = "assets.view_asset"
    template_name = "assets/asset_list.html"

    def get_queryset(self):
        qs = Asset.objects.select_related("category", "location", "custodian")
        g = self.request.GET
        if q := g.get("q", "").strip():
            qs = qs.filter(Q(name__icontains=q) | Q(tag_no__icontains=q) | Q(serial_number__icontains=q))
        if g.get("category"):
            qs = qs.filter(category_id=g["category"])
        if g.get("location"):
            qs = qs.filter(location_id=g["location"])
        if g.get("status") == "all":
            pass
        elif g.get("status"):
            qs = qs.filter(status=g["status"])
        else:
            qs = qs.exclude(status__in=[Asset.Status.DISPOSED, Asset.Status.LOST])
        return qs

    def get(self, request, *args, **kwargs):
        if request.GET.get("export") == "xlsx":
            return excel_response("Asset register", [
                "Tag", "Name", "Category", "Qty", "Location", "Custodian", "Condition", "Status", "Serial no.",
                "Purchased", "Cost", "Book value", "Funded by", "Warranty until",
            ], [
                [a.tag_no, a.name, str(a.category), a.quantity, str(a.location or a.location_note or ""),
                 str(a.custodian or ""), a.get_condition_display(), a.get_status_display(), a.serial_number,
                 a.purchase_date, a.cost, a.book_value(), a.funded_by, a.warranty_until]
                for a in self.get_queryset()
            ])
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        assets = list(self.object_list)
        ctx.update(
            total_cost=sum((a.cost for a in assets), Decimal("0")),
            total_value=sum((a.book_value() for a in assets), Decimal("0")),
            item_count=sum(a.quantity for a in assets),
            categories=Category.objects.all(), locations=Facility.objects.all(), statuses=Asset.Status.choices,
            needs_repair=Asset.objects.filter(condition=Asset.Condition.POOR).exclude(
                status__in=[Asset.Status.DISPOSED, Asset.Status.LOST]).count(),
            service_due=Maintenance.objects.filter(next_due__lte=date.today() + timedelta(days=30),
                                                   asset__status=Asset.Status.IN_USE)
            .select_related("asset").order_by("next_due")[:10],
        )
        return ctx


class AssetCreateView(StaffPermissionMixin, CreateView):
    permission_required = "assets.add_asset"
    model = Asset
    form_class = AssetForm
    template_name = "form.html"
    extra_context = {"title": "Add asset", "multipart": True}


class AssetUpdateView(StaffPermissionMixin, UpdateView):
    permission_required = "assets.change_asset"
    model = Asset
    form_class = AssetForm
    template_name = "form.html"
    extra_context = {"title": "Edit asset", "multipart": True}


class AssetDetailView(StaffPermissionMixin, DetailView):
    permission_required = "assets.view_asset"
    model = Asset
    template_name = "assets/asset_detail.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["maintenance_form"] = MaintenanceForm()
        return ctx


class MaintenanceAddView(StaffPermissionMixin, View):
    permission_required = "assets.add_maintenance"

    def post(self, request, pk):
        asset = get_object_or_404(Asset, pk=pk)
        form = MaintenanceForm(request.POST)
        if form.is_valid():
            m = form.save(commit=False)
            m.asset = asset
            m.save()
            messages.success(request, "Maintenance recorded.")
        else:
            messages.error(request, "Check the maintenance details: " + "; ".join(
                f"{k}: {' '.join(v)}" for k, v in form.errors.items()))
        return redirect(asset)


class CategoryCreateView(StaffPermissionMixin, CreateView):
    permission_required = "assets.add_category"
    model = Category
    fields = ["name", "useful_life_years"]
    template_name = "form.html"
    success_url = reverse_lazy("assets:asset_list")
    extra_context = {"title": "Add asset category"}
