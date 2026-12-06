from decimal import Decimal

from django import template
from django.contrib.humanize.templatetags.humanize import intcomma

from ..models import ChurchSettings

register = template.Library()


@register.filter
def money(value):
    """Formats a number as church currency, e.g. GH₵ 1,250.00."""
    if value in (None, ""):
        value = Decimal("0")
    symbol = ChurchSettings.load().currency_symbol
    value = Decimal(value).quantize(Decimal("0.01"))
    sign = "-" if value < 0 else ""
    return f"{sign}{symbol} {intcomma(f'{abs(value):.2f}')}"


@register.simple_tag(takes_context=True)
def query_with(context, **kwargs):
    """Keeps current filters in links while changing one parameter (e.g. page)."""
    params = context["request"].GET.copy()
    for key, value in kwargs.items():
        params[key] = value
    return params.urlencode()


@register.filter
def subtract(value, arg):
    return (value or 0) - (arg or 0)


@register.filter
def budget_total(budget, kind):
    return budget.total(kind)
