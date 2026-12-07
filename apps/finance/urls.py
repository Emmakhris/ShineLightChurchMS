from django.urls import path

from . import views

app_name = "finance"

urlpatterns = [
    path("income/", views.IncomeListView.as_view(), name="income_list"),
    path("income/export/", views.IncomeExportView.as_view(), name="income_export"),
    path("income/add/", views.IncomeCreateView.as_view(), name="income_add"),
    path("income/collection/", views.CollectionEntryView.as_view(), name="collection_add"),
    path("income/<int:pk>/", views.IncomeDetailView.as_view(), name="income_detail"),
    path("income/<int:pk>/reverse/", views.IncomeReverseView.as_view(), name="income_reverse"),
    path("expenses/", views.ExpenseListView.as_view(), name="expense_list"),
    path("expenses/add/", views.ExpenseCreateView.as_view(), name="expense_add"),
    path("expenses/<int:pk>/", views.ExpenseDetailView.as_view(), name="expense_detail"),
    path("expenses/<int:pk>/edit/", views.ExpenseUpdateView.as_view(), name="expense_edit"),
    path("expenses/<int:pk>/<str:action>/", views.ExpenseActionView.as_view(), name="expense_action"),
    path("setup/", views.FundListView.as_view(), name="setup"),
    path("setup/funds/add/", views.fund_add, name="fund_add"),
    path("setup/funds/<int:pk>/edit/", views.fund_edit, name="fund_edit"),
    path("setup/types/add/", views.type_add, name="type_add"),
    path("setup/types/<int:pk>/edit/", views.type_edit, name="type_edit"),
    path("setup/occasions/add/", views.occasion_add, name="occasion_add"),
    path("setup/occasions/<int:pk>/edit/", views.occasion_edit, name="occasion_edit"),
    path("setup/accounts/add/", views.account_add, name="account_add"),
    path("setup/accounts/<int:pk>/edit/", views.account_edit, name="account_edit"),
    path("setup/categories/add/", views.category_add, name="category_add"),
    path("setup/categories/<int:pk>/edit/", views.category_edit, name="category_edit"),
    path("programmes/", views.ProgrammeListView.as_view(), name="programme_list"),
    path("programmes/add/", views.ProgrammeCreateView.as_view(), name="programme_add"),
    path("programmes/<int:pk>/", views.ProgrammeDetailView.as_view(), name="programme_detail"),
    path("programmes/<int:pk>/edit/", views.ProgrammeUpdateView.as_view(), name="programme_edit"),
    path("reports/", views.ReportsHomeView.as_view(), name="reports"),
    path("reports/income-statement/", views.IncomeStatementView.as_view(), name="income_statement"),
    path("reports/fund-balances/", views.FundBalanceView.as_view(), name="fund_balances"),
    path("reports/cash-book/", views.CashBookView.as_view(), name="cash_book"),
    path("reports/tithes/", views.TitheReportView.as_view(), name="tithe_report"),
    path("reports/giving/<int:member_pk>/", views.GivingStatementView.as_view(), name="giving_statement"),
]
