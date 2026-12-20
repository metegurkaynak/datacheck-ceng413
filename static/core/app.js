"use strict";

document.querySelectorAll("form[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
});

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
    const page = new DOMParser().parseFromString(await response.text(), "text/html");
    const errors = Array.from(page.querySelectorAll("form[data-save] .errorlist li"));
    problem.textContent = errors.map(item => item.textContent).join(" ") ||
      "Save failed. Check the current record and your entries before trying again.";
  } catch {
    problem.textContent = "Could not confirm the save. Check the record before trying again.";
  }
  releaseForm(form);
  form.prepend(problem);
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

// Native dialogs keep keyboard focus inside the confirmation and return it on close.
// The links and POST forms also work without JavaScript.
const itemDialog = document.getElementById("item-dialog");
if (itemDialog && typeof itemDialog.showModal === "function") {
  const content = itemDialog.querySelector(".dialog-content");
  const closeButton = itemDialog.querySelector(".dialog-close");
  let loading;
  let submitting = false;

  function showMessage(text) {
    const message = document.createElement("p");
    message.id = "confirm-title";
    message.setAttribute("role", "status");
    message.textContent = text;
    content.replaceChildren(message);
  }

  async function showConfirmation(response) {
    const page = new DOMParser().parseFromString(await response.text(), "text/html");
    const section = page.querySelector(".confirm-body");
    if (!section) throw new Error("Confirmation unavailable");
    content.replaceChildren(section);
    (section.querySelector("input[type=password], [data-dismiss]") || closeButton).focus();
  }

  document.addEventListener("click", async event => {
    const link = event.target.closest("a[data-confirm-item]");
    if (!link || event.defaultPrevented || event.button || event.ctrlKey || event.metaKey ||
        event.shiftKey || event.altKey || itemDialog.open) return;
    event.preventDefault();
    loading = new AbortController();
    const signal = loading.signal;
    showMessage("Loading…");
    itemDialog.showModal();
    try {
      const response = await fetch(link.href, { signal, cache: "no-store" });
      if (!signal.aborted) await showConfirmation(response);
    } catch {
      if (!signal.aborted) showMessage("Could not open this item. Refresh the page and try again.");
    }
  });

  itemDialog.addEventListener("click", event => {
    const dismiss = event.target.closest("[data-dismiss]");
    if (dismiss) event.preventDefault();
    if (!submitting && (dismiss || event.target === itemDialog)) itemDialog.close();
  });
  itemDialog.addEventListener("cancel", event => {
    if (submitting) event.preventDefault();
  });
  itemDialog.addEventListener("close", () => {
    loading?.abort();
    content.replaceChildren();
  });

  itemDialog.addEventListener("submit", async event => {
    event.preventDefault();
    if (submitting) return;
    submitting = true;
    closeButton.disabled = true;
    const form = event.target;
    const button = form.querySelector("button[type=submit]");
    button.disabled = true;
    try {
      const response = await fetch(form.action, {
        method: "POST", body: new FormData(form), headers: { "X-Item-Dialog": "1" }
      });
      if (response.ok && response.headers.get("content-type")?.includes("application/json")) {
        const { destination } = await response.json();
        location.assign(destination);
        return;
      }
      if (response.status === 403) await showConfirmation(response);
      else showMessage("This item is no longer available. Refresh the page.");
    } catch {
      showMessage("Could not confirm the change. Refresh before trying again.");
    } finally {
      submitting = false;
      closeButton.disabled = false;
    }
  });
}
