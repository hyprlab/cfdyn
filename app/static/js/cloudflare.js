/* "Read Cloudflare again": every zone and record, past the caches. */
import { api, setBusy } from "../ui/js/api.js";
import { reloadWith, toastError } from "../ui/js/toast.js";

function plural(n, word) { return n + " " + word + (n === 1 ? "" : "s"); }

// On the document: the list of records not managed is replaced once read.
document.addEventListener("click", function (e) {
  var button = e.target.closest("[data-reread]");
  if (!button) return;
  button.classList.add("is-busy");
  setBusy(button, true);
  api("/hostnames/refresh").then(function (data) {
    reloadWith("Read " + plural(data.zones, "zone") + ", " + plural(data.unmanaged, "hostname") + " not managed");
  }).catch(function (err) {
    button.classList.remove("is-busy");
    setBusy(button, false);
    toastError(err);
  });
});
