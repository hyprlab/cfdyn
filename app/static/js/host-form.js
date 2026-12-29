/* The one form for a new hostname and a change to one, in the panel beside
 * the page. The page stays in use meanwhile, so another hostname may be opened
 * over one that has changes: those are let go with an Undo. */
import { api, setBusy } from "../ui/js/api.js";
import { formError, openDialogElement, plainKey } from "../ui/js/dom.js";
import { reloadWith, toast } from "../ui/js/toast.js";
import { showSyncs } from "./host-syncs.js";
import { closePanel, isPanelOpen, openPanel } from "./panel.js";

var DRAFT_KEY = "host-form";
var EMPTY = { id: "", name: "", families: "both", proxied: false, enabled: true };

var panel = document.getElementById("panel");
var form = document.getElementById("host-form");
var error = document.getElementById("host-error");
var clean = null;   // the hostname as it was opened

function read() {
  var f = form.elements;
  return { id: f.id.value, name: f.name.value.trim(), families: f.families.value, proxied: f.proxied.checked, enabled: f.enabled.checked };
}

function changed() { return clean && JSON.stringify(read()) !== JSON.stringify(clean); }

function fill(host) {
  var f = form.elements, editing = !!host.id;
  f.id.value = host.id;
  f.name.value = host.name;
  f.name.required = !editing;
  f.families.value = host.families;
  f.proxied.checked = host.proxied;
  f.enabled.checked = host.enabled;
  form.querySelector("[data-new-only]").hidden = editing;
  form.querySelectorAll("[data-edit-only]").forEach(function (el) { el.hidden = !editing; });
  form.querySelector(".btn-label").textContent = editing ? "Save" : "Add hostname";
  document.getElementById("host-heading").textContent = editing ? host.name : "New hostname";
  formError(error, "");
}

function markRow(id) {
  document.querySelectorAll("[data-host]").forEach(function (row) {
    row.classList.toggle("is-open", !!id && row.dataset.host === id);
  });
}

function letGo() {
  if (!changed()) return;
  var was = clean, typed = read();
  toast("Changes discarded", "Undo", function () { show(was, typed); });
}

// host: as it is saved; typed: what the form had in it, when that is brought back.
function show(host, typed, slide) {
  if (isPanelOpen()) letGo();
  openPanel(slide !== false);
  fill(host);
  clean = read();
  if (typed) fill(typed);
  markRow(host.id);
  showSyncs(host.id);
  (host.id ? document.getElementById("host-heading") : form.elements.name).focus({ preventScroll: true });
}

export function editHost(host) {
  if (isPanelOpen() && clean.id === host.id) return;
  show(host);
}

function newHost() {
  if (isPanelOpen() && !clean.id) form.elements.name.focus();
  else show(EMPTY);
}

// Paused or resumed from the list: or saving the form would undo that.
export function hostEnabled(id, on) {
  if (!isPanelOpen() || clean.id !== id) return;
  form.elements.enabled.checked = clean.enabled = on;
}

export function hostRemoved(id) {
  if (!isPanelOpen() || clean.id !== id) return;
  clean = null;
  closePanel();
}

function submit(e) {
  e.preventDefault();
  var button = form.querySelector("button[type=submit]"), host = read();
  formError(error, "");
  setBusy(button, true);
  api(host.id ? "/hostnames/" + host.id : "/hostnames", host).then(function (data) {
    clean = null;   // nothing left to keep
    closePanel();
    reloadWith(host.id ? "Saved " + host.name : "Added " + data.name);
  }).catch(function (err) {
    formError(error, err.message);
    setBusy(button, false);
  });
}

// A reload keeps the panel as it was; arriving any other way starts clean.
function keepDraft() {
  try {
    if (isPanelOpen()) sessionStorage.setItem(DRAFT_KEY, JSON.stringify({ path: location.pathname, clean: clean, typed: read() }));
    else sessionStorage.removeItem(DRAFT_KEY);
  } catch (_) { /* private browsing: a reload just closes it */ }
}

export function reopenHost() {
  if (!form) return;
  var draft = null;
  try {
    draft = JSON.parse(sessionStorage.getItem(DRAFT_KEY));
    sessionStorage.removeItem(DRAFT_KEY);
  } catch (_) { /* as above */ }
  var entry = performance.getEntriesByType("navigation")[0];
  if (draft && entry && entry.type === "reload" && draft.path === location.pathname) show(draft.clean, draft.typed, false);
}

if (form) {
  form.addEventListener("submit", submit);
  panel.addEventListener("panel:closing", function () {
    letGo();
    clean = null;
    markRow("");
  });
  window.addEventListener("pagehide", keepDraft);
  // On the document: the overview's own button comes and goes with its refresh.
  document.addEventListener("click", function (e) { if (e.target.closest("[data-new-host]")) newHost(); });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "n" || !plainKey(e) || openDialogElement()) return;
    e.preventDefault();
    newHost();
  });
}
