from pathlib import Path

from django.conf import settings
from django.test import TestCase
from django.urls import reverse

from core.models import Epic, Project, Requirement, TestCase as Case, TestStep
from core.services import create_run, finalize_run
from core.tests.test_workflow import upload


class PreflightTests(TestCase):
    def setUp(self):
        self.enterContext(self.settings(EDITOR_KEY="fixture-editor"))
        self.assertEqual(self.client.post("/editing/unlock/", {"editor_key": "fixture-editor"}).status_code, 200)
        self.req = self.new_requirement("A")
        self.case = Case.objects.create(
            requirement=self.req,
            title="Price"
        )
        self.url = reverse("run_create", args=[self.case.pk])

    def new_requirement(self, name):
        project = Project.objects.create(name=name)
        epic = Epic.objects.create(
            project=project,
            title="Data"
        )
        return Requirement.objects.create(
            epic=epic,
            title="Price",
            acceptance_criteria="Numeric"
        )

    def step(self, kind):
        TestStep.objects.create(
            test_case=self.case,
            position=self.case.steps.count() + 1,
            check_type=kind,
            column_name="" if kind == "MANUAL" else "price",
            instruction=kind,
            expected_result="Valid",
            lower_bound=0 if kind == "RANGE" else None
        )

    def sample(self, name):
        return upload(
            (Path(settings.BASE_DIR) / "samples" / name).read_bytes()
        )

    def test_manual_without_file(self):
        self.step("MANUAL")
        response = self.client.post(self.url)
        run = self.case.runs.get()

        self.assertRedirects(
            response,
            reverse("run_review", args=[run.pk])
        )

        self.assertEqual(
            (run.file_name, run.row_count, run.result_status),
            ("(manual run)", 0, "NOT_RUN")
        )

    def test_automatic_and_mixed_require_file(self):
        for kind in ("NUMBER", "MANUAL"):
            self.step(kind)

            self.assertContains(
                self.client.post(self.url),
                "Upload a CSV file for automated steps."
            )

            self.assertFalse(self.case.runs.exists())

    def test_arabic_digits(self):
        self.step("NUMBER")

        run = create_run(
            self.case,
            self.sample("arabic_digits_test.csv")
        )

        self.assertEqual(run.result_status, "FAILED")

    def test_project_numbering(self):
        self.assertEqual(self.req.code, "REQ-001")

        self.assertEqual(
            self.new_requirement("B").code,
            "REQ-001"
        )

        other = Requirement.objects.create(
            epic=self.req.epic,
            title="ID",
            acceptance_criteria="Unique"
        )

        self.assertEqual(other.code, "REQ-002")

    def test_demo_files_and_history(self):
        self.step("NUMBER")
        self.step("RANGE")

        for name, status in (
            ("invalid", "FAILED"),
            ("valid", "VERIFIED")
        ):
            run = create_run(
                self.case,
                self.sample(name + "_products.csv")
            )

            results = list(run.step_results.all())

            self.assertEqual(
                results[0].suggested_status,
                "PASSED"
            )

            finalize_run(
                run,
                {
                    r.pk: (r.suggested_status, "")
                    for r in results
                }
            )

            self.assertEqual(
                self.req.current_status,
                status
            )

        self.assertEqual(self.case.runs.count(), 2)