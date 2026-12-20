from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone

from core.models import Project, Epic, Requirement, Sprint, TestCase as Case, TestStep, TestRun, Evidence, StepResult
from core.services import create_run, finalize_run
from core.trash import purge_expired


class TrashTests(TestCase):
    def setUp(self):
        self.enterContext(self.settings(EDITOR_KEY="fixture-editor"))
        self.assertEqual(self.client.post("/editing/unlock/", {"editor_key": "fixture-editor"}).status_code, 200)
        self.project = Project.objects.create(name="Products")
        self.epic = Epic.objects.create(project=self.project, title="Prices")
        self.req = Requirement.objects.create(epic=self.epic, title="Positive prices")
        self.sprint = Sprint.objects.create(project=self.project, name="Review")
        self.sprint.requirements.add(self.req)
        self.case = Case.objects.create(requirement=self.req, title="Manual")
        self.step = TestStep.objects.create(test_case=self.case, instruction="Read", position=1,
                                            expected_result="OK", check_type="MANUAL")
        self.run = create_run(self.case)
        self.result = self.run.step_results.get()
        self.file = Evidence.objects.create(result=self.result, name="proof.txt", data=b"test")

    def change(self, kind, item, action="move"):
        url = reverse("trash_change", args=[kind, item.pk, action])
        page = self.client.get(url)
        self.assertNotContains(page, 'type="password"')
        response = self.client.post(url, {"confirm": action})
        self.assertRedirects(response, reverse("trash"))
        self.assertEqual(type(item).objects.filter(pk=item.pk).exists(), action == "restore")

    def test_editor_confirmations_without_password_fields(self):
        for action in ["move", "restore", "move", "purge"]:
            url = reverse("trash_change", args=["sprint", self.sprint.pk, action])
            page = self.client.get(url, HTTP_X_ITEM_DIALOG="1")
            self.assertNotContains(page, 'type="password"')
            self.assertContains(page, "Cancel")
            data = {"confirm": action}
            if action == "purge":
                data["ticket"] = page.context["ticket"]
            self.assertEqual(Client().post(url, data).status_code, 403)
            self.assertEqual(self.client.post(url, data).status_code, 302)

    def test_lock_while_dialog_is_open(self):
        url = reverse("trash_change", args=["sprint", self.sprint.pk, "move"])
        self.assertContains(self.client.get(url), "Delete this item?")
        self.client.post(reverse("lock"))
        self.assertEqual(self.client.post(url, {"confirm":"move"}).status_code, 403)
        self.assertTrue(Sprint.objects.filter(pk=self.sprint.pk).exists())

    def expire(self):
        with patch("core.trash.timezone.now", return_value=timezone.now()+timedelta(days=15, seconds=1)):
            purge_expired()
            purge_expired()

    def test_project_cascade(self):
        self.change("project", self.project)
        for model in [Epic, Requirement, Case, TestStep, TestRun, Evidence, Sprint]:
            self.assertFalse(model.objects.exists())
            self.assertTrue(model.all_objects.exists())
        with patch("core.trash.timezone.now", return_value=timezone.now()+timedelta(days=14, hours=23)):
            purge_expired()
        self.assertTrue(Project.all_objects.exists())
        self.expire()
        for model in [Project, Epic, Requirement, Case, TestStep, TestRun, Evidence, Sprint]:
            self.assertFalse(model.all_objects.exists())
        self.assertFalse(StepResult.objects.exists())

    def test_restore_all_record_types(self):
        for kind, item in [("epic", self.epic), ("requirement", self.req), ("test", self.case),
                           ("sprint", self.sprint), ("project", self.project)]:
            self.change(kind, item)
            self.change(kind, item, "restore")
        self.expire()
        self.assertTrue(self.sprint.requirements.exists())
        self.assertEqual(bytes(Evidence.objects.get().data), b"test")

    def test_requirement_numbers_survive(self):
        other = Requirement.objects.create(epic=self.epic, title="Next")
        self.change("requirement", self.req)
        self.expire()
        other.refresh_from_db()
        self.assertEqual(other.code, "REQ-002")
        self.assertEqual(Requirement.objects.create(epic=self.epic).code, "REQ-003")
        self.assertFalse(TestRun.all_objects.exists())
        self.assertTrue(Sprint.objects.exists())

    def test_step_recovery_position(self):
        self.change("step", self.step)
        TestStep.objects.create(test_case=self.case, position=1, check_type="MANUAL")
        self.change("step", self.step, "restore")
        self.step.refresh_from_db()
        self.assertEqual(self.step.position, 2)
        self.assertEqual(self.run.step_results.get().instruction, "Read")

    def test_run_attachment_and_deadline(self):
        self.change("evidence", self.file)
        self.change("run", self.run)
        self.change("run", self.run, "restore")
        self.assertFalse(Evidence.objects.exists())
        self.change("evidence", self.file, "restore")
        self.change("run", self.run)
        with patch("core.trash.timezone.now", return_value=timezone.now()+timedelta(days=15, seconds=1)):
            self.assertEqual(self.client.post("/editing/unlock/", {"editor_key": "fixture-editor"}).status_code, 200)
            response = self.client.post(reverse("trash_change", args=["run", self.run.pk, "restore"]),
                                        {"confirm": "restore"})
            self.assertEqual(response.status_code, 410)
        self.expire()
        self.assertFalse(Evidence.all_objects.exists())
        self.assertTrue(Case.objects.exists())

    def test_explicit_confirmation_required(self):
        url = reverse("trash_change", args=["run", self.run.pk, "move"])
        for data in ({}, {"confirm":"purge"}, {"confirm":"restore"}):
            self.assertEqual(self.client.post(url, data).status_code, 400)
        self.assertTrue(TestRun.objects.filter(pk=self.run.pk).exists())

    def test_sprint_only_removes_membership(self):
        self.change("sprint", self.sprint)
        self.expire()
        self.assertTrue(Requirement.objects.exists())
        self.assertTrue(Evidence.objects.exists())

    def test_final_run_evidence_and_status(self):
        finalize_run(self.run, {self.result.pk: ("PASSED", "Reviewed")})
        url = reverse("run_detail", args=[self.run.pk])
        self.assertContains(self.client.get(url), "Delete Attachment")
        self.assertEqual(self.req.current_status, "VERIFIED")
        self.change("evidence", self.file)
        self.assertNotContains(self.client.get(url), "Download Evidence")
        self.change("evidence", self.file, "restore")
        self.change("run", self.run)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.req.current_status, "WAITING")
        self.change("run", self.run, "restore")
        self.assertEqual(self.req.current_status, "VERIFIED")
        self.assertContains(self.client.get(url), "Download Evidence")

    def test_every_action_opens_in_place(self):
        finalize_run(self.run, {self.result.pk: ("PASSED", "Reviewed")})
        for kind, obj in [("project", self.project), ("epic", self.epic),
                          ("sprint", self.sprint), ("requirement", self.req),
                          ("test", self.case), ("step", self.step),
                          ("run", self.run), ("evidence", self.file)]:
            with self.subTest(kind=kind):
                url = reverse("trash_change", args=[kind, obj.pk, "move"])
                page = self.client.get(self.client.get(url).context["back"])
                self.assertContains(page, f'aria-controls="item-dialog" data-confirm-item="{url}"')
                self.assertNotContains(page, f'href="{url}"')
                self.assertContains(page, '<dialog id="item-dialog"')
        self.change("sprint", self.sprint)
        page = self.client.get(reverse("trash"))
        for action in ("restore", "purge"):
            url = reverse("trash_change", args=["sprint", self.sprint.pk, action])
            self.assertContains(page, f'data-confirm-item="{url}"')
            self.assertNotContains(page, f'href="{url}"')

    def test_dialog_cannot_include_switch_to_viewer(self):
        for kind, obj in [("project", self.project), ("epic", self.epic),
                          ("sprint", self.sprint), ("requirement", self.req),
                          ("test", self.case), ("step", self.step),
                          ("run", self.run), ("evidence", self.file)]:
            url = reverse("trash_change", args=[kind, obj.pk, "move"])
            page = self.client.get(url, HTTP_X_ITEM_DIALOG="1")
            self.assertContains(page, "data-item-confirmation", count=1)
            self.assertContains(page, "<form ", count=1)
            self.assertContains(page, f'action="{url}"')
            self.assertNotContains(page, "Switch to Viewer")
        self.change("sprint", self.sprint)
        for action in ("restore", "purge"):
            url = reverse("trash_change", args=["sprint", self.sprint.pk, action])
            page = self.client.get(url, HTTP_X_ITEM_DIALOG="1")
            self.assertContains(page, f'action="{url}"')
            self.assertNotContains(page, "Switch to Viewer")
            self.assertNotContains(page, 'type="password"')

    def test_active_views_offer_trash(self):
        for kind, obj in [("requirement",self.req),("test",self.case),("sprint",self.sprint),("project",self.project)]:
            self.assertContains(self.client.get(reverse(kind+"_detail", args=[obj.pk])),
                                reverse("trash_change", args=[kind, obj.pk, "move"]))

    def test_existing_trash_uses_original_timestamp_and_fifteen_days(self):
        start = timezone.now() - timedelta(days=5)
        TestRun.all_objects.filter(pk=self.run.pk).update(trashed_at=start)
        purge_expired()
        self.change("run", self.run, "restore")
        TestRun.all_objects.filter(pk=self.run.pk).update(trashed_at=start)
        with patch("core.trash.timezone.now", return_value=start+timedelta(days=15)):
            purge_expired()
        self.assertFalse(TestRun.all_objects.filter(pk=self.run.pk).exists())

    def test_direct_delete_confirmation_and_cancel(self):
        finalize_run(self.run, {self.result.pk: ("PASSED", "Reviewed")})
        for kind, obj in [("project", self.project), ("epic", self.epic),
                          ("sprint", self.sprint), ("requirement", self.req),
                          ("test", self.case), ("step", self.step),
                          ("run", self.run), ("evidence", self.file)]:
            with self.subTest(kind=kind):
                page = self.client.get(reverse("trash_change", args=[kind, obj.pk, "move"]))
                self.assertNotContains(page, 'type="password"')
                self.assertEqual(Client().post(page.wsgi_request.path, {"confirm": "move"}).status_code, 403)
                self.assertContains(page, "15 days")
                self.assertContains(page, "Cancel")
                self.assertEqual(self.client.get(page.context["back"]).status_code, 200)
                self.assertTrue(type(obj).objects.filter(pk=obj.pk).exists())
        self.assertNotContains(self.client.get("/?archived=1"), "View Archive")
        self.assertEqual(self.client.post(f"/projects/{self.project.pk}/archive/").status_code, 404)

    def test_modal_delete_and_restore(self):
        for action, title in [("move", "Delete this item?"), ("restore", "Restore requirement?")]:
            url = reverse("trash_change", args=["requirement", self.req.pk, action])
            page = self.client.get(url)
            self.assertContains(page, title)
            self.assertContains(page, f'action="{url}"')
            self.assertContains(page, f'name="confirm" value="{action}"')
            data = {"confirm": action}
            result = self.client.post(url, data, HTTP_X_ITEM_DIALOG="1")
            self.assertEqual(result.json(), {"destination": reverse("trash")})
            self.assertEqual(Requirement.objects.filter(pk=self.req.pk).exists(), action == "restore")

    def test_recovery_columns(self):
        self.change("requirement", self.req)
        item = Requirement.all_objects.get(pk=self.req.pk)
        page = self.client.get(reverse("trash"))
        self.assertContains(page, "Recently Deleted")
        self.assertNotContains(page, "Istanbul")
        self.assertContains(page, "<th>Deleted On</th><th>Recovery Deadline</th>")
        for days in (0, 15):
            stamp = timezone.localtime(item.trashed_at + timedelta(days=days))
            self.assertContains(page, stamp.strftime("%d %b %Y, %H:%M"))
        self.assertContains(page, "data-confirm-item")
        self.assertContains(page, 'id="item-dialog"')

    def test_purge_needs_deleted_item_and_confirmation(self):
        url = reverse("trash_change", args=["project", self.project.pk, "purge"])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.change("project", self.project)
        self.assertContains(self.client.get(reverse("trash")), "Delete Permanently")
        page = self.client.get(url)
        self.assertContains(page, "This action cannot be undone.")
        self.assertContains(page, "Products")
        self.assertContains(page, "Cancel")
        data = {"confirm":"purge"}
        self.assertEqual(self.client.post(url, data).status_code, 409)
        data["ticket"] = page.context["ticket"]
        self.assertEqual(Client().post(url, data).status_code, 403)
        self.assertEqual(self.client.post(url, {**data, "confirm":"restore"}).status_code, 400)
        self.assertTrue(Evidence.all_objects.exists())
        result = self.client.post(url, data, HTTP_X_ITEM_DIALOG="1")
        self.assertEqual(result.json()["destination"], reverse("trash"))
        for model in (Project, Epic, Sprint, Requirement, Case, TestStep, TestRun, Evidence):
            self.assertFalse(model.all_objects.exists())
        self.assertFalse(StepResult.objects.exists())
        self.assertEqual(self.client.post(url, data).status_code, 404)

    def test_old_confirmation_does_not_delete_restored_run(self):
        url = reverse("trash_change", args=["run", self.run.pk, "purge"])
        self.change("run", self.run)
        ticket = self.client.get(url).context["ticket"]
        data = {"confirm":"purge", "ticket":ticket}
        self.change("run", self.run, "restore")
        self.assertEqual(self.client.post(url, data).status_code, 404)
        self.change("run", self.run)
        self.assertEqual(self.client.post(url, data).status_code, 409)
        self.assertTrue(TestRun.all_objects.exists())

    def test_sprint_purge_retains_requirements_and_runs(self):
        self.change("sprint", self.sprint)
        url = reverse("trash_change", args=["sprint", self.sprint.pk, "purge"])
        ticket = self.client.get(url).context["ticket"]
        self.assertRedirects(self.client.post(url, {"confirm":"purge","ticket":ticket}), reverse("trash"))
        self.assertFalse(Sprint.all_objects.exists())
        self.assertTrue(Requirement.objects.exists())
        self.assertTrue(TestRun.objects.exists())

    def test_same_named_epic_remains_listed_after_deleting_project(self):
        self.change("test", self.case)
        project = Project.objects.create(name="test")
        epic = Epic.objects.create(project=project, title="test")
        self.change("epic", epic)
        deleted = Epic.all_objects.get(pk=epic.pk).trashed_at
        self.change("project", project)
        purge_expired()
        page = self.client.get(reverse("trash"))
        self.assertCountEqual([row["kind"] for row in page.context["rows"]], ["test", "epic", "project"])
        self.assertContains(page, f"Restore Project #{project.pk} first")
        for action in ("restore", "purge"):
            url = reverse("trash_change", args=["epic", epic.pk, action])
            self.assertNotContains(page, url)
            self.assertEqual(self.client.post(url, {"confirm": action}).status_code, 404)
        self.change("project", project, "restore")
        self.assertEqual(Epic.all_objects.get(pk=epic.pk).trashed_at, deleted)
        self.change("epic", epic, "restore")
        self.change("test", self.case, "restore")

    def test_nested_deletions_show_outermost_owner_first(self):
        items = [("evidence", self.file), ("run", self.run), ("step", self.step),
                 ("test", self.case), ("requirement", self.req), ("epic", self.epic),
                 ("sprint", self.sprint), ("project", self.project)]
        for kind, item in items:
            self.change(kind, item)
        page = self.client.get(reverse("trash"))
        self.assertEqual(len(page.context["rows"]), 8)
        self.assertContains(page, f"Restore Project #{self.project.pk} first", count=7)
        self.change("project", self.project, "restore")
        self.assertContains(self.client.get(reverse("trash")), f"Restore Epic #{self.epic.pk} first", count=5)
        for kind, item in reversed(items[:-1]):
            self.change(kind, item, "restore")
        self.assertContains(self.client.get(reverse("trash")), "No recently deleted items.")
