/* A page that shows what Cloudflare holds opens with what was last read. If
 * that is old, this reads it anew and fills it in: meanwhile the page says so,
 * and what has to wait is greyed out ([data-sync], .is-reading). */
import { get } from "../ui/js/api.js";
import { showUnmanaged } from "./unmanaged.js";

var bar = document.getElementById("readstate");
var WAITS = "[data-sync], [data-sync-all], [data-reread]";

function plain(text) { bar.classList.remove("is-error"); bar.textContent = text; }

function wait(on) {
  bar.toggleAttribute("data-reading", on);
  document.querySelectorAll(WAITS).forEach(function (el) { el.disabled = on; });
  document.querySelectorAll(".hosts, #unmanaged").forEach(function (el) {
    el.classList.toggle("is-reading", on);
    if (el.id === "unmanaged") el.inert = on;
  });
}

function failed(message) {
  bar.classList.add("is-error");
  bar.textContent = message + " ";
  var again = document.createElement("button");
  again.type = "button";
  again.className = "link";
  again.textContent = "Try again";
  again.addEventListener("click", read);
  bar.appendChild(again);
}

function fill(data) {
  // Rendered and escaped by the server.
  Object.keys(data.hosts || {}).forEach(function (id) {
    var cell = document.querySelector('[data-host="' + id + '"] .host-live');
    if (cell) cell.innerHTML = data.hosts[id];
  });
  if (data.html !== undefined) showUnmanaged(data.html);
  if (data.unmanaged !== undefined) count(data.unmanaged);
}

// The sidebar's count of records not managed.
function count(n) {
  var item = document.querySelector('.navitem[href="/hostnames/unmanaged"]');
  var pip = item.querySelector(".count");
  if (!n) { if (pip) pip.remove(); return; }
  if (!pip) {
    pip = document.createElement("span");
    pip.className = "count";
    item.appendChild(pip);
  }
  pip.textContent = n < 1000 ? n : "999+";
}

function read() {
  var spinner = document.createElement("span");
  spinner.className = "spinner";
  plain("Reading your records from Cloudflare…");
  bar.prepend(spinner);
  wait(true);
  return get(bar.dataset.src).then(function (data) {
    fill(data);
    if (data.errors.length) failed(data.errors.join(" "));
    else plain("Records read just now");
  }, function (err) { failed(err.message); }).finally(function () { wait(false); });
}

if (bar) {
  (bar.hasAttribute("data-reading") ? read() : Promise.resolve()).then(function () {
    // The other zones, for the sidebar's count alone: nothing waits for them.
    if (bar.dataset.then) get(bar.dataset.then).then(function (data) { count(data.unmanaged); }).catch(function () {});
  });
}
