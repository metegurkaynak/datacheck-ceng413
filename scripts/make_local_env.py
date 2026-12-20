"""Generate credentials for the local Compose demo without printing them."""
import os
import secrets
from pathlib import Path

destination = Path(__file__).resolve().parent.parent / ".env"
if destination.exists():
    raise SystemExit(".env already exists; nothing was overwritten.")
content = (
    "# Local Docker Compose development only. Do not commit or share this file.\n"
    "DJANGO_DEBUG=1\n"
    f"DJANGO_SECRET_KEY={secrets.token_urlsafe(48)}\n"
    f"DATACHECK_EDITOR_KEY={secrets.token_urlsafe(24)}\n"
    f"DATACHECK_TRASH_KEY={secrets.token_urlsafe(24)}\n"
    f"DATACHECK_EVIDENCE_KEY={secrets.token_urlsafe(24)}\n"
    "POSTGRES_DB=datacheck\nPOSTGRES_USER=datacheck\n"
    f"POSTGRES_PASSWORD={secrets.token_hex(24)}\n"
)
descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(descriptor, "w", encoding="utf-8") as output:
    output.write(content)
print("Created local .env. Its values were not printed.")
