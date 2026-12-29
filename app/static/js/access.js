/* Settings: the account's password and the Cloudflare API token. */
import { api, setBusy } from "../ui/js/api.js";
import { formError } from "../ui/js/dom.js";
import { toast } from "../ui/js/toast.js";
import { saved } from "./updater.js";

function onSave(id, url, done) {
  var form = document.getElementById(id);
  if (!form) return;
  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var button = form.querySelector("button[type=submit]"), error = form.querySelector(".form-error");
    formError(error, "");
    setBusy(button, true);
    api(url, Object.fromEntries(new FormData(form))).then(function (data) {
      form.reset();
      done(data);
    }).catch(function (err) {
      formError(error, err.message);
    }).finally(function () { setBusy(button, false); });
  });
}

onSave("password-form", "/account/password", function () { toast("Password changed; other browsers are signed out"); });

onSave("token-form", "/settings/token", function (data) {
  document.getElementById("token-hint").textContent = data.hint;
  var since = document.getElementById("token-since");
  if (since) since.textContent = "since just now";
  saved(data.apply);
  if (!data.apply) toast("Token replaced");
});
