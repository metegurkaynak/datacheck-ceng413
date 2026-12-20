from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Q


class ResultStatus(models.TextChoices):
    NOT_RUN = "NOT_RUN", "Not run"
    PASSED = "PASSED", "Passed"
    FAILED = "FAILED", "Failed"


class RequirementStatus(models.TextChoices):
    WAITING = "WAITING", "Waiting for tests"
    VERIFIED = "VERIFIED", "Verified"
    FAILED = "FAILED", "Failed"


def combine_steps(statuses):
    statuses = list(statuses)
    if ResultStatus.FAILED in statuses:
        return ResultStatus.FAILED
    if statuses and all(s == ResultStatus.PASSED for s in statuses):
        return ResultStatus.PASSED
    return ResultStatus.NOT_RUN


def combine_tests(statuses):
    statuses = list(statuses)
    if ResultStatus.FAILED in statuses:
        return RequirementStatus.FAILED
    if statuses and all(s == ResultStatus.PASSED for s in statuses):
        return RequirementStatus.VERIFIED
    return RequirementStatus.WAITING


class VisibleManager(models.Manager):
    def get_queryset(self):
        filters = {path + "trashed_at__isnull": True for path in self.model.trash_paths}
        return super().get_queryset().filter(**filters)


class Trashable(models.Model):
    trashed_at = models.DateTimeField(null=True, editable=False, db_index=True)
    objects = VisibleManager()
    all_objects = models.Manager()

    class Meta:
        abstract = True


class Project(Trashable):
    last_requirement = models.PositiveIntegerField(default=0, editable=False)
    trash_paths = ('',)

    @property
    def display_description(self):
        # Keep existing demo installations readable without modifying saved data.
        if self.name == "Product Data Migration" and self.description == "Prepare a clean product catalog for delivery. Track acceptance criteria, CSV checks, and each correction.":
            return "Validate product data, track requirements, and manage test results."
        return self.description

    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return self.name


class Epic(Trashable):
    trash_paths = ('', 'project__')

    class Priority(models.IntegerChoices):
        LOW = 1, "Low"
        MEDIUM = 2, "Medium"
        HIGH = 3, "High"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="epics")
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    priority = models.PositiveSmallIntegerField(choices=Priority, default=Priority.MEDIUM)

    class Meta:
        ordering = ["-priority", "title", "pk"]

    def __str__(self):
        return self.title


class Requirement(Trashable):
    trash_paths = ('', 'epic__', 'epic__project__')


    @property
    def active_tests(self):
        return self.test_cases.all()

    epic = models.ForeignKey(Epic, on_delete=models.CASCADE, related_name="requirements")
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    acceptance_criteria = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["pk"]

    def __str__(self):
        return f"{self.code} · {self.title}"

    @property
    def code(self):
        if self.pk is None:
            return "REQ-NEW"
        return f"REQ-{self.number:03d}"

    number = models.PositiveIntegerField(default=0, editable=False)

    def save(self, *args, **kwargs):
        if not self._state.adding:
            return super().save(*args, **kwargs)
        with transaction.atomic():
            project = Project.objects.select_for_update().get(pk=self.epic.project_id)
            project.last_requirement += 1
            project.save(update_fields=["last_requirement"])
            self.number = project.last_requirement
            return super().save(*args, **kwargs)

    @property
    def current_status(self):
        return combine_tests(test.current_status for test in self.active_tests)


class Sprint(Trashable):
    trash_paths = ('', 'project__')


    @property
    def active_requirements(self):
        return self.requirements.all()

    class State(models.TextChoices):
        PLANNED = "PLANNED", "Planned"
        ACTIVE = "ACTIVE", "Active"
        COMPLETED = "COMPLETED", "Completed"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="sprints")
    name = models.CharField(max_length=120)
    goal = models.TextField(blank=True)
    start_date = models.DateField(blank=True, null=True)
    end_date = models.DateField(blank=True, null=True)
    state = models.CharField(max_length=12, choices=State, default=State.PLANNED)
    requirements = models.ManyToManyField(Requirement, through="SprintRequirement", related_name="sprints", blank=True)

    class Meta:
        ordering = ["-pk"]
        constraints = [models.CheckConstraint(condition=Q(end_date__isnull=True) | Q(start_date__isnull=True) | Q(end_date__gte=models.F("start_date")), name="sprint_dates_ordered")]

    def clean(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": "End date cannot be before start date."})

    def __str__(self):
        return self.name


class SprintRequirement(models.Model):
    sprint = models.ForeignKey(Sprint, on_delete=models.CASCADE)
    requirement = models.ForeignKey(Requirement, on_delete=models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["sprint", "requirement"], name="unique_sprint_requirement")]

    def clean(self):
        if self.sprint_id and self.requirement_id and self.sprint.project_id != self.requirement.epic.project_id:
            raise ValidationError("Sprint and requirement must belong to the same project.")


class TestCase(Trashable):
    trash_paths = ('', 'requirement__', 'requirement__epic__', 'requirement__epic__project__')

    requirement = models.ForeignKey(Requirement, on_delete=models.CASCADE, related_name="test_cases")
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    definition_version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["pk"]

    def __str__(self):
        return f"TC-{self.pk:03d} · {self.title}"

    @property
    def current_status(self):
        run = self.runs.filter(state=TestRun.State.FINAL, definition_version=self.definition_version).order_by("-finalized_at", "-pk").first()
        return run.result_status if run else ResultStatus.NOT_RUN


class TestStep(Trashable):
    trash_paths = ('', 'test_case__', 'test_case__requirement__', 'test_case__requirement__epic__', 'test_case__requirement__epic__project__')

    class Check(models.TextChoices):
        MANUAL = "MANUAL", "Manual observation"
        REQUIRED = "REQUIRED", "Required field"
        UNIQUE = "UNIQUE", "Uniqueness"
        NUMBER = "NUMBER", "Numeric value"
        RANGE = "RANGE", "Numeric range"

    test_case = models.ForeignKey(TestCase, on_delete=models.CASCADE, related_name="steps")
    position = models.PositiveIntegerField()
    instruction = models.CharField(max_length=240)
    expected_result = models.TextField()
    check_type = models.CharField(max_length=12, choices=Check, default=Check.REQUIRED)
    column_name = models.CharField(max_length=100, blank=True)
    lower_bound = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    upper_bound = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)

    class Meta:
        ordering = ["position", "pk"]
        constraints = [models.UniqueConstraint(fields=["test_case", "position"], condition=Q(trashed_at__isnull=True), name="unique_active_step_position")]

    def clean(self):
        errors = {}
        if self.check_type != self.Check.MANUAL and not self.column_name.strip():
            errors["column_name"] = "Choose a CSV column for this check."
        if self.check_type == self.Check.RANGE:
            if self.lower_bound is None and self.upper_bound is None:
                errors["lower_bound"] = "Set at least one bound."
            if self.lower_bound is not None and self.upper_bound is not None and self.lower_bound > self.upper_bound:
                errors["upper_bound"] = "Upper bound must be greater than or equal to the lower bound."
        if errors:
            raise ValidationError(errors)

    def rule_snapshot(self):
        return {"type": self.check_type, "column": self.column_name,
                "lower": str(self.lower_bound) if self.lower_bound is not None else None,
                "upper": str(self.upper_bound) if self.upper_bound is not None else None}


class TestRun(Trashable):
    trash_paths = ('', 'test_case__', 'test_case__requirement__', 'test_case__requirement__epic__', 'test_case__requirement__epic__project__')

    class State(models.TextChoices):
        DRAFT = "DRAFT", "Awaiting QA review"
        CANCELLED = "VOID", "Cancelled"
        FINAL = "FINAL", "Saved"

    test_case = models.ForeignKey(TestCase, on_delete=models.CASCADE, related_name="runs")
    definition_version = models.PositiveIntegerField()
    test_title = models.CharField(max_length=180)
    requirement_title = models.CharField(max_length=180)
    file_name = models.CharField(max_length=255)
    file_sha256 = models.CharField(max_length=64)
    row_count = models.PositiveIntegerField()
    state = models.CharField(max_length=8, choices=State, default=State.DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)
    finalized_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    @property
    def result_status(self):
        return combine_steps(self.step_results.values_list("qa_status", flat=True))


class StepResult(models.Model):
    run = models.ForeignKey(TestRun, on_delete=models.CASCADE, related_name="step_results")
    position = models.PositiveIntegerField()
    instruction = models.CharField(max_length=240)
    expected_result = models.TextField()
    rule_snapshot = models.JSONField(default=dict)
    observation = models.JSONField(default=dict)
    suggested_status = models.CharField(max_length=8, choices=ResultStatus, default=ResultStatus.NOT_RUN)
    qa_status = models.CharField(max_length=8, choices=ResultStatus, default=ResultStatus.NOT_RUN)
    explanation = models.TextField(blank=True)

    class Meta:
        ordering = ["position", "pk"]
        constraints = [models.UniqueConstraint(fields=["run", "position"], name="unique_result_position")]


class Evidence(Trashable):
    trash_paths = ("", "result__run__", "result__run__test_case__", "result__run__test_case__requirement__", "result__run__test_case__requirement__epic__", "result__run__test_case__requirement__epic__project__")
    result = models.OneToOneField(StepResult, on_delete=models.CASCADE, related_name="evidence")
    name = models.CharField(max_length=180)
    data = models.BinaryField()


class KeyAttempts(models.Model):
    bucket = models.CharField(max_length=64, primary_key=True)
    failures = models.PositiveSmallIntegerField(default=0)
    level = models.PositiveSmallIntegerField(default=0)
    until = models.DateTimeField(null=True)
    updated = models.DateTimeField(auto_now=True, db_index=True)
