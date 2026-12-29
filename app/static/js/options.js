/* Settings: every control named by [data-option] saves as it is changed. A
 * value that is refused stays in its field with the reason under it; a switch
 * goes back. */
import { api } from "../ui/js/api.js";
import { formError } from "../ui/js/dom.js";
import { toastError } from "../ui/js/toast.js";
import { saved } from "./updater.js";

function showError(el, message) {
  var error = el.closest(".option").querySelector(".form-error");
  formError(error, message);
  if (message) el.setAttribute("aria-invalid", "true");
  else el.removeAttribute("aria-invalid");
}

// "Something else…" isn't a value of its own: it shows the field for one.
function showCustom(select) {
  var input = document.getElementById(select.getAttribute("data-custom"));
  var custom = select.value === "";
  input.hidden = !custom;
  if (custom) input.focus();
  return custom;
}

function save(el) {
  var key = el.getAttribute("data-option"), isSwitch = el.type === "checkbox";
  var body = {};
  body[key] = isSwitch ? el.checked : el.value;
  api("/settings", body).then(function (data) {
    if (!isSwitch) {
      showError(el, "");
      // As stored: an emptied number goes back to its default.
      if (key in data.values && el.tagName !== "SELECT") el.value = data.values[key];
    }
    if ("apply" in data) saved(data.apply);
  }).catch(function (err) {
    if (!isSwitch) return showError(el, err.message);
    el.checked = !el.checked;
    toastError(err);
  });
}

document.querySelectorAll("[data-option]").forEach(function (el) {
  el.addEventListener("change", function () {
    if (el.hasAttribute("data-custom") && showCustom(el)) return;
    save(el);
  });
});

// Closing the window with a field still being typed in keeps what was typed.
var modal = document.getElementById("settings-modal");
if (modal) {
  modal.addEventListener("closing", function () {
    if (modal.contains(document.activeElement)) document.activeElement.blur();
  });
}
