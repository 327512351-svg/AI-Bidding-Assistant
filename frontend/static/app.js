const $ = (id) => document.getElementById(id);

const state = {
  taskId: null,
  pollTimer: null,
  result: null,
};

function setStatus(status, progress, message) {
  $("taskStatus").textContent = status || "idle";
  $("taskMsg").textContent = message || "";
  $("progressBar").style.width = `${Math.max(0, Math.min(100, progress || 0))}%`;

  const badge = $("taskStatus");
  badge.classList.remove("ok", "warn", "err");
  if (status === "succeeded") badge.classList.add("ok");
  if (status === "failed") badge.classList.add("err");
  if (status === "running" || status === "pending") badge.classList.add("warn");
}

function pretty(obj) {
  try {
    return JSON.stringify(obj, null, 2);
  } catch {
    return String(obj);
  }
}

function clearOutputs() {
  state.result = null;
  $("proposalOut").textContent = "（暂无）";
  $("analysisOut").textContent = "（暂无）";
  $("scoringOut").textContent = "（暂无）";
  $("casesOut").textContent = "（暂无）";
  $("optOut").textContent = "（暂无）";
  $("exportBtn").disabled = true;
}

function stopPolling() {
  if (state.pollTimer) {
    clearInterval(state.pollTimer);
    state.pollTimer = null;
  }
}

async function apiJson(url, options = {}) {
  const res = await fetch(url, options);
  const ct = res.headers.get("content-type") || "";
  const data = ct.includes("application/json") ? await res.json() : await res.text();
  if (!res.ok) {
    const msg = data?.error?.message || data?.detail || res.statusText;
    throw new Error(msg);
  }
  return data;
}

async function startTask(formData) {
  const data = await apiJson("/api/v1/async/run-end-to-end", {
    method: "POST",
    body: formData,
  });
  if (!data?.success) throw new Error(data?.error?.message || "请求失败");
  return data.data.task_id;
}

async function fetchTask(taskId) {
  const data = await apiJson(`/api/v1/tasks/${taskId}`);
  if (!data?.success) throw new Error(data?.error?.message || "请求失败");
  return data.data;
}

async function fetchTaskResult(taskId) {
  const data = await apiJson(`/api/v1/tasks/${taskId}/result`);
  if (!data?.success) throw new Error(data?.error?.message || "请求失败");
  return data.data;
}

function renderResult(result) {
  state.result = result;
  const proposal = result?.proposal?.proposal_draft || "（暂无）";
  const analysis = result?.analysis?.parsed_json || result?.analysis?.raw_text || {};
  const scoring = result?.scoring_items || [];
  const cases = result?.retrieved_cases || [];
  const opt = result?.optimization?.advice || "（暂无）";

  $("proposalOut").textContent = proposal;
  $("analysisOut").textContent = typeof analysis === "string" ? analysis : pretty(analysis);
  $("scoringOut").textContent = pretty(scoring);
  $("casesOut").textContent = pretty(cases);
  $("optOut").textContent = opt;
  $("exportBtn").disabled = !proposal || proposal === "（暂无）";
}

async function exportDocx() {
  const proposal = state.result?.proposal?.proposal_draft || "";
  if (!proposal) return;
  const title = "投标文件（草稿）";

  const res = await fetch("/api/v1/export-proposal-docx", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ markdown: proposal, title }),
  });
  if (!res.ok) {
    const ct = res.headers.get("content-type") || "";
    const err = ct.includes("application/json") ? await res.json() : await res.text();
    throw new Error(err?.error?.message || res.statusText);
  }
  const blob = await res.blob();
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "proposal_draft.docx";
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.URL.revokeObjectURL(url);
}

function setupTabs() {
  const tabs = Array.from(document.querySelectorAll(".tab"));
  const panels = {
    proposal: $("panel-proposal"),
    analysis: $("panel-analysis"),
    scoring: $("panel-scoring"),
    cases: $("panel-cases"),
    optimization: $("panel-optimization"),
  };

  tabs.forEach((t) => {
    t.addEventListener("click", () => {
      tabs.forEach((x) => x.classList.remove("active"));
      t.classList.add("active");
      const key = t.dataset.tab;
      Object.entries(panels).forEach(([k, el]) => {
        if (k === key) el.classList.remove("hidden");
        else el.classList.add("hidden");
      });
    });
  });
}

function parseFilters(text) {
  const s = (text || "").trim();
  if (!s) return "";
  JSON.parse(s); // validate
  return s;
}

function setup() {
  setupTabs();
  clearOutputs();
  setStatus("idle", 0, "等待开始");

  $("resetBtn").addEventListener("click", () => {
    stopPolling();
    state.taskId = null;
    $("taskId").textContent = "task: -";
    setStatus("idle", 0, "等待开始");
    clearOutputs();
  });

  $("exportBtn").addEventListener("click", async () => {
    try {
      await exportDocx();
    } catch (e) {
      alert(`导出失败：${e.message}`);
    }
  });

  $("runForm").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    stopPolling();
    clearOutputs();

    const file = $("fileInput").files?.[0];
    if (!file) return;

    let filters = "";
    try {
      filters = parseFilters($("filtersInput").value);
    } catch (e) {
      alert(`检索过滤 JSON 不合法：${e.message}`);
      return;
    }

    const fd = new FormData();
    fd.append("file", file);
    fd.append("k", String(parseInt($("kInput").value || "0", 10) || 0));
    fd.append("no_optimize", $("noOptimize").checked ? "true" : "false");
    fd.append("retrieval_filters", filters);
    fd.append("retrieval_query", ($("queryInput").value || "").trim());

    $("runBtn").disabled = true;
    setStatus("pending", 1, "提交任务...");

    try {
      const taskId = await startTask(fd);
      state.taskId = taskId;
      $("taskId").textContent = `task: ${taskId}`;
      setStatus("pending", 2, "任务已创建，开始轮询...");

      state.pollTimer = setInterval(async () => {
        try {
          const t = await fetchTask(taskId);
          setStatus(t.status, t.progress, t.message || "");
          if (t.status === "succeeded") {
            stopPolling();
            const result = await fetchTaskResult(taskId);
            renderResult(result);
          }
          if (t.status === "failed") {
            stopPolling();
            alert(`任务失败：${t.error || "unknown"}`);
          }
        } catch (e) {
          stopPolling();
          alert(`轮询失败：${e.message}`);
        }
      }, 1000);
    } catch (e) {
      alert(`提交失败：${e.message}`);
      setStatus("idle", 0, "等待开始");
    } finally {
      $("runBtn").disabled = false;
    }
  });
}

window.addEventListener("DOMContentLoaded", setup);


