from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, Client
from django.urls import reverse
from core.models import Project, Epic, Requirement, Sprint, TestCase as Case, TestStep, Evidence
from core.services import create_run


class ExtensionTests(TestCase):
    def setUp(self):
        self.enterContext(self.settings(EDITOR_KEY="fixture-editor"))
        self.assertEqual(self.client.post("/editing/unlock/", {"editor_key": "fixture-editor"}).status_code, 200)
        self.project = Project.objects.create(name="QA")
        epic = Epic.objects.create(project=self.project, title="Data")
        self.req = Requirement.objects.create(epic=epic, title="Prices")
        self.sprint = Sprint.objects.create(name="Sprint", project=self.project)
        self.sprint.requirements.add(self.req)
        self.case = Case.objects.create(requirement=self.req, title="Inspect")
        self.step = TestStep.objects.create(test_case=self.case, position=1,
            instruction="Read", expected_result="Correct", check_type="MANUAL")
        self.run = create_run(self.case, None)
        self.result = self.run.step_results.get()
        self.review = reverse("run_review", args=[self.run.pk])
        self.download = reverse("download_evidence", args=[self.result.pk])

    def save(self, file=None, **extra):
        data = {f"status_{self.result.pk}": "PASSED",
                f"note_{self.result.pk}": "<script>unsafe</script>", **extra}
        if file:
            data.update({f"evidence_{self.result.pk}": file})
        return self.client.post(self.review, data)

    def trash(self, obj, action="move"):
        kind = "test" if obj == self.case else "requirement"
        return self.client.post(reverse("trash_change", args=[kind, obj.pk, action]),
                                {"confirm": action})

    def test_restore_requirement_keeps_sprint_and_history(self):
        self.save()
        self.trash(self.req)
        self.assertFalse(self.sprint.active_requirements.exists())
        self.assertContains(self.client.get(reverse("trash")), "Prices")
        self.assertEqual(self.client.get(reverse("run_detail", args=[self.run.pk])).status_code, 404)
        self.client.post(reverse("sprint_edit", args=[self.sprint.pk]), {"name":"Updated","state":"ACTIVE"})
        self.sprint.refresh_from_db()
        self.assertEqual(self.sprint.name, "Updated")
        self.trash(self.req, "restore")
        self.assertEqual(self.sprint.active_requirements.get().current_status, "VERIFIED")

    def test_trash_case_recalculates_status(self):
        self.save()
        self.trash(self.case)
        self.assertEqual(self.req.current_status, "WAITING")
        self.assertContains(self.client.get(reverse("trash")), "Inspect")
        self.trash(self.case, "restore")
        self.assertEqual(self.req.current_status, "VERIFIED")

    def test_trashed_parent_blocks_writes(self):
        self.trash(self.req)
        self.assertEqual(self.trash(self.case).status_code,404)
        self.assertEqual(self.save().status_code,404)
        self.assertEqual(self.client.post(reverse("test_copy",args=[self.case.pk])).status_code,404)

    def test_trashed_case_blocks_new_runs_and_steps(self):
        self.trash(self.case)
        for route, obj in [("run_create",self.case),("step_delete",self.step)]:
            self.assertEqual(self.client.post(reverse(route,args=[obj.pk])).status_code,404)
        self.assertEqual(self.client.get(reverse("test_detail",args=[self.case.pk])).status_code, 404)

    def test_evidence_roundtrip(self):
        self.assertContains(self.client.get(self.review), "Attach Evidence")
        response = self.save(SimpleUploadedFile("note.log", b"test log"))
        self.assertEqual(response.status_code,302)
        self.assertContains(self.client.get(response.url), "Download Evidence")
        self.assertEqual(Client().post(self.download).status_code,403)
        self.assertEqual(self.client.get(self.download).status_code,405)
        saved = self.client.post(self.download)
        self.assertEqual(saved.content, b"test log")
        self.assertIn("attachment", saved["Content-Disposition"])

    def test_invalid_attachment_leaves_draft(self):
        for name, data in [("x.png", b"invalid"),("x.exe", b"test"),("x.txt", b"x"*524289),
                           ("x.log", b"\xff")]:
            self.assertEqual(self.save(SimpleUploadedFile(name,data)).status_code,200)
        self.run.refresh_from_db()
        self.assertEqual(self.run.state,"DRAFT")
        self.assertFalse(Evidence.objects.exists())

    def test_evidence_uses_editor_session_only(self):
        self.assertNotContains(self.client.get(self.review), 'type="password"')
        response = self.save(SimpleUploadedFile("proof.txt", b"note"))
        self.assertNotContains(self.client.get(response.url), 'type="password"')
        self.assertEqual(self.client.post(self.download).content, b"note")
        self.client.post(reverse("lock"))
        self.assertEqual(self.client.post(self.download).status_code, 403)

    def test_viewer_cannot_upload(self):
        self.client.post(reverse("lock"))
        self.assertEqual(self.save(SimpleUploadedFile("proof.log", b"data")).status_code,403)
        self.assertFalse(Evidence.objects.exists())

    def test_sprint_delete_and_restore(self):
        listing = reverse("sprint_list", args=[self.project.pk])
        for action in ("move", "restore"):
            url = reverse("trash_change", args=["sprint", self.sprint.pk, action])
            self.assertContains(self.client.get(url), "Recently Deleted")
            self.assertRedirects(self.client.post(url, {"confirm":action}), reverse("trash"))
            self.assertEqual(self.client.get(listing).context["sprints"].exists(), action=="restore")
        self.assertEqual(self.sprint.requirements.get(),self.req)

    def test_cancel_and_restore_draft(self):
        url=reverse("draft_state", args=[self.run.pk])
        self.assertEqual(self.client.post(url,{"action":"cancel"}).status_code,302)
        self.assertContains(self.client.get(reverse("history",args=[self.project.pk])),"Restore Draft")
        self.assertEqual(self.save().status_code,409)
        self.assertRedirects(self.client.post(url,{"action":"restore"}),self.review)
        self.assertEqual(self.save().status_code,302)
        self.assertEqual(self.client.post(url,{"action":"cancel"}).status_code,409)

    def test_saved_run_rejects_duplicate_post(self):
        self.assertEqual(self.save().status_code,302)
        self.assertEqual(self.save().status_code,409)
        self.assertEqual(self.run.step_results.count(),1)

    def test_image_and_second_download(self):
        import base64
        png=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
        self.assertEqual(self.save(SimpleUploadedFile("sample.png",png)).status_code,302)
        for i in range(2):
            self.assertEqual(self.client.post(self.download).content,png)

    def test_sprint_direct_delete(self):
        page = self.client.get(reverse("sprint_detail",args=[self.sprint.pk]))
        self.assertContains(page,"Delete Sprint")
        self.assertNotContains(page,"Archive")
        self.assertContains(page,"Manage Sprint")

    def test_cancel_links(self):
        project = self.project.pk
        for route, args, destination, target in [
            ("project_create", [], "dashboard", []),
            ("project_edit", [project], "project_detail", [project]),
            ("epic_create", [project], "project_detail", [project]),
            ("epic_edit", [self.req.epic_id], "project_detail", [project]),
            ("requirement_create", [project], "project_detail", [project]),
            ("requirement_edit", [self.req.pk], "requirement_detail", [self.req.pk]),
            ("sprint_create", [project], "sprint_list", [project]),
            ("sprint_edit", [self.sprint.pk], "sprint_detail", [self.sprint.pk]),
            ("test_create", [project], "test_list", [project]),
            ("test_edit", [self.case.pk], "test_detail", [self.case.pk]),
            ("step_create", [self.case.pk], "test_detail", [self.case.pk]),
            ("step_edit", [self.step.pk], "test_detail", [self.case.pk]),
            ("run_create", [self.case.pk], "test_detail", [self.case.pk]),
        ]:
            with self.subTest(route=route):
                page = self.client.get(reverse(route, args=args))
                url = reverse(destination, args=target)
                self.assertContains(page, f'class="button button--secondary" href="{url}">Cancel</a>')
                self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.case.runs.count(), 1)
        self.assertEqual(self.req.test_cases.count(), 1)

    def test_cancel_linked_case_returns_to_requirement(self):
        page = self.client.get(reverse("test_create", args=[self.project.pk]), {"requirement": self.req.pk})
        self.assertEqual(page.context["cancel_url"], reverse("requirement_detail", args=[self.req.pk]))

    def test_remove_only_before_save(self):
        self.assertContains(self.client.get(self.review), 'type="button" class="remove-evidence"')
        response = self.save()
        self.assertNotContains(self.client.get(response.url), 'class="remove-evidence"')
        self.assertFalse(Evidence.objects.exists())

    def test_navigation_and_literal_titles(self):
        self.req.title = "check SKU and ID"
        self.req.save()
        page = self.client.get(reverse("requirement_detail", args=[self.req.pk]))
        self.assertContains(page, "<h1>check SKU and ID</h1>")
        self.assertContains(page, "Delete Requirement")
        self.assertContains(page, "← Project")
        self.assertContains(page, "Acceptance Criteria")
        for route, item, label in [
            ("project_detail", self.project, "All Projects"),
            ("epic_edit", self.req.epic, "Project"),
            ("requirement_edit", self.req, "Requirement"),
            ("test_detail", self.case, "Requirement"),
            ("sprint_detail", self.sprint, "Sprints"),
            ("run_review", self.run, "Test Case"),
        ]:
            with self.subTest(route=route):
                response = self.client.get(reverse(route, args=[item.pk]))
                self.assertContains(response, 'class="back-link"', count=1)
                self.assertContains(response, "← " + label)

    def test_workspace_and_delete_actions(self):
        dashboard = self.client.get(reverse("dashboard"))
        self.assertContains(dashboard, "<title>DataCheck · Quality Workspace</title>")
        self.assertContains(dashboard, 'class="separator"', count=2)
        from django.templatetags.static import static
        self.assertContains(dashboard, static("core/favicon.svg"))
        project = self.client.get(reverse("project_detail", args=[self.project.pk]))
        html = project.content.decode()
        self.assertLess(html.index("Edit Project"), html.index("Delete Project"))
        self.assertLess(html.index("Delete Project"), html.index("+ New Requirement"))
        self.assertContains(project, "Awaiting test results")
        self.assertContains(project, "All Statuses")

    def test_run_fingerprint_visibility(self):
        url = self.save().url
        self.assertNotContains(self.client.get(url), "FILE SHA-256")
        digest = "abc12345" * 8
        type(self.run).objects.filter(pk=self.run.pk).update(file_sha256=digest, file_name="products.csv")
        page = self.client.get(url)
        self.assertContains(page, f'title="{digest}"')
        self.assertContains(page, digest[:16] + "…" + digest[-12:])
        self.assertContains(page, "View Requirement")

    def test_saved_form_destinations(self):
        project = self.project.pk
        case = self.case.pk
        requirement = self.req.pk
        checks = [
            ("project_create", [], {"name": "New"}, "dashboard", []),
            ("epic_create", [project], {"title": "Stock", "priority": 3}, "project_detail", [project]),
            ("requirement_create", [project], {"epic": self.req.epic_id, "title": "Stock",
                "acceptance_criteria": "Stock is positive"}, "project_detail", [project]),
            ("sprint_create", [project], {"name": "QA", "goal": "Check", "state": "PLANNED"},
                "sprint_list", [project]),
            ("test_create", [project], {"title": "Review", "requirement": requirement},
                "requirement_detail", [requirement]),
            ("step_create", [case], {"instruction": "Review", "expected_result": "OK",
                "check_type": "MANUAL"}, "test_detail", [case]),
            ("run_review", [self.run.pk], {f"status_{self.result.pk}": "PASSED",
                f"note_{self.result.pk}": "OK"}, "test_detail", [case]),
        ]
        for route, args, data, parent, ids in checks:
            with self.subTest(route=route):
                url = reverse(route, args=args)
                self.assertContains(self.client.get(url), "data-save")
                response = self.client.post(url, data, HTTP_X_DATACHECK_SAVE="1")
                self.assertEqual(response.json()["parent"], reverse(parent, args=ids))
                self.assertEqual(self.client.get(response.json()["destination"]).status_code, 200)

    def test_unsaved_requirement_keeps_form(self):
        url = reverse("requirement_create", args=[self.project.pk])
        response = self.client.post(url, {"title": "Incomplete"}, HTTP_X_DATACHECK_SAVE="1")
        self.assertContains(response, "Acceptance Criteria")
        self.assertContains(response, "Incomplete")
        self.assertContains(response, "errorlist")
        self.assertFalse(Requirement.objects.filter(title="Incomplete").exists())
