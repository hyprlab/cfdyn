/* cfdyn — small behaviours only. Every page works without this file. */
(function () {
  "use strict";

  // ---- destructive actions ask first -------------------------------------
  document.addEventListener("click", function (event) {
    var el = event.target.closest("[data-confirm]");
    if (el && !window.confirm(el.getAttribute("data-confirm"))) {
      event.preventDefault();
    }
  });

  // ---- settings: advanced options ----------------------------------------
  var advSwitch = document.getElementById("advanced-switch");
  if (advSwitch) {
    var KEY = "cfdyn.advanced";
    var on = localStorage.getItem(KEY) === "1";
    advSwitch.checked = on;
    document.body.classList.toggle("show-advanced", on);
    advSwitch.addEventListener("change", function () {
      document.body.classList.toggle("show-advanced", advSwitch.checked);
      localStorage.setItem(KEY, advSwitch.checked ? "1" : "0");
    });
  }

  // ---- settings: "Something else…" reveals a text box ---------------------
  document.querySelectorAll("select[data-custom-for]").forEach(function (select) {
    var input = document.getElementById(select.getAttribute("data-custom-for"));
    if (!input) return;
    var sync = function () {
      var custom = select.value === "__custom__";
      input.style.display = custom ? "" : "none";
      if (custom) input.focus();
    };
    select.addEventListener("change", sync);
  });

  // ---- dashboard: keep the readout live ----------------------------------
  var pulse = document.getElementById("pulse");
  if (pulse && window.CFDYN_POLL) {
    var render = function (state) {
      var set = function (field, value) {
        var node = document.querySelector('[data-field="' + field + '"]');
        if (node) node.textContent = value;
      };
      var s = state.sample || {};
      var ip4 = document.querySelector('[data-field="ip4"]');
      var ip6 = document.querySelector('[data-field="ip6"]');
      if (ip4) {
        ip4.textContent = s.ip4 || "No IPv4 detected";
        ip4.classList.toggle("none", !s.ip4);
      }
      if (ip6) {
        ip6.textContent = s.ip6 || "No IPv6 detected";
        ip6.classList.toggle("none", !s.ip6);
      }
      set("state", (state.status && state.status.state) || "unknown");

      pulse.innerHTML = "";
      (state.samples || []).forEach(function (sample, index, all) {
        var tick = document.createElement("span");
        tick.className = "tick " + sample.state + (index === all.length - 1 ? " now" : "");
        tick.title = sample.state;
        pulse.appendChild(tick);
      });
    };

    var poll = function () {
      fetch(window.CFDYN_POLL, { headers: { Accept: "application/json" } })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (data) { if (data) render(data); })
        .catch(function () { /* a missed poll is not worth reporting */ });
    };
    setInterval(poll, 30000);

    // "Check now" samples immediately rather than waiting for the next minute.
    var recheck = document.querySelector("[data-recheck]");
    if (recheck) {
      recheck.addEventListener("submit", function (event) {
        event.preventDefault();
        var button = recheck.querySelector("button");
        button.disabled = true;
        fetch(recheck.action, { method: "POST" })
          .then(function () { poll(); })
          .finally(function () { button.disabled = false; });
      });
    }
  }

  // ---- updater: log tail --------------------------------------------------
  var logview = document.getElementById("logview");
  if (logview) {
    var follow = document.getElementById("log-follow");
    // Deliberately narrow. Colouring most lines green would leave nothing standing
    // out, so only record writes count as success and everything else stays plain.
    var LEVEL = [
      [/\b(error|failed|failure|fatal|refused|denied|invalid)\b/i, "l-err"],
      [/\b(warn|warning|retry|retrying|timeout|timed out)\b/i, "l-warn"],
      [/\b(updated|added|deleted|created)\b/i, "l-ok"]
    ];

    var paint = function (text) {
      if (!text.trim()) {
        logview.innerHTML = '<span class="empty">Nothing logged yet.</span>';
        return;
      }
      var atBottom = logview.scrollHeight - logview.scrollTop - logview.clientHeight < 40;
      logview.textContent = "";
      text.split("\n").forEach(function (line) {
        var span = document.createElement("span");
        span.textContent = line + "\n";
        for (var i = 0; i < LEVEL.length; i++) {
          if (LEVEL[i][0].test(line)) { span.className = LEVEL[i][1]; break; }
        }
        logview.appendChild(span);
      });
      if (atBottom || (follow && follow.checked)) logview.scrollTop = logview.scrollHeight;
    };

    var loadLogs = function () {
      fetch(logview.getAttribute("data-src"), { headers: { Accept: "application/json" } })
        .then(function (r) { return r.json(); })
        .then(function (data) { paint(data.logs || ""); })
        .catch(function () { /* leave the last good render in place */ });
    };

    paint(logview.textContent);
    var refresh = document.getElementById("log-refresh");
    if (refresh) refresh.addEventListener("click", loadLogs);
    setInterval(function () { if (follow && follow.checked) loadLogs(); }, 10000);
  }
})();
