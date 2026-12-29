/* The updater page's list of syncs, kept current without closing a row that
 * is open. */
import { get } from "../ui/js/api.js";
import { toastError } from "../ui/js/toast.js";
import { localTimes } from "./times.js";

var EVERY = 15000;
var pane = document.getElementById("syncs");
var limit = null;

function load() {
  return get(pane.getAttribute("data-src") + (limit ? "?limit=" + limit : "")).then(function (data) {
    var open = Array.from(pane.querySelectorAll("details[open]")).map(function (el) { return el.dataset.run; });
    // Rendered and escaped by the server, from the page's own template.
    pane.innerHTML = data.html;
    pane.querySelectorAll("details").forEach(function (el) { el.open = open.indexOf(el.dataset.run) !== -1; });
    localTimes(pane);
  });
}

if (pane) {
  setInterval(function () {
    // Not from under someone tabbing through it, or selecting text in it.
    if (document.hidden || pane.contains(document.activeElement) || !getSelection().isCollapsed) return;
    load().catch(function () {});
  }, EVERY);
  pane.addEventListener("click", function (e) {
    var more = e.target.closest(".syncs-more");
    if (!more) return;
    limit = more.dataset.limit;
    more.disabled = true;
    load().catch(function (err) { more.disabled = false; toastError(err); });
  });
}
