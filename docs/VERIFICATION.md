# Verification record

## 16 December 2026

[Live application](https://ceng413-230212058.okan-uni.atptech.services/) · [Source revision](https://github.com/metegurkaynak/datacheck-ceng413/commit/424a7ae13a26b08d581765ccdc6e31c18ffc987a)

### Automated checks

The GitHub archive identifies commit 424a7ae. In a separate Python 3.12 environment, static collection succeeded, Django reported no system issues, the migration check found no changes and all 37 tests passed. These checks used the local development configuration.

The GitHub Actions history shows DataCheck checks #6 passed on main for this commit in 37 seconds. The workflow includes Django tests, migration checks, a dependency audit and a Docker smoke test for both health endpoints and UID 10001. The first run failed. Runs #2 through #6 passed. Docker and the dependency audit were not repeated in the archive review.

### VibeHub

Image scans blocked the first two builds. Build 20261216.3 passed the scan and build gate, but the initial rollout failed health checks. After the host configuration change, the team reported healthy service and demonstrated the following runs in the deployed application.

| Requirement | Invalid CSV | Corrected CSV | Manual review |
| --- | --- | --- | --- |
| REQ-001 Product Price Validation | #1 Failed, price -10 on line 3 | #2 Passed | — |
| REQ-002 Unique Product IDs | #3 Failed | #4 Passed | — |
| REQ-003 Required Product Fields | #5 Failed | #6 Passed | #7 Passed, no upload |

Run #1 retained its failed step and QA explanation after the retest. The active sprint showed three verified requirements, zero failed and zero waiting. Four tests were linked across the three requirements. These seven data reviews are separate from the automated code suite.

The screenshots document the displayed results. They do not independently measure browser refresh latency or guarantee continued availability.
