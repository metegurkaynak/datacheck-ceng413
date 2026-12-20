from pathlib import Path
from django.core.exceptions import ValidationError
from .key_limits import check_key
from .models import Evidence


def attachments(request, run):
    if not request.FILES:
        return []
    error, wait = check_key(request, "evidence")
    if error:
        request.key_wait = wait
        raise ValidationError(error)
    if len(request.FILES) > 4:
        raise ValidationError("Attach at most four evidence files per run.")
    fields = {f"evidence_{step.pk}": step for step in run.step_results.all()}
    items = []
    for field, files in request.FILES.lists():
        if field not in fields or len(files) != 1:
            raise ValidationError("Choose one file per step.")
        upload = files[0]
        if not 0 < upload.size <= 512 * 1024 or len(upload.name) > 180:
            raise ValidationError("Use a non-empty file up to 512 KiB with a short name.")
        data = upload.read()
        ext = Path(upload.name).suffix.lower()
        if ext in (".txt", ".log"):
            try:
                data.decode("utf-8")
            except UnicodeError:
                raise ValidationError("Logs and text must use UTF-8.")
            valid = b"\0" not in data
        elif ext == ".png":
            valid = data.startswith(b"\x89PNG\r\n\x1a\n") and data.endswith(b"IEND\xaeB`\x82")
        elif ext in (".jpg", ".jpeg"):
            valid = data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9")
        else:
            valid = False
        if not valid:
            raise ValidationError("Check the file type and contents. Use PNG, JPEG, TXT or LOG.")
        items.append(Evidence(result=fields[field], name=upload.name, data=data))
    return items
