from django import template

register = template.Library()


@register.filter
def status_label(value):
    return {"PASSED": "Passed", "VERIFIED": "Verified", "FAILED": "Failed", "NOT_RUN": "Not run", "WAITING": "Waiting for tests"}.get(str(value), str(value))


@register.filter
def status_class(value):
    return "passed" if value in {"PASSED", "VERIFIED"} else "failed" if value == "FAILED" else "waiting"
