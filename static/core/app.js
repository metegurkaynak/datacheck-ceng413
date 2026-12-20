"use strict";

const boardUrl = document.body.dataset.boardUrl;
const labels = { VERIFIED: "Verified", PASSED: "Passed", FAILED: "Failed", WAITING: "Pending", NOT_RUN: "Not Run" };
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

// A second submit should not send another request while the first is pending.
document.addEventListener("submit", event => {
  const form = event.target;
  if (event.defaultPrevented || form.method !== "post" || form.hasAttribute("data-download")) return;
  if (form.dataset.pending) {
    event.preventDefault();
    return;
  }
  form.dataset.pending = "true";
  form.setAttribute("aria-busy", "true");
  if (form.hasAttribute("data-save") && window.fetch) {
    event.preventDefault();
    saveForm(form);
  }
  // Let the browser include the clicked button's name/value (e.g. step direction).
  setTimeout(() => {
    if (!form.dataset.pending) return;
    form.querySelectorAll("button:enabled").forEach(button => {
      button.dataset.original = button.textContent;
      button.disabled = true;
      if (button === event.submitter && !button.name) button.textContent = "Saving…";
    });
  }, 0);
});
function releaseForm(form) {
  delete form.dataset.pending;
  form.removeAttribute("aria-busy");
  form.querySelectorAll("button[data-original]").forEach(button => {
    button.disabled = false;
    button.textContent = button.dataset.original;
    delete button.dataset.original;
  });
}

window.addEventListener("pageshow", event => {
  // A cached form may still occupy an entry now pointing at its parent.
  if (event.persisted && history.state?.savedParent && document.querySelector("form[data-save]")) {
    location.replace(history.state.savedParent);
    return;
  }
  document.querySelectorAll("form[data-pending]").forEach(releaseForm);
});

async function saveForm(form) {
  const problem = document.createElement("div");
  problem.className = "notice";
  problem.setAttribute("role", "alert");
  problem.tabIndex = -1;
  form.querySelector("[data-save-error]")?.remove();
  form.querySelectorAll(".errorlist").forEach(node => node.remove());
  problem.dataset.saveError = "true";
  try {
    const response = await fetch(form.action, {
      method: "POST", body: new FormData(form), headers: { "X-DataCheck-Save": "1" }
    });
    if (response.ok && response.headers.get("Content-Type")?.includes("application/json")) {
      const { parent, destination } = await response.json();
      // Replace only the saved form. Returning loads the updated list or detail.
      history.replaceState({ savedParent: parent }, "", parent);
      location.assign(destination);
      return;
    }
    if (response.status === 429) problem.dataset.wait = response.headers.get("Retry-After");
    const page = new DOMParser().parseFromString(await response.text(), "text/html");
    const errors = Array.from(page.querySelectorAll("form[data-save] .errorlist li"));
    problem.textContent = errors.map(item => item.textContent).join(" ") ||
      "Save failed. Check the current record and your entries before trying again.";
  } catch {
    problem.textContent = "Could not confirm the save. Check the record before trying again.";
  }
  releaseForm(form);
  form.prepend(problem);
  if (problem.dataset.wait) keyCountdown(problem, Number(problem.dataset.wait));
  problem.focus();
}

// Clear only the selected step's unsaved attachment.
document.querySelectorAll(".evidence-box").forEach(box => {
  const input = box.querySelector('input[type="file"]');
  const remove = box.querySelector(".remove-evidence");
  const message = box.querySelector(".evidence-message");
  function sync() {
    remove.hidden = input.files.length === 0;
    message.textContent = "";
  }
  input.addEventListener("change", sync);
  window.addEventListener("pageshow", sync);
  remove.addEventListener("click", () => {
    input.value = "";
    sync();
    message.textContent = "File removed.";
    input.focus();
  });
  sync();
});

// Only the shortened digest is displayed. Copy the full value from its tooltip.
document.querySelectorAll(".hash-row").forEach(row => {
  const code = row.querySelector("code");
  const button = row.querySelector(".copy-hash");
  const short = code.textContent;
  const digest = code.title;
  code.addEventListener("focus", () => { code.textContent = digest; });
  code.addEventListener("blur", () => { code.textContent = short; });
  button.hidden = false;
  let timer;
  button.addEventListener("click", async () => {
    clearTimeout(timer);
    try {
      await navigator.clipboard.writeText(digest);
      button.textContent = "Copied ✓";
    } catch {
      code.focus();
      const selection = window.getSelection();
      selection.selectAllChildren(code);
      button.textContent = "Copy Manually";
    }
    timer = setTimeout(() => { button.textContent = "Copy"; }, 2000);
  });
});

document.querySelectorAll("form[data-download]").forEach(form => {
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const button = form.querySelector("button:not([type=button])");
    button.disabled = true;
    form.querySelector("[data-download-error]")?.remove();
    try {
      const response = await fetch(form.action, {method:"POST", body:new FormData(form)});
      if (!response.ok) {
        const alert = document.createElement("p");
        alert.dataset.downloadError = "";
        alert.setAttribute("role", "alert");
        form.append(alert);
        if (response.status === 429) keyCountdown(alert, Number(response.headers.get("Retry-After")));
        else alert.textContent = response.status === 403 ? await response.text() : "Download unavailable.";
        return;
      }
      const link = document.createElement("a");
      const disposition = response.headers.get("Content-Disposition") || "";
      const encoded = disposition.match(/filename\*=utf-8''([^;]+)/i);
      link.download = encoded ? decodeURIComponent(encoded[1]) : disposition.match(/filename="([^"]+)"/)?.[1] || "evidence";
      link.href = URL.createObjectURL(await response.blob());
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    } catch {
      window.alert("Download failed. Try again.");
    } finally {
      form.querySelector("input[type=password]").value = "";
      button.disabled = false;
    }
  });
});
