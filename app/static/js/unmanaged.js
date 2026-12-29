/* Records in Cloudflare that cfdyn doesn't manage yet: choose some, and the bar
 * at the foot of the window takes them on. */
import { api, setBusy } from "../ui/js/api.js";
import { toastError } from "../ui/js/toast.js";

var pane = document.getElementById("unmanaged");
var form = null;

function boxes(within) { return Array.from(within.querySelectorAll('input[name="names"]')); }

function sync() {
  var chosen = boxes(form).filter(function (b) { return b.checked; }).length;
  document.getElementById("selectbar").hidden = !chosen;
  document.getElementById("import-label").textContent = "Manage " + chosen + (chosen === 1 ? " hostname" : " hostnames");
  form.querySelectorAll("[data-zone]").forEach(function (zone) {
    var all = zone.querySelector("[data-all]"), mine = boxes(zone);
    var on = mine.filter(function (b) { return b.checked; }).length;
    all.checked = on === mine.length;
    all.indeterminate = on > 0 && on < mine.length;
  });
}

function setUp() {
  form = document.getElementById("import-form");
  if (!form) return;
  form.addEventListener("change", function (e) {
    if (e.target.matches("[data-all]")) {
      boxes(e.target.closest("[data-zone]")).forEach(function (b) { b.checked = e.target.checked; });
    }
    sync();
  });
  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var button = form.querySelector("button[type=submit]");
    var names = boxes(form).filter(function (b) { return b.checked; }).map(function (b) { return b.value; });
    setBusy(button, true);
    api("/hostnames/import", { names: names, families: form.elements.families.value })
      .then(function () { location.href = "/hostnames"; })
      .catch(function (err) {
        setBusy(button, false);
        toastError(err);
      });
  });
  sync();   // the browser may bring ticks back on a reload
}

// The list as it is once Cloudflare has been read (reading.js).
export function showUnmanaged(html) {
  if (!pane) return;
  pane.innerHTML = html;
  setUp();
}

setUp();
