from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def url_replace(context, **kwargs):
    """Preserve current filter query parameters when changing pages."""
    query = context["request"].GET.copy()
    for key, value in kwargs.items():
        query[key] = value
    return query.urlencode()


@register.filter
def star_range(value):
    try:
        return range(int(round(float(value))))
    except (ValueError, TypeError):
        return range(0)
