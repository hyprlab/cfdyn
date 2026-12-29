/* Times in the reader's own zone. The server knows only its own, which in a
 * container is usually UTC. */
export function stamp(when, seconds) {
  return when.toLocaleString(undefined, {
    month: "short", day: "numeric", hour: "numeric", minute: "2-digit", second: seconds ? "2-digit" : undefined
  });
}

// [data-stamp] shows the date and time itself; any other keeps its words, such
// as "5m ago", with the date and time on hover.
export function localTimes(root) {
  root.querySelectorAll("time[datetime]").forEach(function (el) {
    var when = new Date(el.dateTime);
    if (el.hasAttribute("data-stamp")) el.textContent = stamp(when);
    el.title = when.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "medium" });
  });
}

localTimes(document);
