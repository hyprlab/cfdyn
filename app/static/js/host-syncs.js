/* What the updater did with the hostname open in the panel, kept current while
 * it is. */
import { get } from "../ui/js/api.js";
import { isPanelOpen } from "../ui/js/panel.js";
import { localTimes } from "./times.js";

var EVERY = 15000;
var pane = document.getElementById("host-syncs");
var shown = "";     // the hostname's id
var limit = null;

function load() {
  var id = shown;
  return get("/hostnames/" + id + "/syncs" + (limit ? "?limit=" + limit : "")).then(function (data) {
    if (id !== shown) return;   // another was opened meanwhile
    // Rendered and escaped by the server.
    pane.innerHTML = data.html;
    localTimes(pane);
  });
}

function say(text) {
  var line = document.createElement("p");
  line.className = "hint";
  line.textContent = text;
  pane.replaceChildren(line);
}

// id: empty for a new hostname, which has none.
export function showSyncs(id) {
  shown = id;
  limit = null;
  if (!id) { pane.replaceChildren(); return; }
  say("Reading the log…");
  load().catch(function (err) { if (id === shown) say(err.message); });
}

// After a sync of this hostname from its row.
export function syncedHost(id) { if (id === shown && isPanelOpen("host-panel")) load().catch(function () {}); }

if (pane) {
  setInterval(function () {
    if (!shown || !isPanelOpen("host-panel") || document.hidden || pane.contains(document.activeElement) || !getSelection().isCollapsed) return;
    load().catch(function () {});
  }, EVERY);
  pane.addEventListener("click", function (e) {
    var older = e.target.closest("[data-older]");
    if (!older) return;
    limit = older.dataset.older;
    older.disabled = true;
    load().catch(function () { older.disabled = false; });
  });
}
