"""Self-contained offline HTML5 Dashboard generator for USB Monitor v2.0.

Generates `USB_Logs/dashboard.html` with zero external CDN dependencies so it
opens instantaneously from any USB drive even without Internet access.
"""

import json
import os
from datetime import datetime
from typing import Any, Dict, List

from .storage import atomic_write_text

_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>USB Monitor v2.0 — Audit Dashboard</title>
<style>
  :root {
    --bg: #0b1020;
    --surface: #121a2e;
    --surface-2: #18233d;
    --border: rgba(148, 163, 184, 0.16);
    --text: #e2e8f0;
    --muted: #94a3b8;
    --accent: #38bdf8;
    --in: #22c55e;
    --out: #f59e0b;
    --add: #3b82f6;
    --move: #a855f7;
    --delete: #ef4444;
    --modify: #06b6d4;
    --vc: #ec4899;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    background: radial-gradient(circle at top right, #172554 0%, var(--bg) 52%);
    color: var(--text);
    min-height: 100vh;
    line-height: 1.5;
    padding: 24px;
  }
  .container { max-width: 1280px; margin: 0 auto; }
  header {
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
    gap: 16px; margin-bottom: 24px; padding: 20px 24px;
    background: linear-gradient(135deg, rgba(30,41,59,0.9), rgba(15,23,42,0.95));
    border: 1px solid var(--border); border-radius: 16px;
    box-shadow: 0 12px 32px rgba(0, 0, 0, 0.35);
  }
  .brand h1 { font-size: 1.45rem; font-weight: 700; letter-spacing: -0.02em; }
  .brand p { color: var(--muted); font-size: 0.88rem; margin-top: 4px; }
  .meta-pill {
    background: rgba(56, 189, 248, 0.12); color: var(--accent);
    border: 1px solid rgba(56, 189, 248, 0.28);
    padding: 6px 14px; border-radius: 999px; font-size: 0.82rem; font-weight: 600;
  }
  .kpi-grid {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
    gap: 14px; margin-bottom: 22px;
  }
  .kpi {
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 14px; padding: 16px 18px;
    transition: transform 0.15s ease, border-color 0.15s ease;
  }
  .kpi:hover { transform: translateY(-2px); border-color: rgba(56, 189, 248, 0.4); }
  .kpi .label { font-size: 0.78rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }
  .kpi .value { font-size: 1.65rem; font-weight: 700; margin-top: 6px; }
  .kpi .sub { font-size: 0.78rem; color: var(--muted); margin-top: 4px; }

  .tabs { display: flex; gap: 8px; margin-bottom: 16px; flex-wrap: wrap; }
  .tab-btn {
    background: var(--surface); color: var(--muted); border: 1px solid var(--border);
    padding: 9px 18px; border-radius: 10px; cursor: pointer; font-weight: 600; font-size: 0.88rem;
  }
  .tab-btn.active {
    background: rgba(56, 189, 248, 0.16); color: var(--accent); border-color: var(--accent);
  }
  .panel {
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 16px; padding: 20px; display: none;
  }
  .panel.active { display: block; }
  .panel-title { font-size: 1.05rem; font-weight: 600; margin-bottom: 14px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; }

  .controls { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 16px; align-items: center; }
  input[type="search"], select {
    background: var(--surface-2); color: var(--text); border: 1px solid var(--border);
    padding: 8px 12px; border-radius: 9px; font-size: 0.88rem; outline: none;
  }
  input[type="search"] { min-width: 240px; flex: 1; }
  input[type="search"]:focus, select:focus { border-color: var(--accent); }
  .pill-group { display: flex; flex-wrap: wrap; gap: 6px; }
  .filter-pill {
    background: var(--surface-2); color: var(--muted); border: 1px solid var(--border);
    padding: 5px 12px; border-radius: 999px; font-size: 0.8rem; cursor: pointer; font-weight: 600;
  }
  .filter-pill.active { color: #fff; border-color: var(--accent); background: rgba(56, 189, 248, 0.25); }

  .table-wrap { overflow-x: auto; max-height: 540px; overflow-y: auto; border-radius: 10px; border: 1px solid var(--border); }
  table { width: 100%; border-collapse: collapse; font-size: 0.86rem; }
  th, td { text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--border); }
  th { position: sticky; top: 0; background: var(--surface-2); color: var(--muted); font-weight: 600; font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.04em; z-index: 1; }
  tr:hover td { background: rgba(148, 163, 184, 0.06); }
  .mono { font-family: "Cascadia Code", "Consolas", "Courier New", monospace; font-size: 0.82rem; }

  .badge {
    display: inline-block; padding: 2px 9px; border-radius: 999px;
    font-size: 0.74rem; font-weight: 700; letter-spacing: 0.02em;
  }
  .b-In { background: rgba(34,197,94,0.18); color: #4ade80; }
  .b-Out { background: rgba(245,158,11,0.2); color: #fbbf24; }
  .b-Add { background: rgba(59,130,246,0.2); color: #60a5fa; }
  .b-Move { background: rgba(168,85,247,0.2); color: #c084fc; }
  .b-Delete { background: rgba(239,68,68,0.2); color: #f87171; }
  .b-Modify { background: rgba(6,182,212,0.2); color: #22d3ee; }
  .b-VeraCrypt { background: rgba(236,72,153,0.22); color: #f472b6; }
  .b-Session { background: rgba(148,163,184,0.2); color: #cbd5e1; }
  .b-Active { background: rgba(34,197,94,0.2); color: #4ade80; }
  .b-Completed { background: rgba(148,163,184,0.18); color: #cbd5e1; }

  .chart-bars { display: flex; flex-direction: column; gap: 10px; margin-bottom: 18px; }
  .bar-row { display: grid; grid-template-columns: 95px 1fr 64px; align-items: center; gap: 12px; font-size: 0.84rem; }
  .bar-track { background: var(--surface-2); border-radius: 999px; height: 12px; overflow: hidden; }
  .bar-fill { height: 100%; border-radius: 999px; transition: width 0.4s ease; }

  pre.tree-box {
    background: #0a0f1d; border: 1px solid var(--border); border-radius: 12px;
    padding: 18px; overflow: auto; max-height: 540px;
    font-family: "Cascadia Code", "Consolas", monospace; font-size: 0.84rem; color: #cbd5e1;
    white-space: pre;
  }
  .empty { text-align: center; padding: 36px; color: var(--muted); }
  footer { margin-top: 22px; text-align: center; font-size: 0.8rem; color: var(--muted); }
</style>
</head>
<body>
<div class="container">
  <header>
    <div class="brand">
      <h1>USB Monitor v2.0 — Audit Dashboard</h1>
      <p id="deviceSubtitle">Đang tải dữ liệu...</p>
    </div>
    <div class="meta-pill" id="generatedAt">Offline Report</div>
  </header>

  <section class="kpi-grid" id="kpiGrid"></section>

  <div class="tabs">
    <button class="tab-btn active" data-tab="timeline">Nhật Ký Thao Tác</button>
    <button class="tab-btn" data-tab="sessions">Lịch Sử Phiên Cắm</button>
    <button class="tab-btn" data-tab="analytics">Thống Kê Hành Động</button>
    <button class="tab-btn" data-tab="tree">Cây Thư Mục (root.txt)</button>
  </div>

  <section class="panel active" id="panel-timeline">
    <div class="panel-title">
      <span>Dòng Thời Gian Hoạt Động</span>
      <span id="eventCountLabel" style="font-size:0.84rem;color:var(--muted);"></span>
    </div>
    <div class="controls">
      <input type="search" id="searchInput" placeholder="Tìm theo tên file, đường dẫn, máy chủ, SHA-256..." />
      <select id="sessionFilter"><option value="ALL">Tất cả phiên cắm</option></select>
      <div class="pill-group" id="actionPills"></div>
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Thời gian</th>
            <th>Phiên</th>
            <th>Hành động</th>
            <th>Đường dẫn / Chi tiết</th>
            <th>Dung lượng</th>
          </tr>
        </thead>
        <tbody id="eventsBody"></tbody>
      </table>
    </div>
  </section>

  <section class="panel" id="panel-sessions">
    <div class="panel-title"><span>Danh Sách Phiên Cắm USB</span></div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>#</th>
            <th>Trạng thái</th>
            <th>Plug-in</th>
            <th>Plug-out</th>
            <th>Thời lượng</th>
            <th>Máy tính / User</th>
            <th>Ổ đĩa</th>
            <th>In / Out / Del / Move</th>
          </tr>
        </thead>
        <tbody id="sessionsBody"></tbody>
      </table>
    </div>
  </section>

  <section class="panel" id="panel-analytics">
    <div class="panel-title"><span>Phân Bổ Loại Thao Tác</span></div>
    <div class="chart-bars" id="actionChart"></div>
  </section>

  <section class="panel" id="panel-tree">
    <div class="panel-title"><span>Sơ Đồ Cây Thư Mục (Folder-Only Snapshot)</span></div>
    <pre class="tree-box" id="treeContent"></pre>
  </section>

  <footer>USB Monitor &amp; Activity Logger v2.0 — 100% Offline Standalone HTML5 Audit Report</footer>
</div>

<script>
const REPORT_DATA = __REPORT_DATA_JSON__;

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[c]));
}

function fmtBytes(b) {
  if (!b || b <= 0) return "0 B";
  const u = ["B", "KB", "MB", "GB", "TB"];
  let i = 0, v = b;
  while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
  return (i === 0 ? v : v.toFixed(2)) + " " + u[i];
}

const state = REPORT_DATA.state || { sessions: [], total_plug_count: 0 };
const sessions = state.sessions || [];
const events = (REPORT_DATA.events || []).slice().reverse();

document.getElementById("deviceSubtitle").textContent =
  `Thiết bị: ${state.device_name || "USB_STORAGE"} | Tổng số lần cắm: ${state.total_plug_count || 0}`;
document.getElementById("generatedAt").textContent =
  `Cập nhật: ${REPORT_DATA.generated_at || ""}`;

// Aggregate totals
let totIn = 0, totOut = 0, totDel = 0, totMove = 0, totAdd = 0, totMod = 0, totBytesIn = 0, totBytesOut = 0;
const hosts = new Set();
for (const s of sessions) {
  if (s.host_name) hosts.add(s.host_name);
  totBytesIn += (s.bytes_in || 0);
  totBytesOut += (s.bytes_out || 0);
}
for (const ev of events) {
  const a = ev.action || "";
  if (a === "In") totIn += (ev.count || 1);
  else if (a === "Out") totOut += (ev.count || 1);
  else if (a === "Delete") totDel += (ev.count || 1);
  else if (a === "Move") totMove += (ev.count || 1);
  else if (a === "Add") totAdd += (ev.count || 1);
  else if (a === "Modify") totMod += (ev.count || 1);
}

const kpis = [
  { label: "Tổng lần cắm", value: state.total_plug_count || 0, sub: `${hosts.size || 1} máy tính đã ghi nhận`, color: "var(--accent)" },
  { label: "File chép vào (In)", value: totIn, sub: fmtBytes(totBytesIn), color: "var(--in)" },
  { label: "File copy ra (Out)", value: totOut, sub: fmtBytes(totBytesOut), color: "var(--out)" },
  { label: "Di chuyển (Move)", value: totMove, sub: "Bao gồm đổi tên & cắt dán", color: "var(--move)" },
  { label: "Đã xóa (Delete)", value: totDel, sub: "File & thư mục", color: "var(--delete)" },
  { label: "Tạo mới (Add)", value: totAdd, sub: `Chỉnh sửa: ${totMod}`, color: "var(--add)" },
];

document.getElementById("kpiGrid").innerHTML = kpis.map(k => `
  <div class="kpi">
    <div class="label">${esc(k.label)}</div>
    <div class="value" style="color:${k.color}">${esc(k.value)}</div>
    <div class="sub">${esc(k.sub)}</div>
  </div>
`).join("");

// Tabs
document.querySelectorAll(".tab-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".panel").forEach(p => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById("panel-" + btn.dataset.tab).classList.add("active");
  });
});

// Session filter & table
const sessionSelect = document.getElementById("sessionFilter");
sessions.slice().reverse().forEach(s => {
  const opt = document.createElement("option");
  opt.value = String(s.session_id);
  opt.textContent = `Session #${s.session_id} (${s.plug_in || ""})`;
  sessionSelect.appendChild(opt);
});

const sessionsBody = document.getElementById("sessionsBody");
if (!sessions.length) {
  sessionsBody.innerHTML = '<tr><td colspan="8" class="empty">Chưa có dữ liệu phiên cắm.</td></tr>';
} else {
  sessionsBody.innerHTML = sessions.slice().reverse().map(s => {
    const st = s.status || "Completed";
    const hostInfo = [s.host_name, s.user_name].filter(Boolean).join(" / ") || "-";
    const counts = `${s.files_in || 0} / ${s.files_out || 0} / ${s.files_deleted || 0} / ${s.files_moved || 0}`;
    return `<tr>
      <td class="mono">#${esc(s.session_id)}</td>
      <td><span class="badge b-${esc(st)}">${esc(st)}</span></td>
      <td class="mono">${esc(s.plug_in || "-")}</td>
      <td class="mono">${esc(s.plug_out || "-")}</td>
      <td class="mono">${esc(s.duration_formatted || "00:00:00")}</td>
      <td>${esc(hostInfo)}</td>
      <td class="mono">${esc(s.drive || "-")}</td>
      <td class="mono">${esc(counts)}</td>
    </tr>`;
  }).join("");
}

// Action filter pills
const ACTIONS = ["ALL", "In", "Out", "Add", "Move", "Delete", "Modify", "VeraCrypt", "Session"];
let activeAction = "ALL";
const pillWrap = document.getElementById("actionPills");
ACTIONS.forEach(act => {
  const b = document.createElement("button");
  b.className = "filter-pill" + (act === "ALL" ? " active" : "");
  b.textContent = act === "ALL" ? "Tất cả" : act;
  b.addEventListener("click", () => {
    activeAction = act;
    pillWrap.querySelectorAll(".filter-pill").forEach(el => el.classList.remove("active"));
    b.classList.add("active");
    renderEvents();
  });
  pillWrap.appendChild(b);
});

function renderEvents() {
  const q = document.getElementById("searchInput").value.trim().toLowerCase();
  const sf = sessionSelect.value;
  const filtered = events.filter(ev => {
    if (sf !== "ALL" && String(ev.session_id) !== sf) return false;
    if (activeAction !== "ALL") {
      if (activeAction === "VeraCrypt") {
        if (!(ev.tag || "").includes("VeraCrypt") && ev.action !== "VeraCrypt") return false;
      } else if (ev.action !== activeAction) {
        return false;
      }
    }
    if (q) {
      const hay = `${ev.target || ""} ${ev.dest || ""} ${ev.summary || ""} ${ev.tag || ""} ${ev.sha256 || ""} ${ev.time || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  document.getElementById("eventCountLabel").textContent = `Hiển thị ${filtered.length} / ${events.length} sự kiện`;
  const tbody = document.getElementById("eventsBody");
  if (!filtered.length) {
    tbody.innerHTML = '<tr><td colspan="5" class="empty">Không có sự kiện nào khớp bộ lọc.</td></tr>';
    return;
  }
  tbody.innerHTML = filtered.slice(0, 600).map(ev => {
    const act = ev.action || "Info";
    const cls = ["In","Out","Add","Move","Delete","Modify","VeraCrypt","Session"].includes(act) ? act : "Session";
    const tagHtml = ev.tag ? `<span class="badge b-VeraCrypt" style="margin-right:4px;">${esc(ev.tag)}</span>` : "";
    let detail = ev.summary
      ? esc(ev.summary)
      : (act === "Move" && ev.dest ? `${esc(ev.target)} &rarr; ${esc(ev.dest)}` : esc(ev.target || ""));
    if (ev.sha256) {
      detail += `<div style="font-size:0.75rem;color:var(--muted);margin-top:2px;">SHA-256: ${esc(ev.sha256)}</div>`;
    }
    return `<tr>
      <td class="mono">${esc(ev.time || "")}</td>
      <td class="mono">#${esc(ev.session_id || "-")}</td>
      <td>${tagHtml}<span class="badge b-${cls}">${esc(act)}</span></td>
      <td class="mono">${detail}</td>
      <td class="mono">${esc(ev.size_human || "-")}</td>
    </tr>`;
  }).join("");
}

document.getElementById("searchInput").addEventListener("input", renderEvents);
sessionSelect.addEventListener("change", renderEvents);
renderEvents();

// Analytics Bar Chart
const chartData = [
  { label: "In", val: totIn, color: "var(--in)" },
  { label: "Out", val: totOut, color: "var(--out)" },
  { label: "Add", val: totAdd, color: "var(--add)" },
  { label: "Move", val: totMove, color: "var(--move)" },
  { label: "Delete", val: totDel, color: "var(--delete)" },
  { label: "Modify", val: totMod, color: "var(--modify)" },
];
const maxVal = Math.max(1, ...chartData.map(d => d.val));
document.getElementById("actionChart").innerHTML = chartData.map(d => `
  <div class="bar-row">
    <span class="badge b-${d.label}">${d.label}</span>
    <div class="bar-track"><div class="bar-fill" style="width:${(d.val / maxVal * 100).toFixed(1)}%;background:${d.color}"></div></div>
    <span class="mono" style="text-align:right;">${d.val}</span>
  </div>
`).join("");

// Folder tree
document.getElementById("treeContent").textContent = REPORT_DATA.folder_tree || "(Chưa có sơ đồ cây thư mục)";
</script>
</body>
</html>
"""


def generate_dashboard(
    output_html: str,
    state: Dict[str, Any],
    events: List[Dict[str, Any]],
    folder_tree_text: str,
) -> bool:
    """Render and atomically write the offline HTML5 audit dashboard."""
    payload = {
        "generated_at": datetime.now().strftime("%Y/%m/%d %H:%M:%S"),
        "state": state,
        "events": events,
        "folder_tree": folder_tree_text,
    }
    # Escape `</` to prevent premature `</script>` termination from arbitrary filenames
    safe_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    html = _HTML_TEMPLATE.replace("__REPORT_DATA_JSON__", safe_json)
    return atomic_write_text(output_html, html)
