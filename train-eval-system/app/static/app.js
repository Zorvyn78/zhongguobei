/* 智能实训评价系统 · 前端逻辑（原生 JS，零构建、零 CDN 依赖，可完全离线运行） */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const GRADE_COLOR = { "优秀": "#1a56db", "良好": "#3b82f6", "中等": "#60a5fa", "及格": "#f59e0b", "不及格": "#dc2626", "未评": "#cbd5e1" };

const state = { tasks: [], rubrics: [], subs: [], current: null, uploads: [], page: "dashboard",
  role: "teacher", stuFiles: [], stuSid: null, stuTaskId: null };

/* 提交文件的类型识别：用于学生端展示"AI 识别到的作业类型" */
const LANG_MAP = {
  ".java": "Java", ".py": "Python", ".c": "C", ".cpp": "C++", ".cc": "C++", ".cxx": "C++",
  ".h": "C/C++ 头文件", ".hpp": "C++ 头文件", ".cs": "C#", ".js": "JavaScript",
  ".ts": "TypeScript", ".go": "Go", ".rs": "Rust", ".php": "PHP", ".rb": "Ruby",
  ".kt": "Kotlin", ".swift": "Swift", ".sql": "SQL", ".html": "HTML", ".css": "CSS",
  ".vue": "Vue", ".json": "JSON", ".xml": "XML", ".yml": "YAML", ".yaml": "YAML",
  ".sh": "Shell", ".bat": "批处理", ".docx": "Word 报告", ".pdf": "PDF 报告",
  ".txt": "文本", ".md": "Markdown", ".csv": "CSV", ".png": "截图", ".jpg": "截图",
  ".jpeg": "截图",
};
const CODE_LANGS = ["Java", "Python", "C", "C++", "C#", "JavaScript", "TypeScript",
  "Go", "Rust", "PHP", "Ruby", "Kotlin", "Swift", "C/C++ 头文件", "C++ 头文件"];

function langOf(name) {
  const m = String(name || "").toLowerCase().match(/\.[a-z0-9]+$/);
  return m ? (LANG_MAP[m[0]] || m[0].toUpperCase().slice(1)) : "未知";
}
function isCodeLang(lang) {
  return CODE_LANGS.includes(lang);
}

async function api(path, opts = {}) {
  const res = await fetch(path, opts);
  const ct = res.headers.get("content-type") || "";
  if (!ct.includes("application/json")) return res;
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || data.detail || "请求失败");
  return data;
}
function toast(msg, type = "") {
  const el = document.createElement("div");
  el.className = "toast " + type;
  el.textContent = msg;
  $("#toast").appendChild(el);
  requestAnimationFrame(() => el.classList.add("on"));
  setTimeout(() => { el.classList.remove("on"); setTimeout(() => el.remove(), 260); }, 2600);
}

/* ------------------------- 图表 ------------------------- */
function donut(data, size = 190) {
  const items = data.filter((d) => d.value > 0);
  const total = items.reduce((a, b) => a + b.value, 0);
  const r = size / 2 - 15, c = size / 2, circ = 2 * Math.PI * r;
  let off = 0, arcs = "";
  if (!total) {
    arcs = `<circle cx="${c}" cy="${c}" r="${r}" fill="none" stroke="#eef2f8" stroke-width="15"/>`;
  }
  items.forEach((d) => {
    const len = (d.value / total) * circ;
    arcs += `<circle cx="${c}" cy="${c}" r="${r}" fill="none" stroke="${d.color}" stroke-width="15"
      stroke-dasharray="${Math.max(len - 2, 0)} ${circ}" stroke-dashoffset="${-off}"
      transform="rotate(-90 ${c} ${c})"/>`;
    off += len;
  });
  const legend = data.map((d) => `<span><i style="background:${d.color}"></i>${esc(d.name)} ${d.value}</span>`).join("");
  return `<div style="display:flex;flex-direction:column;align-items:center;gap:8px">
    <svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}">
      ${arcs}
      <text x="${c}" y="${c - 4}" text-anchor="middle" font-size="24" font-weight="700" fill="#0f172a">${total}</text>
      <text x="${c}" y="${c + 16}" text-anchor="middle" font-size="11" fill="#6b7b93">份成果</text>
    </svg>
    <div class="legend">${legend}</div></div>`;
}

function hbars(data) {
  if (!data.length) return `<div class="empty">暂无评分数据，上传成果并完成评价后展示</div>`;
  const max = 100;
  return `<div style="display:flex;flex-direction:column;gap:13px;padding:6px 2px">` + data.map((d) => `
    <div>
      <div style="display:flex;justify-content:space-between;font-size:12.5px;margin-bottom:5px">
        <span style="color:#334155;font-weight:600">${esc(d.name)}</span>
        <span style="color:#1a56db;font-weight:700">${d.avg}<span style="color:#8595ad;font-weight:400"> / 100</span></span>
      </div>
      <div style="height:9px;border-radius:6px;background:#eef2f8;overflow:hidden">
        <div style="height:100%;width:${Math.min(100, (d.avg / max) * 100)}%;border-radius:6px;background:linear-gradient(90deg,#93c5fd,#1a56db)"></div>
      </div>
    </div>`).join("") + `</div>`;
}

/* ------------------------- 导航 ------------------------- */
const PAGE_META = {
  dashboard: ["数据总览", "实训成果全流程智能化评价 · 上传 → 解析 → 核查 → 评分 → 报表"],
  tasks: ["实训任务", "定义实训要求条目，作为智能核查与覆盖度评价的基准"],
  upload: ["成果上传", "支持文档、报告、代码与界面截图，上传后自动解析核心信息"],
  eval: ["智能核查与评价", "要求覆盖度 · 步骤完整性 · 逻辑漏洞 · 多维度评分"],
  reports: ["报表中心", "评价报告与科目统计报表，支持 Excel / PDF 导出"],
  rubric: ["评价指标", "自定义指标与权重，AI 评分与教师主观评分结合"],
  settings: ["系统设置", "大模型服务接入与评分策略配置"],
  "stu-tasks": ["实训任务", "老师发布的全部实训任务，点击任务卡片即可提交作业"],
  student: ["提交作业", "选择题目 → 提交代码或报告 → AI 自动识别并评分"],
  "stu-mine": ["我的作业", "查看自己提交过的全部作业与评分结果"],
};
const TOP_ACTIONS = {
  dashboard: `<button class="btn" data-act="go" data-page="upload">上传成果</button><button class="btn primary" data-act="go" data-page="eval">进入评价</button>`,
  tasks: `<button class="btn primary" data-act="newTask">+ 新建实训任务</button>`,
  upload: `<button class="btn" data-act="go" data-page="eval">查看评价结果</button>`,
  eval: `<button class="btn" data-act="exportExcel">导出 Excel</button>`,
  reports: `<button class="btn" data-act="go" data-page="eval">评价列表</button>`,
  rubric: `<button class="btn primary" data-act="newRubric">+ 新建指标体系</button>`,
  settings: `<button class="btn" data-act="loadSettings">重新读取</button>`,
  "stu-tasks": `<button class="btn" data-act="switchRole">⇄ 返回教师端</button>`,
  student: `<button class="btn" data-act="switchRole">⇄ 返回教师端</button>`,
  "stu-mine": `<button class="btn" data-act="switchRole">⇄ 返回教师端</button>`,
};

const ACTIONS = {
  go: (el) => go(el.dataset.page),
  newTask: () => editTask(),
  newRubric: () => editRubric(),
  exportExcel: () => exportExcel(),
  loadSettings: () => loadSettings(),
  loadSubs: () => loadSubmissions(),
  batchEval: () => batchEvaluate(),
  editTask: (el) => editTask(num(el)),
  uploadFor: (el) => goUpload(num(el)),
  delTask: (el) => delTask(num(el)),
  drawer: (el) => openDrawer(num(el)),
  closeDrawer: () => closeDrawer(),
  closeModal: () => closeModal(),
  rmUpload: (el) => { state.uploads.splice(num(el), 1); renderUploads(); },
  evaluate: (el) => evaluate(num(el)),
  downloadPdf: (el) => downloadPdf(num(el)),
  delSub: (el) => delSub(num(el)),
  tab: (el) => tab(el.dataset.tab),
  saveTeacher: (el) => saveTeacher(num(el)),
  editRubric: (el) => editRubric(num(el)),
  delRubric: (el) => delRubric(num(el)),
  rmIndRow: (el) => { el.closest(".ind-row").remove(); sumWeight(); },
  addIndRow: () => addIndRow(),
  switchRole: () => switchRole(),
  stuRmFile: (el) => { state.stuFiles.splice(num(el), 1); stuRenderFiles(); },
  stuViewResult: (el) => stuViewResult(num(el)),
};

function num(el) {
  const n = Number(el.dataset.id);
  return Number.isFinite(n) ? n : undefined;
}

function showErr(e) {
  console.error(e);
  toast("操作失败：" + (e && e.message ? e.message : e), "err");
}

/* 统一走事件委托：任何 data-act 元素（含动态插入的弹窗/抽屉内容）都能响应 */
document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-act]");
  if (!el || el.disabled) return;
  const fn = ACTIONS[el.dataset.act];
  if (!fn) return;
  try {
    const r = fn(el);
    if (r && r.catch) r.catch(showErr);
  } catch (err) { showErr(err); }
});

function go(page) {
  state.page = page;
  $$("#nav button").forEach((b) => b.classList.toggle("on", b.dataset.page === page));
  $$(".view").forEach((v) => v.classList.toggle("on", v.id === "view-" + page));
  const [t, s] = PAGE_META[page];
  $("#pageTitle").textContent = t;
  $("#pageSub").textContent = s;
  $("#topActions").innerHTML = TOP_ACTIONS[page] || "";
  if (page === "dashboard") loadDashboard();
  if (page === "tasks") loadTasks();
  if (page === "upload") initUploadPage();
  if (page === "eval") loadSubmissions();
  if (page === "reports") loadReports();
  if (page === "rubric") loadRubrics();
  if (page === "settings") loadSettings();
  if (page === "student") initStudentPage();
  if (page === "stu-tasks") loadStuTasks();
  if (page === "stu-mine") loadStuMine();
}
$$("#nav button").forEach((b) => (b.onclick = () => go(b.dataset.page)));

/* ------------------------- 总览 ------------------------- */
async function loadDashboard() {
  const d = await api("/api/dashboard");
  const cards = [
    { k: "实训任务数", v: d.tasks.length, d: "覆盖全部实训科目", p: 100 },
    { k: "已上传成果", v: d.total_submissions, d: `累计 ${d.files} 个成果文件`, p: 100 },
    { k: "已评价成果", v: d.evaluated, d: `完成率 ${d.total_submissions ? Math.round((d.evaluated / d.total_submissions) * 100) : 0}%`, p: d.total_submissions ? (d.evaluated / d.total_submissions) * 100 : 0 },
    { k: "平均成绩", v: d.avg_score, unit: "分", d: `及格率 ${d.pass_rate}%`, p: d.avg_score },
  ];
  $("#statRow").innerHTML = cards.map((c) => `
    <div class="card stat">
      <div class="k">${c.k}</div>
      <div class="v">${c.v}${c.unit ? `<small>${c.unit}</small>` : ""}</div>
      <div class="d">${c.d}</div>
      <div class="bar"><i style="width:${Math.min(100, c.p)}%"></i></div>
    </div>`).join("");

  $("#chartInd").innerHTML = hbars(d.indicator_avg);
  $("#chartDist").innerHTML = donut(d.distribution.map((x) => ({ name: x.name, value: x.value, color: GRADE_COLOR[x.name] })));

  $("#recentTable").innerHTML = d.recent.length ? `<table><thead><tr>
      <th>学生</th><th>实训任务</th><th>AI 总分</th><th>最终成绩</th><th>状态</th><th></th></tr></thead><tbody>
      ${d.recent.map((r) => `<tr>
        <td><b>${esc(r.student_name || "—")}</b><div class="muted mono">${esc(r.student_no || "")}</div></td>
        <td>${esc(r.task || "")}</td>
        <td>${r.ai_total == null ? '<span class="muted">—</span>' : r.ai_total}</td>
        <td>${r.final_score == null ? '<span class="badge mute">未评价</span>' : `<b>${r.final_score}</b> <span class="muted">${gradeOf(r.final_score)}</span>`}</td>
        <td>${statusBadge(r.status)}</td>
        <td class="right"><button class="btn sm ghost" data-act="drawer" data-id="${r.id}">查看</button></td>
      </tr>`).join("")}</tbody></table>` : `<div class="empty">还没有上传记录，先到「成果上传」提交一份实训成果吧</div>`;

  const l = d.check_level;
  const tot = l.pass + l.warn + l.fail || 1;
  $("#checkSummary").innerHTML = `
    <div class="kv" style="margin-bottom:14px">
      <div class="k">核查总项</div><div><b>${l.pass + l.warn + l.fail}</b> 项</div>
      <div class="k">通过</div><div><span class="badge ok">${l.pass} 项</span></div>
      <div class="k">需关注</div><div><span class="badge warn">${l.warn} 项</span></div>
      <div class="k">不通过</div><div><span class="badge bad">${l.fail} 项</span></div>
    </div>
    <div style="display:flex;height:10px;border-radius:6px;overflow:hidden;background:#eef2f8">
      <div style="width:${(l.pass / tot) * 100}%;background:#16a34a"></div>
      <div style="width:${(l.warn / tot) * 100}%;background:#f59e0b"></div>
      <div style="width:${(l.fail / tot) * 100}%;background:#dc2626"></div>
    </div>
    <div class="muted" style="font-size:12px;margin-top:10px">通过率 ${Math.round((l.pass / tot) * 100)}%，可用于快速定位实训薄弱环节。</div>`;
}

const gradeOf = (s) => s == null ? "未评" : s >= 90 ? "优秀" : s >= 80 ? "良好" : s >= 70 ? "中等" : s >= 60 ? "及格" : "不及格";
const statusBadge = (st) => st === "evaluated" ? '<span class="badge info">已评价</span>' : st === "parsed" ? '<span class="badge warn">待评价</span>' : '<span class="badge mute">已上传</span>';
const scoreCls = (s) => s == null ? "" : s >= 80 ? "hi" : s >= 60 ? "mid" : "lo";

/* ------------------------- 任务 ------------------------- */
async function loadTasks() {
  state.tasks = await api("/api/tasks");
  $("#taskList").innerHTML = state.tasks.length ? state.tasks.map((t) => `
    <div class="card">
      <div class="card-h"><h3>${esc(t.name)}</h3><span class="badge info">${t.count} 份成果</span></div>
      <div class="card-b">
        <div class="muted" style="font-size:12px;margin-bottom:8px">${esc(t.course || "未设置科目")} · 创建于 ${esc((t.created_at || "").slice(0, 10))}</div>
        <div style="font-size:13px;color:#334155;margin-bottom:10px;min-height:42px">${esc(t.description || "（无描述）")}</div>
        <div class="muted" style="font-size:12px;margin-bottom:4px">实训要求</div>
        <div class="reqs">${(t.requirements || "").split("\n").filter((x) => x.trim()).slice(0, 4).map((r) => `<span><i>•</i>${esc(r)}</span>`).join("") || '<span class="muted">未设置要求条目</span>'}</div>
        ${(t.requirements || "").split("\n").filter((x) => x.trim()).length > 4 ? `<div class="muted" style="font-size:11.5px">…共 ${(t.requirements || "").split("\n").filter((x) => x.trim()).length} 条</div>` : ""}
        <div style="display:flex;gap:6px;margin-top:12px">
          <button class="btn sm" data-act="editTask" data-id="${t.id}">编辑</button>
          <button class="btn sm" data-act="uploadFor" data-id="${t.id}">上传成果</button>
          <button class="btn sm danger" data-act="delTask" data-id="${t.id}">删除</button>
        </div>
      </div>
    </div>`).join("") : `<div class="card"><div class="empty">暂无实训任务，点击右上角新建</div></div>`;
}

async function editTask(id) {
  const t = state.tasks.find((x) => x.id === id) || { name: "", course: "", description: "", requirements: "", rubric_id: 1 };
  if (!state.rubrics.length) {
    try {
      const r = await api("/api/rubrics");
      state.rubrics = Array.isArray(r) ? r : (r && r.rubrics) || [];
    } catch (e) {
      state.rubrics = [];
      toast("读取评价指标失败，不影响继续填写任务", "");
    }
  }
  if (!state.rubrics.length) state.rubrics = [{ id: 1, name: "默认评价指标", sum_weight: 100 }];
  openModal(id ? "编辑实训任务" : "新建实训任务", `
    <label class="f"><span>任务名称</span><input id="tName" value="${esc(t.name)}" placeholder="如：Web 应用开发综合实训"></label>
    <label class="f"><span>所属科目</span><input id="tCourse" value="${esc(t.course)}" placeholder="如：软件技术"></label>
    <label class="f"><span>任务说明</span><textarea id="tDesc" placeholder="说明实训目标与场景">${esc(t.description)}</textarea></label>
    <label class="f"><span>实训要求<span class="hint">每行一条，系统逐条核查覆盖度</span></span><textarea id="tReq" style="min-height:130px" placeholder="完成需求分析文档&#10;实现不少于 3 个功能模块">${esc(t.requirements)}</textarea></label>
    <label class="f"><span>评价指标体系</span><select id="tRubric">${state.rubrics.map((r) => `<option value="${r.id}" ${r.id === t.rubric_id ? "selected" : ""}>${esc(r.name)}（权重和 ${r.sum_weight}%）</option>`).join("")}</select></label>
  `, async () => {
    const payload = { name: $("#tName").value.trim(), course: $("#tCourse").value.trim(), description: $("#tDesc").value.trim(), requirements: $("#tReq").value.trim(), rubric_id: Number($("#tRubric").value) };
    if (!payload.name) return toast("请填写任务名称", "err");
    if (!payload.requirements) return toast("请填写实训要求：逐条核查与跑题判定都依赖它，留空会导致评分不准", "err");
    if (id) await api(`/api/tasks/${id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    else await api("/api/tasks", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    closeModal(); toast("已保存", "ok"); loadTasks();
  });
}

async function delTask(id) {
  if (!confirm("删除任务会同时删除其下所有成果与评价记录，确认继续？")) return;
  await api(`/api/tasks/${id}`, { method: "DELETE" });
  toast("已删除", "ok"); loadTasks();
}

/* ------------------------- 上传 ------------------------- */
async function initUploadPage() {
  if (!state.tasks.length) state.tasks = await api("/api/tasks");
  const sel = $("#upTask");
  sel.innerHTML = state.tasks.map((t) => `<option value="${t.id}">${esc(t.name)}</option>`).join("") || `<option value="">请先创建实训任务</option>`;
  renderUploads();
  renderUpRecords();
}
function goUpload(taskId) {
  go("upload");
  setTimeout(() => { if (taskId) $("#upTask").value = taskId; }, 50);
}

$("#drop").onclick = () => $("#fileInput").click();
$("#fileInput").onchange = (e) => addFiles(e.target.files);
["dragover", "dragenter"].forEach((ev) => $("#drop").addEventListener(ev, (e) => { e.preventDefault(); $("#drop").classList.add("over"); }));
["dragleave", "drop"].forEach((ev) => $("#drop").addEventListener(ev, (e) => { e.preventDefault(); $("#drop").classList.remove("over"); }));
$("#drop").addEventListener("drop", (e) => addFiles(e.dataTransfer.files));

function addFiles(list) {
  Array.from(list).forEach((f) => state.uploads.push(f));
  renderUploads();
}
function renderUploads() {
  $("#fileList").innerHTML = state.uploads.map((f, i) => `
    <div class="fileitem"><span class="badge mute">${esc((f.name.split(".").pop() || "").toUpperCase())}</span>
      <span class="nm">${esc(f.name)}</span><span class="muted">${(f.size / 1024).toFixed(0)} KB</span>
      <span class="x" data-act="rmUpload" data-id="${i}">✕</span></div>`).join("");
  $("#upCount").textContent = state.uploads.length ? `${state.uploads.length} 个待上传文件` : "";
}
$("#btnClearFiles").onclick = () => { state.uploads = []; renderUploads(); $("#fileInput").value = ""; };

$("#btnUpload").onclick = async () => {
  const taskId = $("#upTask").value;
  if (!taskId) return toast("请先选择实训任务", "err");
  if (!state.uploads.length) return toast("请选择要上传的文件", "err");
  const btn = $("#btnUpload");
  const split = !!($("#upSplit") && $("#upSplit").checked) && state.uploads.length > 1;
  btn.disabled = true;

  try {
    if (split) {
      // 批量收作业：每个文件各建一份成果，学生名取文件名，逐个评价
      const ids = [];
      const total = state.uploads.length;
      for (let i = 0; i < total; i++) {
        const f = state.uploads[i];
        btn.textContent = `提交 ${i + 1}/${total}…`;
        const fd = new FormData();
        fd.append("task_id", taskId);
        fd.append("student_name", f.name.replace(/\.[^.]+$/, "") || $("#upName").value.trim() || "未命名");
        fd.append("student_no", $("#upNo").value.trim());
        fd.append("files", f);
        const r = await api("/api/submissions", { method: "POST", body: fd });
        ids.push(r.id);
      }
      for (let i = 0; i < ids.length; i++) {
        btn.textContent = `评价 ${i + 1}/${ids.length}…`;
        try { await api(`/api/submissions/${ids[i]}/evaluate`, { method: "POST" }); } catch (e) { console.warn(e); }
      }
      toast(`已分别提交并评价 ${ids.length} 份成果`, "ok");
    } else {
      const fd = new FormData();
      fd.append("task_id", taskId);
      fd.append("student_name", $("#upName").value.trim());
      fd.append("student_no", $("#upNo").value.trim());
      state.uploads.forEach((f) => fd.append("files", f));
      btn.textContent = "解析中…";
      const r = await api("/api/submissions", { method: "POST", body: fd });
      toast(`上传成功，已解析 ${r.files} 个文件`, "ok");
      btn.textContent = "评价中…";
      try { await api(`/api/submissions/${r.id}/evaluate`, { method: "POST" }); } catch (e) { console.warn(e); }
    }
    state.uploads = []; renderUploads(); $("#fileInput").value = "";
    renderUpRecords();
  } catch (e) {
    toast(e.message, "err");
  } finally {
    btn.disabled = false;
    btn.textContent = "上传并解析";
  }
};

function renderUpRecords() {
  api("/api/submissions").then((list) => {
    $("#upList").innerHTML = list.length ? `<table><thead><tr><th>学生</th><th>任务</th><th>文件</th><th>状态</th><th>最终成绩</th><th></th></tr></thead><tbody>
      ${list.slice(0, 10).map((s) => `<tr>
        <td><b>${esc(s.student_name || "—")}</b> <span class="muted mono">${esc(s.student_no || "")}</span></td>
        <td>${esc(s.task_name || "")}</td><td>${s.file_count}</td>
        <td>${statusBadge(s.status)}</td>
        <td>${s.final_score == null ? "—" : `<b>${s.final_score}</b>`}</td>
        <td class="right"><button class="btn sm" data-act="evaluate" data-id="${s.id}">重新评价</button>
        <button class="btn sm ghost" data-act="drawer" data-id="${s.id}">详情</button></td></tr>`).join("")}
      </tbody></table>` : `<div class="empty">暂无上传记录</div>`;
  });
}

async function evaluate(id) {
  toast("正在调用评价引擎…");
  try {
    const r = await api(`/api/submissions/${id}/evaluate`, { method: "POST" });
    const tag = r.engine === "llm" ? `大模型（${r.model}）` : "本地规则引擎";
    toast(`评价完成 · ${tag} · AI 总分 ${r.ai_total}`, "ok");
    if (r.llm_error) setTimeout(() => toast("大模型调用异常，已自动降级：" + r.llm_error, "err"), 400);
    if (state.page === "eval") loadSubmissions();
    if (state.page === "upload") renderUpRecords();
    if (state.page === "dashboard") loadDashboard();
    if (state.current && state.current.id === id) openDrawer(id);
  } catch (e) { toast(e.message, "err"); }
}

/* ------------------------- 评价列表 ------------------------- */
async function loadSubmissions() {
  if (!state.tasks.length) state.tasks = await api("/api/tasks");
  const f = $("#evalFilter");
  const cur = f.value;
  f.innerHTML = `<option value="">全部实训任务</option>` + state.tasks.map((t) => `<option value="${t.id}">${esc(t.name)}</option>`).join("");
  if (cur) f.value = cur;
  f.onchange = loadSubmissions;
  const q = $("#evalQ").value.trim();
  const st = $("#evalStatus").value;
  const qs = new URLSearchParams();
  if (f.value) qs.set("task_id", f.value);
  if (q) qs.set("q", q);
  if (st) qs.set("status", st);
  const list = await api("/api/submissions" + (qs.toString() ? "?" + qs.toString() : ""));
  state.subs = list;
  if (!list.length) { $("#subTable").innerHTML = `<div class="empty">没有符合条件的成果，换个筛选条件或先上传</div>`; return; }
  $("#subTable").innerHTML = `<table><thead><tr>
    <th>学生</th><th>实训任务</th><th>文件</th><th>AI 总分</th><th>教师评分</th><th>最终成绩</th><th>状态</th><th class="right">操作</th></tr></thead><tbody>
    ${list.map((s) => `<tr>
      <td><b>${esc(s.student_name || "—")}</b><div class="muted mono">${esc(s.student_no || "")}</div></td>
      <td>${esc(s.task_name || "")}</td>
      <td>${s.file_count}</td>
      <td>${s.ai_total == null ? '<span class="muted">—</span>' : `<span class="score ${scoreCls(s.ai_total)}">${s.ai_total}</span>`}</td>
      <td>${s.teacher_score == null ? '<span class="muted">—</span>' : s.teacher_score}</td>
      <td>${s.final_score == null ? '<span class="badge mute">未评价</span>' : `<b>${s.final_score}</b> <span class="muted" style="font-size:12px">${s.grade}</span>`}</td>
      <td>${statusBadge(s.status)}</td>
      <td class="right nowrap">
        <button class="btn sm" data-act="evaluate" data-id="${s.id}">${s.status === "evaluated" ? "重新评价" : "智能评价"}</button>
        <button class="btn sm ghost" data-act="drawer" data-id="${s.id}">详情</button>
        <button class="btn sm ghost" data-act="downloadPdf" data-id="${s.id}">报告</button>
        <button class="btn sm danger" data-act="delSub" data-id="${s.id}">删除</button>
      </td></tr>`).join("")}</tbody></table>`;
}
async function delSub(id) {
  if (!confirm("确认删除该成果及其评价记录？")) return;
  await api(`/api/submissions/${id}`, { method: "DELETE" });
  toast("已删除", "ok"); loadSubmissions();
}
function downloadPdf(id) { window.open(`/api/report/pdf/${id}`, "_blank"); }

async function batchEvaluate() {
  const pending = state.subs.filter((s) => s.status !== "evaluated").map((s) => s.id);
  if (!pending.length) return toast("当前列表里没有待评价的成果", "err");
  if (!confirm(`将对 ${pending.length} 份成果执行智能评价，预计数秒完成，确认继续？`)) return;
  toast(`正在评价 ${pending.length} 份成果…`);
  try {
    const r = await api("/api/submissions/batch-evaluate", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ids: pending }),
    });
    toast(`批量评价完成：成功 ${r.ok_count}/${r.count} 份`, r.ok_count === r.count ? "ok" : "err");
    loadSubmissions();
  } catch (e) { toast(e.message, "err"); }
}
$("#evalQ").onkeydown = (e) => { if (e.key === "Enter") loadSubmissions(); };
$("#evalStatus").onchange = () => loadSubmissions();

function exportExcel() {
  const t = $("#evalFilter") ? $("#evalFilter").value : "";
  window.open("/api/report/excel" + (t ? "?task_id=" + t : ""), "_blank");
}

/* ------------------------- 详情抽屉 ------------------------- */
async function openDrawer(id, tabName) {
  const s = await api(`/api/submissions/${id}`);
  state.current = s;
  $("#dTitle").textContent = `${s.student_name || "未署名"} 的实训成果`;
  $("#dSub").textContent = `${s.task ? s.task.name : ""} · ${s.student_no || "无学号"} · ${(s.files || []).length} 个文件 · ${s.engine === "llm" ? "大模型评价" : s.status === "evaluated" ? "规则引擎评价" : "未评价"}`;
  $("#dPdf").onclick = () => downloadPdf(id);
  tab(tabName || "overview");
  $("#drawer").classList.add("on"); $("#mask").classList.add("on");
}
function closeDrawer() { $("#drawer").classList.remove("on"); $("#mask").classList.remove("on"); state.current = null; }
$$("#dTabs button").forEach((b) => (b.onclick = () => tab(b.dataset.tab)));

function tab(name) {
  $$("#dTabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === name));
  const s = state.current;
  if (!s) return;
  if (name === "overview") {
    const scoreRows = s.scores.length ? s.scores.map((x) => `<tr>
        <td><b>${esc(x.indicator_name)}</b></td><td>${x.weight}%</td>
        <td><span class="score ${scoreCls(x.ai_score)}" style="font-size:15px">${x.ai_score}</span></td>
        <td>${x.teacher_score == null ? '<span class="muted">—</span>' : `<b style="color:#1a56db">${x.teacher_score}</b> <span class="badge info">已采用</span>`}</td>
        <td class="muted" style="font-size:12.5px">${esc(x.reason)}</td></tr>`).join("")
      : `<tr><td colspan="5"><div class="empty">尚未评价，点击下方按钮开始智能评价</div></td></tr>`;
    $("#dBody").innerHTML = `
      <div class="grid g3" style="margin-bottom:14px">
        <div class="card stat"><div class="k">AI 总分</div><div class="v" style="color:#1a56db">${s.ai_total ?? "—"}</div>
          <div class="d">${s.ai_adjusted != null ? `单指标纠偏后 <b style="color:#1a56db">${s.ai_adjusted}</b>` : "加权计算"}</div></div>
        <div class="card stat"><div class="k">教师评分</div><div class="v">${s.teacher_score ?? "—"}</div><div class="d">主观评价入口</div></div>
        <div class="card stat"><div class="k">最终成绩</div><div class="v ${scoreCls(s.final_score) ? "score " + scoreCls(s.final_score) : ""}">${s.final_score ?? "—"}</div><div class="d">${gradeOf(s.final_score)}</div></div>
      </div>
      <div class="card"><div class="card-h"><h3>多维度评分明细</h3><span class="sub">${esc(s.model || "规则引擎")}</span></div>
        <table><thead><tr><th>评价指标</th><th>权重</th><th>AI 评分</th><th>教师评分</th><th>评分依据</th></tr></thead><tbody>${scoreRows}</tbody></table>
      </div>
      <div class="card" style="margin-top:14px"><div class="card-h"><h3>综合评语</h3></div>
        <div class="card-b" style="color:#334155">${esc(s.ai_comment || "暂无评语")}</div></div>
      <div style="margin-top:14px;display:flex;gap:8px">
        <button class="btn primary" data-act="evaluate" data-id="${s.id}">${s.status === "evaluated" ? "重新智能评价" : "开始智能评价"}</button>
        <button class="btn" data-act="tab" data-tab="teacher">录入教师评分</button>
      </div>`;
  }
  if (name === "checks") {
    const g = { "要求覆盖": [], "步骤完整性": [], "逻辑漏洞": [] };
    s.checks.forEach((c) => (g[c.kind] || (g[c.kind] = [])).push(c));
    const lvlTxt = { pass: "通过", warn: "关注", fail: "不通过" };
    $("#dBody").innerHTML = Object.entries(g).filter(([, v]) => v.length).map(([k, v]) => `
      <div class="card" style="margin-bottom:14px">
        <div class="card-h"><h3>${esc(k)}</h3><span class="sub">${v.length} 项</span></div>
        <div class="card-b">${v.map((c) => `<div class="checkitem"><div class="dot ${c.level}"></div>
          <div><div class="t">${esc(c.title)} <span class="badge ${c.level === "pass" ? "ok" : c.level === "warn" ? "warn" : "bad"}">${lvlTxt[c.level] || c.level}</span></div>
          <div class="d">${esc(c.detail)}</div></div></div>`).join("")}</div>
      </div>`).join("") || `<div class="card"><div class="empty">暂无核查记录，请先执行智能评价</div></div>`;
    const a = s.analysis;
    if (a && a.features) {
      const f = a.features;
      $("#dBody").innerHTML += `<div class="card"><div class="card-h"><h3>解析特征</h3><span class="sub">供评价引用的结构化证据</span></div>
        <div class="card-b kv">
          <div class="k">解析字符数</div><div>${a.text_len} 字</div>
          <div class="k">代码特征</div><div class="mono" style="font-size:12px">${f.code && Object.keys(f.code).length ? Object.entries(f.code).map(([k2, v2]) => `${k2}: ${v2}`).join("　|　") : "未检测到源码文件"}</div>
          <div class="k">文档特征</div><div class="mono" style="font-size:12px">${f.doc && Object.keys(f.doc).length ? Object.entries(f.doc).map(([k2, v2]) => `${k2}: ${Array.isArray(v2) ? v2.join("/") : v2}`).join("　|　") : "未检测到文档"}</div>
          <div class="k">图片数</div><div>${f.images} 张</div>
        </div></div>`;
    }
  }
  if (name === "teacher") {
    const w = Number(s.teacher_weight ?? 0.3);
    $("#dBody").innerHTML = `<div class="card">
      <div class="card-h"><h3>教师主观评分</h3><span class="sub">单指标评分参与最终成绩计算</span></div>
      <div class="card-b">
        <div class="hintbox" style="background:#f5f8ff;border:1px solid #dbe6fb;border-radius:8px;padding:10px 12px;font-size:12.5px;line-height:1.75;margin-bottom:14px">
          <b>计分规则（按指标加权）</b><br>
          给下面各项指标打分，系统按各项权重加权得出最终成绩；<br>
          某项不填则沿用该项 AI 分数。
        </div>
        ${s.scores.map((x) => `<label class="f"><span>${esc(x.indicator_name)}<span class="hint">权重 ${x.weight}%　AI 给出 ${x.ai_score} 分</span></span>
          <input class="ind" data-name="${esc(x.indicator_name)}" data-weight="${x.weight}"
                 data-ai="${x.ai_score}" type="number" min="0" max="100" step="0.5"
                 value="${x.teacher_score ?? ""}" placeholder="留空则沿用 AI 分"></label>`).join("")}
        <div id="tPreview" class="muted" style="font-size:12.5px;margin:2px 0 12px"></div>
        <label class="f"><span>教师评语</span><textarea id="tComment" placeholder="补充人工评价意见">${esc(s.teacher_comment || "")}</textarea></label>
        <button class="btn primary" data-act="saveTeacher" data-id="${s.id}">保存教师评分</button>
      </div></div>`;
    const calc = () => {
      const items = $$(".ind").map((i) => ({
        w: Number(i.dataset.weight) || 0,
        ai: Number(i.dataset.ai) || 0,
        t: i.value === "" ? null : Number(i.value),
      }));
      const tw = items.reduce((a, b) => a + b.w, 0);
      const anyT = items.some((x) => x.t !== null);
      let adj = null;
      if (anyT && tw > 0) adj = items.reduce((a, x) => a + (x.t !== null ? x.t : x.ai) * x.w, 0) / tw;
      const fin = adj !== null ? adj : Number(s.ai_total);
      let txt = `AI 原分 <b>${s.ai_total}</b>`;
      if (adj !== null) txt += ` → 按教师指标分加权后 <b style="color:#1a56db">${adj.toFixed(1)}</b>`;
      txt += `　⇒ 预计最终成绩 <b style="color:#0b7a3b;font-size:14px">${(fin || 0).toFixed(1)}</b>`;
      $("#tPreview").innerHTML = txt;
    };
    $$(".ind").forEach((i) => (i.oninput = calc));
    calc();
  }
  if (name === "text") {
    $("#dBody").innerHTML = `<div class="card"><div class="card-h"><h3>成果原文（解析结果）</h3><span class="sub">前 20000 字</span></div>
      <div class="card-b"><pre class="text" id="rawText">加载中…</pre></div></div>`;
    api(`/api/submissions/${s.id}/text`).then((r) => {
      $("#rawText").textContent = r.text || "（未解析到文本内容，可能上传的是图片文件）";
    });
  }
}

async function saveTeacher(id) {
  const inds = $$(".ind").map((i) => ({ name: i.dataset.name, score: i.value === "" ? null : Number(i.value) }));
  const r = await api(`/api/submissions/${id}/teacher`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ teacher_comment: $("#tComment").value, indicators: inds }),
  });
  toast(r.adjusted
    ? `已保存：AI ${r.ai_total} → 单指标纠偏 ${r.ai_adjusted}，最终成绩 ${r.final_score}`
    : `已保存，最终成绩 ${r.final_score ?? "—"}`, "ok");
  // 保存后：保持「教师评分」页签重新渲染抽屉，并刷新列表，确保最终成绩立即反映
  openDrawer(id, "teacher");
  if (state.page === "eval") loadSubmissions();
  if (state.page === "reports") loadReports();
  if (state.page === "dashboard") loadDashboard();
}

/* ------------------------- 报表 ------------------------- */
async function loadReports() {
  if (!state.tasks.length) state.tasks = await api("/api/tasks");
  const sel = $("#repTask");
  const cur = sel.value;
  sel.innerHTML = `<option value="">全部任务</option>` + state.tasks.map((t) => `<option value="${t.id}">${esc(t.name)}</option>`).join("");
  if (cur) sel.value = cur;
  const list = await api("/api/submissions" + (sel.value ? "?task_id=" + sel.value : ""));
  sel.onchange = loadReports;
  const finals = list.filter((x) => x.final_score != null).map((x) => x.final_score);
  const avg = finals.length ? (finals.reduce((a, b) => a + b, 0) / finals.length).toFixed(1) : 0;
  const pass = finals.length ? Math.round((finals.filter((x) => x >= 60).length / finals.length) * 100) : 0;
  $("#reportStats").innerHTML = `
    <div class="card stat"><div class="k">参评成果</div><div class="v">${list.length}<small>份</small></div><div class="d">已出成绩 ${finals.length} 份</div></div>
    <div class="card stat"><div class="k">平均成绩</div><div class="v">${avg}<small>分</small></div><div class="d">最高 ${finals.length ? Math.max(...finals) : 0} / 最低 ${finals.length ? Math.min(...finals) : 0}</div></div>
    <div class="card stat"><div class="k">及格率</div><div class="v">${pass}<small>%</small></div><div class="d">≥60 分占比</div><div class="bar"><i style="width:${pass}%"></i></div></div>`;
  $("#reportTable").innerHTML = list.length ? `<table><thead><tr><th>学号</th><th>姓名</th><th>实训任务</th><th>AI 总分</th><th>教师评分</th><th>最终成绩</th><th>等级</th><th></th></tr></thead><tbody>
    ${list.map((s) => `<tr><td class="mono">${esc(s.student_no || "")}</td><td>${esc(s.student_name || "")}</td><td>${esc(s.task_name || "")}</td>
      <td>${s.ai_total ?? "—"}</td><td>${s.teacher_score ?? "—"}</td><td><b>${s.final_score ?? "—"}</b></td>
      <td><span class="badge ${s.grade === "优秀" ? "ok" : s.grade === "不及格" ? "bad" : s.grade === "未评" ? "mute" : "info"}">${s.grade}</span></td>
      <td class="right"><button class="btn sm ghost" data-act="downloadPdf" data-id="${s.id}">单份报告</button></td></tr>`).join("")}</tbody></table>`
    : `<div class="empty">暂无数据</div>`;
  $("#btnExcel").onclick = () => window.open("/api/report/excel" + (sel.value ? "?task_id=" + sel.value : ""), "_blank");
  $("#btnTaskPdf").onclick = () => {
    if (!sel.value) return toast("请先选择一个具体实训任务", "err");
    window.open("/api/report/task-pdf?task_id=" + sel.value, "_blank");
  };
}

/* ------------------------- 指标体系 ------------------------- */
async function loadRubrics() {
  state.rubrics = await api("/api/rubrics");
  const CL = ["#1a56db", "#3b82f6", "#60a5fa", "#93c5fd", "#c7d9f7", "#0e7490"];
  $("#rubricList").innerHTML = state.rubrics.map((r) => `
    <div class="card">
      <div class="card-h"><h3>${esc(r.name)}</h3>
        <div style="display:flex;gap:6px;align-items:center">
          <span class="weight-sum ${Math.abs(r.sum_weight - 100) > 0.01 ? "bad" : ""}">权重和 ${r.sum_weight}%</span>
          <button class="btn sm" data-act="editRubric" data-id="${r.id}">编辑</button>
          <button class="btn sm danger" data-act="delRubric" data-id="${r.id}">删除</button>
        </div></div>
      <div style="padding:14px 18px 4px">
        <div style="display:flex;height:9px;border-radius:6px;overflow:hidden;background:#eef2f8">
          ${r.indicators.map((i, x) => `<div style="width:${Math.min(100, i.weight)}%;background:${CL[x % CL.length]}"></div>`).join("")}
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:12px;margin-top:8px">
          ${r.indicators.map((i, x) => `<span style="font-size:12px;color:#475569;display:flex;align-items:center;gap:5px">
            <i style="width:8px;height:8px;border-radius:3px;background:${CL[x % CL.length]};display:block"></i>${esc(i.name)} ${i.weight}%</span>`).join("")}
        </div>
      </div>
      <table><thead><tr><th>评价指标</th><th>权重</th><th>说明</th></tr></thead><tbody>
        ${r.indicators.map((i) => `<tr><td><b>${esc(i.name)}</b></td><td>${i.weight}%</td><td class="muted">${esc(i.descr || "")}</td></tr>`).join("")}
      </tbody></table>
    </div>`).join("") || `<div class="card"><div class="empty">暂未定义指标体系</div></div>`;
}

function editRubric(id) {
  const r = state.rubrics.find((x) => x.id === id) || { name: "自定义指标体系", indicators: [{ name: "代码质量", weight: 30, descr: "" }, { name: "文档规范性", weight: 25, descr: "" }, { name: "功能实现度", weight: 30, descr: "" }, { name: "步骤完整性", weight: 15, descr: "" }] };
  const row = (i) => `<div class="ind-row">
      <input class="iName" value="${esc(i.name)}" placeholder="指标名称">
      <input class="iDesc" value="${esc(i.descr || "")}" placeholder="说明（可选）">
      <input class="iW" type="number" min="0" max="100" value="${i.weight}" placeholder="权重">
      <span class="w">%</span>
      <button class="btn sm danger" data-act="rmIndRow">✕</button>
    </div>`;
  openModal(id ? "编辑评价指标体系" : "新建评价指标体系", `
    <label class="f"><span>体系名称</span><input id="rName" value="${esc(r.name)}"></label>
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
      <span style="font-size:12.5px;font-weight:600;color:#334155">评价指标与权重</span>
      <span class="weight-sum" id="wSum">权重和 0%</span>
    </div>
    <div style="display:grid;grid-template-columns:1.4fr 1fr 90px 1.9fr 34px;gap:8px;font-size:11.5px;color:#6b7b93;margin-bottom:6px">
      <span>指标名称</span><span>说明</span><span>权重(%)</span><span></span><span></span></div>
    <div id="indRows">${r.indicators.map(row).join("")}</div>
    <button class="btn sm" style="margin-top:6px" data-act="addIndRow">+ 添加指标</button>
    <div class="muted" style="font-size:12px;margin-top:10px">提示：指标名称中出现"代码/文档/功能/步骤"等关键词时，系统会自动匹配对应的规则评分器，便于离线演示。</div>
  `, async () => {
    const indicators = $$(".ind-row").map((el) => ({
      name: $(".iName", el).value.trim(), descr: $(".iDesc", el).value.trim(), weight: Number($(".iW", el).value) || 0,
    })).filter((x) => x.name);
    if (!indicators.length) return toast("至少需要一个有效指标", "err");
    const payload = { name: $("#rName").value.trim() || "评价指标", indicators };
    if (id) await api(`/api/rubrics/${id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    else await api("/api/rubrics", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    closeModal(); toast("已保存", "ok"); loadRubrics();
  });
  setTimeout(() => { sumWeight(); $$(".iW").forEach((el) => (el.oninput = sumWeight)); }, 0);
}
function addIndRow() {
  const div = document.createElement("div");
  div.className = "ind-row";
  div.innerHTML = `<input class="iName" placeholder="指标名称"><input class="iDesc" placeholder="说明（可选）">
    <input class="iW" type="number" min="0" max="100" value="10"><span class="w">%</span>
    <button class="btn sm danger" data-act="rmIndRow">✕</button>`;
  $("#indRows").appendChild(div);
  $(".iW", div).oninput = sumWeight;
  sumWeight();
}
function sumWeight() {
  const s = $$(".iW").reduce((a, b) => a + (Number(b.value) || 0), 0);
  const el = $("#wSum");
  if (!el) return;
  el.textContent = `权重和 ${Math.round(s * 100) / 100}%`;
  el.classList.toggle("bad", Math.abs(s - 100) > 0.01);
}
async function delRubric(id) {
  if (!confirm("确认删除该指标体系？")) return;
  try { await api(`/api/rubrics/${id}`, { method: "DELETE" }); toast("已删除", "ok"); loadRubrics(); }
  catch (e) { toast(e.message, "err"); }
}

/* ------------------------- 设置 ------------------------- */
let PROVIDERS = [];

async function loadProviders() {
  try {
    const r = await api("/api/llm/providers");
    PROVIDERS = r.providers || [];
    const sel = $("#stPreset");
    sel.innerHTML = '<option value="">— 手动填写 —</option>' +
      PROVIDERS.map((p, i) => `<option value="${i}">${esc(p.name)}</option>`).join("");
  } catch (e) { /* 预设加载失败不影响手动配置 */ }
}

$("#stPreset").onchange = () => {
  const i = $("#stPreset").value;
  const hint = $("#stPresetHint");
  if (i === "") { hint.textContent = ""; return; }
  const p = PROVIDERS[Number(i)];
  if (!p) return;
  $("#stBase").value = p.base_url || "";
  $("#stModel").value = p.model || "";
  if (p.vision_model) $("#stVisionModel").value = p.vision_model;
  hint.innerHTML = `${esc(p.note || "")}` +
    (p.key_url ? ` · 获取密钥：<a href="${esc(p.key_url)}" target="_blank" rel="noopener">${esc(p.key_url)}</a>` : "");
};

async function loadSettings() {
  const c = await api("/api/settings");
  $("#stEnabled").value = c.enabled ? "1" : "0";
  $("#stBase").value = c.base_url || "";
  $("#stKey").value = "";
  $("#stKey").placeholder = c.api_key_set ? `已保存：${c.api_key}（留空不修改）` : "sk-...";
  $("#stModel").value = c.model || "";
  $("#stTimeout").value = c.timeout || 60;
  $("#stVision").value = c.vision_enabled ? "1" : "0";
  $("#stVisionModel").value = c.vision_model || "";
  $("#stWeight").value = c.teacher_weight ?? 0.3;
  // 若当前配置命中某个预设，则选中它，方便用户看清自己接的是哪家
  const sel = $("#stPreset");
  const idx = PROVIDERS.findIndex((p) => p.base_url === (c.base_url || "").replace(/\/+$/, ""));
  sel.value = idx >= 0 ? String(idx) : "";
  if (idx >= 0) sel.onchange();
  if ((c.from_env || []).length) {
    $("#testOut").innerHTML = `<span class="badge warn">注意</span> 以下配置来自环境变量，页面保存不会覆盖：${esc((c.from_env || []).join("、"))}`;
  }
  const tag = c.enabled && c.api_key_set ? `已接入 ${c.model}` : "未配置（规则引擎）";
  $("#llmTag").textContent = tag;
}
$("#btnSaveSetting").onclick = async () => {
  await api("/api/settings", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      enabled: $("#stEnabled").value === "1", base_url: $("#stBase").value.trim(), api_key: $("#stKey").value.trim(),
      model: $("#stModel").value.trim(), timeout: Number($("#stTimeout").value) || 60, teacher_weight: Number($("#stWeight").value),
      vision_enabled: $("#stVision").value === "1", vision_model: $("#stVisionModel").value.trim(),
    }),
  });
  toast("配置已保存", "ok"); loadSettings();
};
$("#btnTest").onclick = async () => {
  const out = $("#testOut");
  out.textContent = "正在连接…";
  const r = await api("/api/settings/test", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ base_url: $("#stBase").value.trim(), model: $("#stModel").value.trim(), api_key: $("#stKey").value.trim(), timeout: Number($("#stTimeout").value) || 60 }),
  });
  out.innerHTML = r.ok ? `<span class="badge ok">连接成功</span> 模型返回：${esc(r.message)}`
    : `<span class="badge bad">连接失败</span> ${esc(r.message)}`;
};

/* ------------------------- 弹窗 ------------------------- */
function openModal(title, body, onOk) {
  $("#mTitle").textContent = title;
  $("#mBody").innerHTML = body;
  $("#mOk").onclick = onOk;
  $("#modal").classList.add("on"); $("#mask").classList.add("on");
}
function closeModal() { $("#modal").classList.remove("on"); $("#mask").classList.remove("on"); }
$("#mask").addEventListener("click", () => { if ($("#modal").classList.contains("on")) closeModal(); else closeDrawer(); });

/* ------------------------- 启动 ------------------------- */
(async function init() {
  $("#envTag").textContent = navigator.userAgent.includes("Windows") ? "Windows Server" : "Linux";
  await loadProviders();
  try {
    const r = await api("/api/settings");
    $("#llmTag").textContent = r.enabled && r.api_key_set ? "已接入 " + r.model : "未配置（规则引擎）";
  } catch (e) { }
  const q = new URLSearchParams(location.search);
  const p = q.get("page");
  if (p && PAGE_META[p]) go(p); else loadDashboard();
  if (q.get("sub")) setTimeout(() => openDrawer(Number(q.get("sub")), q.get("tab")), 600);
})();

/* ------------------------- 学生端 ------------------------- */
const ROLE_PAGES = {
  teacher: ["dashboard", "tasks", "upload", "eval", "reports", "rubric", "settings"],
  student: ["stu-tasks", "student", "stu-mine"],
};

function switchRole() {
  state.role = state.role === "teacher" ? "student" : "teacher";
  applyRole();
  go(state.role === "student" ? "stu-tasks" : "dashboard");
  toast(state.role === "student" ? "已切换到学生端" : "已切换到教师端", "ok");
}

function applyRole() {
  const pages = ROLE_PAGES[state.role] || ROLE_PAGES.teacher;
  $$("#nav button").forEach((b) => {
    b.style.display = pages.includes(b.dataset.page) ? "" : "none";
  });
  const btn = $("#roleBtn");
  if (btn) btn.textContent = state.role === "student" ? "⇄ 切换到教师端" : "⇄ 切换到学生端";
  document.body.classList.toggle("role-student", state.role === "student");
}

async function initStudentPage() {
  let tasks = [];
  try { tasks = await api("/api/tasks"); } catch (e) { tasks = []; }
  state.tasks = tasks;
  if (state.stuTaskId == null && tasks.length) state.stuTaskId = tasks[0].id;

  renderStuTaskList();

  const q = $("#stuTaskQ");
  if (q && !q.dataset.bound) {
    q.dataset.bound = "1";
    q.oninput = () => renderStuTaskList();
  }

  const modeSel = $("#stuTaskMode");
  if (modeSel && !modeSel.dataset.bound) {
    modeSel.dataset.bound = "1";
    modeSel.onchange = () => applyStuMode();
    applyStuMode();
  }
}

/* 学生端「实训任务」页：卡片列表，点击进入提交 */
async function loadStuTasks() {
  let tasks = [];
  try { tasks = await api("/api/tasks"); } catch (e) { tasks = []; }
  state.tasks = tasks;
  renderStuTaskGrid();
  const q = $("#stuTasksQ");
  if (q && !q.dataset.bound) {
    q.dataset.bound = "1";
    q.oninput = renderStuTaskGrid;
  }
  const rf = $("#stuTasksRefresh");
  if (rf && !rf.dataset.bound) {
    rf.dataset.bound = "1";
    rf.onclick = loadStuTasks;
  }
}

function renderStuTaskGrid() {
  const box = $("#stuTaskGrid");
  if (!box) return;
  const kw = (($("#stuTasksQ") || {}).value || "").trim().toLowerCase();
  const list = (state.tasks || []).filter((t) =>
    !kw || String(t.name).toLowerCase().includes(kw) || String(t.course || "").toLowerCase().includes(kw));

  if (!list.length) {
    box.innerHTML = `<div class="empty">${(state.tasks || []).length ? "没有匹配的任务" : "老师还没有发布实训任务"}</div>`;
    return;
  }
  box.innerHTML = list.map((t) => {
    const reqs = String(t.requirements || "").split("\n").map((x) => x.trim()).filter(Boolean);
    return `<div class="stu-task-big" data-taskid="${t.id}">
      <div class="stu-task-big-h">
        <b>${esc(t.name)}</b>
        <span class="badge info">${reqs.length} 条要求</span>
      </div>
      <div class="muted" style="font-size:12px;margin-bottom:8px">${esc(t.course || "未设置科目")}${t.count ? ` · ${t.count} 人已交` : ""}</div>
      <div class="stu-task-big-d">${esc(String(t.description || "（无说明）").slice(0, 90))}${String(t.description || "").length > 90 ? "…" : ""}</div>
      <div class="reqs">${reqs.slice(0, 3).map((r) => `<span><i>•</i>${esc(r)}</span>`).join("") || '<span class="muted">未设置要求条目</span>'}</div>
      ${reqs.length > 3 ? `<div class="muted" style="font-size:11.5px;margin-top:5px">…共 ${reqs.length} 条</div>` : ""}
      <div class="stu-task-big-foot"><button class="btn primary sm">提交这份作业 →</button></div>
    </div>`;
  }).join("");

  box.querySelectorAll(".stu-task-big").forEach((el) => {
    el.onclick = () => {
      state.stuTaskId = Number(el.dataset.taskid);
      go("student");
      const modeSel = $("#stuTaskMode");
      if (modeSel) { modeSel.value = "task"; applyStuMode(); }
      setTimeout(() => { renderStuTaskList(); renderStuTaskDesc(); }, 120);
    };
  });
}

/* 学生端「我的作业」：按姓名/学号查询历史提交与成绩 */
const STU_KEY = "traineval_student";

function stuIdentity() {
  let name = "", no = "";
  try {
    const saved = JSON.parse(localStorage.getItem(STU_KEY) || "{}");
    name = saved.name || "";
    no = saved.no || "";
  } catch (e) {}
  name = (($("#stuMineName") || {}).value || name || "").trim();
  no = (($("#stuMineNo") || {}).value || no || "").trim();
  return { name, no };
}

function rememberIdentity() {
  const name = (($("#stuName") || {}).value || "").trim();
  const no = (($("#stuNo") || {}).value || "").trim();
  if (name || no) {
    try { localStorage.setItem(STU_KEY, JSON.stringify({ name, no })); } catch (e) {}
  }
}

async function loadStuMine() {
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(STU_KEY) || "{}"); } catch (e) {}
  if ($("#stuMineName") && !$("#stuMineName").value) $("#stuMineName").value = saved.name || "";
  if ($("#stuMineNo") && !$("#stuMineNo").value) $("#stuMineNo").value = saved.no || "";

  const btn = $("#stuMineQuery");
  if (btn && !btn.dataset.bound) {
    btn.dataset.bound = "1";
    btn.onclick = () => loadStuMine();
    ["#stuMineName", "#stuMineNo"].forEach((sel) => {
      const el = $(sel);
      if (el) el.addEventListener("keydown", (e) => { if (e.key === "Enter") loadStuMine(); });
    });
  }
  await renderStuMine();
}

async function renderStuMine() {
  const { name, no } = stuIdentity();
  const box = $("#stuMineList");
  const stats = $("#stuMineStats");
  if (!box) return;

  let all = [];
  try { all = await api("/api/submissions"); } catch (e) { all = []; }
  const kw = (name || "").toLowerCase();
  const numQ = (no || "").trim();
  const hasQuery = !!(kw || numQ);
  // 未填姓名/学号时展示全部记录，方便学生直接看到自己刚交的作业；填了则按身份过滤
  const mine = hasQuery
    ? all.filter((s) => {
        const sn = String(s.student_name || "").toLowerCase();
        const snum = String(s.student_no || "");
        return (kw && sn.includes(kw)) || (numQ && snum.includes(numQ));
      })
    : all;

  const scored = mine.filter((x) => x.final_score != null).map((x) => x.final_score);
  const avg = scored.length ? (scored.reduce((a, b) => a + b, 0) / scored.length).toFixed(1) : "—";
  const best = scored.length ? Math.max(...scored) : "—";
  const pass = scored.length ? Math.round((scored.filter((x) => x >= 60).length / scored.length) * 100) : 0;
  stats.innerHTML = `
    <div class="card stat"><div class="k">提交份数</div><div class="v">${mine.length}<small>份</small></div><div class="d">已出分 ${scored.length} 份</div></div>
    <div class="card stat"><div class="k">平均成绩</div><div class="v">${avg}<small>分</small></div><div class="d">最高 ${best}</div></div>
    <div class="card stat"><div class="k">及格率</div><div class="v">${pass}<small>%</small></div><div class="d">≥60 分占比</div><div class="bar"><i style="width:${pass}%"></i></div></div>
    <div class="card stat"><div class="k">${hasQuery ? "当前身份" : "当前范围"}</div>
      <div class="v" style="font-size:15px">${esc(hasQuery ? (name || "—") : "全部记录")}</div>
      <div class="d">${esc(hasQuery ? (no || "未填学号") : "填姓名可只看自己的")}</div></div>`;

  if (!mine.length) {
    box.innerHTML = hasQuery
      ? `<div class="empty">没有找到「${esc(name || no)}」的提交记录。请确认姓名/学号与提交时一致，或先去「提交作业」交一份。</div>`
      : `<div class="empty">系统里还没有任何提交记录，去「提交作业」交一份吧</div>`;
    return;
  }

  const gradeOf = (t) => t == null ? "未评" : t >= 90 ? "优秀" : t >= 80 ? "良好" : t >= 70 ? "中等" : t >= 60 ? "及格" : "不及格";
  box.innerHTML = `<table><thead><tr>
    <th>实训任务</th><th>文件</th><th>提交时间</th><th>最终成绩</th><th>等级</th><th class="right">操作</th>
  </tr></thead><tbody>
  ${mine.map((s) => {
    const g = gradeOf(s.final_score);
    const color = GRADE_COLOR[g] || "#94a3b8";
    return `<tr>
      <td><b>${esc(s.task_name || "—")}</b></td>
      <td>${s.file_count}</td>
      <td class="muted" style="font-size:12px">${esc((s.created_at || "").slice(0, 16))}</td>
      <td><b style="font-size:15px;color:${color}">${s.final_score == null ? "—" : s.final_score}</b></td>
      <td><span class="badge" style="background:${color};color:#fff">${g}</span></td>
      <td class="right"><button class="btn sm" data-act="stuViewResult" data-id="${s.id}">查看结果</button></td>
    </tr>`;
  }).join("")}
  </tbody></table>`;
}

/* 学生端查看某次提交的评分结果 */
async function stuViewResult(id) {
  const ev = await api(`/api/submissions/${id}`);
  go("student");
  await new Promise((r) => setTimeout(r, 250));
  const card = $("#stuResultCard");
  if (card) card.style.display = "";
  renderStuResult(Object.assign({}, {
    engine: ev.engine, model: ev.model, ai_total: ev.ai_total,
    final_score: ev.final_score, comment: ev.ai_comment || ev.comments || "",
    scores: ev.scores || [], checks: ev.checks || [],
  }));
  const box = $("#stuResult");
  if (box) box.scrollIntoView({ behavior: "smooth", block: "start" });
}

/* 学生端：教师任务卡片列表 */
function renderStuTaskList() {
  const box = $("#stuTaskList");
  if (!box) return;
  const kw = (($("#stuTaskQ") || {}).value || "").trim().toLowerCase();
  const list = (state.tasks || []).filter((t) =>
    !kw || String(t.name).toLowerCase().includes(kw) || String(t.course || "").toLowerCase().includes(kw));

  if (!list.length) {
    box.innerHTML = `<div class="empty">${(state.tasks || []).length ? "没有匹配的任务" : "老师还没有发布实训任务"}</div>`;
    return;
  }
  box.innerHTML = list.map((t) => {
    const reqs = String(t.requirements || "").split("\n").map((x) => x.trim()).filter(Boolean);
    const on = state.stuTaskId === t.id;
    return `<div class="stu-task-card${on ? " on" : ""}" data-taskid="${t.id}">
      <div class="stu-task-card-h">
        <b>${esc(t.name)}</b>
        ${on ? '<span class="stu-task-check">✓ 已选</span>' : ""}
      </div>
      <div class="muted" style="font-size:12px;margin-bottom:6px">${esc(t.course || "未设置科目")} · ${reqs.length} 条要求${t.count ? ` · ${t.count} 人已交` : ""}</div>
      ${t.description ? `<div class="stu-task-card-d">${esc(String(t.description).slice(0, 80))}${String(t.description).length > 80 ? "…" : ""}</div>` : ""}
      <div class="reqs">${reqs.slice(0, 3).map((r) => `<span><i>•</i>${esc(r)}</span>`).join("") || '<span class="muted">未设置要求条目</span>'}</div>
      ${reqs.length > 3 ? `<div class="muted" style="font-size:11.5px;margin-top:4px">…共 ${reqs.length} 条要求</div>` : ""}
    </div>`;
  }).join("");

  box.querySelectorAll(".stu-task-card").forEach((el) => {
    el.onclick = () => {
      state.stuTaskId = Number(el.dataset.taskid);
      renderStuTaskList();
      renderStuTaskDesc();
    };
  });
}

function applyStuMode() {
  const custom = ($("#stuTaskMode") || {}).value !== "task";
  const cb = $("#stuCustomBox"), tb = $("#stuTaskBox");
  if (cb) cb.style.display = custom ? "" : "none";
  if (tb) tb.style.display = custom ? "none" : "";
}

function renderStuTaskDesc() {
  const box = $("#stuTaskDesc");
  if (!box) return;
  const t = state.tasks.find((x) => x.id === state.stuTaskId);
  if (!t) { box.innerHTML = ""; return; }
  const reqs = String(t.requirements || "").split(/\n+/).map((x) => x.trim()).filter(Boolean);
  box.innerHTML = `
    <div class="stu-selected-bar">已选任务</div>
    <div class="stu-task-title">${esc(t.name)} <span class="muted">${esc(t.course || "")}</span></div>
    ${t.description ? `<div class="stu-task-desc">${esc(t.description)}</div>` : ""}
    ${reqs.length ? `<div class="stu-req-h">实训要求（AI 将逐条核查，共 ${reqs.length} 条）</div>
      <ul class="stu-reqs">${reqs.map((r, i) => `<li><b>${i + 1}.</b> ${esc(r)}</li>`).join("")}</ul>` : ""}`;
}

function stuAddFiles(list) {
  state.stuFiles.push(...Array.from(list));
  stuRenderFiles();
}

function stuRenderFiles() {
  const box = $("#stuFileList");
  if (!box) return;
  box.innerHTML = state.stuFiles.length
    ? state.stuFiles.map((f, i) => {
        const lang = langOf(f.name);
        const cls = isCodeLang(lang) ? "lang-tag code" : "lang-tag";
        return `<div class="filerow"><span class="${cls}">${esc(lang)}</span>
          <span class="fname">${esc(f.name)}</span>
          <span class="muted mono">${(f.size / 1024).toFixed(1)} KB</span>
          <button class="btn sm ghost" data-act="stuRmFile" data-id="${i}">移除</button></div>`;
      }).join("")
    : "";
}

async function stuSubmit() {
  const name = $("#stuName").value.trim();
  const no = $("#stuNo").value.trim();
  const mode = ($("#stuTaskMode") || {}).value || "custom";
  rememberIdentity();

  if (!name) return toast("请先填写姓名", "err");
  if (!state.stuFiles.length) return toast("请选择要提交的代码或报告", "err");

  const btn = $("#btnStuSubmit");
  btn.disabled = true;
  const oldText = btn.textContent;
  btn.textContent = "AI 识别评分中…";

  try {
    // ① 确定题目：自拟则先建任务，否则用教师发布的
    let taskId;
    if (mode === "task") {
      taskId = state.stuTaskId;
      if (!taskId) throw new Error("请选择教师发布的题目");
    } else {
      const title = ($("#stuCustomName").value || "").trim() || "学生自拟题目";
      const reqs = ($("#stuCustomReq").value || "").trim();
      if (!reqs) throw new Error("请填写题目要求，AI 需要据此评分");
      btn.textContent = "创建题目中…";
      const t = await api("/api/tasks", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: title,
          course: "学生自测",
          description: reqs,
          requirements: reqs,
          rubric_id: 1,
        }),
      });
      taskId = t.id;
      btn.textContent = "AI 识别评分中…";
    }

    // ② 上传成果（可勾选"每个文件分别评分"）
    const split = !!($("#stuSplit") && $("#stuSplit").checked) && state.stuFiles.length > 1;

    if (split) {
      const all = [];
      const total = state.stuFiles.length;
      for (let i = 0; i < total; i++) {
        const f = state.stuFiles[i];
        btn.textContent = `提交 ${i + 1}/${total}…`;
        const fd = new FormData();
        fd.append("task_id", taskId);
        fd.append("student_name", `${name}-${f.name.replace(/\.[^.]+$/, "")}`);
        fd.append("student_no", no);
        fd.append("files", f);
        const r = await api("/api/submissions", { method: "POST", body: fd });
        all.push(r.id);
      }
      const results = [];
      for (let i = 0; i < all.length; i++) {
        btn.textContent = `评分 ${i + 1}/${all.length}…`;
        const ev = await api(`/api/submissions/${all[i]}/evaluate`, { method: "POST" });
        let detail = null;
        try { detail = await api(`/api/submissions/${all[i]}`); } catch (e) { detail = null; }
        results.push(Object.assign({}, ev, {
          _label: state.stuFiles[i] ? state.stuFiles[i].name : `文件${i + 1}`,
          scores: (detail && detail.scores) || [],
          checks: (detail && detail.checks) || [],
        }));
      }
      state.stuSid = all[0];
      renderStuMulti(results);
      toast(`已分别评价 ${results.length} 份成果`, "ok");
    } else {
      const fd = new FormData();
      fd.append("task_id", taskId);
      fd.append("student_name", name);
      fd.append("student_no", no);
      state.stuFiles.forEach((f) => fd.append("files", f));
      const up = await api("/api/submissions", { method: "POST", body: fd });
      state.stuSid = up.id;

      // ③ 智能评价（评价接口只回总分与评语，指标明细与核查清单需再取一次详情）
      const ev = await api(`/api/submissions/${up.id}/evaluate`, { method: "POST" });
      let detail = null;
      try { detail = await api(`/api/submissions/${up.id}`); } catch (e) { detail = null; }
      renderStuResult(Object.assign({}, ev, {
        scores: (detail && detail.scores) || ev.scores || [],
        checks: (detail && detail.checks) || ev.checks || [],
      }));
      toast("评分完成", "ok");
    }
  } catch (e) {
    toast(e.message || String(e), "err");
  } finally {
    btn.disabled = false;
    btn.textContent = oldText;
  }
}

function renderStuMulti(list) {
  const card = $("#stuResultCard");
  const box = $("#stuResult");
  card.style.display = "";
  $("#stuResultMeta").textContent = `共 ${list.length} 份成果，分别评分`;
  const gradeOf = (t) => t >= 90 ? "优秀" : t >= 80 ? "良好" : t >= 70 ? "中等" : t >= 60 ? "及格" : "不及格";
  box.innerHTML = list.map((ev) => {
    const total = ev.final_score != null ? ev.final_score : (ev.ai_total || 0);
    const grade = gradeOf(total);
    const color = GRADE_COLOR[grade] || "#1a56db";
    return `<div class="multi-item">
      <div class="multi-head">
        <b>${esc(ev._label || "")}</b>
        <span class="stu-grade" style="background:${color}">${grade}</span>
        <span class="multi-score" style="color:${color}">${total}</span>
      </div>
      <div class="muted" style="font-size:12.5px;margin-bottom:8px">${esc(ev.comment || "")}</div>
      <div class="multi-ind">${(ev.scores || []).map((x) =>
        `<span>${esc(x.indicator_name)} <b>${x.ai_score}</b></span>`).join("")}</div>
      ${(ev.checks || []).length ? `<div class="muted" style="font-size:12px;margin-top:6px">核查 ${ev.checks.length} 条</div>` : ""}
    </div>`;
  }).join("");
}

function renderStuResult(ev) {
  $("#stuResultCard").style.display = "";
  const langSet = Array.from(new Set((state.stuFiles || []).map((f) => langOf(f.name))));
  const langText = langSet.length ? ` · 识别类型：${langSet.join(" / ")}` : "";
  $("#stuResultMeta").textContent = (ev.engine === "llm"
    ? `大模型评分 · ${ev.model || ""}` : "本地规则引擎评分") + langText;

  const scores = ev.scores || [];
  const total = ev.final_score != null ? ev.final_score : (ev.ai_total || 0);
  const grade = total >= 90 ? "优秀" : total >= 80 ? "良好" : total >= 70 ? "中等" : total >= 60 ? "及格" : "不及格";
  const color = GRADE_COLOR[grade] || "#1a56db";

  $("#stuResult").innerHTML = `
    <div class="stu-score">
      <div class="stu-score-num" style="color:${color}">${total}</div>
      <div class="stu-score-meta">
        <div class="stu-grade" style="background:${color}">${grade}</div>
        <div class="muted">${esc(ev.comment || "")}</div>
      </div>
    </div>
    ${scores.length ? `<div class="stu-ind">${scores.map((x) => `
      <div class="stu-ind-row">
        <div class="stu-ind-name">${esc(x.indicator_name)} <span class="muted">权重 ${x.weight}</span></div>
        <div class="stu-ind-bar"><i style="width:${Math.max(2, x.ai_score)}%;background:${color}"></i></div>
        <div class="stu-ind-score">${x.ai_score}</div>
        <div class="stu-ind-reason muted">${esc(x.reason || "")}</div>
      </div>`).join("")}</div>` : ""}
    ${(ev.checks || []).length ? `<div class="stu-checks">
      <div class="stu-checks-h">智能核查清单（${ev.checks.length} 项）</div>
      ${ev.checks.map((c) => `<div class="checkitem">
        <div class="dot ${c.level === "pass" ? "pass" : c.level === "fail" ? "fail" : "warn"}"></div>
        <div><div class="t">${esc(c.title)}</div><div class="d">${esc(c.detail || "")}</div></div>
      </div>`).join("")}</div>` : ""}`;
}

/* 学生端事件绑定 */
$("#roleBtn").onclick = () => switchRole();
$("#stuDrop").onclick = () => $("#stuFileInput").click();
$("#stuFileInput").onchange = (e) => stuAddFiles(e.target.files);
["dragover", "dragenter"].forEach((ev) =>
  $("#stuDrop").addEventListener(ev, (e) => { e.preventDefault(); $("#stuDrop").classList.add("over"); }));
["dragleave", "drop"].forEach((ev) =>
  $("#stuDrop").addEventListener(ev, (e) => { e.preventDefault(); $("#stuDrop").classList.remove("over"); }));
$("#stuDrop").addEventListener("drop", (e) => stuAddFiles(e.dataTransfer.files));
$("#btnStuSubmit").onclick = () => stuSubmit();
applyRole();
