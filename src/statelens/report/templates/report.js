// StateLens HTML Report — inline script
// Pure vanilla JS, no build step, no external dependencies. The entire
// report is data-driven off the JSON blob embedded in #sl-session-data.
(function () {
  "use strict";

  const DATA = JSON.parse(document.getElementById("sl-session-data").textContent);
  const EVENTS = DATA.events;
  const META = DATA.metadata;
  const STATS = DATA.stats;
  const CALL_TREE = DATA.call_tree;
  const EXCEPTIONS = DATA.exceptions;
  const MEMORY_SAMPLES = DATA.memory_samples;

  // ---------- Theme ----------
  const root = document.documentElement;
  const themeToggle = document.getElementById("sl-theme-toggle");
  themeToggle.addEventListener("click", () => {
    const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
    root.setAttribute("data-theme", next);
    themeToggle.textContent = next === "dark" ? "\u2600" : "\u263D";
  });

  // ---------- Mobile nav ----------
  const nav = document.getElementById("sl-nav");
  document.getElementById("sl-nav-toggle").addEventListener("click", () => {
    nav.classList.toggle("sl-nav-open");
  });

  // ---------- Tabs ----------
  const tabButtons = document.querySelectorAll(".sl-tab");
  const panels = document.querySelectorAll(".sl-tab-panel");
  tabButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      tabButtons.forEach((b) => b.classList.remove("active"));
      panels.forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById("tab-" + btn.dataset.tab).classList.add("active");
      nav.classList.remove("sl-nav-open");
    });
  });

  // ---------- Helpers ----------
  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = String(str);
    return div.innerHTML;
  }

  function humanDuration(seconds) {
    if (seconds == null) return "";
    if (seconds < 1e-3) return (seconds * 1e6).toFixed(1) + "\u00b5s";
    if (seconds < 1) return (seconds * 1000).toFixed(2) + "ms";
    return seconds.toFixed(3) + "s";
  }

  function humanBytes(n) {
    if (n == null) return "";
    const units = ["B", "KB", "MB", "GB", "TB"];
    let v = n, i = 0;
    while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
    return (i === 0 ? Math.round(v) : v.toFixed(1)) + units[i];
  }

  function shortFile(path) {
    if (!path) return "";
    const parts = path.split("/");
    return parts.slice(-2).join("/");
  }

  // ---------- Overview ----------
  function renderOverview() {
    const grid = document.getElementById("sl-stat-grid");
    const cards = [
      ["Total Events", STATS.total_events],
      ["Function Calls", STATS.total_calls],
      ["Exceptions", STATS.total_exceptions],
      ["Duration", humanDuration(STATS.total_duration)],
      ["Exit Status", META.exit_status],
    ];
    grid.innerHTML = cards
      .map(
        ([label, value]) =>
          `<div class="sl-stat-card"><div class="sl-stat-value">${escapeHtml(value)}</div>` +
          `<div class="sl-stat-label">${escapeHtml(label)}</div></div>`
      )
      .join("");

    document.getElementById("sl-entry-point").textContent = shortFile(META.entry_point);

    const metaTable = document.getElementById("sl-meta-table");
    const rows = [
      ["Entry point", META.entry_point],
      ["Python version", META.python_version],
      ["Platform", META.platform_name],
      ["StateLens version", META.statelens_version],
      ["Schema version", META.schema_version],
      ["Duration", humanDuration(META.duration_seconds)],
      ["Total events", META.total_events],
      ["Exit status", META.exit_status],
    ];
    metaTable.innerHTML = rows
      .map(([k, v]) => `<tr><td>${escapeHtml(k)}</td><td>${escapeHtml(v)}</td></tr>`)
      .join("");
  }

  // ---------- Timeline ----------
  function eventSummary(e) {
    switch (e.event_type) {
      case "call": {
        const args = (e.args || []).map((a) => `${a.name}=${a.value_repr}`).join(", ");
        return `call(${args})`;
      }
      case "return":
        return `\u2192 ${e.return_value_repr}`;
      case "line":
        return e.source_line;
      case "variable_change":
        return e.variable ? `${e.variable.name} = ${e.variable.value_repr}` : "";
      case "exception":
        return `${e.exception_type}: ${e.exception_message}`;
      case "memory_sample":
        return `current=${humanBytes(e.current_bytes)} peak=${humanBytes(e.peak_bytes)}`;
      case "session_start":
        return `entry_point=${e.entry_point}`;
      case "session_end":
        return `status=${e.exit_status}, duration=${humanDuration(e.duration_seconds)}`;
      default:
        return "";
    }
  }

  function renderTimeline(filterTypes, searchTerm) {
    const list = document.getElementById("sl-timeline-list");
    const term = (searchTerm || "").toLowerCase();
    const rows = [];
    for (const e of EVENTS) {
      if (filterTypes && !filterTypes.has(e.event_type)) continue;
      const summary = eventSummary(e);
      const fn = e.location ? e.location.function_name : "";
      if (term && !(summary.toLowerCase().includes(term) || fn.toLowerCase().includes(term))) {
        continue;
      }
      rows.push(
        `<div class="sl-timeline-row">` +
          `<span>#${e.seq}</span>` +
          `<span class="sl-badge sl-badge-${e.event_type}">${e.event_type}</span>` +
          `<span title="${escapeHtml(fn)}">${escapeHtml(fn)}</span>` +
          `<span class="sl-mono">${escapeHtml(summary)}</span>` +
          `</div>`
      );
      if (rows.length > 3000) break; // guard against pathological render sizes
    }
    list.innerHTML = rows.join("") || '<p class="sl-empty" style="padding:12px;">No matching events.</p>';
  }

  const filterCheckboxes = document.querySelectorAll(".sl-event-filter");
  function currentFilterSet() {
    const set = new Set();
    filterCheckboxes.forEach((cb) => { if (cb.checked) set.add(cb.value); });
    return set;
  }
  filterCheckboxes.forEach((cb) => cb.addEventListener("change", () => renderTimeline(currentFilterSet(), searchInput.value)));

  // ---------- Function Tree ----------
  function renderTreeNode(node) {
    const hasChildren = node.children && node.children.length > 0;
    const errorMark = node.raised ? '<span class="sl-tree-error">&#9888; raised</span>' : "";
    const toggle = hasChildren ? "&#9656;" : "&nbsp;";
    return (
      `<div class="sl-tree-node" data-call-id="${node.call_id}">` +
        `<div class="sl-tree-header" onclick="this.parentElement.classList.toggle('sl-tree-collapsed')">` +
          `<span class="sl-tree-toggle">${toggle}</span>` +
          `<span class="sl-tree-fn">${escapeHtml(node.function_name)}</span>` +
          `<span class="sl-tree-duration">${humanDuration(node.duration_seconds)}</span>` +
          errorMark +
        `</div>` +
        (hasChildren
          ? `<div class="sl-tree-children">${node.children.map(renderTreeNode).join("")}</div>`
          : "") +
      `</div>`
    );
  }

  function renderCallTree() {
    const container = document.getElementById("sl-call-tree");
    if (!CALL_TREE.length) {
      container.innerHTML = '<p class="sl-empty">No function calls were recorded.</p>';
      return;
    }
    container.innerHTML = CALL_TREE.map(renderTreeNode).join("");
  }

  // ---------- Variable Inspector ----------
  function collectVariableHistory() {
    const history = new Map(); // name -> [ {seq, value_repr, previous_value_repr, call_id} ]
    for (const e of EVENTS) {
      if (e.event_type === "variable_change" && e.variable) {
        const name = e.variable.name;
        if (!history.has(name)) history.set(name, []);
        history.get(name).push({
          seq: e.seq,
          value_repr: e.variable.value_repr,
          previous_value_repr: e.previous_value_repr,
          type_name: e.variable.type_name,
          function_name: e.location ? e.location.function_name : "",
        });
      }
    }
    return history;
  }
  const VARIABLE_HISTORY = collectVariableHistory();

  function renderVariableList(searchTerm) {
    const list = document.getElementById("sl-variable-list");
    const term = (searchTerm || "").toLowerCase();
    const names = Array.from(VARIABLE_HISTORY.keys())
      .filter((n) => !term || n.toLowerCase().includes(term))
      .sort();
    if (!names.length) {
      list.innerHTML = '<p class="sl-empty">No variables recorded.</p>';
      return;
    }
    list.innerHTML = names
      .map(
        (name) =>
          `<div class="sl-variable-item" data-var="${escapeHtml(name)}">` +
          `<span>${escapeHtml(name)}</span>` +
          `<span class="sl-hint">${VARIABLE_HISTORY.get(name).length} changes</span></div>`
      )
      .join("");
    list.querySelectorAll(".sl-variable-item").forEach((item) => {
      item.addEventListener("click", () => {
        list.querySelectorAll(".sl-variable-item").forEach((i) => i.classList.remove("active"));
        item.classList.add("active");
        renderVariableHistory(item.dataset.var);
      });
    });
  }

  function renderVariableHistory(name) {
    const container = document.getElementById("sl-variable-history");
    const entries = VARIABLE_HISTORY.get(name) || [];
    if (!entries.length) {
      container.innerHTML = '<p class="sl-empty">No history for this variable.</p>';
      return;
    }
    container.innerHTML = entries
      .map(
        (h) =>
          `<div class="sl-var-change">` +
          `<div><b>#${h.seq}</b> in <span class="sl-mono">${escapeHtml(h.function_name)}</span></div>` +
          `<div>${escapeHtml(h.previous_value_repr ?? "\u2205")} &rarr; <b>${escapeHtml(h.value_repr)}</b>` +
          ` <span class="sl-hint">(${escapeHtml(h.type_name)})</span></div>` +
          `</div>`
      )
      .join("");
  }

  // ---------- Memory chart ----------
  function renderMemoryChart() {
    const svg = document.getElementById("sl-memory-chart");
    if (!MEMORY_SAMPLES.length) {
      svg.innerHTML = `<text x="20" y="150" fill="var(--sl-text-muted)">No memory samples recorded.</text>`;
      return;
    }
    const W = 800, H = 300, PAD = 30;
    const maxPeak = Math.max(...MEMORY_SAMPLES.map((s) => s.peak_bytes), 1);
    const n = MEMORY_SAMPLES.length;
    const xStep = (W - 2 * PAD) / Math.max(1, n - 1);

    function pointsFor(key) {
      return MEMORY_SAMPLES.map((s, i) => {
        const x = PAD + i * xStep;
        const y = H - PAD - (s[key] / maxPeak) * (H - 2 * PAD);
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      }).join(" ");
    }

    const currentLine = pointsFor("current_bytes");
    const peakLine = pointsFor("peak_bytes");

    svg.innerHTML =
      `<line x1="${PAD}" y1="${H - PAD}" x2="${W - PAD}" y2="${H - PAD}" stroke="var(--sl-border)" />` +
      `<line x1="${PAD}" y1="${PAD}" x2="${PAD}" y2="${H - PAD}" stroke="var(--sl-border)" />` +
      `<polyline points="${peakLine}" fill="none" stroke="var(--sl-danger)" stroke-width="2" opacity="0.7" />` +
      `<polyline points="${currentLine}" fill="none" stroke="var(--sl-accent)" stroke-width="2" />` +
      `<text x="${PAD}" y="18" fill="var(--sl-text-muted)" font-size="11">${humanBytes(maxPeak)}</text>` +
      `<text x="${PAD}" y="${H - 10}" fill="var(--sl-text-muted)" font-size="11">0</text>`;
  }

  // ---------- Execution graph ----------
  function flattenTree(nodes, acc) {
    for (const n of nodes) {
      acc.push(n);
      if (n.children && n.children.length) flattenTree(n.children, acc);
    }
    return acc;
  }

  function renderExecutionGraph() {
    const container = document.getElementById("sl-execution-graph");
    const all = flattenTree(CALL_TREE, []);
    if (!all.length) {
      container.innerHTML = '<p class="sl-empty">No calls to graph.</p>';
      return;
    }
    const maxDuration = Math.max(...all.map((n) => n.duration_seconds || 0), 1e-9);
    container.innerHTML = all
      .slice(0, 300)
      .map((n) => {
        const scale = 0.85 + (n.duration_seconds / maxDuration) * 0.9;
        return (
          `<div class="sl-graph-node" style="transform:scale(${scale.toFixed(2)})">` +
          `<b>${escapeHtml(n.function_name)}</b><br/>` +
          `<span class="sl-hint">${humanDuration(n.duration_seconds)}</span>` +
          `</div>`
        );
      })
      .join("");
  }

  // ---------- Exceptions ----------
  function renderExceptions() {
    const container = document.getElementById("sl-exceptions-list");
    if (!EXCEPTIONS.length) {
      container.innerHTML = '<p class="sl-empty">No exceptions were recorded. Clean run!</p>';
      return;
    }
    container.innerHTML = EXCEPTIONS.map(
      (e) =>
        `<div class="sl-exception-item">` +
        `<h4>${escapeHtml(e.exception_type)}: ${escapeHtml(e.exception_message)}</h4>` +
        `<div class="sl-hint">at ${escapeHtml(e.location ? e.location.function_name : "")} ` +
        `(${escapeHtml(shortFile(e.location ? e.location.filename : ""))}:${e.location ? e.location.lineno : "?"})</div>` +
        `<pre>${escapeHtml(e.traceback_text)}</pre>` +
        `</div>`
    ).join("");
  }

  // ---------- Replay ----------
  const slider = document.getElementById("sl-replay-slider");
  const positionLabel = document.getElementById("sl-replay-position");
  const eventDetail = document.getElementById("sl-replay-event-detail");
  const stateDetail = document.getElementById("sl-replay-state-detail");
  let replayIndex = 0;

  function computeStateAt(index) {
    const stack = [];
    for (let i = 0; i <= index; i++) {
      const e = EVENTS[i];
      if (e.event_type === "call") {
        stack.push({
          call_id: e.call_id,
          location: e.location,
          variables: new Map((e.args || []).map((a) => [a.name, a])),
        });
      } else if (e.event_type === "return") {
        stack.pop();
      } else if (e.event_type === "variable_change" && e.variable) {
        if (stack.length) stack[stack.length - 1].variables.set(e.variable.name, e.variable);
      }
    }
    return stack;
  }

  function renderReplay() {
    const e = EVENTS[replayIndex];
    positionLabel.textContent = `Event ${replayIndex + 1} / ${EVENTS.length}`;
    eventDetail.textContent = JSON.stringify(e, null, 2);

    const stack = computeStateAt(replayIndex);
    if (!stack.length) {
      stateDetail.innerHTML = '<p class="sl-empty">No active call frames (top-level scope).</p>';
      return;
    }
    stateDetail.innerHTML = stack
      .map((frame) => {
        const vars = Array.from(frame.variables.values())
          .map((v) => `<div class="sl-frame-var"><b>${escapeHtml(v.name)}</b> = ${escapeHtml(v.value_repr)} <span class="sl-hint">(${escapeHtml(v.type_name)})</span></div>`)
          .join("");
        return (
          `<div class="sl-frame-card">` +
          `<h4>${escapeHtml(frame.location ? frame.location.function_name : "?")}</h4>` +
          (vars || '<span class="sl-hint">No local variables</span>') +
          `</div>`
        );
      })
      .reverse()
      .join("");
  }

  function setReplayIndex(i) {
    replayIndex = Math.max(0, Math.min(EVENTS.length - 1, i));
    slider.value = String(replayIndex);
    renderReplay();
  }

  slider.max = String(EVENTS.length - 1);
  slider.addEventListener("input", () => setReplayIndex(parseInt(slider.value, 10)));
  document.getElementById("sl-replay-start").addEventListener("click", () => setReplayIndex(0));
  document.getElementById("sl-replay-end").addEventListener("click", () => setReplayIndex(EVENTS.length - 1));
  document.getElementById("sl-replay-back").addEventListener("click", () => setReplayIndex(replayIndex - 1));
  document.getElementById("sl-replay-fwd").addEventListener("click", () => setReplayIndex(replayIndex + 1));

  // ---------- Search ----------
  const searchInput = document.getElementById("sl-search-input");
  let searchDebounce = null;
  searchInput.addEventListener("input", () => {
    clearTimeout(searchDebounce);
    searchDebounce = setTimeout(() => {
      const term = searchInput.value;
      renderTimeline(currentFilterSet(), term);
      renderVariableList(term);
    }, 150);
  });

  // ---------- Keyboard shortcuts for replay when its tab is active ----------
  document.addEventListener("keydown", (ev) => {
    const replayActive = document.getElementById("tab-replay").classList.contains("active");
    if (!replayActive) return;
    if (ev.key === "ArrowRight") setReplayIndex(replayIndex + 1);
    if (ev.key === "ArrowLeft") setReplayIndex(replayIndex - 1);
  });

  // ---------- Init ----------
  renderOverview();
  renderTimeline(currentFilterSet(), "");
  renderCallTree();
  renderVariableList("");
  renderMemoryChart();
  renderExecutionGraph();
  renderExceptions();
  setReplayIndex(0);
})();
