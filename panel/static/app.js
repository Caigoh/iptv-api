/* IPTV-API 面板前端（原生 JS，无外部依赖） */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

const ui = {
  schema: null,
  files: null,
  currentFile: "subscribe",
  currentLog: "log",
  state: null,
  logTimer: null,
  stateTimer: null,
  activeTab: "overview",
  booted: false,
};

const KEY_LABELS = {
  open_update: "总开关：允许更新",
  speed_test_mode: "测速模式",
  performance_mode: "性能模式",
  output_urls_limit: "每频道保留线路数",
  min_resolution: "最低分辨率",
  max_resolution: "最高分辨率",
  min_speed: "最低速率",
  sort_by: "结果排序优先级",
  ipv_type: "接口协议类型",
  ipv_type_prefer: "协议偏好",
  location: "接口归属地偏好",
  isp: "运营商偏好",
  update_mode: "定时模式",
  update_interval: "定时间隔（小时）",
  update_times: "定时时间点（HH:MM）",
  open_epg: "启用 EPG 节目单",
  open_update_time: "显示更新时间",
  open_url_info: "在 URL 后附带说明",
  open_rtmp: "启用 RTMP 推流",
  open_supply: "接口不足时补偿",
  open_stream_screenshot: "自动截取播放画面",
  open_realtime_write: "实时写入结果文件",
  update_startup: "启动时立即更新",
  source_file: "频道模板路径",
  public_url: "对外访问地址",
  open_local: "启用本地源",
  open_subscribe: "启用订阅源",
  open_history: "使用历史结果",
  open_filter_resolution: "按分辨率过滤",
  open_filter_speed: "按速率过滤",
  open_filter_ad: "过滤广告/占位源",
  open_full_speed_test: "全量测速",
  open_auto_disable_source: "自动停用失效源",
  open_subscribe_epg: "自动提取订阅源 EPG",
  open_unmatch_category: "未匹配频道单独分类",
  open_empty_category: "保留空频道分类",
  speed_test_timeout: "单接口测速超时（秒）",
  request_timeout: "请求超时（秒）",
  open_headers: "使用 M3U 内置请求头",
  user_agent: "全局 User-Agent",
  http_proxy: "拉取订阅/EPG 用的代理",
  cdn_url: "CDN 代理地址",
  logo_url: "台标库地址",
  open_subscribe_logo: "优先用源自带台标",
  local_num: "优先本地源条数",
  subscribe_num: "优先订阅源条数",
  origin_type_prefer: "来源偏好排序",
  speed_test_filter_host: "同 Host 共用测速结果",
  speed_test_target: "快速测速目标数",
  quick_test_target: "快速测速目标数（别名）",
  stream_screenshot_timeout: "截图超时（秒）",
  stream_screenshot_width: "截图宽度（像素）",
  rtmp_idle_timeout: "RTMP 空闲停止（秒）",
  rtmp_max_streams: "RTMP 最大并发数",
  rtmp_transcode_mode: "RTMP 转码模式",
  resolution_speed_map: "分辨率-速率映射",
  time_zone: "时区",
};

const LOG_NAMES = { log: "运行日志", result: "结果日志", speed: "测速日志", unmatch: "未匹配频道" };

/* ---------------- 基础工具 ---------------- */
function showToast(message, isError = false) {
  const el = $("#toast");
  el.textContent = message;
  el.classList.toggle("err", !!isError);
  el.classList.add("show");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => el.classList.remove("show"), 2600);
}

function fmtTime(ts) {
  if (!ts) return "—";
  const d = new Date(ts * 1000);
  return d.toLocaleString("zh-CN", { hour12: false });
}

function fmtAgo(ts) {
  if (!ts) return "";
  const diff = Math.max(0, Date.now() / 1000 - ts);
  if (diff < 60) return "刚刚";
  if (diff < 3600) return `${Math.floor(diff / 60)} 分钟前`;
  if (diff < 86400) return `${Math.floor(diff / 3600)} 小时前`;
  return `${Math.floor(diff / 86400)} 天前`;
}

function fmtDuration(sec) {
  if (sec === null || sec === undefined) return "—";
  sec = Math.max(0, Math.floor(sec));
  if (sec < 60) return `${sec} 秒`;
  if (sec < 3600) return `${Math.floor(sec / 60)} 分 ${sec % 60} 秒`;
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  return `${h} 小时 ${m} 分`;
}

function fmtBytes(n) {
  if (n === null || n === undefined) return "—";
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

function esc(text) {
  return String(text ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

async function api(path, options = {}) {
  const opts = { method: "GET", ...options, headers: { "Content-Type": "application/json", ...(options.headers || {}) } };
  if (opts.body && typeof opts.body !== "string") opts.body = JSON.stringify(opts.body);
  let res;
  try {
    res = await fetch(path, opts);
  } catch (err) {
    return { ok: false, status: 0, error: "网络错误，无法连接面板" };
  }
  let data = {};
  try { data = await res.json(); } catch (err) { /* ignore */ }
  if (res.status === 401 && path !== "/api/login") {
    showLogin();
    return { ok: false, status: 401, error: "登录已失效，请重新登录" };
  }
  return { status: res.status, ...data };
}

/* ---------------- 登录 / 界面切换 ---------------- */
function showLogin() {
  clearInterval(ui.stateTimer);
  clearInterval(ui.logTimer);
  ui.stateTimer = null;
  ui.logTimer = null;
  $("#appView").classList.add("hidden");
  $("#loginView").classList.remove("hidden");
  setTimeout(() => $("#loginPassword").focus(), 50);
}

function showApp() {
  $("#loginView").classList.add("hidden");
  $("#appView").classList.remove("hidden");
  if (!ui.booted) {
    ui.booted = true;
    boot();
  }
}

$("#loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const password = $("#loginPassword").value;
  const res = await api("/api/login", { method: "POST", body: { password } });
  if (res.ok) {
    $("#loginPassword").value = "";
    $("#loginError").textContent = "";
    showApp();
    refreshState();
  } else {
    $("#loginError").textContent = res.error || "登录失败";
  }
});

$("#logoutBtn").addEventListener("click", async () => {
  await api("/api/logout", { method: "POST" });
  showLogin();
});

/* ---------------- 导航 ---------------- */
function switchTab(name) {
  ui.activeTab = name;
  $$("#tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  $$("section.tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${name}`));
  if (name === "config" && !ui.schema) loadConfig();
  if (name === "files" && !ui.files) initFiles();
  if (name === "logs") loadLog();
  if (name === "overview") refreshState();
}

$("#tabs").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-tab]");
  if (btn) switchTab(btn.dataset.tab);
});

/* ---------------- 概览 ---------------- */
function statusMeta(state) {
  const run = state.run_state || {};
  const main = state.runtime?.processes?.main;
  if (main && !main.alive && run.status !== "running") {
    return { cls: "bad", pill: "更新进程已停止", title: "更新进程未运行" };
  }
  if (run.status === "running") return { cls: "busy", pill: "正在更新…", title: "正在采集与测速…" };
  if (run.status === "completed") return { cls: "ok", pill: "运行正常", title: "上次更新成功" };
  if (run.status === "completed_empty") return { cls: "busy", pill: "更新完成·无结果", title: "上次更新没有拿到可用结果" };
  if (run.status === "failed") return { cls: "bad", pill: "更新失败", title: "上次更新失败" };
  if (main && !main.alive) return { cls: "bad", pill: "进程异常", title: "更新进程未在运行" };
  return { cls: "", pill: "尚未运行", title: "还没有运行过更新" };
}

function renderState(state) {
  ui.state = state;
  const pill = $("#statusPill");
  const meta = statusMeta(state);
  pill.textContent = meta.pill;
  pill.className = `pill ${meta.cls}`;
  $("#verText").textContent = `v${state.version || "?"} · 面板与播放接口已就绪`;

  const run = state.run_state || {};
  $("#heroTitle").textContent = meta.title;
  const bits = [];
  if (run.status === "completed" || run.status === "completed_empty") {
    bits.push(`完成于 ${fmtTime(run.updated_at)}`);
  } else if (run.status === "running") {
    bits.push(`开始于 ${fmtTime(run.started_at)}（${fmtDuration(Date.now() / 1000 - (run.started_at || 0))}）`);
  } else if (run.status === "failed") {
    bits.push(`失败于 ${fmtTime(run.updated_at)}`);
  } else {
    bits.push("点击「立即更新」开始第一次采集");
  }
  if (run.duration_seconds) bits.push(`耗时 ${fmtDuration(run.duration_seconds)}`);
  if (run.status === "completed_empty" && run.message) bits.push(run.message);
  $("#heroSub").textContent = bits.join(" · ");

  const result = state.result || {};
  $("#statGroups").textContent = result.exists ? `${result.groups} 组` : "—";
  $("#statChannels").textContent = result.exists ? `${result.channels} 个频道` : "暂无结果文件";
  $("#statUrls").textContent = result.exists ? `${result.urls} 条` : "—";
  $("#statSize").textContent = result.exists
    ? `${fmtBytes(result.size)} · ${fmtAgo(result.mtime)}`
    : "等待首次更新";
  const res = state.resources || {};
  $("#statCpu").textContent = res.cpu_percent === null || res.cpu_percent === undefined ? "—" : `${res.cpu_percent}%`;
  $("#statMem").textContent = res.mem_bytes === null || res.mem_bytes === undefined
    ? "—" : `${(res.mem_bytes / 1024 / 1024).toFixed(0)} MB`;
  $("#statMemLimit").textContent = res.mem_limit
    ? `上限 ${(res.mem_limit / 1024 / 1024 / 1024).toFixed(1)} GB` : "无限制";

  const links = state.links || {};
  ["linkM3u", "linkTxt", "linkEpg"].forEach((id, idx) => {
    const key = ["m3u", "txt", "epg"][idx];
    $(`#${id}`).textContent = links[key] || "—";
  });

  const procs = state.runtime?.processes || {};
  const names = { main: "更新进程", service: "Web 服务", nginx: "Nginx 反代" };
  $("#procList").innerHTML = Object.entries(names).map(([key, label]) => {
    const p = procs[key] || {};
    const alive = !!p.alive;
    const up = p.started_at ? `已运行 ${fmtDuration(Date.now() / 1000 - p.started_at)}` : "";
    const pid = p.pid ? `PID ${p.pid}` : "未运行";
    const restarts = p.restarts ? ` · 自动重启 ${p.restarts} 次` : "";
    return `<div class="proc-row">
      <span class="dot ${alive ? "on" : "off"}"></span>
      <span class="proc-name">${label}</span>
      <span class="proc-meta">${pid}${up ? " · " + up : ""}${restarts}</span>
    </div>`;
  }).join("");

  const events = state.runtime?.events || [];
  $("#eventList").innerHTML = events.length
    ? events.slice(0, 12).map((ev) => `<li><span class="t">${fmtTime(ev.time).split(" ")[1] || ""}</span><span>${esc(ev.text)}</span></li>`).join("")
    : `<li class="small muted">暂无事件</li>`;
}

async function refreshState() {
  const res = await api("/api/state");
  if (res.ok) renderState(res);
}

$("#refreshBtn").addEventListener("click", async () => {
  await refreshState();
  showToast("已刷新");
});

$("#updateBtn").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  try {
    const res = await api("/api/update", { method: "POST" });
    if (res.ok) {
      showToast(res.message || "已开始更新");
      setTimeout(refreshState, 800);
      switchTab("overview");
    } else {
      showToast(res.error || "操作失败", true);
    }
  } finally {
    btn.disabled = false;
  }
});

$("#restartBtn").addEventListener("click", async (e) => {
  if (!confirm("重启更新进程与 Web 服务？如果开启了「启动时立即更新」，会立即开始一次更新。")) return;
  const btn = e.currentTarget;
  btn.disabled = true;
  try {
    const res = await api("/api/restart", { method: "POST" });
    showToast(res.ok ? (res.message || "服务已重启") : (res.error || "重启失败"), !res.ok);
    setTimeout(refreshState, 800);
  } finally {
    btn.disabled = false;
  }
});

/* 复制按钮 */
document.addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-copy]");
  if (!btn) return;
  const text = $(`#${btn.dataset.copy}`).textContent.trim();
  if (!text || text === "—") return;
  try {
    await navigator.clipboard.writeText(text);
    showToast("已复制");
  } catch (err) {
    const ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand("copy"); showToast("已复制"); } catch (e2) { showToast("复制失败，请手动选中", true); }
    ta.remove();
  }
});

/* ---------------- 配置 ---------------- */
async function loadConfig() {
  const res = await api("/api/config");
  if (!res.ok) return showToast(res.error || "加载配置失败", true);
  ui.schema = res;
  renderConfig();
}

function fieldControl(item) {
  const wrap = document.createElement("div");
  wrap.className = "field";
  wrap.dataset.key = item.key;

  const head = document.createElement("div");
  head.className = "field-head";
  const label = document.createElement("span");
  label.className = "field-label";
  label.textContent = KEY_LABELS[item.key] || item.key;
  const code = document.createElement("code");
  code.className = "field-key";
  code.textContent = item.key;
  const tag = document.createElement("span");
  tag.className = "changed-tag";
  tag.textContent = "已修改";
  head.append(label, code, tag);

  const control = document.createElement("div");
  control.className = "field-control";

  if (item.kind === "boolean") {
    const toggle = document.createElement("label");
    toggle.className = "toggle";
    const input = document.createElement("input");
    input.type = "checkbox";
    input.checked = String(item.value).toLowerCase() === "true";
    const slider = document.createElement("span");
    slider.className = "slider";
    toggle.append(input, slider);
    control.appendChild(toggle);
  } else if (item.kind === "enum") {
    const select = document.createElement("select");
    item.choices.forEach((choice) => {
      const opt = document.createElement("option");
      opt.value = choice;
      opt.textContent = choice;
      if (choice === item.value) opt.selected = true;
      select.appendChild(opt);
    });
    control.appendChild(select);
  } else if (item.kind === "multi") {
    const chips = document.createElement("div");
    chips.className = "chips";
    const selected = new Set(String(item.value || "").split(",").map((s) => s.trim()).filter(Boolean));
    item.choices.forEach((choice) => {
      const chip = document.createElement("label");
      chip.className = "chip" + (selected.has(choice) ? " on" : "");
      const input = document.createElement("input");
      input.type = "checkbox";
      input.value = choice;
      input.checked = selected.has(choice);
      input.addEventListener("change", () => chip.classList.toggle("on", input.checked));
      chip.append(input, document.createTextNode(choice));
      chips.appendChild(chip);
    });
    control.appendChild(chips);
  } else if (item.kind === "int" || item.kind === "float") {
    const numWrap = document.createElement("div");
    numWrap.className = "num-wrap";
    const input = document.createElement("input");
    input.type = "number";
    input.inputMode = item.kind === "int" ? "numeric" : "decimal";
    input.step = item.kind === "int" ? "1" : "0.1";
    input.value = item.value;
    numWrap.appendChild(input);
    if (item.unit) {
      const unit = document.createElement("span");
      unit.className = "small muted";
      unit.textContent = item.unit;
      numWrap.appendChild(unit);
    }
    control.appendChild(numWrap);
  } else {
    const input = document.createElement("input");
    input.type = "text";
    input.value = item.value;
    input.spellcheck = false;
    control.appendChild(input);
  }

  const desc = document.createElement("div");
  desc.className = "field-desc";
  desc.textContent = item.desc || "";

  wrap.append(head, control, desc);
  if (String(item.value) !== String(item.default)) wrap.classList.add("changed");

  wrap.addEventListener("input", () => updateFieldChanged(wrap, item));
  wrap.addEventListener("change", () => updateFieldChanged(wrap, item));
  return wrap;
}

function readField(wrap, item) {
  if (item.kind === "boolean") return wrap.querySelector('input[type="checkbox"]').checked ? "True" : "False";
  if (item.kind === "enum") return wrap.querySelector("select").value;
  if (item.kind === "multi") {
    return $$(".chip input:checked", wrap).map((i) => i.value).join(",");
  }
  return wrap.querySelector("input").value.trim();
}

function updateFieldChanged(wrap, item) {
  wrap.classList.toggle("changed", readField(wrap, item) !== String(item.default));
}

function renderConfig() {
  const schema = ui.schema;
  const commonWrap = $("#commonFields");
  const advWrap = $("#advancedFields");
  commonWrap.innerHTML = "";
  advWrap.innerHTML = "";
  const commonSet = new Set(schema.common_keys || []);
  const byKey = new Map(schema.items.map((i) => [i.key, i]));
  (schema.common_keys || []).forEach((key) => {
    if (byKey.has(key)) commonWrap.appendChild(fieldControl(byKey.get(key)));
  });
  schema.items.forEach((item) => {
    if (!commonSet.has(item.key)) advWrap.appendChild(fieldControl(item));
  });
  const advCount = schema.items.length - (schema.common_keys || []).length;
  $("#advancedBox").querySelector("summary").textContent = `展开全部配置项（高级，共 ${advCount} 项）`;
  const tmpl = $("#templatePathHint");
  if (tmpl) tmpl.textContent = schema.template_path || "";
}

function collectConfigValues() {
  const values = {};
  $$("#tab-config .field").forEach((wrap) => {
    const key = wrap.dataset.key;
    const item = ui.schema.items.find((i) => i.key === key);
    if (item) values[key] = readField(wrap, item);
  });
  return values;
}

$("#saveConfigBtn").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  $("#configMsg").textContent = "正在校验并保存…";
  try {
    const res = await api("/api/config", { method: "POST", body: { values: collectConfigValues() } });
    if (res.ok) {
      $("#configMsg").textContent = "已保存，正在重启并更新";
      showToast(res.message || "已保存并应用");
      ui.schema = null;
      await loadConfig();
      switchTab("overview");
      setTimeout(refreshState, 1200);
    } else {
      $("#configMsg").textContent = res.error || "保存失败";
      showToast(res.error || "保存失败", true);
    }
  } finally {
    btn.disabled = false;
  }
});

$("#resetConfigBtn").addEventListener("click", async () => {
  if (!confirm("恢复默认配置？会删除面板保存的 user_config.ini，并重启服务、触发一次更新。")) return;
  const res = await api("/api/config/reset", { method: "POST" });
  if (res.ok) {
    showToast(res.message || "已恢复默认");
    ui.schema = null;
    await loadConfig();
    switchTab("overview");
    setTimeout(refreshState, 1000);
  } else {
    showToast(res.error || "恢复失败", true);
  }
});

/* ---------------- 源与模板 ---------------- */
async function initFiles() {
  const res = await api("/api/files");
  if (!res.ok) return showToast(res.error || "加载文件列表失败", true);
  ui.files = res.files;
  const chips = $("#fileChips");
  chips.innerHTML = "";
  ui.files.forEach((file) => {
    const btn = document.createElement("button");
    btn.textContent = file.label;
    btn.dataset.file = file.name;
    btn.classList.toggle("active", file.name === ui.currentFile);
    btn.addEventListener("click", () => selectFile(file.name));
    chips.appendChild(btn);
  });
  await selectFile(ui.currentFile);
}

async function selectFile(name) {
  ui.currentFile = name;
  $$("#fileChips button").forEach((b) => b.classList.toggle("active", b.dataset.file === name));
  const meta = ui.files.find((f) => f.name === name);
  $("#fileDesc").textContent = meta ? meta.desc : "";
  const res = await api(`/api/file?name=${encodeURIComponent(name)}`);
  if (res.ok) {
    $("#fileEditor").value = res.content || "";
    $("#filePath").textContent = `文件：${res.path}`;
  } else {
    showToast(res.error || "读取失败", true);
  }
}

async function saveCurrentFile() {
  const btn = $("#saveFileBtn");
  btn.disabled = true;
  try {
    const res = await api("/api/file", {
      method: "POST",
      body: { name: ui.currentFile, content: $("#fileEditor").value },
    });
    if (res.ok) showToast(res.message || "已保存");
    else showToast(res.error || "保存失败", true);
    return res.ok;
  } finally {
    btn.disabled = false;
  }
}

$("#saveFileBtn").addEventListener("click", saveCurrentFile);

$("#saveAndUpdateBtn").addEventListener("click", async () => {
  const ok = await saveCurrentFile();
  if (!ok) return;
  const res = await api("/api/update", { method: "POST" });
  if (res.ok) {
    showToast("已保存，并开始更新");
    switchTab("overview");
    setTimeout(refreshState, 800);
  } else {
    showToast(res.error || "触发更新失败", true);
  }
});

/* ---------------- 日志 ---------------- */
async function loadLog() {
  const btn = $(`#logChips button[data-log="${ui.currentLog}"]`);
  if (btn) {
    $$("#logChips button").forEach((b) => b.classList.toggle("active", b.dataset.log === ui.currentLog));
  }
  const res = await api(`/api/logs?name=${encodeURIComponent(ui.currentLog)}&lines=300`);
  const view = $("#logView");
  if (res.ok) {
    view.textContent = res.exists ? (res.content || "（日志为空）") : "（日志文件尚未生成）";
    view.scrollTop = view.scrollHeight;
  } else {
    view.textContent = res.error || "读取日志失败";
  }
}

$("#logChips").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-log]");
  if (!btn) return;
  ui.currentLog = btn.dataset.log;
  loadLog();
});
$("#logRefreshBtn").addEventListener("click", loadLog);

/* ---------------- 密码 ---------------- */
$("#passwordForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const oldPwd = $("#pwdOld").value;
  const newPwd = $("#pwdNew").value;
  const confirmPwd = $("#pwdConfirm").value;
  if (newPwd !== confirmPwd) return showToast("两次输入的新密码不一致", true);
  const res = await api("/api/password", { method: "POST", body: { old: oldPwd, new: newPwd } });
  if (res.ok) {
    showToast("密码已修改");
    $("#pwdOld").value = $("#pwdNew").value = $("#pwdConfirm").value = "";
  } else {
    showToast(res.error || "修改失败", true);
  }
});

/* ---------------- 启动 ---------------- */
async function boot() {
  await refreshState();
  setInterval(() => {
    if (ui.activeTab === "overview" && !document.hidden) refreshState();
  }, 5000);
  setInterval(() => {
    if (ui.activeTab === "logs" && !document.hidden) loadLog();
  }, 5000);
}

(async function start() {
  const res = await api("/api/session");
  if (res.authenticated) showApp();
  else showLogin();
})();
