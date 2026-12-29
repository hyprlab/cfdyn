/* The updater's log as it wrote it, followed as it grows while it is open. */
import { get } from "../ui/js/api.js";
import { stamp } from "./times.js";

var EVERY = 5000;
var section = document.getElementById("full-log");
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
  var lines = document.createDocumentFragment();
  text.replace(/\n$/, "").split("\n").forEach(function (whole) {
    // Docker's timestamp, then the line. An empty one only parts two checks.
    var cut = whole.indexOf(" "), when = new Date(whole.slice(0, cut)), line = whole.slice(cut + 1);
    var span = document.createElement("span");
    if (line.trim() && !isNaN(when)) {
      var time = document.createElement("time");
      time.textContent = stamp(when, true);
      span.append(time, "  ", line, "\n");
    } else {
      span.textContent = line + "\n";
    }
    var tone = TONES.find(function (t) { return t[0].test(line); });
    if (tone) span.className = tone[1];
    lines.appendChild(span);
  });
  log.appendChild(lines);
  if (follow.checked) log.scrollTop = log.scrollHeight;
}

function load() {
  // A missed poll keeps the last good log in place.
  return get(log.getAttribute("data-src")).then(function (data) { paint(data.logs); }).catch(function () {});
}

if (log) {
  setInterval(function () { if (section.open && follow.checked && !document.hidden) load(); }, EVERY);
  section.addEventListener("toggle", function () { if (section.open) load(); });
  follow.addEventListener("change", function () { if (follow.checked) load(); });
}
