"use strict";

document.querySelectorAll("form[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
});

const boardUrl = document.body.dataset.boardUrl;
const labels = { VERIFIED: "Verified", PASSED: "Passed", FAILED: "Failed", WAITING: "Waiting for tests", NOT_RUN: "Not run" };
if (boardUrl) {
  let busy = false;
  const refresh = async () => {
    if (busy || document.hidden) return;
    busy = true;
    try {
      const response = await fetch(boardUrl, { headers: { Accept: "application/json" }, cache: "no-store" });
      if (!response.ok) return;
      const data = await response.json();
      Object.entries(data.counts).forEach(([key, value]) => {
        document.querySelectorAll(`[data-stat="${key}"]`).forEach((node) => { node.textContent = value; });
      });
      data.requirements.forEach((requirement) => {
        document.querySelectorAll(`[data-requirement-status="${requirement.id}"] .badge`).forEach((node) => {
          node.textContent = labels[requirement.status] || requirement.status;
          const style = requirement.status === "VERIFIED" ? "passed" : requirement.status === "FAILED" ? "failed" : "waiting";
          node.className = `badge badge--${style}`;
        });
      });
    } catch (_) {
      // The next refresh retries without interrupting the user's work.
    } finally {
      busy = false;
    }
  };
  window.setInterval(refresh, 3000);
}
