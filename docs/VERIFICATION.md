# DataCheck Verification

## 2026-12-16 - Deployment and demo

All 37 automated tests passed locally. GitHub Actions also passed for [commit 424a7ae](https://github.com/metegurkaynak/datacheck-ceng413/commit/424a7ae13a26b08d581765ccdc6e31c18ffc987a). After the Django host configuration fix, VibeHub reported a healthy service.

The team ran seven checks in the deployed application. All three requirements finished as Verified.

| Requirement | Invalid CSV | Corrected CSV |
| --- | --- | --- |
| REQ-001 Product Price Validation | #1 Failed | #2 Passed |
| REQ-002 Unique Product IDs | #3 Failed | #4 Passed |
| REQ-003 Required Product Fields | #5 Failed | #6 Passed |

Run #7 passed after a manual review of REQ-003 without a CSV upload. Run #1 retained the negative price (-10 on line 3) and the QA explanation after the successful retest.

## 2026-12-20 - Local verification

All 74 Django tests passed on SQLite. Checks covered CSV validation, draft cancellation, QA results, evidence attachments and recovery. Simulated time checks confirmed the 15-day recovery period. Permanent deletion required separate confirmation.

Django system checks, migration checks and static file collection passed. Browser interactions were simulated. Live browser testing, GitHub Actions and VibeHub deployment remain unverified for this update.
