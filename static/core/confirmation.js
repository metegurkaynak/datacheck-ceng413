"use strict";
// Native dialogs keep keyboard focus inside the confirmation and return it on close.
const itemDialog = document.getElementById("item-dialog");
if (itemDialog && typeof itemDialog.showModal === "function") {
  const content = itemDialog.querySelector(".dialog-content");
  function setContent(node) {
    content.textContent = "";
    if (node) content.appendChild(node);
  }
  const closeButton = itemDialog.querySelector(".dialog-close");
  // A direct visit or a missed click handler should still use the same dialog.
  const standalone = document.querySelector("main section[data-item-confirmation]");
  let itemURL = standalone ? location.origin + location.pathname : null;
  function matchesAction(form) {
    return form && form.method === "post" && form.action === itemURL &&
      form.querySelector('input[type="hidden"][name="confirm"]');
  }
  const returnLink = document.querySelector("main .back-link");
  if (standalone && returnLink) {
    setContent(standalone);
    itemDialog.showModal();
    (standalone.querySelector("input[type=password], [data-dismiss]") || closeButton).focus();
  }
  let draftForm;
  document.addEventListener("submit", event => {
    const form = event.target;
    if (!form.matches("form[data-confirm]")) return;
    event.preventDefault();
    if (itemDialog.open) return;
    draftForm = form;
    const panel = document.getElementById("draft-confirmation").content.cloneNode(true);
    panel.querySelector("h1").textContent = form.dataset.confirm;
    panel.querySelector("p").textContent = form.dataset.detail;
    panel.querySelector("[data-proceed]").textContent = form.dataset.action;
    setContent(panel);
    itemDialog.showModal();
    content.querySelector("[data-dismiss]").focus();
  }, true);
  let loading;
  let submitting = false;

  function showMessage(text) {
    const message = document.createElement("p");
    message.id = "confirm-title";
    message.setAttribute("role", "status");
    message.textContent = text;
    setContent(message);
  }

  async function showConfirmation(response) {
    const page = new DOMParser().parseFromString(await response.text(), "text/html");
    const section = page.querySelector("section[data-item-confirmation]");
    if (!section) throw new Error("Confirmation unavailable");
    const form = section.querySelector("form");
    if (form && !matchesAction(form)) throw new Error("Unexpected confirmation action");
    setContent(section);
    const alert = section.querySelector("[data-wait]");
    if (alert && Number(alert.dataset.wait)) {
      keyCountdown(alert, Number(alert.dataset.wait), section.querySelector("button[type=submit]"));
    }
    (section.querySelector("input[type=password], [data-dismiss]") || closeButton).focus();
  }

  document.addEventListener("click", async event => {
    const trigger = event.target.closest("button[data-confirm-item]");
    if (!trigger || event.defaultPrevented || itemDialog.open) return;
    event.preventDefault();
    const target = new URL(trigger.dataset.confirmItem, location.href);
    if (target.origin !== location.origin) return;
    itemURL = target.href;
    loading = new AbortController();
    const signal = loading.signal;
    showMessage("Loading…");
    itemDialog.showModal();
    try {
      const response = await fetch(itemURL, { signal, cache: "no-store", headers: { "X-Item-Dialog": "1" } });
      if (!signal.aborted) await showConfirmation(response);
    } catch {
      if (!signal.aborted) showMessage("Could not open this item. Refresh the page and try again.");
    }
  });

  itemDialog.addEventListener("click", event => {
    if (draftForm && event.target.closest("[data-proceed]")) {
      event.target.disabled = true;
      draftForm.submit();
      return;
    }
    const dismiss = event.target.closest("[data-dismiss]");
    if (dismiss) event.preventDefault();
    if (!submitting && (dismiss || event.target === itemDialog)) itemDialog.close();
  });
  itemDialog.addEventListener("cancel", event => {
    if (submitting) event.preventDefault();
  });
  itemDialog.addEventListener("close", () => {
    if (itemDialog.open) return;
    itemURL = null;
    if (standalone && returnLink) location.replace(returnLink.href);
    draftForm = null;
    loading?.abort();
    setContent();
  });

  itemDialog.addEventListener("submit", async event => {
    event.preventDefault();
    if (submitting) return;
    if (!matchesAction(event.target)) {
      showMessage("Could not open this item. Refresh the page and try again.");
      return;
    }
    submitting = true;
    closeButton.disabled = true;
    const form = event.target;
    const button = form.querySelector("button[type=submit]");
    button.disabled = true;
    try {
      const response = await fetch(itemURL, {
        method: "POST", body: new FormData(form), headers: { "X-Item-Dialog": "1" }
      });
      if (response.ok && response.headers.get("content-type")?.includes("application/json")) {
        const { destination } = await response.json();
        location.assign(destination);
        return;
      }
      if ([403, 429].includes(response.status)) await showConfirmation(response);
      else showMessage("This item is no longer available. Refresh the page.");
    } catch {
      showMessage("Could not confirm the change. Refresh before trying again.");
    } finally {
      submitting = false;
      closeButton.disabled = false;
    }
  });
}

function keyCountdown(alert, seconds, button) {
  const end = Date.now() + seconds * 1000;
  if (button) button.disabled = true;
  function tick() {
    if (!alert.isConnected) return;
    const left = Math.max(0, Math.ceil((end - Date.now()) / 1000));
    if (!left) {
      if (button) button.disabled = false;
      alert.textContent = "You can try again. 5 attempts available.";
      return;
    }
    const time = new Date(left * 1000).toISOString().slice(11, 19);
    alert.textContent = "Too many incorrect attempts. Try again in " + time + ".";
    setTimeout(tick, 1000);
  }
  tick();
}
