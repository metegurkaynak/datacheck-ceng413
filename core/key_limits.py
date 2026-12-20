from datetime import timedelta
from math import ceil
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from .models import KeyAttempts

MINUTES = (1, 5, 15, 30, 60, 120, 240, 480)


def bucket(request):
    # Django validates the browser's CSRF cookie before protected POSTs.
    # The session fallback also covers clients running without CSRF middleware.
    client = request.COOKIES.get(settings.CSRF_COOKIE_NAME)
    if not client:
        if not request.session.session_key:
            request.session.create()
        client = request.session.session_key
    return salted_hmac("team-key.editor", client, algorithm="sha256").hexdigest()


def seconds(until):
    return max(0, ceil((until - timezone.now()).total_seconds())) if until else 0


@transaction.atomic
def check_key(request):
    expected = settings.EDITOR_KEY
    if not expected:
        return "Editor Key is not configured.", 0
    row, _ = KeyAttempts.objects.select_for_update().get_or_create(pk=bucket(request))
    wait = seconds(row.until)
    if wait:
        return "Too many incorrect attempts.", wait
    supplied = request.POST.get("editor_key", "")
    if not supplied:
        return "Enter the Editor Key.", 0
    if constant_time_compare(supplied, expected):
        row.delete()
        return "", 0
    row.failures += 1
    if row.failures == 5:
        wait = MINUTES[row.level] * 60
        row.level = min(row.level + 1, len(MINUTES) - 1)
        row.failures = 0
        row.until = timezone.now() + timedelta(seconds=wait)
    row.save()
    if wait:
        return "Too many incorrect attempts.", wait
    left = 5 - row.failures
    return f"Invalid Editor Key. {left} attempt{'s' if left != 1 else ''} left.", 0
