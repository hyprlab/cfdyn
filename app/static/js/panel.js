/* The panel beside the page: it slides in and out, and its left edge is
 * dragged to make it wider. What is in it is host-form.js's. */
import { openDialogElement, prefersReducedMotion } from "../ui/js/dom.js";

var STEP = 24;          // px an arrow key moves the edge
var NARROWEST = 340;
var PAGE_KEEPS = 360;   // px left to the page
var WIDTH_KEY = "panel-w";

var panel = document.getElementById("panel");
var opener = null;

export function isPanelOpen() { return !!panel && !panel.inert; }

// slide: not when it was open before a reload.
export function openPanel(slide) {
  if (isPanelOpen()) return;
  opener = document.activeElement;
  panel.inert = false;
  panel.classList.remove("is-closing");
  panel.classList.toggle("is-opening", slide);
}

// Tells host-form.js, which may have something unsaved to keep.
export function closePanel() {
  if (!isPanelOpen()) return;
  panel.dispatchEvent(new Event("panel:closing"));
  panel.classList.remove("is-opening");
  panel.inert = true;
  if (!prefersReducedMotion()) {
    panel.classList.add("is-closing");
    setTimeout(function () { panel.classList.remove("is-closing"); }, 240);   // as long as panel-out
  }
  if (opener && opener.isConnected) opener.focus({ preventScroll: true });
}

function kept(width) {
  try {
    if (width === undefined) return parseInt(localStorage.getItem(WIDTH_KEY), 10);
    if (width) localStorage.setItem(WIDTH_KEY, width);
    else localStorage.removeItem(WIDTH_KEY);
  } catch (_) { /* private browsing: the width just isn't remembered */ }
  return 0;
}

function widens(grip) {
  function set(width, save) {
    var widest = innerWidth - document.querySelector(".content").getBoundingClientRect().left - PAGE_KEEPS;
    var fits = Math.round(Math.max(NARROWEST, Math.min(width, widest)));
    panel.style.setProperty("--panel-w", fits + "px");
    if (save) kept(fits);
  }
  function now() { return panel.getBoundingClientRect().width; }
  function fit() { if (kept()) set(kept()); }

  fit();
  addEventListener("resize", fit);
  grip.addEventListener("pointerdown", function (e) {
    e.preventDefault();
    grip.setPointerCapture(e.pointerId);
    var right = panel.getBoundingClientRect().right;
    function move(ev) { set(right - ev.clientX); }
    document.documentElement.classList.add("is-widening");
    grip.addEventListener("pointermove", move);
    grip.addEventListener("lostpointercapture", function () {
      grip.removeEventListener("pointermove", move);
      document.documentElement.classList.remove("is-widening");
      set(now(), true);
    }, { once: true });
  });
  grip.addEventListener("keydown", function (e) {
    var step = { ArrowLeft: STEP, ArrowRight: -STEP }[e.key];
    if (!step) return;
    e.preventDefault();
    set(now() + step, true);
  });
  grip.addEventListener("dblclick", function () {
    panel.style.removeProperty("--panel-w");
    kept(0);
  });
}

if (panel) {
  widens(document.getElementById("panel-grip"));
  panel.querySelector("[data-panel-close]").addEventListener("click", closePanel);
  document.addEventListener("keydown", function (e) {
    // Escape is first for whatever is open over the page.
    if (e.key !== "Escape" || e.defaultPrevented || openDialogElement() || document.querySelector(".menu.is-open")) return;
    closePanel();
  });
}
