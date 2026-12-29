/* Links to something that opens over a page: #settings and #settings-<section>
 * from the settings' old addresses, and ?edit=<id> for a hostname. The address
 * drops them once open, so a reload or a shared link shows the page itself. */
import { openDialog } from "../ui/js/dialogs.js";
import { editRow } from "./hostnames.js";

export function openLinked() {
  var url = new URL(location.href);
  var settings = /^#settings(?:-(\w+))?$/.exec(url.hash);
  var row = url.searchParams.has("edit") &&
    document.querySelector('[data-host="' + CSS.escape(url.searchParams.get("edit")) + '"]');
  if (settings && document.getElementById("settings-modal")) openDialog("settings-modal", settings[1]);
  else if (row) editRow(row);
  else return;
  url.hash = "";
  url.searchParams.delete("edit");
  history.replaceState(null, "", url.pathname + url.search);
}
