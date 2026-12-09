// Mission 2: a tiny autoscaling simulator. No libraries, no network calls.
(function () {
  "use strict";
  var root = document.getElementById("scaling-sim");
  if (!root) return;

  var HOURS = ["8pm", "9pm", "10pm", "11pm", "12am", "1am", "2am", "3am"];
  var VISITORS = [300, 700, 1600, 3000, 2400, 900, 250, 80];
  var PER_SERVER = 200;   // visitors one server can handle
  var COST = 1;           // dollars per server per hour
  var CHART_MAX = 3800;   // top of the chart (leaves room for the status icons)

  var slider = document.getElementById("sim-servers");
  var out = document.getElementById("sim-servers-out");
  var auto = document.getElementById("sim-auto");
  var chart = document.getElementById("sim-chart");
  var summary = document.getElementById("sim-summary");

  // Build the columns once.
  chart.textContent = "";
  var cols = HOURS.map(function () {
    var col = document.createElement("div");
    col.className = "sim-col";
    var status = document.createElement("span");
    status.className = "sim-status";
    var bar = document.createElement("div");
    bar.className = "sim-bar";
    var cap = document.createElement("div");
    cap.className = "sim-cap";
    col.appendChild(status);
    col.appendChild(bar);
    col.appendChild(cap);
    chart.appendChild(col);
    return { col: col, bar: bar, cap: cap, status: status };
  });
  var hours = document.createElement("div");
  hours.className = "sim-hours";
  HOURS.forEach(function (h) {
    var s = document.createElement("span");
    s.textContent = h;
    hours.appendChild(s);
  });
  chart.insertAdjacentElement("afterend", hours);

  function pct(n) { return Math.min(100, (n / CHART_MAX) * 100) + "%"; }

  function render() {
    var fixed = parseInt(slider.value, 10);
    var autoOn = auto.checked;
    slider.disabled = autoOn;
    out.textContent = autoOn ? "auto" : String(fixed);

    var crashes = 0, cost = 0, wasted = 0;
    VISITORS.forEach(function (v, i) {
      var servers = autoOn ? Math.max(1, Math.ceil(v / PER_SERVER)) : fixed;
      var capacity = servers * PER_SERVER;
      var crash = v > capacity;
      var empty = Math.floor((capacity - v) / PER_SERVER);
      cost += servers * COST;
      if (crash) crashes++;
      if (!crash && empty >= 2) wasted += empty;

      var c = cols[i];
      c.bar.style.height = pct(v);
      c.cap.style.bottom = pct(capacity);
      c.col.className = "sim-col" + (crash ? " crash" : (empty >= 2 ? " waste" : ""));
      c.status.textContent = crash ? "💥" : (empty >= 2 ? "💤" : "✅");
      c.col.title = HOURS[i] + ": " + v + " visitors, " + servers + " server" + (servers === 1 ? "" : "s");
    });

    var msg;
    summary.className = "sim-summary";
    if (crashes > 0) {
      msg = "💥 The Vault crashed during " + crashes + " hour" + (crashes === 1 ? "" : "s") +
        ". Cost: $" + cost + ". Students are furious.";
      summary.className += " bad";
    } else if (autoOn) {
      msg = "✅ Autoscaling: zero crashes, and you only paid $" + cost +
        ". Servers were added as visitors showed up and removed as they went to bed.";
      summary.className += " good";
    } else {
      msg = "No crashes, but you paid $" + cost + " and had " + wasted +
        " empty server-hours (💤). Can you do better? Try autoscaling.";
    }
    summary.textContent = msg;
  }

  slider.addEventListener("input", render);
  auto.addEventListener("change", render);
  render();
})();
