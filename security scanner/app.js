const SEV_ORDER = ["Critical", "High", "Medium", "Low", "Info"];

// ---------- Module switching ----------
document.querySelectorAll(".module-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".module-btn").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".panel").forEach(p => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById("panel-" + btn.dataset.module).classList.add("active");
  });
});

// ---------- Helpers ----------
function sevChipHtml(findings) {
  const counts = {};
  SEV_ORDER.forEach(s => counts[s] = 0);
  findings.forEach(f => { if (counts[f.severity] !== undefined) counts[f.severity]++; });
  return SEV_ORDER
    .filter(s => counts[s] > 0)
    .map(s => `<span class="summary-chip"><strong>${counts[s]}</strong> ${s}</span>`)
    .join("");
}

function findingHtml(f) {
  const evidence = f.evidence ? `<div class="finding-evidence">${escapeHtml(String(f.evidence))}</div>` : "";
  const lineTag = f.line ? ` <span style="color:var(--text-muted)">— line ${f.line}</span>` : "";
  const cwe = f.cwe ? ` <span class="cwe-tag">${escapeHtml(f.cwe)}</span>` : "";
  const row = (cls, label, text) => text
    ? `<div class="analysis-row ${cls}"><span class="analysis-label">${label}</span><span class="analysis-text">${escapeHtml(text)}</span></div>`
    : "";
  const analysis = (f.threat || f.recovery || f.vulnerability || f.cause)
    ? `<div class="analysis">
         ${row("a-threat", "Threat", f.threat)}
         ${row("a-recovery", "Recovery", f.recovery)}
         ${row("a-vuln", "Vulnerability", f.vulnerability)}
         ${row("a-cause", "Why it happened", f.cause)}
       </div>`
    : "";
  return `
    <div class="finding sev-${f.severity}">
      <div class="sev-tag sev-${f.severity}">${f.severity}</div>
      <div class="finding-body">
        <div class="finding-title">${escapeHtml(f.title)}${lineTag}${cwe}</div>
        <div class="finding-detail">${escapeHtml(f.detail)}</div>
        ${analysis}
        ${evidence}
      </div>
    </div>`;
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str;
  return div.innerHTML;
}

function setLoading(container, label) {
  container.innerHTML = `<div class="results-empty"><span class="spin" style="border-top-color:var(--accent); border-color:rgba(76,159,232,0.25);"></span>${label}</div>`;
}

function showError(container, message) {
  container.innerHTML = `<div class="error-box">Scan failed: ${escapeHtml(message)}</div>`;
}

async function postJSON(url, body) {
  const resp = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  let data;
  try { data = await resp.json(); }
  catch { throw new Error(`Server error (HTTP ${resp.status}). Check the terminal running app.py.`); }
  if (!resp.ok || data.ok === false) {
    throw new Error(data.error || "Unknown error");
  }
  return data;
}

function notesHtml(notes) {
  return (notes || []).map(n => `<div class="meta-line">ℹ ${escapeHtml(n)}</div>`).join("");
}

function severityDotColor(entry) {
  if (!entry.ok) return "var(--crit)";
  const findings = (entry.result && entry.result.findings) || [];
  for (const s of SEV_ORDER) {
    if (findings.some(f => f.severity === s)) {
      return { Critical: "var(--crit)", High: "var(--high)", Medium: "var(--med)", Low: "var(--low)", Info: "var(--info)" }[s];
    }
  }
  return "var(--low)";
}

function prependHistory(entry) {
  const list = document.getElementById("historyList");
  if (list.querySelector(".history-empty")) list.innerHTML = "";
  const div = document.createElement("div");
  div.className = "history-item";
  div.innerHTML = `<span class="h-dot" style="background:${severityDotColor(entry)}"></span>
                    <span class="h-target">[${entry.type}] ${escapeHtml(entry.target)}</span>`;
  div.style.display = "flex";
  div.style.alignItems = "flex-start";
  div.style.gap = "8px";
  list.prepend(div);
}

// ---------- Port scan ----------
document.getElementById("form-port").addEventListener("submit", async (e) => {
  e.preventDefault();
  const target = document.getElementById("port-target").value.trim();
  const mode = document.getElementById("port-mode").value;
  const container = document.getElementById("results-port");
  const btn = e.target.querySelector("button");
  btn.disabled = true;
  setLoading(container, `Scanning ${escapeHtml(target)}…`);
  try {
    const entry = await postJSON("/api/scan/port", { target, mode });
    prependHistory(entry);
    const r = entry.result;
    let html = `<div class="meta-line">Resolved to ${r.resolved_ip} · engine: ${r.engine} · ${r.duration_seconds}s</div>`;
    html += `<div class="summary-bar">${sevChipHtml(r.findings) || '<span class="summary-chip">No open ports found</span>'}</div>`;
    if (r.open_ports.length) {
      html += `<table class="ports-table"><thead><tr><th>Port</th><th>Service</th><th>Banner</th></tr></thead><tbody>`;
      r.open_ports.forEach(p => {
        html += `<tr><td>${p.port}</td><td>${escapeHtml(p.service)}</td><td>${escapeHtml(p.banner || "—")}</td></tr>`;
      });
      html += `</tbody></table>`;
    }
    html += r.findings.map(findingHtml).join("");
    container.innerHTML = html || '<div class="results-empty">No open ports in the scanned range.</div>';
  } catch (err) {
    showError(container, err.message);
  } finally {
    btn.disabled = false;
  }
});

// ---------- Web scan ----------
document.getElementById("form-web").addEventListener("submit", async (e) => {
  e.preventDefault();
  const target = document.getElementById("web-target").value.trim();
  const container = document.getElementById("results-web");
  const btn = e.target.querySelector("button");
  btn.disabled = true;
  setLoading(container, `Scanning ${escapeHtml(target)}…`);
  try {
    const entry = await postJSON("/api/scan/web", { target });
    prependHistory(entry);
    const r = entry.result;
    let html = `<div class="meta-line">${escapeHtml(r.final_url)} · HTTP ${r.status_code} · ${r.forms_found} form(s) found</div>` + notesHtml(r.notes);
    html += `<div class="summary-bar">${sevChipHtml(r.findings) || '<span class="summary-chip">No issues found</span>'}</div>`;
    html += r.findings.map(findingHtml).join("");
    container.innerHTML = html || '<div class="results-empty">No issues detected by these checks.</div>';
  } catch (err) {
    showError(container, err.message);
  } finally {
    btn.disabled = false;
  }
});

// ---------- Code scan ----------
document.getElementById("code-file").addEventListener("change", (e) => {
  const file = e.target.files[0];
  if (!file) return;
  document.getElementById("code-filename").value = file.name;
  const reader = new FileReader();
  reader.onload = () => { document.getElementById("code-input").value = reader.result; };
  reader.readAsText(file);
});

document.getElementById("form-code").addEventListener("submit", async (e) => {
  e.preventDefault();
  const code = document.getElementById("code-input").value;
  const filename = document.getElementById("code-filename").value.trim();
  const language = document.getElementById("code-language").value;
  const container = document.getElementById("results-code");
  const btn = e.target.querySelector("button");
  btn.disabled = true;
  setLoading(container, "Analyzing code…");
  try {
    const entry = await postJSON("/api/scan/code", { code, filename, language });
    prependHistory(entry);
    const r = entry.result;
    let html = `<div class="meta-line">${escapeHtml(r.filename)} · language: ${r.language} · ${r.lines_scanned} lines scanned</div>`;
    html += `<div class="summary-bar">${sevChipHtml(r.findings) || '<span class="summary-chip">No issues found</span>'}</div>`;
    html += r.findings.map(findingHtml).join("");
    container.innerHTML = html || '<div class="results-empty">No known-risky patterns detected.</div>';
  } catch (err) {
    showError(container, err.message);
  } finally {
    btn.disabled = false;
  }
});
