import { ModelViewer } from './viewer.js';

// ------------------------------------------------------------------ state & tiny helpers
const ALL_AREAS = [
  { id: 'living_1f', label: '一楼客厅', hint: '本地 z=0 取一楼地面。层高按已知尺寸；有挑空的地方不要封天花板，只在确有平顶的区域建顶。' },
  { id: 'living_2f', label: '二楼客厅', hint: '本地 z=0 取二楼地面（拼装时默认整体抬高一个层高）。挑空处楼板要留洞，保留护栏/栏杆，不要把挑空封成楼板。' },
  { id: 'stair', label: '旋转楼梯', hint: '本地 z=0 取楼梯起步的一楼地面，向上建到二楼地面高度，包含台阶、中心柱、扶手栏杆；玻璃可简化成透明或细框。' },
  { id: 'other', label: '其他区域', hint: '本地 z=0 取主要地面；保持真实尺度并写清楚对齐基准。' },
];
const STATUS_TEXT = { queued: '排队中', preparing: '准备中', running: '建模中', done: '已完成', error: '失败', cancelled: '已取消' };
const QUALITY_TEXT = { good: '证据较扎实', fair: '可用 · 部分估计', rough: '粗略版' };
const DEFAULT_BRIEF = '一楼客厅、二楼客厅、旋转楼梯三个分区，最后拼成一个整体模型。一楼和二楼客厅有一部分挑空：一楼的挑空处不要封顶，二楼挑空处楼板要留洞并保留护栏，旋转楼梯要连接两层。';

const state = {
  meta: null,
  health: null,
  projects: [],
  jobs: [],
  project: null,
  job: null,
  jobProject: null,
  renderSeq: 0,
  cleanups: [],
  viewers: [],
  lastRouteKey: null,
};

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

function esc(v) {
  return String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
function pad2(n) { return String(n).padStart(2, '0'); }
function fmtDate(ts) {
  if (!ts) return '—';
  const d = new Date(ts * 1000);
  const now = new Date();
  const hm = `${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
  if (d.toDateString() === now.toDateString()) return `今天 ${hm}`;
  return `${d.getMonth() + 1}-${pad2(d.getDate())} ${hm}`;
}
function fmtRelative(ts) {
  if (!ts) return '';
  const s = Math.max(0, Date.now() / 1000 - ts);
  if (s < 60) return '刚刚';
  if (s < 3600) return `${Math.floor(s / 60)} 分钟前`;
  if (s < 86400) return `${Math.floor(s / 3600)} 小时前`;
  return fmtDate(ts);
}
function fmtDuration(sec) {
  if (sec == null || Number.isNaN(Number(sec))) return '—';
  sec = Number(sec);
  if (sec < 1) return `${Math.round(sec * 1000)} 毫秒`;
  if (sec < 60) return `${sec.toFixed(sec < 10 ? 1 : 0)} 秒`;
  const m = Math.floor(sec / 60), s = Math.round(sec % 60);
  return `${m}:${pad2(s)}`;
}
function fmtElapsed(startedAt) {
  if (!startedAt) return '0:00';
  return fmtDuration(Math.max(0, Date.now() / 1000 - startedAt));
}
function fmtBytes(n) {
  if (!n && n !== 0) return '—';
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(n < 10240 ? 1 : 0)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}
function shortTime(sec) {
  sec = Number(sec) || 0;
  const m = Math.floor(sec / 60), s = Math.round(sec % 60);
  return `${m}:${pad2(s)}`;
}
function statusBadge(status) {
  const label = STATUS_TEXT[status] || status || '未知';
  return `<span class="badge badge-${esc(status)}">${esc(label)}</span>`;
}
function qualityBadge(q) {
  if (!q) return '';
  const cls = q === 'good' ? 'badge-done' : q === 'rough' ? 'badge-error' : 'badge-running';
  return `<span class="badge ${cls} badge-plain">${esc(QUALITY_TEXT[q] || q)}</span>`;
}
function areaLabel(id) { return (state.meta?.areas || ALL_AREAS).find((a) => a.id === id)?.label || id || '未分类'; }
function areaList() { return state.meta?.areas || ALL_AREAS; }
function projectName(id) { return state.projects.find((p) => p.id === id)?.name || ''; }
function fileUrl(job, key, download = true) {
  const base = job?.files?.[key];
  if (!base) return '';
  return download ? `${base}?download=1` : base;
}

async function api(path, opts = {}) {
  const init = { ...opts, headers: { ...(opts.headers || {}) } };
  if (opts.json !== undefined) {
    init.body = JSON.stringify(opts.json);
    init.headers['Content-Type'] = 'application/json';
    delete init.json;
  }
  let res;
  try {
    res = await fetch(path, init);
  } catch (err) {
    throw new Error('无法连接到 Studio3D 服务，请确认后端仍在运行。');
  }
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch (err) { /* not JSON */ }
  if (!res.ok) {
    const msg = data && data.error ? data.error : `请求失败（${res.status}）`;
    throw new Error(msg);
  }
  return data;
}

function toast(msg, kind = '') {
  const root = $('#toast-root');
  if (!root) return;
  const el = document.createElement('div');
  el.className = `toast ${kind}`;
  el.textContent = msg;
  root.appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; el.style.transition = 'opacity .25s'; }, kind === 'err' ? 4800 : 2800);
  setTimeout(() => el.remove(), kind === 'err' ? 5200 : 3200);
}

// ------------------------------------------------------------------ modal
function modalOpen() { return !!document.querySelector('#modal-root .modal-backdrop'); }
function closeModal(force = false) {
  const root = $('#modal-root');
  const modal = root.querySelector('.modal');
  if (!modal) return;
  if (!force && modal.dataset.busy === '1') return;
  root.innerHTML = '';
  document.body.style.overflow = '';
}
function openModal(innerHtml, { wide = false } = {}) {
  const root = $('#modal-root');
  root.innerHTML = `<div class="modal-backdrop" role="dialog" aria-modal="true"><div class="modal ${wide ? 'wide' : ''}">${innerHtml}</div></div>`;
  const backdrop = root.querySelector('.modal-backdrop');
  backdrop.addEventListener('mousedown', (e) => { if (e.target === backdrop) closeModal(); });
  $$('[data-close]', root).forEach((b) => b.addEventListener('click', () => closeModal()));
  document.body.style.overflow = 'hidden';
  const modal = root.querySelector('.modal');
  setTimeout(() => {
    const f = modal.querySelector('input:not([type=file]), textarea, select');
    if (f) f.focus({ preventScroll: true });
  }, 30);
  return modal;
}
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeModal(); });

// ------------------------------------------------------------------ page lifecycle & router
function addCleanup(fn) { state.cleanups.push(fn); }
function addViewer(v) { state.viewers.push(v); }
function cleanupPage({ closeDialogs = true } = {}) {
  for (const fn of state.cleanups.splice(0)) { try { fn(); } catch (err) { console.error(err); } }
  for (const v of state.viewers.splice(0)) { try { v.dispose(); } catch (err) { console.error(err); } }
  if (closeDialogs) closeModal(true);
  state.project = null;
  state.job = null;
  state.jobProject = null;
}
function parseRoute() {
  const raw = (location.hash || '').replace(/^#/, '') || '/';
  const parts = raw.split('/').filter(Boolean);
  if (parts[0] === 'project' && parts[1]) return { name: 'project', id: decodeURIComponent(parts[1]) };
  if (parts[0] === 'job' && parts[1]) return { name: 'job', id: decodeURIComponent(parts[1]) };
  if (parts[0] === 'jobs') return { name: 'jobs' };
  if (parts[0] === 'guide') return { name: 'guide' };
  return { name: 'home' };
}
function setActiveNav(routeName) {
  const target = ['home', 'project'].includes(routeName) ? 'projects' : (['jobs', 'job'].includes(routeName) ? 'jobs' : 'guide');
  $$('.nav a').forEach((a) => a.classList.toggle('active', a.dataset.nav === target));
}
function routeKey(route) { return `${route.name}:${route.id || ''}`; }

async function render() {
  const seq = ++state.renderSeq;
  const route = parseRoute();
  const key = routeKey(route);
  const sameRoute = state.lastRouteKey === key;
  state.lastRouteKey = key;
  cleanupPage({ closeDialogs: !sameRoute });
  setActiveNav(route.name);
  if (!sameRoute) window.scrollTo(0, 0);
  const app = $('#app');
  if (!state.meta) app.innerHTML = `<div class="wrap"><div class="loading"><span class="spinner"></span>正在连接建模服务…</div></div>`;
  try {
    if (route.name === 'home') await pageHome(seq);
    else if (route.name === 'project') await pageProject(route.id, seq);
    else if (route.name === 'job') await pageJob(route.id, seq);
    else if (route.name === 'jobs') await pageJobs(seq);
    else if (route.name === 'guide') pageGuide(seq);
  } catch (err) {
    if (seq !== state.renderSeq) return;
    console.error('[render]', err && err.stack ? err.stack : err);
    app.innerHTML = `<div class="wrap"><div class="empty"><h3>页面加载失败</h3><p>${esc(err.message || err)}</p>
      <button class="btn btn-primary" id="err-retry">重试</button> <a class="btn" href="#/">回到项目列表</a></div></div>`;
    const btn = $('#err-retry');
    if (btn) btn.addEventListener('click', () => render());
  }
  // If the service went away and meta was not loaded yet but the page succeeded, try again.
  if (!state.meta) loadMeta().catch(() => {});
}

// ------------------------------------------------------------------ topbar health
async function checkHealth() {
  const pill = $('#health-pill');
  const label = $('#health-label');
  try {
    const h = await api('/api/health');
    state.health = h;
    if (pill) { pill.classList.remove('bad'); pill.title = `Studio3D v${h.version} · ${h.model} · ${h.active_jobs} 个任务运行中`; }
    if (label) label.textContent = `运行中${h.active_jobs ? ` · ${h.active_jobs} 个任务` : ''}`;
  } catch (err) {
    if (pill) { pill.classList.add('bad'); pill.title = '无法连接 Studio3D 服务'; }
    if (label) label.textContent = '服务未连接';
  }
}
async function loadMeta() {
  try {
    state.meta = await api('/api/meta');
  } catch (err) {
    // keep previous meta (or null → ALL_AREAS fallback)
  }
}

// ------------------------------------------------------------------ HOME
function projectCardHtml(p) {
  const preview = (p.parts_preview || []).find((x) => x.status === 'done');
  const done = p.counts?.done || 0, total = p.counts?.parts || 0;
  const chips = (p.parts_preview || []).map((x) => `<span class="chip ${esc(x.status)}"><i class="dot"></i>${esc(x.label || '分区')}</span>`).join('');
  const thumb = preview && preview.thumb
    ? `<img src="${esc(preview.thumb)}" alt="${esc(preview.label)} 对比预览" loading="lazy" />`
    : `<div class="placeholder">${total ? '建模中 · 等待第一张预览' : '还没有分区视频'}</div>`;
  return `<a class="card project-card" href="#/project/${encodeURIComponent(p.id)}">
    <div class="project-thumb">${thumb}<span class="thumb-badge">${done}/${total} 分区完成</span></div>
    <div class="project-body">
      <h3>${esc(p.name)}</h3>
      <p class="desc">${esc(p.brief || '还没有填写整体说明，点开后可编辑。')}</p>
      <div class="project-parts">${chips || '<span class="chip"><i class="dot"></i>等待添加分区</span>'}</div>
      <div class="project-foot"><span>层高 ${esc(p.floor_height ?? '—')} m · 更新于 ${esc(fmtRelative(p.updated_at))}</span><span>打开 →</span></div>
    </div>
  </a>`;
}

function jobRowHtml(job, projectNameText) {
  const thumb = job.thumb
    ? `<img src="${esc(job.thumb)}" alt="对比图" loading="lazy" />`
    : `<span>${job.status === 'done' ? '无预览图' : (job.is_active ? '建模中…' : '—')}</span>`;
  const meta = [];
  if (projectNameText) meta.push(`项目：${projectNameText}`); else meta.push('独立任务');
  if (job.duration != null) meta.push(shortTime(job.duration));
  meta.push(fmtDate(job.created_at));
  if (job.agent_duration_sec) meta.push(`用时 ${fmtDuration(job.agent_duration_sec)}`);
  const msg = job.status === 'done'
    ? (job.result?.title || '3D 模型已生成')
    : (job.status === 'error' ? (job.error || '建模失败') : (job.message || ''));
  const side = job.is_active
    ? `<span data-role="row-pct">${Number(job.progress) || 0}%</span><span class="muted">点击查看日志</span>`
    : job.status === 'done'
      ? `<span>GLB 已生成</span><span class="muted">点击查看模型 →</span>`
      : `<span class="muted">点击查看原因 →</span>`;
  return `<a class="job-row" href="#/job/${encodeURIComponent(job.id)}" data-job-row="${esc(job.id)}">
    <div class="job-row-thumb">${thumb}</div>
    <div class="job-row-main">
      <div class="job-row-title"><span class="name">${esc(job.label)}</span>${statusBadge(job.status)}${job.status === 'done' ? qualityBadge(job.result?.quality) : ''}</div>
      <div class="job-row-meta">${meta.map((m) => `<span>${esc(m)}</span>`).join('')}</div>
      <div class="job-row-msg" data-role="row-msg">${esc(msg)}</div>
    </div>
    <div class="job-row-side" data-role="row-side">${side}</div>
  </a>`;
}

async function pageHome(seq) {
  const [projectsRes, jobsRes] = await Promise.all([api('/api/projects'), api('/api/jobs')]);
  if (seq !== state.renderSeq) return;
  state.projects = projectsRes.projects || [];
  state.jobs = jobsRes.jobs || [];
  const pmap = Object.fromEntries(state.projects.map((p) => [p.id, p.name]));
  const cards = state.projects.map(projectCardHtml).join('');
  const recent = state.jobs.slice(0, 5);
  $('#app').innerHTML = `<div class="wrap">
    <section class="hero">
      <div class="hero-copy">
        <div class="eyebrow">陪你看宅 · 3D 工作室</div>
        <h1>把家走拍成<br><em>可以转动的 3D 模型</em></h1>
        <p class="hero-lead">每个分区拍一段慢走视频，建模 Agent 用真实尺寸在 Blender 里重建；完成后在浏览器里旋转、对齐、拼成整套客厅与旋转楼梯。原始视频只留在你的电脑上。</p>
        <div class="hero-actions">
          <button class="btn btn-primary btn-lg" id="hero-new">＋ 新建项目</button>
          <a class="btn btn-lg" href="#/guide">先看拍摄指南</a>
          <a class="btn btn-ghost btn-lg" href="#/jobs">全部建模任务 →</a>
        </div>
      </div>
      <aside class="hero-steps">
        <h3>怎么把整屋“捡”起来</h3>
        <div class="hero-step"><span class="num">01</span><div><b>分三段拍</b><span>一楼客厅、二楼客厅、旋转楼梯各拍一条 30–90 秒慢走视频，光线充足，拍到地面和角。</span></div></div>
        <div class="hero-step"><span class="num">02</span><div><b>Agent 按真实尺寸建模</b><span>用 60×60 cm 地砖和 2.55 m 层高标定，先解相机，再建墙、地、顶、挑空和家具。</span></div></div>
        <div class="hero-step"><span class="num">03</span><div><b>拼成一个整体</b><span>在项目里调 X/Y/Z 与朝向，二楼默认抬高一个层高；满意后导出合并 GLB。</span></div></div>
        <div class="foot">模型跑在这台电脑上（Blender 5 + OpenCode Agent），手机只负责拍。</div>
      </aside>
    </section>
    <div class="section-head"><h2>我的建模项目</h2><span class="more">${state.projects.length} 个项目</span></div>
    ${state.projects.length ? `<div class="projects-grid">${cards}
        <button class="project-add" id="add-project-card"><span class="plus">＋</span><span>新建项目</span><small class="muted">为一楼客厅、二楼客厅与楼梯建一个整体</small></button>
      </div>` : `<div class="empty"><h3>还没有 3D 建模项目</h3><p>先建一个项目，把一楼客厅、二楼客厅和旋转楼梯放进同一个整体里。层高 2.55 m、地砖 60×60 cm 可以直接用默认值。</p><button class="btn btn-primary btn-lg" id="empty-new">＋ 新建第一个项目</button></div>`}
    <div class="section-head"><h2>最近的建模任务</h2><a class="more" href="#/jobs">查看全部 ${state.jobs.length} 个 →</a></div>
    ${recent.length ? `<div class="job-list">${recent.map((j) => jobRowHtml(j, j.project_id ? (pmap[j.project_id] || '') : '')).join('')}</div>` : `<div class="empty"><h3>还没有建模任务</h3><p>新建项目后上传第一段视频，任务会出现在这里。</p></div>`}
  </div>`;
  $('#hero-new')?.addEventListener('click', () => openNewProjectModal());
  $('#add-project-card')?.addEventListener('click', () => openNewProjectModal());
  $('#empty-new')?.addEventListener('click', () => openNewProjectModal());
}

// ------------------------------------------------------------------ PROJECT
function projectSignature(p) {
  const parts = p.parts || [];
  return parts.map((x) => `${x.id}:${x.status}`).join('|') + `#${p.assembly?.status || 'idle'}#${p.parts?.length || 0}`;
}

function assemblyBarHtml(p) {
  const parts = p.parts || [];
  const ready = parts.filter((x) => x.status === 'done' && x.files?.glb);
  const asm = p.assembly || { status: 'idle' };
  let note = '', cls = '', buttons = '';
  if (asm.status === 'running') {
    cls = '';
    note = `<span class="spinner" style="width:14px;height:14px;border-width:2px;margin:0"></span><span>正在把 ${ready.length} 个分区拼成一个 GLB…</span>`;
    buttons = `<button class="btn btn-primary btn-sm" id="btn-assemble" disabled>拼装中…</button>`;
  } else if (asm.status === 'done') {
    cls = 'done';
    const n = asm.parts?.length || ready.length;
    note = `<span>✓ 合并模型已生成（${n} 个分区 · ${fmtBytes(asm.size)}）</span>`;
    buttons = `<a class="btn btn-dark btn-sm" href="${esc(asm.url)}&download=1" download>下载合并 GLB</a><button class="btn btn-sm" id="btn-assemble">重新生成</button>`;
  } else if (asm.status === 'stale') {
    cls = '';
    note = `<span>分区或位置有变化，需要重新生成合并 GLB。</span>`;
    buttons = `<button class="btn btn-primary btn-sm" id="btn-assemble" ${ready.length ? '' : 'disabled'}>生成整体 GLB</button>`;
  } else if (asm.status === 'error') {
    cls = 'error';
    note = `<span title="${esc(asm.error || '')}">拼装失败：${esc((asm.error || '未知错误').slice(0, 80))}</span>`;
    buttons = `<button class="btn btn-primary btn-sm" id="btn-assemble" ${ready.length ? '' : 'disabled'}>重试生成</button>`;
  } else {
    note = ready.length
      ? `<span>拼装会使用右侧每个分区的 X / Y / Z / 朝向（米、度）。</span>`
      : `<span>至少完成 1 个分区后，才能生成合并 GLB。</span>`;
    buttons = `<button class="btn btn-primary btn-sm" id="btn-assemble" ${ready.length ? '' : 'disabled'}>生成整体 GLB</button>`;
  }
  return `<div class="assembly-note ${cls}" id="assembly-note">${note}</div><div class="actions" id="assembly-actions">${buttons}</div>`;
}

function transformBoxHtml(part) {
  const tr = part.transform || { x: 0, y: 0, z: 0, yaw: 0, visible: true };
  const step = '0.05';
  return `<div class="transform-box">
    <div class="transform-grid" data-tf-box="${esc(part.id)}">
      <div class="tf-field"><label>X（米）</label><input type="number" step="${step}" inputmode="decimal" data-tf="x" value="${Number(tr.x).toFixed(2)}" /></div>
      <div class="tf-field"><label>Y（米）</label><input type="number" step="${step}" inputmode="decimal" data-tf="y" value="${Number(tr.y).toFixed(2)}" /></div>
      <div class="tf-field"><label>Z 高度（米）</label><input type="number" step="${step}" inputmode="decimal" data-tf="z" value="${Number(tr.z).toFixed(2)}" /></div>
      <div class="tf-field"><label>朝向（°）</label><input type="number" step="5" inputmode="decimal" data-tf="yaw" value="${Number(tr.yaw).toFixed(0)}" /></div>
      <label class="tf-visible" title="在整体视图中显示"><input type="checkbox" data-tf="visible" ${tr.visible ? 'checked' : ''} /><span>显示</span></label>
    </div>
    <div class="transform-hint"><span>拼装位置：改完自动保存并刷新视图</span><span class="saved-flag" data-saved="${esc(part.id)}"></span></div>
  </div>`;
}

function partCardHtml(part) {
  const done = part.status === 'done';
  const active = part.is_active;
  const hasModel = done && part.files?.glb;
  let main = '';
  if (part.thumb) {
    main = `<img class="part-thumb" src="${esc(part.thumb)}" alt="${esc(part.label)} 对比预览" loading="lazy" />`;
  } else {
    main = `<div class="part-thumb placeholder">${active ? '建模中' : (done ? '无预览' : '—')}</div>`;
  }
  let body = '';
  if (done) {
    body = `<div class="part-summary">${esc(part.result?.summary || '模型已生成。')}</div>`;
  } else if (active) {
    body = `<div class="part-progress">
      <div class="progress running"><i data-role="part-bar" style="width:${Number(part.progress) || 0}%"></i></div>
      <div class="row" style="justify-content:space-between;gap:6px"><span data-role="part-msg" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(part.message || '等待建模…')}</span><span data-role="part-pct" class="nowrap">${Number(part.progress) || 0}%</span></div>
    </div>`;
  } else if (part.status === 'error') {
    body = `<div class="part-error">${esc((part.error || '建模失败').slice(0, 240))}</div>`;
  } else {
    body = `<div class="part-summary muted">${esc(part.message || '已取消')}</div>`;
  }
  let actions = '';
  if (active) {
    actions = `<a class="btn btn-sm" href="#/job/${encodeURIComponent(part.id)}">查看进度与日志</a><button class="btn btn-sm btn-danger" data-action="cancel" data-job="${esc(part.id)}">取消</button>`;
  } else if (done) {
    actions = `<a class="btn btn-sm" href="#/job/${encodeURIComponent(part.id)}">查看详情</a><button class="link-btn" data-action="retry" data-job="${esc(part.id)}">重新建模</button>`;
  } else {
    actions = `<a class="btn btn-sm" href="#/job/${encodeURIComponent(part.id)}">查看日志</a><button class="btn btn-sm" data-action="retry" data-job="${esc(part.id)}">重新建模</button>`;
  }
  return `<div class="part-card ${done ? '' : 'pending'}" data-part-card="${esc(part.id)}">
    <div class="part-head">
      <div class="part-name">${esc(part.label)}<small>${esc(part.area_label)} · ${shortTime(part.duration)} · ${fmtRelative(part.created_at)}</small></div>
      ${statusBadge(part.status)}
    </div>
    <div class="part-main">${main}<div>${body}</div></div>
    <div class="part-actions">${actions}</div>
    ${hasModel ? transformBoxHtml(part) : ''}
  </div>`;
}

function projectModels(p) {
  return (p.parts || []).filter((x) => x.status === 'done' && x.files?.glb && x.transform?.visible).map((x) => ({
    url: x.files.glb,
    name: x.label,
    x: x.transform?.x || 0, y: x.transform?.y || 0, z: x.transform?.z || 0, yaw: x.transform?.yaw || 0,
  }));
}

async function pageProject(id, seq) {
  let [project, meta] = await Promise.all([api(`/api/projects/${encodeURIComponent(id)}`), state.meta ? Promise.resolve(state.meta) : loadMeta().then(() => state.meta)]);
  if (seq !== state.renderSeq) return;
  state.meta = meta || state.meta;
  state.project = project;
  paintProject(project, seq);
  if (project.parts.some((x) => x.is_active) || project.assembly?.status === 'running') {
    startProjectPolling(project.id, projectSignature(project), seq);
  }
}

function startProjectPolling(id, sig, seq) {
  let busy = false;
  const iv = setInterval(async () => {
    if (busy || seq !== state.renderSeq || document.hidden) return;
    busy = true;
    try {
      const np = await api(`/api/projects/${encodeURIComponent(id)}`);
      if (seq !== state.renderSeq) return;
      if (projectSignature(np) !== sig) {
        render();
        return;
      }
      state.project = np;
      updateProjectLive(np);
    } catch (err) { /* keep polling */ } finally { busy = false; }
  }, 2200);
  addCleanup(() => clearInterval(iv));
}

function updateProjectLive(np) {
  for (const part of np.parts || []) {
    const card = document.querySelector(`[data-part-card="${part.id}"]`);
    if (!card) continue;
    const bar = $('[data-role="part-bar"]', card);
    const pct = $('[data-role="part-pct"]', card);
    const msg = $('[data-role="part-msg"]', card);
    if (bar) bar.style.width = `${Number(part.progress) || 0}%`;
    if (pct) pct.textContent = `${Number(part.progress) || 0}%`;
    if (msg && part.message) msg.textContent = part.message;
  }
}

function paintProject(p, seq) {
  const parts = p.parts || [];
  const meta = state.meta || { areas: ALL_AREAS, default_floor_height: 2.55 };
  const models = projectModels(p);
  const doneCount = parts.filter((x) => x.status === 'done').length;
  const activeCount = parts.filter((x) => x.is_active).length;
  const visibleCount = models.length;
  $('#app').innerHTML = `<div class="wrap">
    <div class="crumbs"><a href="#/">项目</a><span class="sep">/</span><span>${esc(p.name)}</span></div>
    <div class="project-top">
      <div><h1>${esc(p.name)}</h1></div>
      <div class="row row-wrap">
        <button class="btn btn-sm" id="edit-project-btn">编辑项目说明</button>
        <a class="btn btn-sm btn-ghost" href="#/guide">拍摄指南</a>
      </div>
    </div>
    <div class="brief-bar">
      <span class="brief-label">整体目标</span>
      <div class="brief-text" id="brief-text">${esc(p.brief || '还没有填写整体说明。点右上角「编辑项目说明」，写清需要哪些分区、哪里挑空、怎样连接。')}</div>
      <span class="small muted nowrap" title="项目层高">层高 ${esc(p.floor_height ?? meta.default_floor_height)} m</span>
    </div>

    <div class="studio-layout">
      <section class="card viewer-card" id="project-viewer-card">
        <div class="viewer-toolbar">
          <span class="vt-title">整体 3D 视图 <small>${parts.length ? `${doneCount}/${parts.length} 分区完成 · 当前显示 ${visibleCount} 个` : '等待添加分区'}</small></span>
          <span class="spacer"></span>
          <button class="btn btn-sm btn-ghost" id="btn-reset-view" title="把相机重置到刚好看到全部模型" ${models.length ? '' : 'disabled'}>重置视角</button>
        </div>
        <div class="viewer-shell" id="project-viewer-shell">
          <div id="project-viewer" style="width:100%;height:100%"></div>
          <div class="viewer-top-badge" id="project-viewer-badge"><i></i>${models.length ? `项目拼装视图 · ${visibleCount} 个分区` : '项目拼装视图'}</div>
          <div class="viewer-loading ${models.length ? '' : 'hidden'}" id="project-viewer-loading">正在加载模型…</div>
          <div class="viewer-overlay ${models.length ? 'hidden' : ''}" id="project-viewer-overlay">
            <svg class="cube" viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"><path d="M24 5 41 14.5v19L24 43 7 33.5v-19L24 5Z"/><path d="M7 14.5 24 24l17-9.5M24 24v19"/></svg>
            <b>${parts.length ? '还没有完成的分区模型' : '把家里的客厅和楼梯，一块块拼起来'}</b>
            <span>${parts.length ? '建模完成后模型会自动出现在这里；期间可以查看右侧进度。' : '点击右侧「＋ 添加分区视频」，建议顺序：一楼客厅 → 二楼客厅 → 旋转楼梯。二楼默认自动抬高一个层高（' + esc(p.floor_height ?? 2.55) + ' m）。'}</span>
          </div>
          <div class="viewer-hint">拖动旋转 · 滚轮缩放 · 右键平移 · 近侧墙自动隐藏</div>
        </div>
        <div class="viewer-foot" id="viewer-foot">${assemblyBarHtml(p)}</div>
      </section>

      <aside class="side-stack">
        <button class="add-capture" id="add-capture-btn">
          <span class="plus">＋</span>
          <span><b>添加分区视频</b><span>一楼客厅 / 二楼客厅 / 旋转楼梯…</span></span>
        </button>
        <div class="panel-title"><h2>分区模型</h2><small>${activeCount ? `${activeCount} 个建模中` : (parts.length ? `${parts.length} 个分区` : '暂无')}</small></div>
        ${parts.length ? parts.map(partCardHtml).join('') : `<div class="empty" style="padding:26px 18px"><h3 style="font-size:17px">先加第一段视频</h3><p style="font-size:13px;margin-bottom:0">一楼客厅是很好的起点。拍之前看一眼<a href="#/guide">拍摄指南</a>：慢走、转一圈、拍清地面和角落。</p></div>`}
        <div class="card card-pad" style="background:var(--paper-2);box-shadow:none;border-style:dashed">
          <div class="small" style="font-weight:700;color:var(--ink);margin-bottom:5px">拼装小贴士</div>
          <div class="small muted" style="line-height:1.75">每个分区用自己的本地坐标（z=0 为该层地面）。二楼客厅默认 Z=${esc(p.floor_height ?? 2.55)}；旋转楼梯默认 Z=0。拼不齐时先调 Z 高度，再调 X/Y 和朝向。</div>
        </div>
      </aside>
    </div>
  </div>`;

  // --- viewer
  let viewer = null;
  try {
    viewer = new ModelViewer($('#project-viewer'), {
      onError: (err) => toast(err.message || '3D 视图出错', 'err'),
    });
    addViewer(viewer);
  } catch (err) {
    const overlay = $('#project-viewer-overlay');
    if (overlay) {
      overlay.classList.remove('hidden');
      overlay.innerHTML = `<b>无法启动 3D 视图</b><span>${esc(err.message || '浏览器不支持 WebGL')}。仍可下载 GLB 用其它查看器打开。</span>`;
    }
  }
  if (viewer) loadProjectModels(viewer, models, { fit: true });

  function reloadViewer(fit) {
    if (!viewer) return;
    loadProjectModels(viewer, projectModels(state.project), { fit });
  }
  async function loadProjectModels(v, list, { fit }) {
    const loading = $('#project-viewer-loading');
    const overlay = $('#project-viewer-overlay');
    const doneParts = (state.project?.parts || []).filter((x) => x.status === 'done' && x.files?.glb).length;
    if (loading) loading.classList.toggle('hidden', !list.length);
    if (overlay) {
      if (list.length) overlay.classList.add('hidden');
      else {
        overlay.classList.remove('hidden');
        if (doneParts) {
          overlay.innerHTML = `<svg class="cube" viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"><path d="M24 5 41 14.5v19L24 43 7 33.5v-19L24 5Z"/><path d="M7 14.5 24 24l17-9.5M24 24v19"/></svg>
            <b>全部分区都已隐藏</b><span>在右侧分区卡片里勾选「显示」，模型会重新出现在这里。</span>`;
        }
      }
    }
    const errors = await v.loadModels(list, { fit });
    if (loading) loading.classList.add('hidden');
    if (errors.length) {
      toast(`有 ${errors.length} 个模型加载失败：${errors[0].message || ''}`, 'err');
    }
    const badge = $('#project-viewer-badge');
    if (badge) {
      const n = list.length;
      badge.innerHTML = `<i></i>${n ? `项目拼装视图 · ${n} 个分区` : '项目拼装视图'}`;
    }
  }

  // --- toolbar & footer actions (event delegation survives footer innerHTML swaps)
  $('#btn-reset-view')?.addEventListener('click', () => { viewer?.resetView(); });
  $('#viewer-foot')?.addEventListener('click', async (e) => {
    const btn = e.target.closest('#btn-assemble');
    if (!btn) return;
    if (btn.disabled) return;
    btn.disabled = true;
    btn.textContent = '正在启动拼装…';
    try {
      await api(`/api/projects/${encodeURIComponent(p.id)}/assemble`, { method: 'POST' });
      toast('已开始拼装整体模型…');
      // Polling will pick up the assembly status; refresh immediately to show "拼装中".
      await refreshProjectAfterAction(p.id, seq);
    } catch (err) {
      toast(err.message || '拼装失败', 'err');
      btn.disabled = false;
      btn.textContent = '生成整体 GLB';
    }
  });

  $('#add-capture-btn')?.addEventListener('click', () => openCaptureModal({ project: p, onDone: () => render() }));
  $('#edit-project-btn')?.addEventListener('click', () => openEditProjectModal(p));

  // --- part card actions
  const side = $('.side-stack');
  side?.addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-action]');
    if (!btn) return;
    const jobId = btn.dataset.job;
    if (btn.dataset.action === 'retry') {
      btn.disabled = true;
      try {
        const nj = await api(`/api/jobs/${encodeURIComponent(jobId)}/retry`, { method: 'POST' });
        toast('已提交重新建模', 'ok');
        await refreshProjectAfterAction(p.id, seq);
      } catch (err) {
        toast(err.message || '重新建模失败', 'err');
        btn.disabled = false;
      }
    } else if (btn.dataset.action === 'cancel') {
      btn.disabled = true;
      try {
        await api(`/api/jobs/${encodeURIComponent(jobId)}/cancel`, { method: 'POST' });
        toast('已请求取消');
        await refreshProjectAfterAction(p.id, seq);
      } catch (err) {
        toast(err.message || '取消失败', 'err');
        btn.disabled = false;
      }
    }
  });

  // Transform inputs: save on change, update viewer without resetting camera.
  side?.addEventListener('change', async (e) => {
    const el = e.target.closest('[data-tf]');
    if (!el) return;
    const box = el.closest('[data-tf-box]');
    const jobId = box?.dataset.tfBox;
    if (!jobId) return;
    const payload = { x: 0, y: 0, z: 0, yaw: 0, visible: true };
    for (const inp of $$('[data-tf]', box)) {
      if (inp.dataset.tf === 'visible') payload.visible = inp.checked;
      else {
        const n = Number(inp.value);
        if (!Number.isFinite(n)) {
          toast('请输入有效数字', 'err');
          const part = (state.project?.parts || []).find((x) => x.id === jobId);
          if (part && part.transform) inp.value = Number(part.transform[inp.dataset.tf] ?? 0).toFixed(inp.dataset.tf === 'yaw' ? 0 : 2);
          return;
        }
        payload[inp.dataset.tf] = n;
      }
    }
    const flag = document.querySelector(`[data-saved="${jobId}"]`);
    if (flag) { flag.textContent = '保存中…'; flag.style.color = 'var(--muted)'; }
    try {
      const updated = await api(`/api/projects/${encodeURIComponent(p.id)}`, { method: 'PATCH', json: { transforms: { [jobId]: payload } } });
      if (seq !== state.renderSeq) return;
      state.project = updated;
      if (flag) { flag.textContent = '已保存 ✓'; flag.style.color = 'var(--ok)'; }
      reloadViewer(false);
      const foot = $('#viewer-foot');
      if (foot) foot.innerHTML = assemblyBarHtml(updated);
    } catch (err) {
      if (flag) { flag.textContent = '保存失败'; flag.style.color = 'var(--err)'; }
      toast(err.message || '保存失败', 'err');
    }
  });
}

async function refreshProjectAfterAction(id, seq) {
  if (seq !== state.renderSeq) return;
  try {
    const np = await api(`/api/projects/${encodeURIComponent(id)}`);
    if (seq !== state.renderSeq) return;
    // Tear down the previous viewer/timers, then repaint in place (keep scroll and any open dialog).
    cleanupPage({ closeDialogs: false });
    state.project = np;
    paintProject(np, seq);
    if (np.parts.some((x) => x.is_active) || np.assembly?.status === 'running') {
      startProjectPolling(np.id, projectSignature(np), seq);
    }
  } catch (err) { /* ignore, next manual refresh will recover */ }
}

function openEditProjectModal(project) {
  const modal = openModal(`
    <div class="modal-head"><div><h2>编辑项目说明</h2><p>这些信息会原样告诉建模 Agent，用来理解整套房子的结构与分区关系。</p></div><button class="modal-close" type="button" data-close aria-label="关闭">×</button></div>
    <form id="edit-project-form">
      <div class="modal-body">
        <div class="field-row">
          <div class="field"><label for="ep-name">项目名称</label><input id="ep-name" type="text" maxlength="100" value="${esc(project.name)}" required /></div>
          <div class="field"><label for="ep-fh">层高（米）</label><input id="ep-fh" type="number" step="0.01" min="0.5" max="20" value="${esc(project.floor_height ?? 2.55)}" required /><span class="help">二楼客厅默认按这个高度抬高。</span></div>
        </div>
        <div class="field"><label for="ep-brief">整体目标与补充说明</label><textarea id="ep-brief" rows="6" maxlength="5000">${esc(project.brief || '')}</textarea><span class="help">写清：要建哪些分区、哪里挑空、上下层怎么连接、哪些东西不用建。</span></div>
      </div>
      <div class="modal-foot"><button class="btn" type="button" data-close>取消</button><button class="btn btn-primary" type="submit" id="ep-submit">保存说明</button></div>
    </form>`);
  $('#edit-project-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const btn = $('#ep-submit');
    btn.disabled = true; btn.textContent = '保存中…';
    try {
      await api(`/api/projects/${encodeURIComponent(project.id)}`, {
        method: 'PATCH',
        json: { name: $('#ep-name').value.trim(), floor_height: Number($('#ep-fh').value), brief: $('#ep-brief').value.trim() },
      });
      closeModal(true);
      toast('项目说明已保存', 'ok');
      render();
    } catch (err) {
      toast(err.message || '保存失败', 'err');
      btn.disabled = false; btn.textContent = '保存说明';
    }
  });
  void modal;
}

// ------------------------------------------------------------------ capture modal
function nextAreaType(project) {
  const have = new Set((project?.parts || []).map((x) => x.area_type));
  for (const id of ['living_1f', 'living_2f', 'stair']) if (!have.has(id)) return id;
  if (!have.has('other')) return 'other';
  return 'other';
}
function knownSuggestion(areaType, floorHeight) {
  const fh = Number(floorHeight) || 2.55;
  if (areaType === 'living_2f') return `层高 ${fh} m（相对一楼地面）；地砖 60×60 cm`;
  return `层高 ${fh} m；地砖 60×60 cm`;
}

function openCaptureModal({ project = null, onDone = null } = {}) {
  const meta = state.meta || {};
  const projects = state.projects || [];
  const toolProjects = project ? [project] : projects;
  const areas = areaList();
  let areaType = nextAreaType(project);
  if (project?.parts?.length) {
    // "other" may have been auto-selected after 3 defaults; that's fine.
    const doneTypes = (project.parts || []).filter((x) => x.status === 'done').map((x) => x.area_type);
    for (const id of ['living_1f', 'living_2f', 'stair']) if (!doneTypes.includes(id) && !(project.parts || []).some((x) => x.area_type === id && x.is_active)) { areaType = id; break; }
  }
  const floorHeight = project?.floor_height ?? meta.default_floor_height ?? 2.55;
  let labelAuto = true;
  const modal = openModal(`
    <div class="modal-head"><div><h2>添加分区视频</h2><p>上传一段这个分区的慢走视频。建模大约需要 20–70 分钟，期间可以离开页面。</p></div><button class="modal-close" type="button" data-close aria-label="关闭">×</button></div>
    <form id="capture-form">
      <div class="modal-body">
        ${project ? '' : `<div class="field"><label for="c-project">所属项目</label><select id="c-project"><option value="">独立任务（不参与拼装）</option>${projects.map((p) => `<option value="${esc(p.id)}">${esc(p.name)}</option>`).join('')}</select><span class="help">选项目后，模型完成后会出现在项目里，并自动按项目层高处理二楼。</span></div>`}
        <div class="field"><span class="field-label">视频文件</span>
          <label class="file-pick" id="c-file-pick" for="c-video">
            <input id="c-video" type="file" accept="video/mp4,video/quicktime,video/*,.mp4,.mov,.m4v" />
            <span class="fp-icon">▶</span>
            <span><b id="c-file-name">点击选择手机拍好的走拍视频</b><span id="c-file-hint">支持 MP4 / MOV；单个文件上限 ${esc(meta.max_upload_mb || 2048)} MB。原始视频只会保存在这台电脑上。</span></span>
          </label>
        </div>
        <div class="field-row">
          <div class="field"><label for="c-area">分区类型</label><select id="c-area">${areas.map((a) => `<option value="${esc(a.id)}" ${a.id === areaType ? 'selected' : ''}>${esc(a.label)}</option>`).join('')}</select></div>
          <div class="field"><label for="c-label">分区名称</label><input id="c-label" type="text" maxlength="80" value="${esc(areaLabel(areaType))}" placeholder="例如：一楼客厅" required /></div>
        </div>
        <div class="area-hint" id="c-area-hint"><b>${esc(areaLabel(areaType))}</b>：${esc(areas.find((a) => a.id === areaType)?.hint || '')}</div>
        <div class="field"><label for="c-known">已知尺寸 / 现场信息</label><textarea id="c-known" rows="2" maxlength="600">${esc(knownSuggestion(areaType, floorHeight))}</textarea><span class="help">这决定模型真实比例。地砖边长、层高、门高都很有用；有卷尺量到的墙长更好。</span></div>
        <div class="field"><label for="c-notes">这个分区的补充说明（可选）</label><textarea id="c-notes" rows="2" maxlength="1500" placeholder="例如：这半是挑空，另一边有平顶；护栏是玻璃的；西侧是电视墙，不用建细节…"></textarea></div>
        <div id="c-upload-box" class="hidden" style="display:flex;flex-direction:column;gap:6px">
          <div class="upload-meter"><i id="c-upload-bar"></i></div>
          <div class="small muted" id="c-upload-text">正在上传…</div>
        </div>
      </div>
      <div class="modal-foot"><button class="btn" type="button" data-close id="c-cancel">取消</button><button class="btn btn-primary" type="submit" id="c-submit">上传并开始建模</button></div>
    </form>`);

  function updateArea(keepLabel) {
    areaType = $('#c-area').value;
    const hint = $('#c-area-hint');
    hint.innerHTML = `<b>${esc(areaLabel(areaType))}</b>：${esc(areas.find((a) => a.id === areaType)?.hint || '')}`;
    if (labelAuto) $('#c-label').value = areaLabel(areaType);
    const knownEl = $('#c-known');
    const oldDefaults = areas.map((a) => knownSuggestion(a.id, floorHeight));
    if (!knownEl.value.trim() || oldDefaults.includes(knownEl.value.trim())) knownEl.value = knownSuggestion(areaType, floorHeight);
    void keepLabel;
  }
  $('#c-area').addEventListener('change', () => updateArea());
  $('#c-label').addEventListener('input', () => { labelAuto = false; });

  const fileInput = $('#c-video');
  let pickedFile = null;
  function setFile(file) {
    if (!file) return;
    const maxBytes = (Number(meta.max_upload_mb) || 2048) * 1024 * 1024;
    if (file.size > maxBytes) { toast(`视频太大（上限 ${meta.max_upload_mb || 2048} MB）`, 'err'); fileInput.value = ''; return; }
    if (file.size < 1024) { toast('这个文件看起来不是有效的视频', 'err'); fileInput.value = ''; return; }
    pickedFile = file;
    $('#c-file-name').textContent = file.name;
    $('#c-file-hint').textContent = `${fmtBytes(file.size)} · ${file.type || '视频'} · 点击可重新选择`;
  }
  fileInput.addEventListener('change', () => setFile(fileInput.files?.[0]));
  const pick = $('#c-file-pick');
  ['dragenter', 'dragover'].forEach((ev) => pick.addEventListener(ev, (e) => { e.preventDefault(); pick.classList.add('dragging'); }));
  ['dragleave', 'drop'].forEach((ev) => pick.addEventListener(ev, (e) => { e.preventDefault(); pick.classList.remove('dragging'); }));
  pick.addEventListener('drop', (e) => { const f = e.dataTransfer?.files?.[0]; if (f) setFile(f); });

  const form = $('#capture-form');
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    if (modal.dataset.busy === '1') return;
    if (!pickedFile) { toast('请先选择一个走拍视频文件', 'err'); return; }
    const label = $('#c-label').value.trim() || areaLabel(areaType);
    const known = $('#c-known').value.trim();
    const notes = $('#c-notes').value.trim();
    let projectId = project ? project.id : '';
    if (!project) projectId = $('#c-project')?.value || '';
    const params = new URLSearchParams({ label, area_type: areaType, known, notes, video_name: pickedFile.name || '' });
    if (projectId) params.set('project_id', projectId);

    modal.dataset.busy = '1';
    const submit = $('#c-submit'), cancel = $('#c-cancel');
    submit.disabled = true; submit.textContent = '上传中…';
    if (cancel) cancel.disabled = true;
    $('#c-upload-box').classList.remove('hidden');
    const bar = $('#c-upload-bar'), text = $('#c-upload-text');
    const resetBusy = () => { modal.dataset.busy = ''; submit.disabled = false; submit.textContent = '上传并开始建模'; if (cancel) cancel.disabled = false; };

    const xhr = new XMLHttpRequest();
    xhr.open('POST', `/api/jobs?${params.toString()}`);
    xhr.setRequestHeader('Content-Type', pickedFile.type || 'video/mp4');
    xhr.upload.onprogress = (ev) => {
      if (!ev.lengthComputable) return;
      const pct = Math.min(100, Math.round((ev.loaded / ev.total) * 100));
      bar.style.width = `${pct}%`;
      text.textContent = pct >= 100 ? '上传完成，正在校验视频…' : `正在上传视频 ${pct}%（${fmtBytes(ev.loaded)} / ${fmtBytes(ev.total)}）`;
    };
    xhr.onerror = () => { resetBusy(); text.textContent = '上传失败：无法连接到服务。'; toast('上传失败，请检查与这台电脑的网络连接', 'err'); };
    xhr.onload = () => {
      let data = null;
      try { data = JSON.parse(xhr.responseText); } catch (err) { /* ignore */ }
      if (xhr.status >= 200 && xhr.status < 300 && data?.id) {
        closeModal(true);
        toast('视频已上传，已开始排队建模', 'ok');
        if (onDone) onDone(data);
        else if (data.project_id) location.hash = `#/project/${encodeURIComponent(data.project_id)}`;
        else location.hash = `#/job/${encodeURIComponent(data.id)}`;
      } else {
        resetBusy();
        const msg = data?.error || `上传失败（HTTP ${xhr.status}）`;
        text.textContent = msg;
        toast(msg, 'err');
      }
    };
    xhr.send(pickedFile);
  });
}

// ------------------------------------------------------------------ new project modal
function openNewProjectModal() {
  const modal = openModal(`
    <div class="modal-head"><div><h2>新建 3D 建模项目</h2><p>一个项目对应一套要拼在一起的空间。你家的目标是：一楼客厅 + 二楼客厅 + 旋转楼梯，部分挑空。</p></div><button class="modal-close" type="button" data-close aria-label="关闭">×</button></div>
    <form id="new-project-form">
      <div class="modal-body">
        <div class="field-row">
          <div class="field"><label for="np-name">项目名称</label><input id="np-name" type="text" maxlength="100" value="客厅与旋转楼梯 3D" placeholder="例如：客厅与旋转楼梯 3D" required /></div>
          <div class="field"><label for="np-fh">层高（米）</label><input id="np-fh" type="number" step="0.01" min="0.5" max="20" value="${esc(state.meta?.default_floor_height ?? 2.55)}" required /><span class="help">一楼地面到二楼地面的高度。二楼模型拼装时默认自动抬高这个值。</span></div>
        </div>
        <div class="field"><label for="np-brief">整体目标与补充说明</label><textarea id="np-brief" rows="5" maxlength="5000">${esc(DEFAULT_BRIEF)}</textarea><span class="help">可以之后再改。每个分区建模时，Agent 都会看到这段说明。</span></div>
      </div>
      <div class="modal-foot"><button class="btn" type="button" data-close>取消</button><button class="btn btn-primary" type="submit" id="np-submit">创建项目</button></div>
    </form>`);
  $('#new-project-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const btn = $('#np-submit');
    btn.disabled = true; btn.textContent = '创建中…';
    try {
      const project = await api('/api/projects', {
        method: 'POST',
        json: { name: $('#np-name').value.trim(), floor_height: Number($('#np-fh').value), brief: $('#np-brief').value.trim() },
      });
      closeModal(true);
      toast('项目已创建，接下来添加第一段视频', 'ok');
      if (location.hash === `#/project/${encodeURIComponent(project.id)}`) render();
      else location.hash = `#/project/${encodeURIComponent(project.id)}`;
    } catch (err) {
      toast(err.message || '创建项目失败', 'err');
      btn.disabled = false; btn.textContent = '创建项目';
    }
  });
  void modal;
}

// ------------------------------------------------------------------ JOBS list
function jobsSignature(jobs) {
  return jobs.map((j) => `${j.id}:${j.status}`).join('|');
}

async function pageJobs(seq) {
  let [jobsRes, projectsRes] = await Promise.all([api('/api/jobs'), api('/api/projects')]);
  if (seq !== state.renderSeq) return;
  state.jobs = jobsRes.jobs || [];
  state.projects = projectsRes.projects || [];
  paintJobs(state.jobs, state.projects);
  if (state.jobs.some((j) => j.is_active)) startJobsPolling(jobsSignature(state.jobs), seq);
}

function paintJobs(jobs, projects) {
  const pmap = Object.fromEntries(projects.map((p) => [p.id, p.name]));
  const anyActive = jobs.some((j) => j.is_active);
  $('#app').innerHTML = `<div class="wrap wrap-narrow">
    <div class="page-head">
      <div><div class="eyebrow">建模任务</div><h1>全部建模任务</h1><div class="sub">共 ${jobs.length} 个任务${anyActive ? ' · 有任务正在建模，页面会自动刷新' : ''}</div></div>
      <div class="row row-wrap"><button class="btn btn-primary" id="jobs-upload">＋ 上传独立视频</button><a class="btn" href="#/">项目列表</a></div>
    </div>
    ${jobs.length ? `<div class="job-list">${jobs.map((j) => jobRowHtml(j, j.project_id ? (pmap[j.project_id] || '') : '')).join('')}</div>` : `<div class="empty"><h3>还没有建模任务</h3><p>可以在项目里添加分区视频，也可以上传一段独立视频单独建模。</p><button class="btn btn-primary" id="jobs-empty-upload">＋ 上传一段视频</button></div>`}
  </div>`;
  const open = () => openCaptureModal({ project: null, onDone: (job) => { location.hash = job.project_id ? `#/project/${encodeURIComponent(job.project_id)}` : `#/job/${encodeURIComponent(job.id)}`; } });
  $('#jobs-upload')?.addEventListener('click', open);
  $('#jobs-empty-upload')?.addEventListener('click', open);
}

function startJobsPolling(sig, seq) {
  let busy = false;
  const iv = setInterval(async () => {
    if (busy || seq !== state.renderSeq || document.hidden) return;
    busy = true;
    try {
      const res = await api('/api/jobs');
      if (seq !== state.renderSeq) return;
      const jobs = res.jobs || [];
      if (jobsSignature(jobs) !== sig) { render(); return; }
      state.jobs = jobs;
      for (const j of jobs) {
        const row = document.querySelector(`[data-job-row="${j.id}"]`);
        if (!row) continue;
        const msg = $('[data-role="row-msg"]', row);
        const pct = $('[data-role="row-pct"]', row);
        if (msg && j.message) msg.textContent = j.message;
        if (pct) pct.textContent = `${Number(j.progress) || 0}%`;
      }
    } catch (err) { /* keep polling */ } finally { busy = false; }
  }, 2600);
  addCleanup(() => clearInterval(iv));
}

// ------------------------------------------------------------------ JOB detail
async function fillLog(el, jobId, tail = 20000) {
  if (!el) return;
  try {
    const res = await fetch(`/api/jobs/${encodeURIComponent(jobId)}/log?tail=${tail}`, { cache: 'no-store' });
    if (!res.ok) return;
    const text = await res.text();
    const stick = el.dataset.stick !== '0';
    if (el.textContent !== text) el.textContent = text;
    if (stick) el.scrollTop = el.scrollHeight;
  } catch (err) { /* ignore */ }
}
function bindLogStick(el) {
  if (!el) return;
  el.addEventListener('scroll', () => {
    const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 36;
    el.dataset.stick = nearBottom ? '1' : '0';
  });
}

function jobInfoCardHtml(job, project) {
  return `<div class="card card-pad">
    <div class="panel-title"><h2>任务信息</h2></div>
    <div class="kv" style="margin-top:0;padding-top:0;border-top:0">
      <div><div class="k">分区</div><div class="v">${esc(job.area_label)} · ${esc(job.label)}</div></div>
      ${project ? `<div><div class="k">所属项目</div><div class="v"><a href="#/project/${encodeURIComponent(project.id)}">${esc(project.name)}</a></div></div>` : `<div><div class="k">所属项目</div><div class="v">独立任务（不参与拼装）</div></div>`}
      <div><div class="k">视频</div><div class="v">${esc(job.video_name || 'input.mp4')} · ${job.duration != null ? shortTime(job.duration) : '—'}${job.width ? ` · ${job.width}×${job.height}` : ''}</div></div>
      <div><div class="k">已知尺寸 / 现场信息</div><div class="v">${esc(job.known || '未填写')}</div></div>
      ${job.notes ? `<div><div class="k">补充说明</div><div class="v">${esc(job.notes)}</div></div>` : ''}
      <div><div class="k">创建时间</div><div class="v">${esc(fmtDate(job.created_at))}</div></div>
    </div>
  </div>`;
}

function qualityStepsHtml(job) {
  const p = Number(job.progress) || 0;
  const steps = [
    [10, '抽帧与看画面', '提取清晰帧，看布局、采光和已知尺寸'],
    [30, '标记关键点并解算相机', '用 blender-anything 解出相机位姿与房间几何'],
    [60, 'Blender 建模', '按解出的尺寸生成墙、地、顶、挑空、楼梯和家具'],
    [80, '渲染对比与修正', '渲染结果和视频帧并排比较，修正明显问题'],
    [100, '导出与整理', '导出 GLB / .blend、对比图、证据表和摘要'],
  ];
  return `<div class="card card-pad">
    <div class="panel-title"><h2>建模进行到哪一步</h2></div>
    <ol class="compact-list" style="list-style:none;padding-left:0">
      ${steps.map(([th, title, desc], i) => {
        const prev = i === 0 ? 0 : steps[i - 1][0];
        const stateCls = p >= th ? 'done' : (p >= prev ? 'now' : 'todo');
        const color = stateCls === 'done' ? 'var(--ok)' : (stateCls === 'now' ? 'var(--accent)' : 'var(--line-strong)');
        const dot = stateCls === 'done' ? '✓' : (stateCls === 'now' ? '●' : '○');
        return `<li style="margin-bottom:9px;padding-left:22px;position:relative"><span style="position:absolute;left:0;top:0;color:${color};font-weight:700">${dot}</span><b style="font-size:13px">${title}</b><span class="small muted" style="display:block">${desc}</span></li>`;
      }).join('')}
    </ol>
    <div class="small muted" style="border-top:1px dashed var(--line);padding-top:10px;margin-top:8px;line-height:1.7">建模是 Agent 逐步做的：慢一些是正常的，日志会实时显示它正在读图、求解还是渲染。可以离开页面，稍后回来。</div>
  </div>`;
}

async function pageJob(id, seq) {
  let [job, meta] = await Promise.all([api(`/api/jobs/${encodeURIComponent(id)}`), state.meta ? Promise.resolve(state.meta) : loadMeta().then(() => state.meta)]);
  if (seq !== state.renderSeq) return;
  state.meta = meta || state.meta;
  let project = null;
  if (job.project_id) {
    try { project = await api(`/api/projects/${encodeURIComponent(job.project_id)}`); } catch (err) { project = null; }
  }
  if (seq !== state.renderSeq) return;
  state.job = job;
  state.jobProject = project;
  paintJob(job, project, seq);
  if (job.is_active) startJobPolling(job, seq);
}

function startJobPolling(job, seq) {
  const sig = job.status;
  let busy = false;
  const logEl = $('#job-log-live');
  bindLogStick(logEl);
  fillLog(logEl, job.id, 20000);
  const tick = async () => {
    if (busy || seq !== state.renderSeq || document.hidden) return;
    busy = true;
    try {
      const nj = await api(`/api/jobs/${encodeURIComponent(job.id)}`);
      if (seq !== state.renderSeq) return;
      if (nj.status !== sig) { render(); return; }
      state.job = nj;
      updateJobLive(nj);
      await fillLog(logEl, job.id, 20000);
    } catch (err) { /* keep polling */ } finally { busy = false; }
  };
  const iv = setInterval(tick, 1800);
  addCleanup(() => clearInterval(iv));
}

function updateJobLive(job) {
  const p = Number(job.progress) || 0;
  const bar = $('#job-live-bar'), pct = $('#job-live-pct'), msg = $('#job-live-msg'), el = $('#job-live-elapsed');
  if (bar) bar.style.width = `${p}%`;
  if (pct) pct.textContent = `${p}%`;
  if (msg && job.message) msg.textContent = job.message;
  if (el) el.textContent = fmtElapsed(job.started_at || job.created_at);
}

function paintJob(job, project, seq) {
  const active = job.is_active;
  const done = job.status === 'done';
  const app = $('#app');
  const projectCrumbs = project ? `<a href="#/project/${encodeURIComponent(project.id)}">${esc(project.name)}</a><span class="sep">/</span>` : `<a href="#/jobs">建模任务</a><span class="sep">/</span>`;
  const head = `<div class="crumbs"><a href="#/">项目</a><span class="sep">/</span>${projectCrumbs}<span>${esc(job.label)}</span></div>
    <div class="page-head">
      <div><h1>${esc(job.label)}</h1><div class="sub row row-wrap" style="gap:8px">${statusBadge(job.status)}${done ? qualityBadge(job.result?.quality) : ''}<span class="small muted">${esc(areaLabel(job.area_type))} · 任务 ${esc(job.id)}</span></div></div>
      <div class="row row-wrap">
        ${project ? `<a class="btn btn-sm" href="#/project/${encodeURIComponent(project.id)}">在项目中查看</a>` : ''}
        ${active ? `<button class="btn btn-sm btn-danger" id="job-cancel-btn">取消建模</button>` : `<button class="btn btn-sm" id="job-retry-btn">重新建模</button>`}
      </div>
    </div>`;

  // ---------- active (queued / preparing / running)
  if (active) {
    const p = Number(job.progress) || 0;
    app.innerHTML = `<div class="wrap">${head}
      <div class="job-layout">
        <div class="job-side" style="gap:14px">
          <div class="card job-progress-card">
            <div class="row" style="justify-content:space-between"><span class="big-msg" id="job-live-msg">${esc(job.message || '已排队…')}</span><span class="mono" id="job-live-pct">${p}%</span></div>
            <div class="progress running"><i id="job-live-bar" style="width:${p}%"></i></div>
            <div class="meta"><span>开始：${esc(fmtDate(job.started_at || job.created_at))}</span><span>已运行：<span id="job-live-elapsed">${fmtElapsed(job.started_at || job.created_at)}</span></span><span>视频时长：${shortTime(job.duration)}</span></div>
            ${job.status === 'queued' ? `<div class="small muted">前面还有任务在建模，轮到这个分区时会自动开始。</div>` : `<div class="small muted">Agent 正在当前工作区里工作。下面是实时日志，可以滚动查看；离开页面不会中断建模。</div>`}
          </div>
          <div class="card media-card">
            <div class="panel-title"><h2 style="font-size:18px">Agent 实时日志</h2><a class="small" href="${esc(job.log_url)}" target="_blank" rel="noopener">原始日志 ↗</a></div>
            <pre class="log-box tall" id="job-log-live"></pre>
          </div>
        </div>
        <aside class="job-side">
          ${qualityStepsHtml(job)}
          ${jobInfoCardHtml(job, project)}
          <div class="card card-pad" style="background:var(--paper-2);box-shadow:none;border-style:dashed">
            <div class="small" style="font-weight:700;margin-bottom:5px">等待时可以做点什么</div>
            <div class="small muted" style="line-height:1.75">可以先去拍下一个分区：换区域时先站稳，把镜头对准地面，再慢慢走、慢慢转身；上二楼后先拍二楼地面和楼梯口。</div>
          </div>
        </aside>
      </div>
    </div>`;
    const elapsedTimer = setInterval(() => updateJobLive(state.job || job), 1000);
    addCleanup(() => clearInterval(elapsedTimer));
    $('#job-cancel-btn')?.addEventListener('click', async () => {
      const btn = $('#job-cancel-btn');
      if (btn) { btn.disabled = true; btn.textContent = '正在取消…'; }
      try {
        const nj = await api(`/api/jobs/${encodeURIComponent(job.id)}/cancel`, { method: 'POST' });
        // If queued, the backend cancels immediately; polling will notice either way.
        if (nj.status === 'cancelled') { render(); } else { toast('已请求取消，正在停止 Agent…'); }
      } catch (err) {
        toast(err.message || '取消失败', 'err');
        if (btn) { btn.disabled = false; btn.textContent = '取消建模'; }
      }
    });
    $('#job-retry-btn')?.addEventListener('click', () => retryJob(job.id));
    void seq;
    return;
  }

  // ---------- done
  if (done) {
    const r = job.result || {};
    const files = job.files || {};
    const dims = (r.dimensions || []).map((d) => `<li><span class="dname">${esc(d.name)}</span><span class="dval">${esc(d.value)}</span></li>`).join('');
    const counts = r.evidence_counts || {};
    const limits = (r.limitations || []).map((x) => `<li>${esc(x)}</li>`).join('');
    const notModeled = (r.not_modeled || []).map((x) => `<li>${esc(x)}</li>`).join('');
    const warningHtml = (job.warnings || []).length ? `<div class="warn-box"><b>小提示：</b>${esc(job.warnings.join(' '))}</div>` : '';
    app.innerHTML = `<div class="wrap">${head}
      <div class="job-layout">
        <div class="job-side">
          ${files.glb ? `<section class="card viewer-card">
            <div class="viewer-toolbar"><span class="vt-title">3D 模型 <small>本地坐标 · 米</small></span><span class="spacer"></span><button class="btn btn-sm btn-ghost" id="job-reset-view">重置视角</button></div>
            <div class="viewer-shell short job-viewer" id="job-viewer-shell">
              <div id="job-viewer" style="width:100%;height:100%"></div>
              <div class="viewer-loading" id="job-viewer-loading">正在加载模型…</div>
              <div class="viewer-hint">拖动旋转 · 滚轮缩放 · 右键平移 · 近侧墙自动隐藏</div>
            </div>
            <div class="viewer-foot">
              <div class="downloads" style="margin-top:0">
                <a class="btn btn-primary btn-sm" href="${esc(fileUrl(job, 'glb'))}" download>下载 GLB</a>
                ${files.blend ? `<a class="btn btn-sm" href="${esc(fileUrl(job, 'blend'))}" download>下载 Blender 场景</a>` : ''}
                ${files.compare ? `<a class="btn btn-sm" href="${esc(files.compare)}" target="_blank" rel="noopener">查看对比大图</a>` : ''}
              </div>
            </div>
          </section>` : `<div class="error-box">模型文件缺失，无法显示 3D 视图。</div>`}
          ${files.compare ? `<section class="card media-card">
            <div class="panel-title"><h2>视频帧 vs 渲染对比</h2><a class="small" href="${esc(files.compare)}" target="_blank" rel="noopener">看原图 ↗</a></div>
            <div class="compare-wrap"><a href="${esc(files.compare)}" target="_blank" rel="noopener"><img src="${esc(files.compare)}" alt="视频帧与渲染对比图" /></a></div>
            <div class="small muted" style="margin-top:8px">左/上为原视频抽帧，右/下为按解出的相机渲染的结果。主要看比例、门窗位置、大件家具和挑空结构是否一致。</div>
          </section>` : ''}
          ${(files.renders || []).length ? `<section class="card media-card"><h3>更多渲染</h3><div class="render-grid">${files.renders.map((u) => `<a href="${esc(u)}" target="_blank" rel="noopener"><img src="${esc(u)}" alt="渲染图" loading="lazy" /></a>`).join('')}</div></section>` : ''}
          <section class="card media-card">
            <div class="panel-title"><h2>Agent 日志</h2><span class="small muted">共 ${esc(fmtDuration(job.agent_duration_sec || 0))}</span></div>
            <details><summary>展开建模过程日志</summary><pre class="log-box" id="job-log-done">加载中…</pre></details>
            <div class="downloads">
              ${files.evidence ? `<a class="btn btn-sm" href="${esc(fileUrl(job, 'evidence'))}" download>下载证据表 .md</a>` : ''}
              ${files.result ? `<a class="btn btn-sm" href="${esc(fileUrl(job, 'result'))}" download>下载 result.json</a>` : ''}
            </div>
          </section>
        </div>
        <aside class="job-side">
          <div class="card result-card">
            <div class="row row-wrap" style="gap:7px;margin-bottom:6px">${qualityBadge(r.quality)}${r.median_reprojection_px != null ? `<span class="badge badge-queued badge-plain">中位误差 ${esc(r.median_reprojection_px)} px</span>` : ''}${r.solved_frames ? `<span class="badge badge-queued badge-plain">求解帧 ${esc(r.solved_frames)}</span>` : ''}</div>
            <div class="rtitle">${esc(r.title || job.label)}</div>
            <p class="result-summary">${esc(r.summary || '')}</p>
            ${warningHtml ? `<div style="margin-top:12px">${warningHtml}</div>` : ''}
            ${r.scale_basis ? `<div class="kv"><div class="k">真实比例依据</div><div class="v">${esc(r.scale_basis)}</div></div>` : ''}
            ${dims ? `<div class="kv"><div class="k">主要尺寸</div><ul class="dim-list">${dims}</ul></div>` : ''}
            ${(counts.measured || counts.estimated || counts.guessed) ? `<div class="kv"><div class="k">证据构成</div><div class="ev-counts"><span class="badge badge-done badge-plain">实测 ${counts.measured || 0}</span><span class="badge badge-running badge-plain">估计 ${counts.estimated || 0}</span><span class="badge badge-plain" style="background:#ece8e1;color:#625a50">猜测 ${counts.guessed || 0}</span></div></div>` : ''}
            ${limits ? `<div class="kv"><div class="k">已知局限与不确定性</div><ul class="limits">${limits}</ul></div>` : ''}
            ${notModeled ? `<div class="kv"><div class="k">没有建模的部分</div><ul class="limits">${notModeled}</ul></div>` : ''}
            ${r.origin_note ? `<div class="kv"><div class="k">本地坐标说明</div><div class="v">${esc(r.origin_note)}</div></div>` : ''}
            ${r.alignment_hint ? `<div class="kv"><div class="k">拼装对齐建议</div><div class="v">${esc(r.alignment_hint)}</div></div>` : ''}
          </div>
          ${jobInfoCardHtml(job, project)}
          ${project ? `<div class="card card-pad" style="background:var(--paper-2);box-shadow:none"><div class="small" style="font-weight:700;margin-bottom:5px">下一步：拼进整体模型</div><div class="small muted" style="line-height:1.75">回到项目里，在右侧微调这个分区的 X / Y / Z / 朝向；满意后点「生成整体 GLB」。</div><div style="margin-top:9px"><a class="btn btn-sm btn-primary" href="#/project/${encodeURIComponent(project.id)}">回到项目拼装 →</a></div></div>` : ''}
        </aside>
      </div>
    </div>`;

    // viewer (local origin, no project transform)
    let viewer = null;
    try {
      viewer = new ModelViewer($('#job-viewer'), { onError: (err) => toast(err.message || '3D 视图出错', 'err') });
      addViewer(viewer);
      const model = { url: files.glb, name: job.label, x: 0, y: 0, z: 0, yaw: 0 };
      const loading = $('#job-viewer-loading');
      viewer.loadModels([model], { fit: true }).then((errors) => {
        if (loading) loading.classList.add('hidden');
        if (errors.length) toast(`模型加载失败：${errors[0].message || ''}`, 'err');
      });
    } catch (err) {
      const loading = $('#job-viewer-loading');
      if (loading) loading.textContent = `无法启动 3D 视图：${err.message || '浏览器不支持 WebGL'}`;
    }
    $('#job-reset-view')?.addEventListener('click', () => viewer?.resetView());

    const logDone = $('#job-log-done');
    if (logDone) fillLog(logDone, job.id, 60000);
    $('#job-retry-btn')?.addEventListener('click', () => retryJob(job.id));
    void seq;
    return;
  }

  // ---------- error / cancelled
  app.innerHTML = `<div class="wrap">${head}
    <div class="job-layout">
      <div class="job-side">
        <div class="card card-pad">
          <div class="error-box">${esc(job.error || (job.status === 'cancelled' ? '这次建模已取消。' : '建模失败，请查看日志。'))}</div>
          <div class="row row-wrap" style="margin-top:12px"><button class="btn btn-primary" data-retry-job>重新建模</button>${project ? `<a class="btn" href="#/project/${encodeURIComponent(project.id)}">回到项目</a>` : ''}<a class="btn btn-ghost" href="#/jobs">全部任务</a></div>
        </div>
        <div class="card media-card">
          <div class="panel-title"><h2 style="font-size:18px">Agent 日志</h2><a class="small" href="${esc(job.log_url)}" target="_blank" rel="noopener">原始日志 ↗</a></div>
          <pre class="log-box tall" id="job-log-final"></pre>
        </div>
      </div>
      <aside class="job-side">${jobInfoCardHtml(job, project)}
        <div class="card card-pad" style="background:var(--paper-2);box-shadow:none;border-style:dashed"><div class="small" style="font-weight:700;margin-bottom:5px">重新建模前可以看看</div><div class="small muted" style="line-height:1.75">失败常见原因是视频太短、太糊、画面里没有地面或已知尺寸，或者 Agent 没能在时限内收敛。重新拍时慢一点、光线足一点，并在「已知尺寸」里写明地砖/层高。</div></div>
      </aside>
    </div>
  </div>`;
  fillLog($('#job-log-final'), job.id, 60000);
  $$('[data-retry-job]').forEach((b) => b.addEventListener('click', () => retryJob(job.id, b)));
  $('#job-retry-btn')?.addEventListener('click', () => retryJob(job.id, $('#job-retry-btn')));
  void seq;
}

async function retryJob(jobId, btn = null) {
  if (btn) { btn.disabled = true; btn.textContent = '正在提交…'; }
  try {
    const nj = await api(`/api/jobs/${encodeURIComponent(jobId)}/retry`, { method: 'POST' });
    toast('已提交重新建模', 'ok');
    if (parseRoute().name === 'project') render();
    else location.hash = `#/job/${encodeURIComponent(nj.id)}`;
  } catch (err) {
    toast(err.message || '重新建模失败', 'err');
    if (btn) { btn.disabled = false; btn.textContent = '重新建模'; }
  }
}

// ------------------------------------------------------------------ GUIDE
function pageGuide(seq) {
  if (seq !== state.renderSeq) return;
  $('#app').innerHTML = `<div class="wrap wrap-narrow">
    <section class="guide-hero">
      <div class="eyebrow">拍摄指南</div>
      <h1>怎么拍，Agent 才能建得准</h1>
      <p>这套 3D 模型不是扫描仪一键生成的：Agent 要先从视频里找到地面、墙面、角落和已知尺寸，再反推相机位置和房间尺寸。所以“拍得慢、拍得全、拍得有参照物”比“拍得久”重要得多。</p>
      <div class="row row-wrap" style="margin-top:18px"><a class="btn btn-primary" href="#/">回到项目</a><a class="btn btn-dark" href="#/jobs">查看建模任务</a></div>
    </section>
    <div class="guide-grid">
      <section class="card guide-card guide-full">
        <h2>你家这次要拍的 3 段</h2>
        <div class="shot-list">
          <div class="shot-item"><b>① 一楼客厅</b><span>从客厅中间站定，先拍地面；然后顺时针或逆时针慢慢走一圈，依次拍到窗、电视墙/柜、沙发区、楼梯口和挑空上方。走 30–90 秒。<br><br>拍的时候想一件已知尺寸：地砖 60×60 cm，层高 2.55 m。</span></div>
          <div class="shot-item"><b>② 二楼客厅</b><span>上楼后先站在二楼地面，拍清二楼地板；再慢慢绕一圈：书桌/电脑区、储物柜、栏杆、往下看的挑空洞口和楼梯出口都要入镜。<br><br>挑空处站远一点，把洞口边缘和栏杆拍完整，方便 Agent 给楼板留洞。</span></div>
          <div class="shot-item"><b>③ 旋转楼梯</b><span>从一楼起步处开始，先拍最下面几级台阶，再沿着楼梯慢慢往上走（或绕楼梯走半圈），拍台阶、中心柱、扶手和护栏，最后到二楼出口。<br><br>如果楼梯下有柜子/杂物，不用特意清理，但尽量别让镜头被挡住。玻璃栏板可以简化。</span></div>
        </div>
      </section>
      <section class="card guide-card">
        <h2>拍摄动作：慢、稳、转一圈</h2>
        <ul>
          <li><b>慢走 + 慢转。</b>画面糊了的帧，Agent 读不出角点和尺寸。</li>
          <li><b>边走边停顿。</b>每个角落停 2–3 秒，让同一个点在多帧里都出现。</li>
          <li><b>转一圈，回起点。</b>不要只站在一个地方左右摇镜头，前后左右移动才能算出深度。</li>
          <li><b>画面里要有地面。</b>地砖缝是最好的标尺，尽量让镜头能看到地面和墙脚。</li>
          <li><b>光线充足。</b>开灯、拉开窗帘；夜景噪点会让标记变难。</li>
          <li><b>横屏竖屏都可以。</b>保持镜头稳定，别频繁变焦。</li>
        </ul>
      </section>
      <section class="card guide-card">
        <h2>哪些一定要入镜</h2>
        <ul>
          <li><b>房间的 4 个角</b>：至少拍到墙角与天花板、地面的交点。</li>
          <li><b>完整的一圈墙面</b>：窗、门、柜子、电视墙都各给几秒。</li>
          <li><b>挑空关系</b>：一楼仰拍挑空上方的天花板/二楼边缘；二楼俯拍挑空下方，再把二楼栏杆拍全。</li>
          <li><b>层高参照</b>：门框、窗框、从地面到天花板的墙角都很有用。</li>
          <li><b>大件家具</b>：沙发、柜子、书桌、床等都要看到底部怎么落地。</li>
        </ul>
      </section>
      <section class="card guide-card">
        <h2>已知尺寸怎么给</h2>
        <ul>
          <li>目前最方便的是：<b>地砖 60×60 cm</b>、<b>层高 2.55 m</b>。这两项已经写在项目说明里。</li>
          <li>如果知道某个墙长、门高（约 2.0–2.1 m）、柜子宽，欢迎写在“已知尺寸 / 现场信息”里。</li>
          <li>不知道的尺寸不用编；Agent 会用量到的地砖数去推算，并把不确定的标成“估计”或“猜测”。</li>
          <li>如果之后有卷尺或扫地机器人地图，可以截图补充，帮助校验比例。</li>
        </ul>
      </section>
      <section class="card guide-card">
        <h2>不需要 / 不建议拍</h2>
        <ul>
          <li><b>家里人不用入镜</b>：建模时会把人物去掉，但走动的人会挡住场景。</li>
          <li><b>别对着电脑/手机屏幕、快递单、证件、照片拍特写</b>；模型里会用中性物体代替。</li>
          <li>不需要拍得很久；一段 30–90 秒、覆盖完整的素材比 5 分钟随意走动更有用。</li>
          <li>不用为了建模刻意把家里收拾得一尘不染，安全、能走稳最重要。</li>
        </ul>
      </section>
      <section class="card guide-card guide-full">
        <h2>拍摄前 30 秒检查清单</h2>
        <ul class="checklist">
          <li>手机存储和电量够；镜头擦干净。</li>
          <li>要拍的区域灯打开、窗帘拉开。</li>
          <li>想好走位：起点 → 绕一圈 → 回起点；先拍地面，再抬起来拍墙和顶。</li>
          <li>每个区域单独拍一条视频；不要一条视频里从一楼一路拍到二楼又出门。</li>
          <li>二楼默认按层高 2.55 m 抬高，旋转楼梯按一楼地面起步；拍的时候记一下楼梯口/挑空的大致位置，拼装时用得上。</li>
        </ul>
      </section>
      <section class="card guide-card guide-full">
        <h2>建完之后怎么拼</h2>
        <ol>
          <li>项目里依次添加「一楼客厅」「二楼客厅」「旋转楼梯」三条视频，分区类型选对。</li>
          <li>每个分区完成后，在项目右侧微调 <b>X / Y / Z（米）和朝向（度）</b>。二楼客厅默认 Z = 层高（2.55 m），通常先靠这个对齐上下层。</li>
          <li>用挑空位置、楼梯出口和墙角作为参照：比如让旋转楼梯顶部正好落在二楼挑空洞口旁。</li>
          <li>满意后点「生成整体 GLB」，可下载单个合并模型；在 Blender 里继续精修也可以打开各分区的 <code>.blend</code>。</li>
        </ol>
      </section>
    </div>
  </div>`;
}

// ------------------------------------------------------------------ boot
async function boot() {
  await Promise.allSettled([loadMeta(), checkHealth()]);
  window.addEventListener('hashchange', () => render());
  setInterval(checkHealth, 30000);
  await render();
  window.__studio3dReady = true;
}

boot();
