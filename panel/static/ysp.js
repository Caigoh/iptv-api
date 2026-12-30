/* 央视频网关状态面板（由 IPTV-API 面板「央视频」标签页加载） */
(() => {
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const state = {
    data: null,
    filter: "all",
    query: "",
    checks: {},
    loading: false,
    diagOpen: false,
    timer: null,
  };

  function esc(text) {
    return String(text ?? "").replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[c]));
  }

  function fmtDuration(sec) {
    if (sec === null || sec === undefined) return "—";
    sec = Math.max(0, Math.floor(Number(sec) || 0));
    if (sec < 60) return `${sec} 秒`;
    if (sec < 3600) return `${Math.floor(sec / 60)} 分 ${sec % 60} 秒`;
    const h = Math.floor(sec / 3600);
    const m = Math.floor((sec % 3600) / 60);
    return `${h} 小时 ${m} 分`;
  }

  function fmtClock(ts) {
    if (!ts) return "—";
    return new Date(ts * 1000).toLocaleTimeString("zh-CN", { hour12: false });
  }

  async function copyText(text) {
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      showToast("已复制");
    } catch (err) {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand("copy"); showToast("已复制"); } catch (e2) {
        showToast("复制失败，请手动选中", true);
      }
      ta.remove();
    }
  }

  function statusMeta(item, check) {
    if (check?.loading) return { cls: "busy", label: "检测中…" };
    if (item.status === "error") return { cls: "bad", label: "有错误" };
    if (item.status === "idle") return { cls: "idle", label: "空闲" };
    return { cls: "ok", label: "活跃" };
  }

  function checkText(check) {
    if (!check || check.loading) return "";
    if (check.ok) {
      return `实测正常 · 首片 ${check.segment_status} / ${check.segment_ms}ms`;
    }
    return `检测失败：${check.error || "无法读取分片"}`;
  }

  function renderSummary(data) {
    const health = data.health || {};
    const engine = health.engine || {};
    const cache = health.ts_cache || {};
    const channels = data.diag?.channels || [];
    const reachable = !!data.reachable;
    $("#yspTitle").textContent = reachable ? "央视频网关运行正常" : "央视频网关连接异常";
    const publicBase = data.public_base || data.base;
    const sub = [publicBase, `最后读取 ${fmtClock(data.updated_at)}`];
    if (data.error) sub.push(data.error);
    $("#yspSub").textContent = sub.join(" · ");
    $("#yspStatChannels").textContent = health.channels ?? (channels.length || "—");
    $("#yspStatChannelsSub").textContent = `已列出 ${channels.length} 路频道`;
    $("#yspStatSession").textContent = engine.session_valid ? "有效" : "未就绪";
    $("#yspStatHeartbeat").textContent =
      `心跳 ${engine.heartbeat_count ?? "—"} 次 · 并发槽 ${engine.active_device_slots ?? "—"}`;
    $("#yspStatCache").textContent = cache.hit_rate || "—";
    $("#yspStatCacheSub").textContent =
      `${cache.size_mb ?? "—"} MB · 条目 ${cache.count ?? "—"}`;
    $("#yspStatUptime").textContent = fmtDuration(health.uptime_sec);
    $("#yspStatVersion").textContent = `版本 ${health.version || "—"}`;
    $("#yspAllM3u").textContent = `${publicBase}/all.m3u`;
    $("#yspSummary").textContent = (data.diag?.summary || []).join(" · ");
  }

  function filteredChannels() {
    const list = state.data?.diag?.channels || [];
    const q = state.query;
    return list.filter((item) => {
      if (state.filter !== "all" && item.status !== state.filter) return false;
      if (!q) return true;
      return item.name.toLowerCase().includes(q) || item.slug.toLowerCase().includes(q);
    });
  }

  function channelRow(item) {
    const check = state.checks[item.slug];
    const meta = statusMeta(item, check);
    const url = `${state.data.public_base || state.data.base}/${item.slug}.m3u8`;
    const checking = !!check?.loading;
    const checkLine = checkText(check);
    const errorLine = item.error
      ? `<div class="ysp-ch-error">${esc(item.error)}</div>` : "";
    const checkLineHtml = checkLine
      ? `<div class="ysp-check-result ${check.ok ? "ok" : "bad"}">${esc(checkLine)}</div>` : "";
    return `<div class="ysp-channel" data-slug="${esc(item.slug)}">
      <div class="ysp-ch-main">
        <div class="ysp-ch-name">${esc(item.name)} <span class="mono ysp-ch-slug">${esc(item.slug)}</span></div>
        <div class="ysp-ch-meta">模式 ${esc(item.mode)} · 上次刷新 ${esc(item.last_refresh)}</div>
        ${errorLine}${checkLineHtml}
      </div>
      <div class="ysp-ch-actions">
        <span class="ysp-badge ${meta.cls}">${meta.label}</span>
        <button class="btn small" data-ysp-check="${esc(item.slug)}" ${checking ? "disabled" : ""}>${checking ? "检测中…" : "检测"}</button>
        <button class="btn small" data-ysp-copy="${esc(url)}">复制地址</button>
      </div>
    </div>`;
  }

  function renderChannels() {
    const box = $("#yspChannelList");
    if (!box || !state.data) return;
    const all = state.data.diag?.channels || [];
    const rows = filteredChannels();
    $("#yspChannelCount").textContent = `显示 ${rows.length} / 共 ${all.length} 路`;
    if (!rows.length) {
      box.innerHTML = `<p class="small muted">没有匹配的频道</p>`;
      return;
    }
    box.innerHTML = rows.map(channelRow).join("");
  }

  function renderEvents() {
    const events = state.data?.diag?.events || [];
    $("#yspEvents").innerHTML = events.length
      ? events.map((line) => {
          const text = String(line);
          const m = text.match(/^\[([^\]]+)\]\s*(.*)$/);
          return `<li><span class="t">${esc(m ? m[1] : "")}</span><span>${esc(m ? m[2] : text)}</span></li>`;
        }).join("")
      : `<li class="small muted">暂无事件</li>`;
  }

  function render() {
    if (!state.data) return;
    renderSummary(state.data);
    renderChannels();
    renderEvents();
  }

  async function load(showError = true) {
    if (state.loading) return;
    state.loading = true;
    const btn = $("#yspRefreshBtn");
    if (btn) btn.disabled = true;
    try {
      const res = await api("/api/ysp/overview");
      if (res.ok) {
        state.data = res;
        render();
        if (state.diagOpen) loadDiag();
      } else if (showError) {
        showToast(res.error || "读取央视频网关状态失败", true);
      }
    } finally {
      state.loading = false;
      if (btn) btn.disabled = false;
    }
  }

  async function checkChannel(slug) {
    state.checks[slug] = { loading: true };
    renderChannels();
    const res = await api(`/api/ysp/check?slug=${encodeURIComponent(slug)}`);
    state.checks[slug] = { ...res, loading: false };
    renderChannels();
    showToast(res.ok ? `${slug} 检测正常` : `${slug} 检测失败`, !res.ok);
  }

  async function loadDiag() {
    const pre = $("#yspDiag");
    const btn = $("#yspDiagToggle");
    pre.hidden = false;
    pre.textContent = "读取原始诊断…";
    btn.textContent = "收起";
    const res = await api("/api/ysp/diag");
    pre.textContent = res.ok ? (res.content || "（诊断内容为空）") : (res.error || "读取诊断失败");
  }

  function toggleDiag() {
    const pre = $("#yspDiag");
    const btn = $("#yspDiagToggle");
    state.diagOpen = !state.diagOpen;
    if (state.diagOpen) {
      loadDiag();
    } else {
      pre.hidden = true;
      btn.textContent = "展开";
    }
  }

  function wireEvents() {
    $("#yspRefreshBtn").addEventListener("click", async () => {
      await load();
      showToast("已刷新央视频状态");
    });
    $("#yspSearch").addEventListener("input", (e) => {
      state.query = e.target.value.trim().toLowerCase();
      renderChannels();
    });
    $("#yspFilters").addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-ysp-filter]");
      if (!btn) return;
      state.filter = btn.dataset.yspFilter;
      $$("#yspFilters button").forEach((b) => {
        b.classList.toggle("active", b === btn);
      });
      renderChannels();
    });
    $("#yspChannelList").addEventListener("click", (e) => {
      const checkBtn = e.target.closest("[data-ysp-check]");
      if (checkBtn && !checkBtn.disabled) {
        checkChannel(checkBtn.dataset.yspCheck);
        return;
      }
      const copyBtn = e.target.closest("[data-ysp-copy]");
      if (copyBtn) copyText(copyBtn.dataset.yspCopy);
    });
    $("#yspCopyM3uBtn").addEventListener("click", () => {
      copyText($("#yspAllM3u").textContent.trim());
    });
    $("#yspDiagToggle").addEventListener("click", toggleDiag);
  }

  function startTimer() {
    if (state.timer) return;
    state.timer = setInterval(() => {
      const active = document.querySelector("#tab-ysp.active");
      if (active && !document.hidden) load(false);
    }, 15000);
  }

  function onShow() {
    startTimer();
    load();
  }

  wireEvents();
  window.YspPanel = { onShow };
})();
