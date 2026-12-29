/* Sign-in and setup post plain forms. Checking a token or installing the
 * updater takes seconds, so the button says so meanwhile. */
import { setBusy } from "../ui/js/api.js";

document.querySelectorAll("form[data-busy]").forEach(function (form) {
  var button = form.querySelector("button[type=submit]");
  form.addEventListener("submit", function () { setBusy(button, true); });
  // Back from the next page, the browser may show this one as it was left.
  window.addEventListener("pageshow", function (e) { if (e.persisted) setBusy(button, false); });
});
