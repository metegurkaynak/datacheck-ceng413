"""Workspace-wide editing grant. Unknown routes require an editor by default."""
from time import time

from django.conf import settings
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import redirect
from django.utils.cache import add_never_cache_headers
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.deprecation import MiddlewareMixin
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from .key_limits import check_key

IDLE_SECONDS = 30 * 60
PUBLIC = frozenset({
    "dashboard", "project_detail", "requirement_detail", "sprint_list", "sprint_detail",
    "test_list", "test_detail", "history", "run_detail", "sample_download",
    "project_board", "sprint_board",
})
BACKGROUND = {"project_board", "sprint_board", "editor_status"}


def signature():
    return salted_hmac("datacheck.editor", settings.EDITOR_KEY, algorithm="sha256").hexdigest()


def active(request):
    session = request.session
    return bool(settings.EDITOR_KEY and session.get("editor_until", 0) > time()
                and constant_time_compare(session.get("editor_grant", ""), signature()))


def touch(request):
    request.session["editor_until"] = time() + IDLE_SECONDS


class AccessMiddleware(MiddlewareMixin):
    def process_view(self, request, view_func, view_args, view_kwargs):
        name = request.resolver_match.url_name
        if name in {"health", "ready"}:
            return None
        request.is_editor = active(request)
        request.editor_configured = bool(settings.EDITOR_KEY)
        if request.is_editor:
            if name not in BACKGROUND and name not in {"unlock", "lock"}:
                touch(request)
            return None
        if name in {"unlock", "lock", "editor_status"}:
            return None
        if name in PUBLIC and request.method in {"GET", "HEAD"}:
            return None
        return HttpResponseForbidden("Editor access is required. Go to All Projects and select Editor Access.")

    def process_response(self, request, response):
        if hasattr(request, "is_editor"):
            add_never_cache_headers(response)
        return response


@require_POST
@sensitive_post_parameters("editor_key")
def unlock(request):
    error, wait = check_key(request, "editor")
    if error:
        response = JsonResponse({"error": error}, status=429 if wait else 403)
        if wait:
            response["Retry-After"] = str(wait)
        return response
    request.session.cycle_key()
    request.session["editor_grant"] = signature()
    request.session.set_expiry(0)
    touch(request)
    return JsonResponse({"editor": True})


@require_POST
def lock(request):
    request.session.flush()
    return redirect("dashboard")


@require_POST
def editor_status(request):
    if request.is_editor and request.POST.get("activity") == "1":
        touch(request)
    return JsonResponse({"editor": request.is_editor,
                         "seconds": max(0, int(request.session["editor_until"] - time())) if request.is_editor else 0})
