from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import Epic, Project, Requirement, Sprint, TestCase, TestStep
from core.services import create_run, finalize_run


class Command(BaseCommand):
    help = "Create an example project and synthetic CSV run history. Existing demo data is never reset."

    @transaction.atomic
    def handle(self, *args, **options):
        if Project.objects.filter(name="Product Data Migration").exists():
            self.stdout.write("Demo project already exists. Nothing was changed.")
            return
        project = Project.objects.create(name="Product Data Migration", description="Prepare a clean product catalog for delivery. Track acceptance criteria, CSV checks, and each correction.")
        completeness = Epic.objects.create(project=project, title="Data completeness", description="Every product must have an identifier.", priority=Epic.Priority.HIGH)
        consistency = Epic.objects.create(project=project, title="Data consistency", description="Identifiers and prices must meet the delivery contract.", priority=Epic.Priority.HIGH)
        definitions = [
            (completeness, "Product identifiers are present", "Every product_id cell must be non-empty.", [("Check required product identifiers", "Every product_id is present.", "REQUIRED", "product_id", None)]),
            (consistency, "Product identifiers are unique", "No non-empty product_id may occur more than once.", [("Check product identifier uniqueness", "Each product_id occurs once.", "UNIQUE", "product_id", None)]),
            (consistency, "Prices are numeric and non-negative", "Every price must be a finite number greater than or equal to zero.", [("Check numeric prices", "Every price is a finite number.", "NUMBER", "price", None), ("Check non-negative prices", "Every price is at least zero.", "RANGE", "price", 0)]),
        ]
        cases = []
        requirements = []
        for epic, title, criterion, steps in definitions:
            requirement = Requirement.objects.create(epic=epic, title=title, acceptance_criteria=criterion)
            requirements.append(requirement)
            case = TestCase.objects.create(requirement=requirement, title=title, description="CSV data acceptance test.")
            for index, (instruction, expected, kind, column, lower) in enumerate(steps, 1):
                TestStep.objects.create(test_case=case, position=index, instruction=instruction, expected_result=expected, check_type=kind, column_name=column, lower_bound=lower)
            cases.append(case)
        sprint = Sprint.objects.create(project=project, name="Sprint 1 — Basic data acceptance", goal="Resolve missing IDs, duplicate IDs, and invalid prices.", state=Sprint.State.ACTIVE)
        sprint.requirements.set(requirements)
        sample_dir = Path(settings.BASE_DIR) / "samples"
        for case in cases:
            run = create_run(case, ContentFile((sample_dir / "valid_products.csv").read_bytes(), name="valid_products.csv"))
            finalize_run(run, {r.pk: (r.suggested_status, "Synthetic demo run.") for r in run.step_results.all()})
        run = create_run(cases[-1], ContentFile((sample_dir / "invalid_products.csv").read_bytes(), name="invalid_products.csv"))
        finalize_run(run, {r.pk: (r.suggested_status, "Synthetic demo run: negative price detected.") for r in run.step_results.all()})
        self.stdout.write(self.style.SUCCESS("Demo created: 3 requirements, 3 test cases, 1 sprint, 4 saved runs."))
