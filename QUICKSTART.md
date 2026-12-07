# DataCheck on Windows

1. Install Python 3.12 or 3.13 and extract the entire archive.
2. Open the DataCheck folder containing manage.py and double-click start-local.bat.
3. When the development server starts, open http://127.0.0.1:8000/. Keep the terminal open. Press Ctrl+C to stop the server.

The launcher installs dependencies, prepares the SQLite database, and adds sample data. The first setup needs an internet connection. Existing records are stored in var/db.sqlite3.

## Try the demo

1. Open **Product Data Migration** and open **Sprints & board** in a second tab.
2. Select **Test cases → Prices are numeric and non-negative → Run CSV check**.
3. Upload samples/invalid_products.csv. The numeric check passes and the negative price check fails. Select **Save QA results**.
4. Repeat with samples/valid_products.csv. Confirm that the requirement becomes **Verified** and that **Run history** retains both runs.

See README.md for manual commands and docs/TEAM_RESPONSIBILITIES.md for the division of work.
