from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import DatabaseError, connection, transaction
from django.db.models import Max
from django.http import FileResponse, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import resolve, reverse
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from . import forms, evidence
from .key_limits import check_key
from .models import Evidence
from django.views.decorators.debug import sensitive_post_parameters
from .csv_engine import CSVValidationError
from .models import Epic, Project, Requirement, Sprint, TestCase, TestRun, TestStep
from .services import bump_definition, copy_test_case, create_run, finalize_run, move_step, requirement_counts


def project_requirements(project):
    return Requirement.objects.filter(epic__project=project).select_related("epic")


def saved(request, destination, parent=None):
    # Standard POST redirects still work when JavaScript is disabled.
    if request.headers.get("X-DataCheck-Save") == "1":
        return JsonResponse({"destination": destination, "parent": parent or destination})
    return redirect(destination)


def form_page(request, form, title, *, project=None, cancel_url="/", subtitle="", save_label="Save"):
    back_label = {
        "dashboard": "All Projects", "project_detail": "Project",
        "requirement_detail": "Requirement", "test_detail": "Test Case",
        "test_list": "Test Cases", "sprint_list": "Sprints", "sprint_detail": "Sprint Board",
    }[resolve(cancel_url).url_name]
    return render(request, "core/form.html", {"back_label": back_label, "form": form, "title": title, "project": project,
        "cancel_url": cancel_url, "subtitle": subtitle, "save_label": save_label})


@require_GET
def health(request):
    return JsonResponse({"status": "ok", "application": "DataCheck"})


@require_GET
def ready(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError:
        return JsonResponse({"status": "not_ready"}, status=503)
    return JsonResponse({"status": "ready"})


@require_GET
def dashboard(request):
    projects = list(Project.objects.all())
    for project in projects:
        project.summary = requirement_counts(project_requirements(project))
    runs = TestRun.objects.select_related("test_case__requirement__epic__project").filter(state=TestRun.State.FINAL)[:6]
    return render(request, "core/dashboard.html", {"projects": projects, "recent_runs": runs})


@require_http_methods(["GET", "POST"])
def project_create(request):
    form = forms.ProjectForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        project = form.save()
        messages.success(request, "Project created. Add an epic to define your first requirement.")
        return saved(request, reverse("project_detail", args=[project.pk]), reverse("dashboard"))
    return form_page(request, form, "New project", subtitle="Start with a data delivery and define what acceptable data looks like.")


@require_http_methods(["GET", "POST"])
def project_edit(request, pk):
    project = get_object_or_404(Project, pk=pk)
    form = forms.ProjectForm(request.POST or None, instance=project)
    if request.method == "POST" and form.is_valid():
        form.save(commit=False).save(update_fields=["name", "description"])
        return saved(request, reverse("project_detail", args=[project.pk]), None)
    return form_page(request, form, "Edit project", project=project, cancel_url=reverse("project_detail", args=[pk]))



@require_GET
def project_detail(request, pk):
    project = get_object_or_404(Project, pk=pk)
    requirements = project_requirements(project)
    counts = requirement_counts(requirements)
    query = request.GET.get("q", "").strip()
    epic_id = request.GET.get("epic", "")
    status = request.GET.get("status", "")
    if query:
        requirements = requirements.filter(title__icontains=query)
    if epic_id.isdigit():
        requirements = requirements.filter(epic_id=epic_id)
    requirements = list(requirements)
    if status in {"WAITING", "FAILED", "VERIFIED"}:
        requirements = [r for r in requirements if r.current_status == status]
    return render(request, "core/project.html", {"project": project, "requirements": requirements,
        "epics": project.epics.all(), "counts": counts, "q": query, "selected_epic": epic_id,
        "selected_status": status, "board_url": reverse("project_board", args=[pk])})


@require_http_methods(["GET", "POST"])
def epic_edit(request, project_pk=None, pk=None):
    epic = get_object_or_404(Epic.objects.select_related("project"), pk=pk) if pk else None
    project = epic.project if epic else get_object_or_404(Project, pk=project_pk)
    form = forms.EpicForm(request.POST or None, instance=epic)
    if request.method == "POST" and form.is_valid():
        item = form.save(commit=False)
        item.project = project
        item.save()
        return saved(request, reverse("project_detail", args=[project.pk]), None)
    return form_page(request, form, "Edit epic" if epic else "New epic", project=project,
        cancel_url=reverse("project_detail", args=[project.pk]))



@require_http_methods(["GET", "POST"])
def requirement_edit(request, project_pk=None, pk=None):
    requirement = get_object_or_404(Requirement.objects.select_related("epic__project"), pk=pk) if pk else None
    project = requirement.epic.project if requirement else get_object_or_404(Project, pk=project_pk)
    form = forms.RequirementForm(request.POST or None, instance=requirement, project=project)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            item = form.save()
            if requirement and form.changed_data:
                for test in item.test_cases.all():
                    bump_definition(test)
        return saved(request, reverse("requirement_detail", args=[item.pk]), reverse("project_detail", args=[project.pk]))
    return form_page(request, form, "Edit requirement" if requirement else "New requirement", project=project,
        cancel_url=reverse("requirement_detail", args=[pk]) if pk else reverse("project_detail", args=[project.pk]), subtitle="Use measurable acceptance criteria for the data delivery.")


@require_GET
def requirement_detail(request, pk):
    requirement = get_object_or_404(Requirement.objects.select_related("epic__project"), pk=pk)
    return render(request, "core/requirement.html", {"requirement": requirement, "project": requirement.epic.project,
        "tests": requirement.active_tests})


@require_GET
def sprint_list(request, project_pk):
    project = get_object_or_404(Project, pk=project_pk)
    return render(request, "core/sprints.html", {"project": project, "sprints": project.sprints.all()})


@require_http_methods(["GET", "POST"])
def sprint_edit(request, project_pk=None, pk=None):
    sprint = get_object_or_404(Sprint.objects.select_related("project"), pk=pk) if pk else None
    project = sprint.project if sprint else get_object_or_404(Project, pk=project_pk)
    form = forms.SprintForm(request.POST or None, instance=sprint, project=project)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            item = form.save(commit=False)
            item.project = project
            item.save()
            form.save_m2m()
        return saved(request, reverse("sprint_detail", args=[item.pk]), reverse("sprint_list", args=[project.pk]))
    return form_page(request, form, "Edit sprint" if sprint else "New sprint", project=project,
        cancel_url=reverse("sprint_detail", args=[pk]) if pk else reverse("sprint_list", args=[project.pk]), subtitle="Plan a work period and select its requirements.")


@require_GET
def sprint_detail(request, pk):
    sprint = get_object_or_404(Sprint.objects.select_related("project"), pk=pk)
    requirements = list(sprint.active_requirements.select_related("epic"))
    return render(request, "core/sprint.html", {"sprint": sprint, "project": sprint.project,
        "requirements": requirements, "counts": requirement_counts(requirements), "board_url": reverse("sprint_board", args=[pk])})


@require_GET
def test_list(request, project_pk):
    project = get_object_or_404(Project, pk=project_pk)
    tests = TestCase.objects.filter(requirement__epic__project=project).select_related("requirement")
    query = request.GET.get("q", "").strip()
    if query:
        tests = tests.filter(title__icontains=query)
    return render(request, "core/tests.html", {"project": project, "tests": tests, "q": query})


@require_http_methods(["GET", "POST"])
def test_edit(request, project_pk=None, pk=None):
    test = get_object_or_404(TestCase.objects.select_related("requirement__epic__project"), pk=pk) if pk else None
    project = test.requirement.epic.project if test else get_object_or_404(Project, pk=project_pk)
    initial = {}
    requirement_pk = request.GET.get("requirement", "")
    cancel_url = reverse("test_detail", args=[pk]) if pk else reverse("test_list", args=[project.pk])
    if not test and requirement_pk.isascii() and requirement_pk.isdigit() and len(requirement_pk) <= 18:
        if project_requirements(project).filter(pk=requirement_pk).exists():
            initial["requirement"] = requirement_pk
            cancel_url = reverse("requirement_detail", args=[requirement_pk])
    form = forms.TestCaseForm(request.POST or None, instance=test, project=project, initial=initial)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            item = form.save()
            if test and form.changed_data:
                bump_definition(item)
        return saved(request, reverse("test_detail", args=[item.pk]), reverse("requirement_detail", args=[item.requirement_id]))
    return form_page(request, form, "Edit test case" if test else "New test case", project=project,
        cancel_url=cancel_url)


@require_GET
def test_detail(request, pk):
    test = get_object_or_404(TestCase.objects.select_related("requirement__epic__project"), pk=pk)
    runs = test.runs.all()
    if not request.is_editor:
        runs = runs.filter(state=TestRun.State.FINAL)
    return render(request, "core/test.html", {"test": test, "project": test.requirement.epic.project,
        "steps": test.steps.all(), "runs": runs[:10]})


@require_POST
def test_copy(request, pk):
    test = get_object_or_404(TestCase.objects.select_related("requirement__epic__project"), pk=pk)
    copied = copy_test_case(test)
    messages.success(request, "Test copied with independent steps. Previous runs were not copied.")
    return redirect("test_detail", pk=copied.pk)


@require_http_methods(["GET", "POST"])
def step_edit(request, test_pk=None, pk=None):
    step = get_object_or_404(TestStep.objects.select_related("test_case__requirement__epic__project"), pk=pk) if pk else None
    test = step.test_case if step else get_object_or_404(TestCase.objects.select_related("requirement__epic__project"), pk=test_pk)
    project = test.requirement.epic.project
    if not step:
        position = (test.steps.aggregate(value=Max("position"))["value"] or 0) + 1
        step = TestStep(test_case=test, position=position)
    form = forms.TestStepForm(request.POST or None, instance=step)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            TestCase.objects.select_for_update().get(pk=test.pk)
            if not pk:
                form.instance.position = (test.steps.aggregate(value=Max("position"))["value"] or 0) + 1
            form.save()
            if form.changed_data:
                bump_definition(test)
        return saved(request, reverse("test_detail", args=[test.pk]), None)
    return form_page(request, form, "Edit test step" if pk else "New test step", project=project,
        cancel_url=reverse("test_detail", args=[test.pk]), subtitle="A changed test definition requires a fresh run. Previous results remain in history.")


@require_POST
def step_move(request, pk):
    step = get_object_or_404(TestStep.objects.select_related("test_case__requirement__epic__project"), pk=pk)
    direction = request.POST.get("direction", "")
    if direction not in {"up", "down"}:
        return HttpResponse("Invalid direction.", status=400)
    move_step(step, direction)
    return redirect("test_detail", pk=step.test_case_id)


@require_POST
def step_delete(request, pk):
    step = get_object_or_404(TestStep.objects.select_related("test_case__requirement__epic__project"), pk=pk)
    return redirect("trash_change", kind="step", pk=pk, action="move")


@require_http_methods(["GET", "POST"])
def run_create(request, pk):
    test = get_object_or_404(TestCase.objects.select_related("requirement__epic__project"), pk=pk)
    project = test.requirement.epic.project
    form = (
        forms.CSVUploadForm(request.POST, request.FILES)
        if request.method == "POST"
        else forms.CSVUploadForm()
    )
    if request.method == "POST" and form.is_valid():
        try:
            run = create_run(test, form.cleaned_data["file"])
            return redirect("run_review", pk=run.pk)
        except (CSVValidationError, ValidationError) as exc:
            form.add_error(None, exc if isinstance(exc, ValidationError) else str(exc))
    return render(request, "core/upload.html", {"form": form, "test": test, "project": project})


@require_http_methods(["GET", "POST"])
@sensitive_post_parameters("evidence_key")
def run_review(request, pk):
    run = get_object_or_404(TestRun.objects.select_related("test_case__requirement__epic__project"), pk=pk)
    project = run.test_case.requirement.epic.project
    if run.state == TestRun.State.CANCELLED:
        return HttpResponse("Cancelled draft. Restore it from Run history.", status=409)
    if run.state == TestRun.State.FINAL:
        if request.method == "POST":
            return HttpResponse("Saved runs are immutable. Create a new run.", status=409)
        return redirect("run_detail", pk=pk)
    form = forms.RunReviewForm(request.POST or None, run=run)
    if request.method == "POST" and form.is_valid():
        try:
            files = evidence.attachments(request, run)
            with transaction.atomic():
                finalize_run(run, form.decisions())
                Evidence.objects.bulk_create(files)
            messages.success(request, "Results saved. Requirement and sprint statuses have been updated.")
            return saved(request, reverse("run_detail", args=[pk]), reverse("test_detail", args=[run.test_case_id]))
        except ValidationError as exc:
            form.add_error(None, exc)
    response = render(request, "core/review.html", {"run": run, "project": project, "form": form, "cards": form.cards(), "uploads_enabled": bool(settings.EVIDENCE_KEY)})
    if getattr(request, "key_wait", 0):
        response.status_code = 429
        response["Retry-After"] = str(request.key_wait)
    return response


@require_GET
def run_detail(request, pk):
    run = get_object_or_404(TestRun.objects.select_related("test_case__requirement__epic__project"), pk=pk)
    if run.state != TestRun.State.FINAL:
        if not request.is_editor:
            from django.http import Http404
            raise Http404
        return redirect("run_review", pk=pk)
    return render(request, "core/run.html", {"run": run, "project": run.test_case.requirement.epic.project,
        "results": run.step_results.all()})


@require_GET
def history(request, project_pk):
    project = get_object_or_404(Project, pk=project_pk)
    runs = TestRun.objects.filter(test_case__requirement__epic__project=project).select_related("test_case")
    if not request.is_editor:
        runs = runs.filter(state=TestRun.State.FINAL)
    return render(request, "core/history.html", {"project": project, "runs": runs})


def board_payload(requirements):
    requirements = list(requirements)
    return {"counts": requirement_counts(requirements), "requirements": [{"id": r.pk, "status": r.current_status} for r in requirements]}


@require_GET
def project_board(request, pk):
    project = get_object_or_404(Project, pk=pk)
    response = JsonResponse(board_payload(project_requirements(project)))
    response["Cache-Control"] = "no-store"
    return response


@require_GET
def sprint_board(request, pk):
    sprint = get_object_or_404(Sprint, pk=pk)
    response = JsonResponse(board_payload(sprint.active_requirements))
    response["Cache-Control"] = "no-store"
    return response


@require_GET
def sample_download(request, name):
    if name not in {"invalid_products.csv", "valid_products.csv", "non_numeric_prices.csv"}:
        return HttpResponse("Sample not found.", status=404)
    return FileResponse((Path(settings.BASE_DIR) / "samples" / name).open("rb"), as_attachment=True, filename=name, content_type="text/csv")



@require_POST
@sensitive_post_parameters("evidence_key")
def download_evidence(request, pk):
    error, wait = check_key(request, "evidence")
    if error:
        response = HttpResponse(error, status=429 if wait else 403, content_type="text/plain")
        if wait:
            response["Retry-After"] = str(wait)
            response.write(f" Retry in {wait} seconds.")
        return response
    item = get_object_or_404(Evidence, result_id=pk, result__run__state=TestRun.State.FINAL)
    from django.utils.http import content_disposition_header
    response = HttpResponse(bytes(item.data), content_type="application/octet-stream")
    response["Content-Disposition"] = content_disposition_header(True, item.name)
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    return response



@require_POST
@transaction.atomic
def draft_state(request, pk):
    run = get_object_or_404(TestRun.objects.select_for_update(), pk=pk)
    test = run.test_case
    project = test.requirement.epic.project
    if run.state == TestRun.State.FINAL:
        return HttpResponse("Saved results cannot be cancelled.", status=409)
    action = request.POST.get("action")
    if action not in ("cancel", "restore"):
        return HttpResponse("Invalid action.", status=400)
    run.state = TestRun.State.CANCELLED if action == "cancel" else TestRun.State.DRAFT
    run.save(update_fields=["state"])
    if action == "restore":
        return redirect("run_review", pk=pk)
    messages.success(request, "Draft cancelled. Restore it from Run history.")
    return redirect("history", project_pk=project.pk)
