"""One deadline per explicitly trashed record. Children follow the parent."""
from datetime import timedelta
from django.contrib import messages
from django.core import signing
from django.db import transaction
from django.db.models import Max
from django.http import HttpResponse, JsonResponse
from django.urls import reverse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from .models import KeyAttempts
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods
from .models import Project, Epic, Requirement, Sprint, TestCase, TestStep, TestRun, Evidence
from .services import bump_definition

RETENTION = timedelta(days=15)
KINDS = {
    "project": (Project, "Project", "All epics, requirements, sprints, tests, runs and evidence in this project."),
    "epic": (Epic, "Epic", "Its requirements, tests, runs and evidence."),
    "requirement": (Requirement, "Requirement", "Its tests, runs, evidence and sprint memberships."),
    "sprint": (Sprint, "Sprint", "Only the sprint and its memberships. Requirements and test history stay intact."),
    "test": (TestCase, "Test Case", "All steps, runs and evidence for this test."),
    "step": (TestStep, "Test Step", "Only this step. The test will need a new run. Saved snapshots stay intact."),
    "run": (TestRun, "Test Run", "All recorded results and evidence for this run. Current status may change."),
    "evidence": (Evidence, "Evidence", "Only this attachment. The saved QA result stays intact."),
}


def describe(obj):
    if isinstance(obj, TestStep):
        return f"TC-{obj.test_case_id} · {obj.instruction}"
    if isinstance(obj, TestRun):
        return f"Run #{obj.pk} · {obj.test_title}"
    if isinstance(obj, Evidence):
        return f"Run #{obj.result.run_id} · {obj.name}"
    return str(obj)


def purge_expired():
    KeyAttempts.objects.filter(updated__lt=timezone.now()-timedelta(days=30)).delete()
    cutoff = timezone.now() - RETENTION
    for model, _, _ in KINDS.values():
        expired = model.all_objects.filter(trashed_at__lte=cutoff)
        for pk in expired.values_list("pk", flat=True):
            with transaction.atomic():
                # Recheck under lock so a restored record cannot be purged.
                item = expired.select_for_update().filter(pk=pk).first()
                if item:
                    item.delete()


def available(model, deleted):
    if not deleted:
        return model.objects.all()
    parents = {path + "trashed_at__isnull": True for path in model.trash_paths if path}
    return model.all_objects.filter(trashed_at__isnull=False, **parents)


@require_GET
def trash_list(request):
    rows = []
    labels = {model: label for model, label, _ in KINDS.values()}
    for kind, (model, label, _) in KINDS.items():
        # List every explicit deletion, even when its parent was deleted later.
        paths = [path[:-2] for path in model.trash_paths if path]
        items = model.all_objects.filter(trashed_at__isnull=False)
        if paths:
            items = items.select_related(*paths)
        if model == Evidence:
            items = items.defer("data")
        for item in items:
            # Paths run from the immediate owner to the root. Restore the root first.
            blocked_by = None
            for path in reversed(paths):
                owner = item
                for field in path.split("__"):
                    owner = getattr(owner, field)
                if owner.trashed_at is not None:
                    blocked_by = f"{labels[type(owner)]} #{owner.pk}"
                    break
            deadline = item.trashed_at + RETENTION
            rows.append(dict(kind=kind, label=label, name=describe(item), pk=item.pk,
                             blocked_by=blocked_by, deleted_on=item.trashed_at, deadline=deadline, expired=deadline <= timezone.now()))
    return render(request, "core/trash.html", {"rows": sorted(rows, key=lambda row: row["deadline"])})


@never_cache
@require_http_methods(["GET", "POST"])
@transaction.atomic
def change(request, kind, pk, action):
    if kind not in KINDS or action not in ("move", "restore", "purge"):
        return HttpResponse("Unknown action.", status=404)
    model, label, scope = KINDS[kind]
    restoring = action == "restore"
    permanent = action == "purge"
    items = available(model, restoring or permanent)
    if request.method == "POST":
        items = items.select_for_update()
    item = get_object_or_404(items, pk=pk)
    if (restoring or permanent) and item.trashed_at + RETENTION <= timezone.now():
        return HttpResponse("The 15-day recovery period has ended.", status=410)
    if restoring or permanent:
        back = reverse("trash")
    elif kind == "epic":
        back = reverse("project_detail", args=[item.project_id])
    elif kind == "step":
        back = reverse("test_detail", args=[item.test_case_id])
    elif kind == "run":
        back = reverse("history", args=[item.test_case.requirement.epic.project_id])
    elif kind == "evidence":
        back = reverse("run_detail", args=[item.result.run_id])
    else:
        back = reverse(kind + "_detail", args=[pk])
    context = {"back": back, "item_id": pk, "label": label, "name": describe(item), "scope": scope, "restoring": restoring}
    context.update(action=action, permanent=permanent)
    if permanent:
        # Bind irreversible confirmation to this specific deletion, even across restores.
        identity = [kind, pk, item.trashed_at.isoformat()]
        context["ticket"] = signing.dumps(identity, salt="trash.purge")
    dialog = request.headers.get("X-Item-Dialog") == "1"
    template = "core/partials/item_confirmation.html" if dialog else "core/trash_confirm.html"
    if request.method == "GET":
        return render(request, template, context)
    if request.POST.get("confirm") != action:
        return HttpResponse("Confirmation required.", status=400)
    if permanent:
        try:
            confirmed = signing.loads(request.POST.get("ticket", ""), salt="trash.purge", max_age=900)
        except signing.BadSignature:
            confirmed = None
        if confirmed != identity:
            return HttpResponse("Reopen the confirmation to continue.", status=409)
        item.delete()
        messages.success(request, f"{label} permanently deleted.")
    else:
        fields = ["trashed_at"]
        if model == TestStep:
            test = TestCase.objects.select_for_update().get(pk=item.test_case_id)
            if restoring and test.steps.filter(position=item.position).exists():
                item.position = test.steps.aggregate(last=Max("position"))["last"] + 1
                fields.append("position")
            bump_definition(test)
        item.trashed_at = None if restoring else timezone.now()
        item.save(update_fields=fields)
        messages.success(request, f"{label} restored." if restoring else
                         f"{label} moved to Recently Deleted. Restore within 15 days.")
    if dialog:
        return JsonResponse({"destination": reverse("trash")})
    return redirect("trash")
