/* "Sync now": every hostname from the topbar, or one from its row. */
import { api, setBusy } from "../ui/js/api.js";
import { reloadWith, toast, toastError } from "../ui/js/toast.js";
import { syncedHost } from "./host-syncs.js";

function run(button, url, done) {
  button.classList.add("is-busy");
  setBusy(button, true);
  api(url).then(done).catch(toastError).finally(function () {
    button.classList.remove("is-busy");
    setBusy(button, false);
  });
}

var all = document.querySelector("[data-sync-all]");
if (all) all.addEventListener("click", function () {
  toast("Syncing every hostname…");
  run(all, "/sync", function (data) { reloadWith(data.message); });
});

document.querySelectorAll("[data-sync]").forEach(function (button) {
  var row = button.closest("[data-host]");
  button.addEventListener("click", function () {
    run(button, "/hostnames/" + row.dataset.host + "/sync", function (data) {
      // Rendered and escaped by the server, from the page's own template.
      if (data.live) row.querySelector(".host-live").innerHTML = data.live;
      syncedHost(row.dataset.host);
      toast(data.message);
    });
  });
});
