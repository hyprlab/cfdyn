/* The overview keeps itself current. */
import { get } from "../ui/js/api.js";
import { localTimes } from "./times.js";

var EVERY = 30000;
var pane = document.getElementById("overview");

function refresh() {
  return get(pane.getAttribute("data-src")).then(function (data) {
    // Rendered and escaped by the server, from the page's own template.
    pane.innerHTML = data.html;
    localTimes(pane);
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
