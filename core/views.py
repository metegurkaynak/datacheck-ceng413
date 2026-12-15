from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, connection, transaction
from django.db.models import Max
from django.http import FileResponse, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from . import forms
from .csv_engine import CSVValidationError
from .models import Epic, Project, Requirement, Sprint, TestCase, TestRun, TestStep
from .services import bump_definition, copy_test_case, create_run, finalize_run, move_step, requirement_counts


def ensure_writable(project, epic=None):
    if project.is_archived or (epic and epic.is_archived):
        raise PermissionDenied("Archived projects and epics are read-only. Restore them before editing.")


def project_requirements(project):
    return Requirement.objects.filter(epic__project=project, epic__is_archived=False).select_related("epic")


def form_page(request, form, title, *, project=None, cancel_url="/", subtitle="", save_label="Save"):
    return render(request, "core/form.html", {"form": form, "title": title, "project": project,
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
    archived = request.GET.get("archived") == "1"
    projects = list(Project.objects.filter(is_archived=archived))
    for project in projects:
        project.summary = requirement_counts(project_requirements(project))
    runs = TestRun.objects.select_related("test_case__requirement__epic__project").filter(state=TestRun.State.FINAL)[:6]
    return render(request, "core/dashboard.html", {"projects": projects, "recent_runs": runs, "archived": archived})


@require_http_methods(["GET", "POST"])
def project_create(request):
    form = forms.ProjectForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        project = form.save()
        messages.success(request, "Project created. Add an epic to define your first requirement.")
        return redirect("project_detail", pk=project.pk)
    return form_page(request, form, "New project", subtitle="Start with a data delivery and define what acceptable data looks like.")


@require_http_methods(["GET", "POST"])
def project_edit(request, pk):
    project = get_object_or_404(Project, pk=pk)
    ensure_writable(project)
    form = forms.ProjectForm(request.POST or None, instance=project)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("project_detail", pk=project.pk)
    return form_page(request, form, "Edit project", project=project, cancel_url=reverse("project_detail", args=[pk]))


@require_POST
def project_archive(request, pk):
    project = get_object_or_404(Project, pk=pk)
    project.is_archived = not project.is_archived
    project.save(update_fields=["is_archived"])
    messages.success(request, "Project archived." if project.is_archived else "Project restored.")
    return redirect("project_detail", pk=pk)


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
    ensure_writable(project, epic)
    form = forms.EpicForm(request.POST or None, instance=epic)
    if request.method == "POST" and form.is_valid():
        item = form.save(commit=False)
        item.project = project
        item.save()
        return redirect("project_detail", pk=project.pk)
    return form_page(request, form, "Edit epic" if epic else "New epic", project=project,
        cancel_url=reverse("project_detail", args=[project.pk]))


@require_POST
def epic_archive(request, pk):
    epic = get_object_or_404(Epic.objects.select_related("project"), pk=pk)
    ensure_writable(epic.project)
    epic.is_archived = not epic.is_archived
    epic.save(update_fields=["is_archived"])
    return redirect("project_detail", pk=epic.project_id)


@require_http_methods(["GET", "POST"])
def requirement_edit(request, project_pk=None, pk=None):
    requirement = get_object_or_404(Requirement.objects.select_related("epic__project"), pk=pk) if pk else None
    project = requirement.epic.project if requirement else get_object_or_404(Project, pk=project_pk)
    ensure_writable(project, requirement.epic if requirement else None)
    form = forms.RequirementForm(request.POST or None, instance=requirement, project=project)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            item = form.save()
            if requirement and form.changed_data:
                for test in item.test_cases.all():
                    bump_definition(test)
        return redirect("requirement_detail", pk=item.pk)
    return form_page(request, form, "Edit requirement" if requirement else "New requirement", project=project,
        cancel_url=reverse("project_detail", args=[project.pk]), subtitle="Use measurable acceptance criteria for the data delivery.")


@require_GET
def requirement_detail(request, pk):
    requirement = get_object_or_404(Requirement.objects.select_related("epic__project"), pk=pk)
    return render(request, "core/requirement.html", {"requirement": requirement, "project": requirement.epic.project,
        "tests": requirement.test_cases.all()})


@require_GET
def sprint_list(request, project_pk):
    project = get_object_or_404(Project, pk=project_pk)
    return render(request, "core/sprints.html", {"project": project, "sprints": project.sprints.all()})


@require_http_methods(["GET", "POST"])
def sprint_edit(request, project_pk=None, pk=None):
    sprint = get_object_or_404(Sprint.objects.select_related("project"), pk=pk) if pk else None
    project = sprint.project if sprint else get_object_or_404(Project, pk=project_pk)
    ensure_writable(project)
    form = forms.SprintForm(request.POST or None, instance=sprint, project=project)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            item = form.save(commit=False)
            item.project = project
            item.save()
            form.save_m2m()
        return redirect("sprint_detail", pk=item.pk)
    return form_page(request, form, "Edit sprint" if sprint else "New sprint", project=project,
        cancel_url=reverse("sprint_list", args=[project.pk]), subtitle="Plan a work period and select its requirements.")


@require_GET
def sprint_detail(request, pk):
    sprint = get_object_or_404(Sprint.objects.select_related("project"), pk=pk)
    requirements = list(sprint.requirements.filter(epic__is_archived=False).select_related("epic"))
    return render(request, "core/sprint.html", {"sprint": sprint, "project": sprint.project,
        "requirements": requirements, "counts": requirement_counts(requirements), "board_url": reverse("sprint_board", args=[pk])})


@require_GET
def test_list(request, project_pk):
    project = get_object_or_404(Project, pk=project_pk)
    tests = TestCase.objects.filter(requirement__epic__project=project, requirement__epic__is_archived=False).select_related("requirement")
    query = request.GET.get("q", "").strip()
    if query:
        tests = tests.filter(title__icontains=query)
    return render(request, "core/tests.html", {"project": project, "tests": tests, "q": query})


@require_http_methods(["GET", "POST"])
def test_edit(request, project_pk=None, pk=None):
    test = get_object_or_404(TestCase.objects.select_related("requirement__epic__project"), pk=pk) if pk else None
    project = test.requirement.epic.project if test else get_object_or_404(Project, pk=project_pk)
    ensure_writable(project, test.requirement.epic if test else None)
    initial = {}
    requirement_pk = request.GET.get("requirement", "")
    if not test and requirement_pk.isdigit():
        initial["requirement"] = requirement_pk
    form = forms.TestCaseForm(request.POST or None, instance=test, project=project, initial=initial)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            item = form.save()
            if test and form.changed_data:
                bump_definition(item)
        return redirect("test_detail", pk=item.pk)
    return form_page(request, form, "Edit test case" if test else "New test case", project=project,
        cancel_url=reverse("test_list", args=[project.pk]))


@require_GET
def test_detail(request, pk):
    test = get_object_or_404(TestCase.objects.select_related("requirement__epic__project"), pk=pk)
    return render(request, "core/test.html", {"test": test, "project": test.requirement.epic.project,
        "steps": test.steps.all(), "runs": test.runs.all()[:10]})


@require_POST
def test_copy(request, pk):
    test = get_object_or_404(TestCase.objects.select_related("requirement__epic__project"), pk=pk)
    ensure_writable(test.requirement.epic.project, test.requirement.epic)
    copied = copy_test_case(test)
    messages.success(request, "Test copied with independent steps. Previous runs were not copied.")
    return redirect("test_detail", pk=copied.pk)


@require_http_methods(["GET", "POST"])
def step_edit(request, test_pk=None, pk=None):
    step = get_object_or_404(TestStep.objects.select_related("test_case__requirement__epic__project"), pk=pk) if pk else None
    test = step.test_case if step else get_object_or_404(TestCase.objects.select_related("requirement__epic__project"), pk=test_pk)
    project = test.requirement.epic.project
    ensure_writable(project, test.requirement.epic)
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
        return redirect("test_detail", pk=test.pk)
    return form_page(request, form, "Edit test step" if pk else "New test step", project=project,
        cancel_url=reverse("test_detail", args=[test.pk]), subtitle="A changed test definition requires a fresh run. Previous results remain in history.")


@require_POST
def step_move(request, pk):
    step = get_object_or_404(TestStep.objects.select_related("test_case__requirement__epic__project"), pk=pk)
    ensure_writable(step.test_case.requirement.epic.project, step.test_case.requirement.epic)
    direction = request.POST.get("direction", "")
    if direction not in {"up", "down"}:
        return HttpResponse("Invalid direction.", status=400)
    move_step(step, direction)
    return redirect("test_detail", pk=step.test_case_id)


@require_POST
def step_delete(request, pk):
    step = get_object_or_404(TestStep.objects.select_related("test_case__requirement__epic__project"), pk=pk)
    ensure_writable(step.test_case.requirement.epic.project, step.test_case.requirement.epic)
    test = step.test_case
    with transaction.atomic():
        TestCase.objects.select_for_update().get(pk=test.pk)
        step.delete()
        bump_definition(test)
    return redirect("test_detail", pk=test.pk)


@require_http_methods(["GET", "POST"])
def run_create(request, pk):
    test = get_object_or_404(TestCase.objects.select_related("requirement__epic__project"), pk=pk)
    project = test.requirement.epic.project
    ensure_writable(project, test.requirement.epic)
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
def run_review(request, pk):
    run = get_object_or_404(TestRun.objects.select_related("test_case__requirement__epic__project"), pk=pk)
    project = run.test_case.requirement.epic.project
    if run.state == TestRun.State.FINAL:
        if request.method == "POST":
            return HttpResponse("Saved runs are immutable. Create a new run.", status=409)
        return redirect("run_detail", pk=pk)
    ensure_writable(project, run.test_case.requirement.epic)
    form = forms.RunReviewForm(request.POST or None, run=run)
    if request.method == "POST" and form.is_valid():
        try:
            finalize_run(run, form.decisions())
            messages.success(request, "Results saved. Requirement and sprint statuses have been updated.")
            return redirect("run_detail", pk=pk)
        except ValidationError as exc:
            form.add_error(None, exc)
    return render(request, "core/review.html", {"run": run, "project": project, "form": form, "cards": form.cards()})


@require_GET
def run_detail(request, pk):
    run = get_object_or_404(TestRun.objects.select_related("test_case__requirement__epic__project"), pk=pk)
    if run.state != TestRun.State.FINAL:
        return redirect("run_review", pk=pk)
    return render(request, "core/run.html", {"run": run, "project": run.test_case.requirement.epic.project,
        "results": run.step_results.all()})


@require_GET
def history(request, project_pk):
    project = get_object_or_404(Project, pk=project_pk)
    runs = TestRun.objects.filter(test_case__requirement__epic__project=project).select_related("test_case")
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
    response = JsonResponse(board_payload(sprint.requirements.filter(epic__is_archived=False)))
    response["Cache-Control"] = "no-store"
    return response


@require_GET
def sample_download(request, name):
    if name not in {"invalid_products.csv", "valid_products.csv", "non_numeric_prices.csv"}:
        return HttpResponse("Sample not found.", status=404)
    return FileResponse((Path(settings.BASE_DIR) / "samples" / name).open("rb"), as_attachment=True, filename=name, content_type="text/csv")
