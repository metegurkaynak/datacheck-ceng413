# Viewer and Editor access

DataCheck opens in Viewer mode. The shared Editor Key grants editing across the entire workspace. These modes are independent of VibeHub project membership.

| Action | Viewer | Editor |
| --- | --- | --- |
| Browse projects, requirements, sprint boards, test definitions and saved results | Yes | Yes |
| Create or edit records, copy tests, run checks, review drafts and save QA decisions | No | Yes |
| Delete, restore or permanently delete records | No | Also requires the trash key |
| Upload or download evidence | No | Also requires the evidence key |

Choose **Editor Access** to enter the Editor Key. Use **Switch to Viewer** before leaving a shared computer. The server checks access on each request and locks after 30 minutes without activity. Automatic polling does not keep the session open. Five incorrect entries trigger a one-minute wait, with longer waits for repeated failures. Limits are scoped to a browser cookie and key category.

Saved QA notes and results are publicly readable. Use synthetic data. Shared access does not identify individuals or assign project-specific roles.

## Verification

89 Django tests passed locally, including direct requests, CSRF, editor key rotation, idle expiry, manual locking and retry limits. Two independent local HTTP clients verified that one editor can save a project while the viewer cannot, and that locking prevents further changes. Static collection and migration checks passed. Local Qt WebEngine checks covered item dialogs, cancellation, restoration, permanent deletion, editing, filtering, CSV review, attachments, draft actions and returning to Viewer. Hosted rollout remains unverified.

## AI usage note

Codex assisted with the two access modes, server checks, templates and tests. An initial recovery test advanced the clock beyond the session lifetime. The test now reopens editing before checking the expired record. The 15-day recovery deadline remains unchanged.

See [VibeHub deployment](VIBEHUB_DEPLOYMENT.md) for rollout instructions.
