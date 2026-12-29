/* The overview keeps itself current, and "Check the address now" on any page
 * takes a reading at once instead of at the next minute. */
import { api, get } from "../ui/js/api.js";
import { toast, toastError } from "../ui/js/toast.js";

var EVERY = 30000;
var pane = document.getElementById("overview");

function refresh() {
  return get(pane.getAttribute("data-src")).then(function (data) {
    // Rendered and escaped by the server, from the page's own template.
    pane.innerHTML = data.html;
  });
}

if (pane) {
  setInterval(function () {
    // Not from under someone tabbing through it. A missed refresh isn't worth
    // reporting: the next one is seconds away.
    if (document.hidden || pane.contains(document.activeElement)) return;
    refresh().catch(function () {});
  }, EVERY);
}

document.querySelectorAll("[data-check]").forEach(function (button) {
  button.addEventListener("click", function () {
    button.classList.add("is-busy");
    button.disabled = true;
    api("/api/sample").then(function (sample) {
      if (pane) return refresh();
      toast((sample.ip4 || sample.ip6 || "No address") + ": " + sample.label.toLowerCase());
    }).catch(toastError).finally(function () {
      button.classList.remove("is-busy");
      button.disabled = false;
    });
  });
});
