from unittest.mock import patch
from django.test import TestCase, Client, override_settings
from django.urls import reverse

from core.models import Project, Epic, Requirement, TestCase as Case, TestStep
from core.services import create_run, finalize_run
from core.urls import urlpatterns


@override_settings(EDITOR_KEY="editor-fixture")
class AccessTests(TestCase):
    def setUp(self):
        self.project = Project.objects.create(name="Data")
        epic = Epic.objects.create(project=self.project, title="Prices")
        self.req = Requirement.objects.create(epic=epic, title="Check")
        self.case = Case.objects.create(requirement=self.req, title="Price check")
        TestStep.objects.create(test_case=self.case, instruction="Read", position=1,
                                expected_result="Numeric", check_type="MANUAL")
        self.run = create_run(self.case)
        self.edit = reverse("project_edit", args=[self.project.pk])
        self.board = reverse("project_board", args=[self.project.pk])
        self.move = reverse("trash_change", args=["project", self.project.pk, "move"])

    def unlock(self):
        response = self.client.post(reverse("unlock"), {"editor_key":"editor-fixture"})
        self.assertEqual(response.json(), {"editor":True})
        self.assertNotIn("editor-fixture", str(dict(self.client.session)))

    def test_viewer_cannot_post_to_any_business_endpoint(self):
        for pattern in urlpatterns:
            if pattern.name in {"unlock", "lock", "editor_status"}:
                continue
            params = {key: {"name":"valid_products.csv", "kind":"project", "action":"move"}.get(key,1)
                      for key in pattern.pattern.converters}
            with self.subTest(name=pattern.name):
                response = self.client.post(reverse(pattern.name, kwargs=params),
                    {"name":"changed","confirm":"move","trash_key":"trash-fixture","evidence_key":"file-fixture"})
                self.assertEqual(response.status_code, 403)
        self.assertEqual(Project.objects.get().name, "Data")

    def test_viewer_reads_saved_results_only(self):
        run = create_run(self.case)
        finalize_run(run, {run.step_results.get().pk: ("PASSED", "Checked")})
        for name, obj in [("project_detail", self.project), ("test_detail", self.case),
                          ("requirement_detail", self.req), ("history", self.project), ("run_detail", run)]:
            page = self.client.get(reverse(name, args=[obj.pk]))
            self.assertContains(page, "Viewer")
            self.assertNotContains(page, "data-confirm-item=")
            self.assertNotContains(page, 'data-download')
            self.assertNotContains(page, 'Run CSV Check')
            self.assertNotContains(page, "Delete Project")
            self.assertNotContains(page, "Recently Deleted")
            self.assertNotContains(page, 'Edit Project')
        self.assertEqual(self.client.get(reverse("run_detail",args=[self.run.pk])).status_code,404)
        self.assertContains(self.client.get("/"), "Editor Access")
        self.assertNotContains(self.client.get("/"), "New Project")
        for url in [self.edit, self.move, reverse("trash"), reverse("run_review",args=[self.run.pk])]:
            self.assertEqual(self.client.get(url).status_code,403)

    def test_viewer_confirmation(self):
        self.assertContains(self.client.get("/"), ">Continue</button>")
        self.unlock()
        page = self.client.get("/")
        self.assertContains(page, 'aria-controls="viewer-dialog"')
        self.assertContains(page, 'id="viewer-title">Switch to Viewer</h1>')
        self.assertContains(page, 'data-close autofocus>Cancel</button>')
        self.assertContains(page, 'type="submit" class="button">Continue</button>')
        self.assertContains(page, 'id="viewer-description"')
        self.assertNotContains(page, 'name="editor_key"')

    def test_manual_lock_blocks_sensitive_actions(self):
        self.unlock()
        self.assertContains(self.client.get("/"), "Switch to Viewer")
        self.assertContains(self.client.get("/"), "New Project")
        self.assertEqual(Client().get(self.edit).status_code,403)
        self.assertEqual(self.client.get(reverse("lock")).status_code,405)
        self.client.post(reverse("lock"))
        self.assertEqual(self.client.post(self.move, {"confirm":"move"}).status_code,403)
        self.assertEqual(self.client.post(reverse("download_evidence",args=[1])).status_code,403)
        self.assertEqual(self.client.get(self.edit).status_code,403)

    def test_timeout_ignores_polling(self):
        with patch("core.access.time",return_value=10000):
            self.unlock()
        with patch("core.access.time",return_value=11799):
            self.assertEqual(self.client.get(self.board).status_code,200)
            self.assertTrue(self.client.post(reverse("editor_status")).json()["editor"])
        with patch("core.access.time",return_value=11800):
            self.assertEqual(self.client.post(self.edit,{"name":"changed"}).status_code,403)
            self.assertFalse(self.client.post(reverse("editor_status"),{"activity":"1"}).json()["editor"])

    def test_activity_and_rotation(self):
        with patch("core.access.time",return_value=10000):
            self.unlock()
        with patch("core.access.time",return_value=11500):
            self.client.post(reverse("editor_status"),{"activity":"1"})
        with patch("core.access.time",return_value=12000):
            self.assertEqual(self.client.get(self.edit).status_code,200)
            with self.settings(EDITOR_KEY="rotated"):
                self.assertEqual(self.client.get(self.edit).status_code,403)

    def test_wrong_editor_key_times_out(self):
        self.client.get("/")
        for i in range(5):
            result = self.client.post(reverse("unlock"), {"editor_key":"wrong"})
            self.assertEqual(result.status_code, 403 if i < 4 else 429)
        self.assertEqual(result["Retry-After"],"60")
        self.assertEqual(self.client.post(reverse("unlock"), {"editor_key":"editor-fixture"}).status_code,429)
        self.assertEqual(self.client.get(self.edit).status_code,403)

    @override_settings(EDITOR_KEY="")
    def test_missing_key_fails_closed(self):
        self.assertNotContains(self.client.get("/"),"Editor Access")
        self.assertEqual(self.client.post(reverse("unlock"),{"editor_key":""}).status_code,403)
        self.assertEqual(self.client.get(self.edit).status_code,403)

    def test_unlock_requires_csrf(self):
        browser = Client(enforce_csrf_checks=True)
        browser.get("/")
        url = reverse("unlock")
        self.assertEqual(browser.post(url, {"editor_key":"editor-fixture"}).status_code,403)
        self.assertEqual(browser.post(url, {"editor_key":"editor-fixture",
                         "csrfmiddlewaretoken":browser.cookies["csrftoken"].value}).status_code,200)
        self.assertEqual(browser.get(self.edit).status_code,200)

    def test_editor_timeout_progression_and_reset(self):
        from datetime import timedelta
        from django.utils import timezone
        url = reverse("unlock")
        self.client.get("/")
        now = timezone.now()
        for minutes in (1, 5, 15, 30, 60, 120, 240, 480, 480):
            with patch("core.key_limits.timezone.now", return_value=now):
                for left in (4, 3, 2, 1):
                    page = self.client.post(url, {"editor_key":"bad"})
                    self.assertContains(page, f"{left} attempt", status_code=403)
                blocked = self.client.post(url, {"editor_key":"bad"})
                self.assertEqual(blocked.status_code, 429)
                self.assertEqual(blocked["Retry-After"], str(minutes * 60))
                self.assertEqual(self.client.post(url, {"editor_key":"editor-fixture"}).status_code,429)
                self.assertEqual(Client().post(url, {"editor_key":"editor-fixture"}).status_code,200)
            now += timedelta(minutes=minutes)
        with patch("core.key_limits.timezone.now", return_value=now):
            self.unlock()
            self.client.post(reverse("lock"))
            for _ in range(5):
                page = self.client.post(url, {"editor_key":"bad"})
            self.assertEqual(page["Retry-After"], "60")

    def test_idle_expiry_blocks_delete(self):
        self.unlock()
        with patch("core.access.time",return_value=self.client.session["editor_until"]):
            self.assertEqual(self.client.post(self.move, {"confirm":"move"}).status_code,403)
        self.assertTrue(Project.objects.filter(pk=self.project.pk).exists())
