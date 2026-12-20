from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError
from django.test import Client, SimpleTestCase, TestCase as DjangoTestCase
from django.urls import reverse

from core.forms import RunReviewForm, SprintForm
from core.models import Epic, Project, Requirement, Sprint, SprintRequirement, TestCase, TestRun, TestStep, combine_steps, combine_tests
from core.services import bump_definition, copy_test_case, create_run, finalize_run, move_step

VALID = b"product_id,price\nA,10\nB,0\n"
INVALID = b"product_id,price\nA,10\nB,-1\n"


def upload(content=VALID):
    return SimpleUploadedFile("products.csv", content, content_type="text/csv")


class StatusRuleTests(SimpleTestCase):
    def test_step_status_truth_table(self):
        for statuses, expected in [([], "NOT_RUN"), (["NOT_RUN"], "NOT_RUN"), (["PASSED", "NOT_RUN"], "NOT_RUN"), (["PASSED", "PASSED"], "PASSED"), (["FAILED", "NOT_RUN"], "FAILED"), (["FAILED", "PASSED"], "FAILED")]:
            with self.subTest(statuses=statuses):
                self.assertEqual(combine_steps(statuses), expected)

    def test_requirement_status_truth_table(self):
        for statuses, expected in [([], "WAITING"), (["NOT_RUN"], "WAITING"), (["PASSED", "NOT_RUN"], "WAITING"), (["PASSED", "PASSED"], "VERIFIED"), (["FAILED", "NOT_RUN"], "FAILED")]:
            with self.subTest(statuses=statuses):
                self.assertEqual(combine_tests(statuses), expected)


class WorkflowTests(DjangoTestCase):
    def setUp(self):
        self.enterContext(self.settings(EDITOR_KEY="fixture-editor"))
        self.assertEqual(self.client.post("/editing/unlock/", {"editor_key": "fixture-editor"}).status_code, 200)
        self.project = Project.objects.create(name="Migration")
        self.epic = Epic.objects.create(project=self.project, title="Prices")
        self.requirement = Requirement.objects.create(epic=self.epic, title="Prices are acceptable", acceptance_criteria="Finite prices at least zero.")
        self.case = TestCase.objects.create(requirement=self.requirement, title="Price checks")
        TestStep.objects.create(test_case=self.case, position=1, instruction="Check numeric prices", expected_result="All numeric", check_type="NUMBER", column_name="price")
        TestStep.objects.create(test_case=self.case, position=2, instruction="Check price range", expected_result="At least zero", check_type="RANGE", column_name="price", lower_bound=0)

    def saved_run(self, content=VALID, case=None):
        run = create_run(case or self.case, upload(content))
        return finalize_run(run, {r.pk: (r.suggested_status, "") for r in run.step_results.all()})

    def test_failed_delivery_then_corrected_delivery_preserves_history(self):
        first = self.saved_run(INVALID)
        self.assertEqual(self.requirement.current_status, "FAILED")
        second = self.saved_run()
        self.assertEqual(self.requirement.current_status, "VERIFIED")
        self.assertNotEqual(first.pk, second.pk)
        self.assertEqual(first.result_status, "FAILED")
        self.assertEqual(self.case.runs.count(), 2)

    def test_draft_does_not_verify_requirement(self):
        create_run(self.case, upload())
        self.assertEqual(self.requirement.current_status, "WAITING")

    def test_failures_take_precedence_over_unrun_tests(self):
        self.saved_run(INVALID)
        TestCase.objects.create(requirement=self.requirement, title="Not run yet")
        self.assertEqual(self.requirement.current_status, "FAILED")

    def test_completed_runs_cannot_be_overwritten(self):
        run = self.saved_run(INVALID)
        with self.assertRaises(ValidationError):
            finalize_run(run, {r.pk: ("PASSED", "Change") for r in run.step_results.all()})
        self.assertEqual(run.result_status, "FAILED")

    def test_changed_definition_requires_new_run_but_retains_snapshots(self):
        run = self.saved_run()
        step = self.case.steps.first()
        step.instruction = "New instruction"
        step.save()
        bump_definition(self.case)
        self.assertEqual(self.requirement.current_status, "WAITING")
        self.assertEqual(run.step_results.first().instruction, "Check numeric prices")
        self.saved_run()
        self.assertEqual(self.requirement.current_status, "VERIFIED")

    def test_copy_is_independent_and_has_no_runs(self):
        self.saved_run()
        copied = copy_test_case(self.case)
        self.assertEqual(copied.steps.count(), 2)
        self.assertEqual(copied.runs.count(), 0)
        changed = copied.steps.first()
        changed.instruction = "Independent change"
        changed.save()
        self.assertEqual(self.case.steps.first().instruction, "Check numeric prices")
        self.assertEqual(copied.current_status, "NOT_RUN")

    def test_reorder_preserves_old_snapshot(self):
        run = self.saved_run()
        move_step(self.case.steps.last(), "up")
        self.assertEqual(self.case.steps.first().instruction, "Check price range")
        self.assertEqual(run.step_results.first().instruction, "Check numeric prices")
        self.assertEqual(self.requirement.current_status, "WAITING")

    def test_override_requires_explanation(self):
        run = create_run(self.case, upload(INVALID))
        data = {f"status_{r.pk}": "PASSED" for r in run.step_results.all()}
        form = RunReviewForm(data, run=run)
        self.assertFalse(form.is_valid())
        failed = run.step_results.get(suggested_status="FAILED")
        data[f"note_{failed.pk}"] = "Recorded exception for this delivery."
        form = RunReviewForm(data, run=run)
        self.assertTrue(form.is_valid())
        finalize_run(run, form.decisions())
        failed.refresh_from_db()
        self.assertEqual(failed.suggested_status, "FAILED")
        self.assertEqual(failed.qa_status, "PASSED")

    def test_invalid_csv_leaves_no_partial_run(self):
        from core.csv_engine import CSVValidationError
        with self.assertRaises(CSVValidationError):
            create_run(self.case, upload(b"a,b\n1,2,3\n"))
        self.assertEqual(TestRun.objects.count(), 0)

    def test_empty_test_is_not_runnable(self):
        case = TestCase.objects.create(requirement=self.requirement, title="Empty")
        with self.assertRaises(ValidationError):
            create_run(case, upload())
        self.assertEqual(case.current_status, "NOT_RUN")

    def test_cross_project_sprint_membership_is_rejected(self):
        other = Project.objects.create(name="Other")
        other_epic = Epic.objects.create(project=other, title="Other epic")
        other_requirement = Requirement.objects.create(epic=other_epic, title="Other", acceptance_criteria="Other")
        form = SprintForm({"name": "Sprint", "state": "PLANNED", "requirements": [other_requirement.pk]}, project=self.project)
        self.assertFalse(form.is_valid())
        sprint = Sprint.objects.create(project=self.project, name="Sprint")
        with self.assertRaises(ValidationError):
            SprintRequirement(sprint=sprint, requirement=other_requirement).full_clean()

    def test_get_cannot_delete_or_copy(self):
        self.assertContains(self.client.get(reverse("trash_change", args=["project", self.project.pk, "move"])), "Recently Deleted")
        self.assertTrue(Project.objects.filter(pk=self.project.pk).exists())
        self.assertEqual(self.client.get(reverse("test_copy", args=[self.case.pk])).status_code, 405)

    def test_trash_blocks_edits_but_keeps_results(self):
        run = self.saved_run()
        with self.settings(TRASH_KEY="test"):
            self.client.post(reverse("trash_change", args=["project", self.project.pk,"move"]),
                             {"confirm":"move","trash_key":"test"})
        self.assertEqual(self.client.get(reverse("project_edit", args=[self.project.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("run_detail", args=[run.pk])).status_code, 404)
        self.assertTrue(TestRun.all_objects.filter(pk=run.pk).exists())

    def test_full_browser_workflow_and_live_board(self):
        sprint = Sprint.objects.create(project=self.project, name="Sprint 1")
        sprint.requirements.add(self.requirement)
        response = self.client.post(reverse("run_create", args=[self.case.pk]), {"file": upload(INVALID)})
        run = TestRun.objects.latest("pk")
        self.assertRedirects(response, reverse("run_review", args=[run.pk]))
        self.assertEqual(self.client.get(reverse("sprint_board", args=[sprint.pk])).json()["counts"]["waiting"], 1)
        decisions = {f"status_{r.pk}": r.suggested_status for r in run.step_results.all()}
        response = self.client.post(reverse("run_review", args=[run.pk]), decisions, follow=True)
        self.assertContains(response, "This is a saved snapshot.", status_code=200)
        self.assertEqual(self.client.get(reverse("sprint_board", args=[sprint.pk])).json()["counts"]["failed"], 1)
        self.assertEqual(self.client.post(reverse("run_review", args=[run.pk]), decisions).status_code, 409)
        self.saved_run()
        self.assertEqual(self.client.get(reverse("sprint_board", args=[sprint.pk])).json()["counts"]["verified"], 1)
        self.assertContains(self.client.get(reverse("history", args=[self.project.pk])), "products.csv", count=2)

    def test_csrf_is_required_for_mutations(self):
        client = Client(enforce_csrf_checks=True)
        url = reverse("project_create")
        self.assertEqual(client.post(url, {"name": "Blocked"}).status_code, 403)
        client.get("/")
        client.post("/editing/unlock/", {"editor_key": "fixture-editor",
                                        "csrfmiddlewaretoken": client.cookies["csrftoken"].value})
        client.get(url)
        token = client.cookies["csrftoken"].value
        self.assertEqual(client.post(url, {"name": "Allowed", "csrfmiddlewaretoken": token}).status_code, 302)

    def test_user_values_are_html_escaped(self):
        self.project.name = '<script>alert("bad")</script>'
        self.project.save()
        response = self.client.get(reverse("project_detail", args=[self.project.pk]))
        self.assertNotContains(response, self.project.name)
        self.assertContains(response, "&lt;script&gt;")

    def test_health_and_readiness(self):
        self.assertEqual(self.client.get("/healthz").status_code, 200)
        self.assertEqual(self.client.get("/readyz").status_code, 200)
        with patch("core.views.connection.cursor", side_effect=DatabaseError("private details")):
            response = self.client.get("/readyz")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private details", response.content.decode())

    def test_all_main_pages_render(self):
        sprint = Sprint.objects.create(project=self.project, name="Sprint")
        run = self.saved_run()
        routes = [("dashboard", []), ("project_detail", [self.project.pk]), ("project_edit", [self.project.pk]),
            ("epic_create", [self.project.pk]), ("requirement_create", [self.project.pk]), ("requirement_detail", [self.requirement.pk]),
            ("sprint_list", [self.project.pk]), ("sprint_create", [self.project.pk]), ("sprint_edit", [sprint.pk]),
            ("sprint_detail", [sprint.pk]), ("test_list", [self.project.pk]), ("test_detail", [self.case.pk]),
            ("test_create", [self.project.pk]), ("step_create", [self.case.pk]), ("run_create", [self.case.pk]),
            ("history", [self.project.pk]), ("run_detail", [run.pk])]
        for route, args in routes:
            with self.subTest(route=route):
                self.assertEqual(self.client.get(reverse(route, args=args)).status_code, 200)
