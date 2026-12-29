/* The hostnames list: open one, pause it, or stop managing it. */
import { api } from "../ui/js/api.js";
import { reloadWith, toast, toastError } from "../ui/js/toast.js";
import { editHost, hostEnabled, hostRemoved } from "./host-form.js";
import { saved } from "./updater.js";

export function editRow(row) {
  var d = row.dataset;
  editHost({ id: d.host, name: d.name, families: d.families, proxied: !!d.proxied, enabled: !!d.enabled });
}

function setEnabled(row, on) {
  row.classList.toggle("is-paused", !on);
  row.dataset.enabled = on ? "1" : "";
  row.querySelector("[data-enable]").checked = on;
  hostEnabled(row.dataset.host, on);
}

function undo(removed) {
  api("/hostnames/restore", removed).then(function () { reloadWith("Restored " + removed.name); }).catch(toastError);
}

function remove(row) {
  row.hidden = true;
  api("/hostnames/" + row.dataset.host + "/delete").then(function (data) {
    hostRemoved(row.dataset.host);
    saved(data.apply);
    toast("No longer managing " + data.removed.name, "Undo", function () { undo(data.removed); });
  }).catch(function (err) {
    row.hidden = false;
    toastError(err);
  });
}

document.querySelectorAll("[data-host]").forEach(function (row) {
  row.querySelector("[data-edit]").addEventListener("click", function () { editRow(row); });
  row.querySelector("[data-remove]").addEventListener("click", function () { remove(row); });
  row.querySelector("[data-enable]").addEventListener("change", function (e) {
    var on = e.target.checked;
    setEnabled(row, on);
    api("/hostnames/" + row.dataset.host, { enabled: on }).then(function (data) { saved(data.apply); }).catch(function (err) {
      setEnabled(row, !on);
      toastError(err);
    });
  });
});
