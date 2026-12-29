/* Settings: the generated configuration, read each time its section is seen
 * so it follows what was just changed. */
import { get } from "../ui/js/api.js";
import { formError } from "../ui/js/dom.js";
import { toast, toastError } from "../ui/js/toast.js";

var modal = document.getElementById("settings-modal");
var code = document.getElementById("configuration");

// navigator.clipboard is only there over HTTPS, and most consoles are on
// plain HTTP at home.
function copy() {
  if (!navigator.clipboard) return copySelected();
  return navigator.clipboard.writeText(code.textContent).catch(copySelected);
}

function copySelected() {
  var range = document.createRange(), selection = window.getSelection();
  range.selectNodeContents(code);
  selection.removeAllRanges();
  selection.addRange(range);
  return document.execCommand("copy") ? Promise.resolve() : Promise.reject(new Error("The browser refused. The text is selected, so copy it by hand."));
}

if (modal && code) {
  var button = document.getElementById("configuration-copy");
  modal.addEventListener("settings:pane", function (e) {
    if (e.detail.section !== "configuration") return;
    var error = code.parentNode.querySelector(".form-error");
    get(code.getAttribute("data-src")).then(function (data) {
      code.textContent = data.compose;
      formError(error, "");
      code.hidden = button.hidden = false;
    }).catch(function (err) {
      formError(error, err.message);
      code.hidden = button.hidden = true;
    });
  });
  button.addEventListener("click", function () {
    copy().then(function () { toast("Copied"); }).catch(toastError);
  });
}
