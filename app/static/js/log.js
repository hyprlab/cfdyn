/* The updater's log, followed as it grows. */
import { get } from "../ui/js/api.js";

var EVERY = 5000;
var log = document.getElementById("log");
var follow = document.getElementById("log-follow");

// Few lines are colored, or nothing would stand out: trouble, and records
// that were written.
var TONES = [
  [/\b(error|failed|failure|fatal|refused|denied|invalid)\b/i, "is-error"],
  [/\b(warn|warning|retry|retrying|timeout|timed out)\b/i, "is-warn"],
  [/\b(updated|added|deleted|created)\b/i, "is-change"]
];
var shown = null;

function paint(text) {
  if (text === shown) return;
  shown = text;
  log.textContent = "";
  if (!text.trim()) {
    var empty = document.createElement("span");
    empty.className = "log-empty";
    empty.textContent = "Nothing logged yet.";
    log.appendChild(empty);
    return;
  }
  text.replace(/\n$/, "").split("\n").forEach(function (line) {
    var span = document.createElement("span");
    span.textContent = line + "\n";
    var tone = TONES.find(function (t) { return t[0].test(line); });
    if (tone) span.className = tone[1];
    log.appendChild(span);
  });
  if (follow.checked) log.scrollTop = log.scrollHeight;
}

function load() {
  // A missed poll keeps the last good log in place.
  return get(log.getAttribute("data-src")).then(function (data) { paint(data.logs); }).catch(function () {});
}

if (log) {
  paint(log.textContent);
  setInterval(function () { if (follow.checked && !document.hidden) load(); }, EVERY);
  follow.addEventListener("change", function () { if (follow.checked) load(); });
}
