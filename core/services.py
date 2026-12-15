"""Application operations shared by the web views and demo data command."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .csv_engine import evaluate_check, parse_csv
from .models import RequirementStatus, StepResult, TestCase, TestRun


def requirement_counts(requirements):
    counts = {"total": 0, "verified": 0, "failed": 0, "waiting": 0}
    status_keys = {
        RequirementStatus.VERIFIED: "verified",
        RequirementStatus.FAILED: "failed",
        RequirementStatus.WAITING: "waiting",
    }
    for requirement in requirements:
        counts["total"] += 1
        counts[status_keys[requirement.current_status]] += 1
    return counts


@transaction.atomic
def create_run(test_case, uploaded_file=None):
    test_case = (
        TestCase.objects.select_for_update()
        .select_related("requirement")
        .get(pk=test_case.pk)
    )
    steps = list(test_case.steps.all())
    if not steps:
        raise ValidationError("Add at least one test step before running this test.")

    has_automatic_steps = any(step.check_type != "MANUAL" for step in steps)
    if has_automatic_steps and uploaded_file is None:
        raise ValidationError("Upload a CSV file for automated steps.")

    data = None
    file_name = "(manual run)"

    if uploaded_file is not None:
        data = parse_csv(
            uploaded_file.read(settings.CSV_MAX_BYTES + 1),
            max_bytes=settings.CSV_MAX_BYTES,
            max_rows=settings.CSV_MAX_ROWS,
        )
        file_name = uploaded_file.name.replace("\\", "/").rsplit("/", 1)[-1][:255]

    run = TestRun.objects.create(
        test_case=test_case,
        definition_version=test_case.definition_version,
        test_title=test_case.title,
        requirement_title=test_case.requirement.title,
        file_name=file_name,
        file_sha256=data.sha256 if data is not None else "",
        row_count=len(data.rows) if data is not None else 0,
    )

    for step in steps:
        rule = step.rule_snapshot()
        observation = evaluate_check(
            data,
            rule,
            example_limit=settings.CSV_ERROR_EXAMPLES,
        )
        StepResult.objects.create(
            run=run,
            position=step.position,
            instruction=step.instruction,
            expected_result=step.expected_result,
            rule_snapshot=rule,
            observation=observation,
            suggested_status=observation["status"],
            qa_status=observation["status"],
        )

    return run


@transaction.atomic
def finalize_run(run, decisions):
    locked_run = TestRun.objects.select_for_update().get(pk=run.pk)
    if locked_run.state == TestRun.State.FINAL:
        raise ValidationError(
            "This run has already been saved. Create a new run to record new results."
        )

    results = list(locked_run.step_results.all())
    if set(decisions) != {result.pk for result in results}:
        raise ValidationError("A result is required for every step.")

    valid_statuses = {"NOT_RUN", "PASSED", "FAILED"}
    for result in results:
        status, explanation = decisions[result.pk]
        if status not in valid_statuses:
            raise ValidationError("Invalid step status.")
        if (
            status != result.suggested_status
            and result.suggested_status != "NOT_RUN"
            and not explanation.strip()
        ):
            raise ValidationError("Explain any change to an automated result.")

        result.qa_status = status
        result.explanation = explanation.strip()
        result.save(update_fields=["qa_status", "explanation"])

    locked_run.state = TestRun.State.FINAL
    locked_run.finalized_at = timezone.now()
    locked_run.save(update_fields=["state", "finalized_at"])
    return locked_run


@transaction.atomic
def copy_test_case(test_case):
    original = TestCase.objects.select_for_update().get(pk=test_case.pk)
    copy = TestCase.objects.create(
        requirement=original.requirement,
        title=f"{original.title[:170]} (copy)",
        description=original.description,
    )

    for step in original.steps.all():
        step.pk = None
        step.test_case = copy
        step.save()

    return copy


def bump_definition(test_case):
    TestCase.objects.filter(pk=test_case.pk).update(
        definition_version=F("definition_version") + 1
    )


@transaction.atomic
def move_step(step, direction):
    test_case = TestCase.objects.select_for_update().get(pk=step.test_case_id)
    steps = list(test_case.steps.all())
    index = next(i for i, candidate in enumerate(steps) if candidate.pk == step.pk)
    target = index + (-1 if direction == "up" else 1)
    if target < 0 or target >= len(steps):
        return

    other = steps[target]
    temporary_position = max(item.position for item in steps) + 1
    model = type(step)

    model.objects.filter(pk=step.pk).update(position=temporary_position)
    model.objects.filter(pk=other.pk).update(position=step.position)
    model.objects.filter(pk=step.pk).update(position=other.position)
    bump_definition(test_case)