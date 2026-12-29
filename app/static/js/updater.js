/* Whatever tells the updater's container to do something: [data-updater] names
 * the action, and [data-ask] is a question to put first. */
import { api, setBusy } from "../ui/js/api.js";
import { ask } from "../ui/js/ask.js";
import { reloadWith, toast, toastError } from "../ui/js/toast.js";

export function runUpdater(action) {
  return api("/updater/" + action).then(function (data) { reloadWith(data.message); });
}

// After something is saved: whether the updater is running with it yet.
export function saved(needsApplying) {
  var notice = document.getElementById("drift");
  if (notice) notice.hidden = !needsApplying;
  if (!needsApplying) return;
  toast("Saved, not applied yet", "Apply", function () {
    toast("Applying…");
    runUpdater("apply").catch(toastError);
  });
}

function confirmed(el) {
  if (!el.hasAttribute("data-ask")) return Promise.resolve(true);
  return ask({
    title: el.getAttribute("data-ask"),
    text: el.getAttribute("data-ask-text"),
    action: el.getAttribute("data-ask-action"),
    danger: true
  });
}

document.addEventListener("click", function (e) {
  var el = e.target.closest("[data-updater]");
  if (!el) return;
  confirmed(el).then(function (yes) {
    if (!yes) return;
    var inMenu = el.classList.contains("menuopt");
    // The menu has closed, so its button shows the work instead.
    var shown = inMenu ? el.closest(".menu").querySelector(".menubtn") : el;
    if (inMenu) toast("Working…");
    shown.classList.add("is-busy");
    setBusy(shown, true);
    runUpdater(el.getAttribute("data-updater")).catch(function (err) {
      shown.classList.remove("is-busy");
      setBusy(shown, false);
      toastError(err);
    });
  });
});
