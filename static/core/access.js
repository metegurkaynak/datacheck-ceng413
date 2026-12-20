"use strict";
(() => {
  const dialog = document.getElementById("access-dialog");
  if (dialog) {
    const form = dialog.querySelector("form");
    const field = form.elements.editor_key;
    const error = document.getElementById("access-error");
    const submit = form.querySelector('[type="submit"]');
    const cancel = form.querySelector("[data-close]");
    document.getElementById("unlock-editing").onclick = () => dialog.showModal();
    cancel.onclick = () => dialog.close();
    dialog.oncancel = e => { if (cancel.disabled) e.preventDefault(); };
    dialog.onclose = () => {
      form.reset();
      if (!submit.disabled) error.hidden = true;
      field.removeAttribute("aria-invalid");
    };
    form.onsubmit = async event => {
      event.preventDefault();
      if (submit.disabled) return;
      submit.disabled = cancel.disabled = true;
      error.hidden = true;
      let waiting = false;
      try {
        const response = await fetch(form.action, {method:"POST", body:new FormData(form)});
        const data = await response.json();
        if (response.ok && data.editor) {
          location.reload();
          return;
        }
        error.hidden = false;
        error.textContent = data.error;
        field.setAttribute("aria-invalid","true");
        if (response.status === 429) {
          keyCountdown(error, Number(response.headers.get("Retry-After")), submit);
          waiting = true;
        }
      } catch {
        error.hidden = false;
        error.textContent = "Could not enable editing. Refresh the page and try again.";
      } finally {
        field.value = "";
        cancel.disabled = false;
        if (!waiting) submit.disabled = false;
        field.focus();
      }
    };
  }
  const lock = document.getElementById("lock-editing");
  if (lock) {
    const viewerDialog = document.getElementById("viewer-dialog");
    document.getElementById("show-lock").onclick = () => viewerDialog.showModal();
    viewerDialog.querySelector("[data-close]").onclick = () => viewerDialog.close();
    let lastSent = Date.now();
    let pending = false;
    async function check(activity) {
      if (pending || document.hidden) return;
      if (activity && Date.now() - lastSent < 15000) return;
      pending = true;
      const data = new FormData(lock);
      if (activity) data.set("activity", "1");
      try {
        const response = await fetch(lock.dataset.status, {method:"POST",body:data});
        if (response.status === 403 || (response.ok && !(await response.json()).editor)) {
          location.replace(lock.dataset.home);
        } else if (activity && response.ok) lastSent = Date.now();
      } catch { /* The next status check retries. Server checks still apply. */ }
      finally { pending = false; }
    }
    for (const type of ["pointerdown","keydown","input","wheel"]) {
      document.addEventListener(type, e => { if (e.isTrusted) check(true); }, {passive:true});
    }
    setInterval(() => check(false), 15000);
    document.addEventListener("visibilitychange", () => check(false));
  }
  window.addEventListener("pageshow", e => { if (e.persisted) location.reload(); });
})();
