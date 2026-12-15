from django import forms
from django.conf import settings

from .models import Epic, Project, Requirement, ResultStatus, Sprint, TestCase, TestStep


class ProjectForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = ["name", "description"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}


class EpicForm(forms.ModelForm):
    class Meta:
        model = Epic
        fields = ["title", "description", "priority"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}


class RequirementForm(forms.ModelForm):
    class Meta:
        model = Requirement
        fields = ["epic", "title", "description", "acceptance_criteria"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "acceptance_criteria": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, project, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["epic"].queryset = project.epics.filter(is_archived=False)
        self.fields["acceptance_criteria"].help_text = (
            "Describe a measurable condition, such as: every price is numeric "
            "and at least zero."
        )


class SprintForm(forms.ModelForm):
    requirements = forms.ModelMultipleChoiceField(
        queryset=Requirement.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = Sprint
        fields = ["name", "goal", "start_date", "end_date", "state", "requirements"]
        widgets = {
            "goal": forms.Textarea(attrs={"rows": 3}),
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, project, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["requirements"].queryset = Requirement.objects.filter(
            epic__project=project,
            epic__is_archived=False,
        )
        if self.instance.pk and not self.is_bound:
            self.initial["requirements"] = self.instance.requirements.values_list(
                "pk", flat=True
            )


class TestCaseForm(forms.ModelForm):
    class Meta:
        model = TestCase
        fields = ["requirement", "title", "description"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, project, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["requirement"].queryset = Requirement.objects.filter(
            epic__project=project,
            epic__is_archived=False,
        )


class TestStepForm(forms.ModelForm):
    class Meta:
        model = TestStep
        fields = [
            "instruction",
            "expected_result",
            "check_type",
            "column_name",
            "lower_bound",
            "upper_bound",
        ]
        widgets = {"expected_result": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["column_name"].help_text = (
            "Use the exact CSV header, for example product_id or price."
        )
        self.fields["lower_bound"].help_text = (
            "For range checks only. Bounds are inclusive; at least one is required."
        )

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("check_type") != TestStep.Check.RANGE:
            cleaned["lower_bound"] = cleaned["upper_bound"] = None
        if cleaned.get("check_type") == TestStep.Check.MANUAL:
            cleaned["column_name"] = ""
        return cleaned


class CSVUploadForm(forms.Form):
    file = forms.FileField(
        label="CSV file",
        required=False,
        widget=forms.ClearableFileInput(attrs={"accept": ".csv"}),
    )

    def clean_file(self):
        uploaded = self.cleaned_data["file"]
        if uploaded is None:
            return None

        if not uploaded.name.lower().endswith(".csv"):
            raise forms.ValidationError("Choose a .csv file.")
        if uploaded.size > settings.CSV_MAX_BYTES:
            raise forms.ValidationError("The file exceeds the 1 MiB upload limit.")
        return uploaded


class RunReviewForm(forms.Form):
    def __init__(self, *args, run, **kwargs):
        super().__init__(*args, **kwargs)
        self.results = list(run.step_results.all())

        for result in self.results:
            self.fields[f"status_{result.pk}"] = forms.ChoiceField(
                label="QA result",
                choices=ResultStatus.choices,
                initial=result.qa_status,
            )
            self.fields[f"note_{result.pk}"] = forms.CharField(
                label="Explanation",
                required=False,
                max_length=2000,
                initial=result.explanation,
                widget=forms.Textarea(
                    attrs={
                        "rows": 2,
                        "placeholder": "Explain a different decision, or add an observation.",
                    }
                ),
            )

    def clean(self):
        cleaned = super().clean()
        for result in self.results:
            status = cleaned.get(f"status_{result.pk}")
            note = cleaned.get(f"note_{result.pk}", "")
            if (
                status
                and status != result.suggested_status
                and result.suggested_status != ResultStatus.NOT_RUN
                and not note.strip()
            ):
                self.add_error(
                    f"note_{result.pk}",
                    "Explain why your result differs from the automated observation.",
                )
        return cleaned

    def decisions(self):
        return {
            result.pk: (
                self.cleaned_data[f"status_{result.pk}"],
                self.cleaned_data[f"note_{result.pk}"],
            )
            for result in self.results
        }

    def cards(self):
        return [
            {
                "result": result,
                "status_field": self[f"status_{result.pk}"],
                "note_field": self[f"note_{result.pk}"],
            }
            for result in self.results
        ]