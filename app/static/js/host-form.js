/* The one form for a new hostname and a change to one, and the n key. */
import { api, setBusy } from "../ui/js/api.js";
import { onOpen, openDialog } from "../ui/js/dialogs.js";
import { formError, openDialogElement, plainKey } from "../ui/js/dom.js";
import { remember } from "../ui/js/restore.js";
import { reloadWith } from "../ui/js/toast.js";

var modal = document.getElementById("host-modal");
var form = document.getElementById("host-form");
var EMPTY = { id: "", name: "", families: "both", proxied: false, enabled: true };

function read() {
  var f = form.elements;
  return { id: f.id.value, name: f.name.value.trim(), families: f.families.value, proxied: f.proxied.checked, enabled: f.enabled.checked };
}

function fill(host) {
  var f = form.elements, editing = !!host.id;
  f.id.value = host.id;
  f.name.value = host.name;
  f.name.required = !editing;
  f.families.value = host.families;
  f.proxied.checked = host.proxied;
  f.enabled.checked = host.enabled;
  form.querySelector("[data-new-only]").hidden = editing;
  form.querySelector("[data-edit-only]").hidden = !editing;
  form.querySelector(".btn-label").textContent = editing ? "Save" : "Add hostname";
  document.getElementById("host-heading").textContent = editing ? host.name : "New hostname";
  formError(document.getElementById("host-error"), "");
}

export function editHost(host) {
  openDialog("host-modal");
  fill(host);
}

if (form) {
  onOpen("host-modal", function () { fill(EMPTY); });

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var button = form.querySelector("button[type=submit]");
    var host = read();
    formError(document.getElementById("host-error"), "");
    setBusy(button, true);
    api(host.id ? "/hostnames/" + host.id : "/hostnames", host).then(function (data) {
      modal.close();   // or the reload would bring the form back
      reloadWith(host.id ? "Saved " + host.name : "Added " + data.name);
    }).catch(function (err) {
      formError(document.getElementById("host-error"), err.message);
      setBusy(button, false);
    });
  });

  remember("host-modal", { save: read, restore: function (_, state) { editHost(Object.assign({}, EMPTY, state)); } });

  document.addEventListener("keydown", function (e) {
    if (e.key !== "n" || !plainKey(e) || openDialogElement()) return;
    e.preventDefault();
    openDialog("host-modal");
  });
}
