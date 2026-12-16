/* Memo Web (cliente leve, sem build). Toda informação vinda do servidor é escapada antes de renderizar. */
"use strict";

const API = "/api/v1";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const view = () => $("#view");
const state = { token: localStorage.getItem("memo.token"), me: null, timers: [] };

const STATUS = {
  na_fila: ["Na fila", ""], transcrevendo: ["Transcrevendo", "warn"], analisando: ["Analisando conteúdo", "warn"],
  atualizando_memoria: ["Atualizando memória", "warn"], concluido: ["Concluído", "ok"], falha: ["Falha", "err"],
  aguardando_sincronizacao: ["Aguardando sincronização", "warn"], enviando: ["Enviando", "warn"],
};
const TASK_STATUS = {
  aguardando_confirmacao: "Aguardando confirmação", pendente: "Pendente", em_andamento: "Em andamento",
  aguardando_terceiros: "Aguardando terceiros", concluida: "Concluída", cancelada: "Cancelada", descartada: "Descartada",
};
const MODES = { reuniao: "Reunião", aula: "Aula", palestra: "Palestra", entrevista: "Entrevista", conversa: "Conversa",
  treinamento: "Treinamento", nota_rapida: "Nota rápida" };
const FUNCTIONS = { transcription: "Transcrição", analysis: "Resumo e atividades", agent: "Agente (chat)", embedding: "Pesquisa semântica (embeddings)" };
const CAPS = { chat: "Chat / texto", transcription: "Transcrição", embedding: "Embeddings" };
const PROCESSING = ["na_fila", "transcrevendo", "analisando", "atualizando_memoria"];
const MODE_ICON = { reuniao: "users", aula: "book", palestra: "mic", entrevista: "chat", conversa: "chat", treinamento: "cap", nota_rapida: "pencil" };
const MODE_COLOR = { reuniao: "#CFFF3E", aula: "#6FB7FF", palestra: "#B79CFF", entrevista: "#FFB36B", conversa: "#FF8FB1", treinamento: "#FFD866", nota_rapida: "#9BA3AF" };
const icon = (n) => `<svg class="ico" aria-hidden="true"><use href="#i-${n}"/></svg>`;
const avatar = (mode) => `<span class="av ${esc(mode)}">${icon(MODE_ICON[mode] || "wave")}</span>`;
const currentMode = () => $("input[name=r-mode]:checked")?.value || "reuniao";

// ------------------------------------------------------------------ utilidades
function toast(msg) {
  const t = $("#toast"); t.textContent = msg; t.classList.add("show");
  clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.remove("show"), 3500);
}
function fmtTs(sec) {
  const s = Math.max(0, Math.floor(sec || 0));
  return [Math.floor(s / 3600), Math.floor((s % 3600) / 60), s % 60].map((n) => String(n).padStart(2, "0")).join(":");
}
const fmtDate = (iso) => new Date(iso).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
const fmtDay = (d) => d ? new Date(d + "T12:00:00").toLocaleDateString("pt-BR", { weekday: "short", day: "2-digit", month: "2-digit" }) : "";
const badge = (st) => { const [l, c] = STATUS[st] || [st, ""]; return `<span class="badge ${c}">${esc(l)}</span>`; };
function md(text) { // markdown mínimo e seguro (escapa primeiro)
  const lines = esc(text).split(/\r?\n/); let out = "", inList = false;
  for (const raw of lines) {
    const l = raw.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    if (/^\s*[-*] /.test(l)) { if (!inList) { out += "<ul>"; inList = true; } out += `<li>${l.replace(/^\s*[-*] /, "")}</li>`; continue; }
    if (inList) { out += "</ul>"; inList = false; }
    if (/^#{1,4} /.test(l)) out += `<h3>${l.replace(/^#+ /, "")}</h3>`; else if (l.trim()) out += `<p>${l}</p>`;
  }
  return `<div class="prose">${out}${inList ? "</ul>" : ""}</div>`;
}
function clearTimers() { state.timers.forEach(clearInterval); state.timers = []; }

async function api(path, opts = {}) {
  const headers = { ...(opts.headers || {}) };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  let body = opts.body;
  if (body && !(body instanceof FormData) && !(body instanceof URLSearchParams)) {
    headers["Content-Type"] = "application/json"; body = JSON.stringify(body);
  }
  const res = await fetch(API + path, { method: opts.method || (body ? "POST" : "GET"), headers, body });
  if (res.status === 401 && path !== "/auth/login") { logout(); throw new Error("Sessão expirada"); }
  if (res.status === 204) return null;
  const data = res.headers.get("content-type")?.includes("json") ? await res.json() : await res.text();
  if (!res.ok) {
    const d = data?.detail; const msg = Array.isArray(d) ? d.map((e) => e.msg).join("; ") : d || `Erro ${res.status}`;
    throw new Error(msg);
  }
  return data;
}
async function download(path, filename) {
  const res = await fetch(API + path, { headers: { Authorization: `Bearer ${state.token}` } });
  if (!res.ok) return toast("Falha ao exportar");
  const url = URL.createObjectURL(await res.blob());
  const a = Object.assign(document.createElement("a"), { href: url, download: filename }); a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
function guard(fn) { return async (...a) => { try { await fn(...a); } catch (e) { toast(e.message); } }; }

// ------------------------------------------------------------------ fila offline (IndexedDB)
const idb = {
  db: null,
  async open() {
    if (this.db) return this.db;
    this.db = await new Promise((ok, fail) => {
      const r = indexedDB.open("memo", 1);
      r.onupgradeneeded = () => r.result.createObjectStore("pending", { keyPath: "client_id" });
      r.onsuccess = () => ok(r.result); r.onerror = () => fail(r.error);
    });
    return this.db;
  },
  async tx(mode, fn) {
    const db = await this.open();
    return new Promise((ok, fail) => {
      const t = db.transaction("pending", mode); const req = fn(t.objectStore("pending"));
      t.oncomplete = () => ok(req?.result); t.onerror = () => fail(t.error);
    });
  },
  put: (item) => idb.tx("readwrite", (s) => s.put(item)),
  all: () => idb.tx("readonly", (s) => s.getAll()),
  del: (id) => idb.tx("readwrite", (s) => s.delete(id)),
};
let syncing = false;
async function syncPending() {
  if (syncing || !state.token || !navigator.onLine) return;
  syncing = true;
  try {
    for (const item of await idb.all()) {
      const fd = new FormData();
      fd.append("file", item.blob, item.filename);
      for (const [k, v] of Object.entries(item.meta)) fd.append(k, v);
      fd.append("client_id", item.client_id);
      try { const rec = await api("/recordings", { body: fd }); await idb.del(item.client_id); toast(`Gravação sincronizada: ${rec.title}`); }
      catch (e) { if (!/fetch|network/i.test(e.message)) { toast(`Falha ao enviar gravação: ${e.message}`); } break; }
    }
  } finally { syncing = false; }
}
window.addEventListener("online", syncPending);

// ------------------------------------------------------------------ autenticação
function showAuth() {
  $("#shell").hidden = true; $("#auth").hidden = false;
  let register = false;
  const form = $("#auth-form");
  $("#auth-toggle").onclick = () => {
    register = !register; $("#name-field").hidden = !register;
    $("#auth-title").textContent = register ? "Criar sua conta" : "Entrar no Memo";
    $("#auth-submit").textContent = register ? "Criar conta" : "Entrar";
    $("#auth-toggle").textContent = register ? "Já tenho conta. Entrar" : "Não tem conta? Criar conta";
  };
  form.onsubmit = async (e) => {
    e.preventDefault(); $("#auth-error").textContent = "";
    const f = new FormData(form);
    try {
      const r = register
        ? await api("/auth/register", { body: { email: f.get("email"), password: f.get("password"), full_name: f.get("full_name") } })
        : await api("/auth/login", { body: new URLSearchParams({ username: f.get("email"), password: f.get("password") }) });
      state.token = r.access_token; localStorage.setItem("memo.token", r.access_token); form.reset(); boot();
    } catch (err) { $("#auth-error").textContent = err.message; }
  };
}
function logout() { state.token = null; state.me = null; localStorage.removeItem("memo.token"); clearTimers(); showAuth(); }

async function boot() {
  if (!state.token) return showAuth();
  try { state.me = await api("/me"); } catch { return; }
  applyTheme(localStorage.getItem("memo.theme") || "dark");
  $("#auth").hidden = true; $("#shell").hidden = false;
  $("#nav-record").onclick = () => (location.hash = "#/gravar");
  window.onhashchange = route; route(); syncPending();
  setInterval(syncPending, 30000);
  setInterval(checkReminders, 60000); checkReminders();
}
function applyTheme(t) { document.documentElement.dataset.theme = t; }
applyTheme(localStorage.getItem("memo.theme") || "dark");

async function checkReminders() {
  if (!state.token) return;
  try {
    for (const r of await api("/reminders/due", { method: "POST" })) {
      if (window.Notification && Notification.permission === "granted") new Notification("Memo", { body: r.title, icon: "/static/memo-symbol.svg" });
      else toast(`Lembrete: ${r.title}`);
    }
  } catch { /* silencioso */ }
}

// ------------------------------------------------------------------ roteamento
const ROUTES = [
  [/^#\/?$/, "home", renderHome], [/^#\/memo$/, "memo", renderChat], [/^#\/gravacoes$/, "gravacoes", renderRecordings],
  [/^#\/g\/([\w-]+)/, "gravacoes", renderDetail], [/^#\/gravar$/, "gravacoes", renderRecorder],
  [/^#\/atividades$/, "atividades", renderTasks], [/^#\/ia$/, "ia", renderAI], [/^#\/consumo$/, "consumo", renderUsage],
  [/^#\/config$/, "config", renderConfig],
];
function route() {
  if (recorder.active && !location.hash.startsWith("#/gravar")) {
    if (!confirm("Há uma gravação em andamento. Sair desta tela não interrompe a gravação, mas você perderá os controles. Continuar?")) { location.hash = "#/gravar"; return; }
  }
  clearTimers();
  const h = location.hash || "#/";
  for (const [re, nav, fn] of ROUTES) {
    const m = h.match(re);
    if (m) {
      $$(".sidebar a").forEach((a) => a.classList.toggle("active", a.dataset.nav === nav));
      view().innerHTML = '<div class="skeleton" style="width:40%"></div><div class="skeleton"></div><div class="skeleton" style="width:70%"></div>';
      guard(fn)(...m.slice(1)); view().focus(); return;
    }
  }
  location.hash = "#/";
}

// ------------------------------------------------------------------ início
async function renderHome() {
  const [tasks, recs, conns] = await Promise.all([api("/tasks?open_only=true"), api("/recordings?limit=6"), api("/ai/connections")]);
  const p = state.me.profile; const hour = new Date().getHours();
  const greet = hour < 12 ? "Bom dia" : hour < 18 ? "Boa tarde" : "Boa noite";
  const first = (p.full_name || "").split(" ")[0];
  const today = new Date().toISOString().slice(0, 10);
  const toConfirm = tasks.filter((t) => t.status === "aguardando_confirmacao");
  const active = tasks.filter((t) => t.status !== "aguardando_confirmacao");
  const dueToday = active.filter((t) => t.due_date === today);
  const overdue = tasks.filter((t) => t.overdue);
  const line = active.length
    ? `Você tem ${active.length} atividade${active.length > 1 ? "s" : ""} em aberto${dueToday.length ? `, ${dueToday.length} para hoje` : ""}.`
    : "Nada pendente por aqui. Que tal gravar a próxima reunião?";
  view().innerHTML = `
    <section class="hero">
      <span class="chip"><b>${esc(new Date().toLocaleDateString("pt-BR", { weekday: "long" }))}</b>${esc(new Date().toLocaleDateString("pt-BR", { day: "2-digit", month: "long" }))}</span>
      <h1>${esc(greet)}${first ? `, <span class="accent">${esc(first)}</span>` : ""}.</h1>
      <p>${esc(line)}</p>
      <form class="ask" id="ask"><input name="q" placeholder="Pergunte ao Memo… o que ficou pendente para mim?" aria-label="Pergunte ao Memo"><button class="btn primary">Perguntar ${icon("arrow")}</button></form>
      <div class="stats">
        <a class="stat" href="#/atividades"><span class="num">${active.length}</span><span class="lbl">em aberto</span></a>
        <a class="stat ${toConfirm.length ? "good" : ""}" href="#/atividades"><span class="num">${toConfirm.length}</span><span class="lbl">para confirmar</span></a>
        <a class="stat ${overdue.length ? "alert" : ""}" href="#/atividades"><span class="num">${overdue.length}</span><span class="lbl">atrasadas</span></a>
        <a class="stat" href="#/gravacoes"><span class="num">${recs.length}</span><span class="lbl">gravações recentes</span></a>
      </div>
    </section>
    ${conns.length ? "" : `<div class="setup">${icon("cpu")}<div style="flex:1"><strong>Conecte sua IA para começar</strong><p>O Memo usa as suas próprias chaves (BYOK). Cadastre uma conexão para transcrição e outra para análise.</p></div><a class="btn brand" href="#/ia">Abrir Central de IA</a></div>`}
    <div class="grid two">
      <section class="card"><div class="card-head"><h2>Para confirmar</h2><a href="#/atividades">Ver todas</a></div>
        ${toConfirm.length ? `<ul class="list">${toConfirm.slice(0, 5).map(taskLine).join("")}</ul>` : '<p class="muted">Nada esperando sua confirmação.</p>'}</section>
      <section class="card"><div class="card-head"><h2>Prioridades</h2><a href="#/atividades">Ver todas</a></div>
        ${active.length ? `<ul class="list">${active.slice(0, 6).map(taskLine).join("")}</ul>` : '<p class="muted">Nenhuma atividade em aberto.</p>'}</section>
      <section class="card" style="grid-column:1/-1"><div class="card-head"><h2>Gravações recentes</h2><a href="#/gravacoes">Ver todas</a></div>
        ${recs.length ? `<ul class="list">${recs.map(recLine).join("")}</ul>` : `<div class="empty"><img class="mascot" src="/static/memo-mascot.svg" alt="" width="96" height="96"><strong>Nenhuma gravação ainda</strong>Estou de ouvidos abertos. Toque no microfone para gravar sua primeira reunião.</div>`}</section>
    </div>`;
  $("#ask").onsubmit = (e) => { e.preventDefault(); const q = new FormData(e.target).get("q"); if (q) { sessionStorage.setItem("memo.ask", q); location.hash = "#/memo"; } };
  bindTaskActions(renderHome);
}
const recLine = (r) => `<li><a class="item" href="#/g/${esc(r.id)}">${avatar(r.mode)}<span class="body"><span class="title">${esc(r.title)}</span>
  <span class="meta">${MODES[r.mode] || esc(r.mode)} · ${fmtDate(r.recorded_at)} · ${fmtTs(r.duration_seconds)}</span></span>
  <span class="side">${r.pending_tasks ? `<span class="badge ok">${r.pending_tasks} a confirmar</span>` : ""}${badge(r.status)}</span></a></li>`;
function taskLine(t) {
  const src = t.recording_id ? `<a href="#/g/${esc(t.recording_id)}?t=${t.source_seconds ?? 0}" title="Ouvir o trecho">${icon("play")} ${esc(t.recording_title || "gravação")}${t.source_seconds != null ? " · " + fmtTs(t.source_seconds) : ""}</a>` : "";
  const due = t.due_date ? `<span class="badge ${t.overdue ? "err" : "plain"}">${t.overdue ? "Atrasada · " : ""}${fmtDay(t.due_date)}</span>` : "";
  const confirm = t.status === "aguardando_confirmacao";
  const actions = confirm
    ? `<button class="btn sm primary" data-confirm="${esc(t.id)}">Confirmar</button><button class="btn sm" data-discard="${esc(t.id)}">Descartar</button>`
    : (["pendente", "em_andamento"].includes(t.status) ? `<button class="btn sm" data-done="${esc(t.id)}">Concluir</button>` : "");
  return `<li class="item"><span class="av task ${confirm ? "confirm" : esc(t.priority)}">${icon(confirm ? "flag" : "check")}</span>
    <div class="body"><div class="row between"><span class="title">${esc(t.title)}</span><span class="side">${due}<span class="badge plain">${esc(t.priority)}</span></span></div>
    <div class="meta">${t.owner ? "Responsável: " + esc(t.owner) + " · " : ""}${t.confidence ? "Confiança " + esc(t.confidence) + " · " : ""}${src}</div>
    ${t.source_quote ? `<div class="quote">“${esc(t.source_quote)}”</div>` : ""}
    <div class="row" style="margin-top:4px">${actions}</div></div></li>`;
}
function bindTaskActions(rerender) {
  $$("[data-confirm]").forEach((b) => (b.onclick = guard(async () => { await api(`/tasks/${b.dataset.confirm}/confirm`, { method: "POST" }); toast("Atividade confirmada"); rerender(); })));
  $$("[data-discard]").forEach((b) => (b.onclick = guard(async () => { await api(`/tasks/${b.dataset.discard}/discard`, { method: "POST" }); toast("Atividade descartada"); rerender(); })));
  $$("[data-done]").forEach((b) => (b.onclick = guard(async () => { await api(`/tasks/${b.dataset.done}`, { method: "PATCH", body: { status: "concluida" } }); toast("Atividade concluída"); rerender(); })));
}

// ------------------------------------------------------------------ gravador
const recorder = { active: false };
function pickMime() {
  for (const m of ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus", "audio/webm"]) if (window.MediaRecorder && MediaRecorder.isTypeSupported(m)) return m;
  return "";
}
async function renderRecorder() {
  if (recorder.active) return drawRecorderUI();
  const pending = await idb.all().catch(() => []);
  view().innerHTML = `
    <div class="page-head"><div><div class="eyebrow">Captura</div><h1>Nova gravação</h1></div></div>
    <div class="grid two">
      <section class="card recorder stack">
        <label style="text-align:left">Título (opcional)<input id="r-title" placeholder="Ex.: Reunião de integração"></label>
        <div class="modes" role="radiogroup" aria-label="Tipo de gravação">${Object.entries(MODES).map(([k, v], i) => `<label><input type="radio" name="r-mode" value="${k}" ${i ? "" : "checked"}><span><i style="background:${MODE_COLOR[k]}"></i>${v}</span></label>`).join("")}</div>
        <div><button class="big-btn" id="r-start" aria-label="Iniciar gravação">Gravar</button></div>
        <p class="muted" style="font-size:13px">Grave apenas com o conhecimento dos participantes. O indicador de gravação fica visível durante toda a captura.</p>
      </section>
      <section class="card stack">
        <h2>Importar arquivo</h2><p class="muted">Áudio ou vídeo (até 200 MB).</p>
        <input type="file" id="r-file" accept="audio/*,video/*">
        <button class="btn" id="r-upload">Enviar arquivo</button>
        ${pending.length ? `<h2>Aguardando sincronização</h2><ul class="list">${pending.map((p) => `<li class="row between">${esc(p.meta.title || p.filename)} ${badge("aguardando_sincronizacao")}</li>`).join("")}</ul><button class="btn" id="r-sync">Sincronizar agora</button>` : ""}
      </section>
    </div>`;
  $("#r-start").onclick = guard(startRecording);
  $("#r-upload").onclick = guard(async () => {
    const f = $("#r-file").files[0]; if (!f) return toast("Escolha um arquivo");
    const meta = { title: $("#r-title").value || f.name.replace(/\.[^.]+$/, ""), mode: currentMode(), recorded_at: new Date(f.lastModified || Date.now()).toISOString(), duration_seconds: "0", markers: "[]" };
    await queueUpload(f, f.name, meta);
  });
  $("#r-sync")?.addEventListener("click", syncPending);
}
async function queueUpload(blob, filename, meta) {
  const client_id = crypto.randomUUID();
  await idb.put({ client_id, blob, filename, meta });
  toast("Gravação salva no dispositivo. Enviando…");
  await syncPending();
  const still = (await idb.all()).some((p) => p.client_id === client_id);
  location.hash = still ? "#/gravar" : "#/gravacoes";
  if (still) renderRecorder();
}
async function startRecording() {
  if (!navigator.mediaDevices?.getUserMedia) throw new Error("Este navegador não permite gravação de áudio");
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
  const mime = pickMime();
  const mr = new MediaRecorder(stream, { ...(mime ? { mimeType: mime } : {}), audioBitsPerSecond: 32000 });
  const ctx = new AudioContext(); const analyser = ctx.createAnalyser(); analyser.fftSize = 1024;
  ctx.createMediaStreamSource(stream).connect(analyser);
  Object.assign(recorder, { active: true, paused: false, stream, mr, ctx, analyser, chunks: [], markers: [], elapsed: 0, last: performance.now(),
    title: $("#r-title").value, mode: currentMode(), startedAt: new Date() });
  mr.ondataavailable = (e) => e.data.size && recorder.chunks.push(e.data);
  mr.start(1000);
  try { recorder.wake = await navigator.wakeLock?.request("screen"); } catch { /* opcional */ }
  window.onbeforeunload = () => "Gravação em andamento";
  drawRecorderUI();
}
function elapsed() { return recorder.elapsed + (recorder.paused ? 0 : (performance.now() - recorder.last) / 1000); }
function drawRecorderUI() {
  view().innerHTML = `
    <div class="page-head"><h1><span class="rec-dot"></span>Gravando</h1><span class="badge live" id="rec-state">REC</span></div>
    <section class="card recorder">
      <div class="muted">${esc(recorder.title || MODES[recorder.mode])}</div>
      <div class="timer" id="rec-timer">00:00:00</div>
      <canvas class="wave" id="rec-wave" width="900" height="96" aria-hidden="true"></canvas>
      <div class="row rec-controls" style="justify-content:center;margin-top:18px">
        <button class="btn" id="rec-pause">Pausar</button>
        <button class="btn" id="rec-mark">Marcar momento</button>
        <button class="btn" id="rec-note">Anotação</button>
        <button class="btn danger solid" id="rec-stop">Finalizar</button>
      </div>
      <p class="muted" id="rec-info" style="font-size:13px;margin-top:12px"></p>
      <ul class="list" id="rec-markers" style="text-align:left"></ul>
    </section>`;
  const canvas = $("#rec-wave"); const g = canvas.getContext("2d"); const buf = new Uint8Array(recorder.analyser.fftSize);
  const accent = getComputedStyle(document.documentElement).getPropertyValue("--brand-ink");
  const draw = () => {
    if (!recorder.active || !document.body.contains(canvas)) return;
    recorder.analyser.getByteTimeDomainData(buf);
    g.clearRect(0, 0, canvas.width, canvas.height); g.strokeStyle = accent; g.lineWidth = 2; g.beginPath();
    for (let i = 0; i < buf.length; i++) { const x = (i / buf.length) * canvas.width; const y = (buf[i] / 255) * canvas.height; i ? g.lineTo(x, y) : g.moveTo(x, y); }
    g.stroke(); requestAnimationFrame(draw);
  };
  draw();
  const tick = () => {
    $("#rec-timer") && ($("#rec-timer").textContent = fmtTs(elapsed()));
    const bytes = recorder.chunks.reduce((s, c) => s + c.size, 0);
    $("#rec-info") && ($("#rec-info").textContent = `${(bytes / 1048576).toFixed(1)} MB capturados · salvo no dispositivo ao finalizar · ${navigator.onLine ? "online" : "offline — sincroniza depois"}`);
  };
  tick(); state.timers.push(setInterval(tick, 500));
  const renderMarkers = () => ($("#rec-markers").innerHTML = recorder.markers.map((m) => `<li><span class="mono">${fmtTs(m.at)}</span> ${esc(m.note || "Momento importante")}</li>`).join(""));
  renderMarkers();
  $("#rec-pause").onclick = () => {
    if (recorder.paused) { recorder.mr.resume(); recorder.last = performance.now(); recorder.paused = false; $("#rec-pause").textContent = "Pausar"; $("#rec-state").textContent = "REC"; }
    else { recorder.mr.pause(); recorder.elapsed = elapsed(); recorder.paused = true; $("#rec-pause").textContent = "Retomar"; $("#rec-state").textContent = "PAUSADO"; }
  };
  $("#rec-mark").onclick = () => { recorder.markers.push({ at: elapsed(), note: "" }); renderMarkers(); toast("Momento marcado"); };
  $("#rec-note").onclick = () => { const at = elapsed(); const note = prompt("Anotação:"); if (note) { recorder.markers.push({ at, note }); renderMarkers(); } };
  $("#rec-stop").onclick = guard(stopRecording);
}
async function stopRecording() {
  const r = recorder; const duration = elapsed();
  await new Promise((ok) => { r.mr.onstop = ok; r.mr.stop(); });
  r.stream.getTracks().forEach((t) => t.stop()); r.ctx.close(); r.wake?.release?.();
  r.active = false; window.onbeforeunload = null;
  const type = (r.mr.mimeType || "audio/webm").split(";")[0];
  const blob = new Blob(r.chunks, { type });
  const ext = type.includes("mp4") ? "m4a" : type.includes("ogg") ? "ogg" : "webm";
  await queueUpload(blob, `gravacao.${ext}`, { title: r.title, mode: r.mode, recorded_at: r.startedAt.toISOString(),
    duration_seconds: String(Math.round(duration)), markers: JSON.stringify(r.markers) });
}

// ------------------------------------------------------------------ gravações
async function renderRecordings() {
  const [recs, pending] = await Promise.all([api("/recordings"), idb.all().catch(() => [])]);
  view().innerHTML = `
    <div class="page-head"><div><div class="eyebrow">Biblioteca</div><h1>Gravações</h1></div><div class="row"><input id="rq" placeholder="Buscar por título" style="width:220px"><a class="btn primary" href="#/gravar">${icon("mic")} Nova gravação</a></div></div>
    <section class="card">${recs.length || pending.length ? `<ul class="list" id="rl">
      ${pending.map((p) => `<li class="row between">${esc(p.meta.title || p.filename)} ${badge("aguardando_sincronizacao")}</li>`).join("")}
      ${recs.map((r) => recLine(r).replace("<li>", `<li data-title="${esc(r.title.toLowerCase())}">`)).join("")}</ul>`
      : '<div class="empty"><img class="mascot" src="/static/memo-mascot.svg" alt="" width="96" height="96"><strong>Nenhuma gravação ainda</strong>Toque em “Nova gravação” para começar.</div>'}</section>`;
  $("#rq").oninput = (e) => $$("#rl li[data-title]").forEach((li) => (li.hidden = !li.dataset.title.includes(e.target.value.toLowerCase())));
  if (recs.some((r) => PROCESSING.includes(r.status))) state.timers.push(setInterval(() => location.hash === "#/gravacoes" && renderRecordings(), 4000));
}

async function renderDetail(id) {
  const d = await api(`/recordings/${id}`);
  const seek = Number(new URLSearchParams(location.hash.split("?")[1]).get("t") || NaN);
  const speakers = [...new Set(d.segments.map((s) => s.speaker).filter(Boolean))];
  const nameOf = (s) => (s ? d.speaker_names[s] || s : "");
  const s = d.summary || {};
  view().innerHTML = `
    <div class="page-head"><div><h1>${esc(d.title)}</h1><div class="row muted" style="font-size:13px">${MODES[d.mode] || ""} · ${fmtDate(d.recorded_at)} · ${fmtTs(d.duration_seconds)} ${badge(d.status)}</div></div>
      <div class="row"><select id="exp"><option value="">Exportar…</option><option value="md">Markdown</option><option value="txt">TXT</option><option value="srt">SRT</option><option value="vtt">VTT</option><option value="json">JSON</option></select>
      <button class="btn" id="reproc">Reprocessar</button><button class="btn danger" id="del">Excluir</button></div></div>
    ${d.status === "falha" ? `<div class="card" style="border-color:var(--danger);margin-bottom:16px"><strong>Falha no processamento</strong><p class="muted">${esc(d.error)}</p><button class="btn" id="retry">Tentar novamente</button></div>` : ""}
    ${PROCESSING.includes(d.status) ? `<div class="card" style="margin-bottom:16px">${badge(d.status)} <span class="muted">O Memo está processando esta gravação. A página atualiza sozinha.</span></div>` : ""}
    <div class="card" style="margin-bottom:16px"><audio id="player" controls preload="metadata"></audio></div>
    <div class="detail">
      <section class="card"><div class="row between"><h2>Transcrição</h2>${speakers.length ? '<button class="btn sm" id="names">Nomear participantes</button>' : ""}</div>
        <input id="tq" placeholder="Pesquisar na transcrição" style="margin:8px 0">
        <div class="transcript" id="tr">${d.segments.length ? d.segments.map((g, i) => `<div class="seg" data-i="${i}" data-start="${g.start}"><span class="ts">${fmtTs(g.start)}</span><span>${g.speaker ? `<span class="spk">${esc(nameOf(g.speaker))}:</span>` : ""}${esc(g.text)}</span></div>`).join("") : '<p class="muted">Transcrição ainda não disponível.</p>'}</div></section>
      <section class="card"><div class="tabs" role="tablist">
          <button class="active" data-tab="resumo">Resumo</button><button data-tab="ativ">Atividades (${d.tasks.length})</button>
          <button data-tab="dec">Decisões</button><button data-tab="marc">Marcadores</button><button data-tab="chat">Perguntar</button></div>
        <div data-pane="resumo">${d.summary ? `${md(s.summary || "")}${(s.key_points || []).length ? `<h3>Pontos-chave</h3><ul>${s.key_points.map((k) => `<li>${esc(k)}</li>`).join("")}</ul>` : ""}${(s.open_questions || []).length ? `<h3>Questões em aberto</h3><ul>${s.open_questions.map((k) => `<li>${esc(k)}</li>`).join("")}</ul>` : ""}
          <p class="muted" style="font-size:12px">Versão ${d.summary_version} · ${esc(d.summary_model)}${d.summary_versions.length > 1 ? ` · <select id="ver">${d.summary_versions.map((v) => `<option value="${v.version}" ${v.version === d.summary_version ? "selected" : ""}>v${v.version} (${esc(v.template)}, ${esc(v.model)})</option>`).join("")}</select>` : ""}</p>` : '<p class="muted">Resumo ainda não disponível.</p>'}</div>
        <div data-pane="ativ" hidden>${d.tasks.length ? `<ul class="list">${d.tasks.filter((t) => t.status !== "descartada").map(taskLine).join("")}</ul>` : '<p class="muted">Nenhuma atividade identificada.</p>'}</div>
        <div data-pane="dec" hidden>${(s.decisions || []).length ? `<ul class="list">${s.decisions.map((x) => `<li>${x.seconds != null ? `<a href="#" data-seek="${x.seconds}" class="mono">${fmtTs(x.seconds)}</a> ` : ""}${esc(x.text)}</li>`).join("")}</ul>` : '<p class="muted">Nenhuma decisão identificada.</p>'}</div>
        <div data-pane="marc" hidden><ul class="list">${d.markers.map((m) => `<li><a href="#" data-seek="${m.at}" class="mono">${fmtTs(m.at)}</a> ${esc(m.note || "Momento importante")}</li>`).join("") || '<li class="muted">Nenhum marcador.</li>'}</ul>
          <form class="row" id="mk"><input name="note" placeholder="Anotação no ponto atual do áudio" style="flex:1"><button class="btn sm">Adicionar</button></form></div>
        <div data-pane="chat" hidden><form id="rc" class="stack"><textarea name="q" placeholder="Pergunte sobre esta gravação"></textarea><button class="btn primary">Perguntar</button></form><div id="rc-out" class="stack" style="margin-top:12px"></div></div>
      </section>
    </div>
    <dialog id="dlg"></dialog>`;

  const player = $("#player");
  api(`/recordings/${id}/media-token`, { method: "POST" }).then(({ token }) => {
    player.src = `${API}/recordings/${id}/audio?token=${encodeURIComponent(token)}`;
    if (!Number.isNaN(seek)) player.addEventListener("loadedmetadata", () => { player.currentTime = seek; }, { once: true });
  });
  const segs = $$(".seg");
  const goto = (t) => { player.currentTime = t; player.play().catch(() => {}); };
  segs.forEach((el) => (el.onclick = () => goto(Number(el.dataset.start))));
  $$("[data-seek]").forEach((a) => (a.onclick = (e) => { e.preventDefault(); goto(Number(a.dataset.seek)); }));
  player.ontimeupdate = () => {
    let cur = null; for (const el of segs) { if (Number(el.dataset.start) <= player.currentTime) cur = el; else break; }
    segs.forEach((el) => el.classList.toggle("current", el === cur));
  };
  if (!Number.isNaN(seek)) { const el = segs.filter((x) => Number(x.dataset.start) <= seek).pop(); el?.scrollIntoView({ block: "center" }); el?.classList.add("current"); }
  $("#tq").oninput = (e) => { const q = e.target.value.toLowerCase(); segs.forEach((el) => (el.hidden = q && !el.textContent.toLowerCase().includes(q))); };
  $$(".tabs button").forEach((b) => (b.onclick = () => { $$(".tabs button").forEach((x) => x.classList.toggle("active", x === b)); $$("[data-pane]").forEach((p) => (p.hidden = p.dataset.pane !== b.dataset.tab)); }));
  bindTaskActions(() => renderDetail(id));
  $("#exp").onchange = (e) => { if (e.target.value) download(`/recordings/${id}/export?format=${e.target.value}`, `${d.title}.${e.target.value}`); e.target.value = ""; };
  $("#del").onclick = guard(async () => {
    if (!confirm("Excluir definitivamente esta gravação, a transcrição, o resumo, as atividades e as memórias derivadas? Esta ação não pode ser desfeita.")) return;
    await api(`/recordings/${id}`, { method: "DELETE" }); toast("Gravação excluída"); location.hash = "#/gravacoes";
  });
  $("#retry")?.addEventListener("click", guard(async () => { await api(`/recordings/${id}/reprocess`, { body: { stages: d.transcript_text || d.segments.length ? ["analysis"] : ["transcription"] } }); renderDetail(id); }));
  $("#reproc").onclick = () => {
    const dlg = $("#dlg");
    dlg.innerHTML = `<form method="dialog" class="stack" id="rp"><h2>Reprocessar</h2><p class="muted">Etapas concluídas não chamam a API novamente, a menos que você as selecione.</p>
      <label class="row"><input type="checkbox" name="s" value="transcription" style="width:auto"> Refazer transcrição (refaz todas as etapas seguintes)</label>
      <label class="row"><input type="checkbox" name="s" value="analysis" style="width:auto" checked> Gerar novo resumo e extrair atividades</label>
      <label class="row"><input type="checkbox" name="s" value="memory" style="width:auto"> Reindexar memória</label>
      <label>Modelo de resumo<select name="template">${Object.entries(MODES).map(([k, v]) => `<option value="${k}" ${k === d.mode ? "selected" : ""}>${v}</option>`).join("")}</select></label>
      <div class="row"><button class="btn primary" value="ok">Reprocessar</button><button class="btn" value="cancel">Cancelar</button></div></form>`;
    dlg.showModal();
    dlg.onclose = guard(async () => {
      if (dlg.returnValue !== "ok") return;
      const f = new FormData($("#rp")); const stages = f.getAll("s"); if (!stages.length) return;
      await api(`/recordings/${id}/reprocess`, { body: { stages, template: f.get("template") } }); toast("Reprocessamento iniciado"); renderDetail(id);
    });
  };
  $("#names")?.addEventListener("click", () => {
    const dlg = $("#dlg");
    dlg.innerHTML = `<form method="dialog" class="stack" id="nm"><h2>Nomear participantes</h2>${speakers.map((sp) => `<label>${esc(sp)}<input name="${esc(sp)}" value="${esc(d.speaker_names[sp] || "")}"></label>`).join("")}
      <div class="row"><button class="btn primary" value="ok">Salvar</button><button class="btn" value="cancel">Cancelar</button></div></form>`;
    dlg.showModal();
    dlg.onclose = guard(async () => {
      if (dlg.returnValue !== "ok") return;
      await api(`/recordings/${id}`, { method: "PATCH", body: { speaker_names: Object.fromEntries(new FormData($("#nm"))) } });
      toast("Nomes salvos. Reindexe a memória para atualizar as buscas."); renderDetail(id);
    });
  });
  $("#ver")?.addEventListener("change", guard(async (e) => {
    const v = await api(`/recordings/${id}/summaries/${e.target.value}`);
    $("[data-pane=resumo] .prose").outerHTML = md(v.content.summary || "");
  }));
  $("#mk").onsubmit = guard(async (e) => { e.preventDefault(); await api(`/recordings/${id}/markers`, { body: { at: player.currentTime || 0, note: new FormData(e.target).get("note") } }); renderDetail(id); });
  let convId = null;
  $("#rc").onsubmit = guard(async (e) => {
    e.preventDefault(); const q = new FormData(e.target).get("q"); if (!q) return;
    const out = $("#rc-out"); out.insertAdjacentHTML("beforeend", `<div class="msg user">${esc(q)}</div><div class="msg assistant muted" id="rc-wait">Consultando a gravação…</div>`); e.target.reset();
    try { const r = await api("/agent/chat", { body: { message: q, recording_id: id, conversation_id: convId } }); convId = r.conversation_id; $("#rc-wait").outerHTML = answerHTML(r); bindSources(); }
    catch (err) { $("#rc-wait").textContent = err.message; $("#rc-wait").removeAttribute("id"); }
  });
  if (PROCESSING.includes(d.status)) state.timers.push(setInterval(async () => { const x = await api(`/recordings/${id}`); if (!PROCESSING.includes(x.status)) renderDetail(id); }, 4000));
}

// ------------------------------------------------------------------ atividades
async function renderTasks() {
  const filter = sessionStorage.getItem("memo.taskFilter") || "abertas";
  const q = { abertas: "/tasks?open_only=true", confirmar: "/tasks?status=aguardando_confirmacao", concluidas: "/tasks?status=concluida,cancelada", terceiros: "/tasks?scope=others" }[filter];
  const tasks = await api(q);
  view().innerHTML = `
    <div class="page-head"><div><div class="eyebrow">Produtividade</div><h1>Atividades</h1></div><button class="btn primary" id="nt">Nova atividade</button></div>
    <div class="tabs">${[["abertas", "Em aberto"], ["confirmar", "Aguardando confirmação"], ["concluidas", "Concluídas"], ["terceiros", "De terceiros"]].map(([k, l]) => `<button data-f="${k}" class="${k === filter ? "active" : ""}">${l}</button>`).join("")}</div>
    <section class="card">${tasks.length ? `<ul class="list">${tasks.map((t) => taskLine(t).replace('<div class="row">', `<div class="row"><select data-status="${esc(t.id)}" class="btn sm" style="width:auto">${Object.entries(TASK_STATUS).filter(([k]) => k !== "descartada").map(([k, v]) => `<option value="${k}" ${k === t.status ? "selected" : ""}>${v}</option>`).join("")}</select><input type="date" data-due="${esc(t.id)}" value="${esc(t.due_date || "")}" class="btn sm" style="width:auto">`)).join("")}</ul>` : '<div class="empty"><img class="mascot" src="/static/memo-mascot.svg" alt="" width="96" height="96"><strong>Tudo em dia</strong>Nenhuma atividade aqui.</div>'}</section>
    <dialog id="dlg"></dialog>`;
  $$("[data-f]").forEach((b) => (b.onclick = () => { sessionStorage.setItem("memo.taskFilter", b.dataset.f); renderTasks(); }));
  bindTaskActions(renderTasks);
  $$("[data-status]").forEach((s) => (s.onchange = guard(async () => { await api(`/tasks/${s.dataset.status}`, { method: "PATCH", body: { status: s.value } }); toast("Status atualizado"); renderTasks(); })));
  $$("[data-due]").forEach((i) => (i.onchange = guard(async () => { await api(`/tasks/${i.dataset.due}`, { method: "PATCH", body: i.value ? { due_date: i.value } : { clear_due_date: true } }); toast("Prazo atualizado"); })));
  $("#nt").onclick = () => {
    const dlg = $("#dlg");
    dlg.innerHTML = `<form method="dialog" class="stack" id="tf"><h2>Nova atividade</h2><label>Título<input name="title" required></label>
      <label>Descrição<textarea name="description"></textarea></label><div class="grid three"><label>Prazo<input type="date" name="due_date"></label>
      <label>Prioridade<select name="priority"><option value="alta">Alta</option><option value="media" selected>Média</option><option value="baixa">Baixa</option></select></label>
      <label>Projeto<input name="project"></label></div><div class="row"><button class="btn primary" value="ok">Criar</button><button class="btn" value="cancel" formnovalidate>Cancelar</button></div></form>`;
    dlg.showModal();
    dlg.onclose = guard(async () => {
      if (dlg.returnValue !== "ok") return;
      const f = Object.fromEntries(new FormData($("#tf"))); if (!f.due_date) delete f.due_date;
      await api("/tasks", { body: f }); toast("Atividade criada"); renderTasks();
    });
  };
}

// ------------------------------------------------------------------ chat
function answerHTML(r) {
  return `<div class="msg assistant">${esc(r.answer || r.content)}${(r.sources || []).length ? `<div class="sources">${r.sources.map((s) => s.recording_id ? `<a class="badge" href="#/g/${esc(s.recording_id)}?t=${s.seconds ?? 0}" title="${esc(s.excerpt)}">[${s.n}] ${esc(s.recording_title)} · ${esc(s.recorded_at)}${s.seconds != null ? " · " + fmtTs(s.seconds) : ""}</a>` : "").join("")}</div>` : ""}</div>`;
}
function bindSources() { /* links de fonte usam o roteador por hash */ }
async function renderChat() {
  const convs = await api("/agent/conversations");
  let convId = sessionStorage.getItem("memo.conv");
  view().innerHTML = `
    <div class="page-head"><h1>${esc(state.me.profile.agent_name || "Memo")}</h1><div class="row"><select id="cv"><option value="">Nova conversa</option>${convs.map((c) => `<option value="${esc(c.id)}">${esc(c.title)}</option>`).join("")}</select><button class="btn danger sm" id="cv-del" hidden>Excluir conversa</button></div></div>
    <section class="chat"><div class="messages" id="msgs"></div>
      <form class="composer" id="cf"><textarea name="q" placeholder="Pergunte… ex.: Quais compromissos assumi esta semana?" required></textarea><button class="btn primary">Enviar</button></form></section>`;
  const msgs = $("#msgs");
  const empty = () => (msgs.innerHTML = `<div class="empty" style="margin:auto 0;border:0"><img class="mascot" src="/static/memo-mascot.svg" alt="" width="120" height="120"><strong>Pergunte qualquer coisa</strong>Pergunte sobre suas reuniões, compromissos e decisões. As respostas citam as gravações de origem.<div class="suggest">${["O que preciso fazer hoje?", "O que ficou pendente para mim?", "Quais decisões foram tomadas recentemente?"].map((q) => `<button class="btn sm" data-q="${esc(q)}">${esc(q)}</button>`).join("")}</div></div>`,
    $$("[data-q]").forEach((b) => (b.onclick = () => send(b.dataset.q))));
  const load = guard(async (id) => {
    convId = id || null; id ? sessionStorage.setItem("memo.conv", id) : sessionStorage.removeItem("memo.conv");
    $("#cv").value = id || ""; $("#cv-del").hidden = !id;
    if (!id) return empty();
    const c = await api(`/agent/conversations/${id}`);
    msgs.innerHTML = c.messages.map((m) => (m.role === "user" ? `<div class="msg user">${esc(m.content)}</div>` : answerHTML(m))).join("");
    msgs.scrollTop = msgs.scrollHeight;
  });
  const send = guard(async (q) => {
    if (!convId) msgs.innerHTML = "";
    msgs.insertAdjacentHTML("beforeend", `<div class="msg user">${esc(q)}</div><div class="msg assistant muted" id="wait">Consultando suas memórias…</div>`);
    msgs.scrollTop = msgs.scrollHeight;
    try {
      const r = await api("/agent/chat", { body: { message: q, conversation_id: convId } });
      $("#wait").outerHTML = answerHTML(r); msgs.scrollTop = msgs.scrollHeight;
      if (!convId) { convId = r.conversation_id; sessionStorage.setItem("memo.conv", convId); $("#cv").insertAdjacentHTML("beforeend", `<option value="${esc(convId)}">${esc(q.slice(0, 80))}</option>`); $("#cv").value = convId; $("#cv-del").hidden = false; }
    } catch (e) { $("#wait").textContent = e.message; $("#wait").removeAttribute("id"); }
  });
  $("#cv").onchange = (e) => load(e.target.value);
  $("#cv-del").onclick = guard(async () => { if (!confirm("Excluir esta conversa?")) return; await api(`/agent/conversations/${convId}`, { method: "DELETE" }); sessionStorage.removeItem("memo.conv"); renderChat(); });
  $("#cf").onsubmit = (e) => { e.preventDefault(); const q = new FormData(e.target).get("q").trim(); e.target.reset(); if (q) send(q); };
  $("#cf textarea").onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#cf").requestSubmit(); } };
  await load(convs.some((c) => c.id === convId) ? convId : null);
  const ask = sessionStorage.getItem("memo.ask"); if (ask) { sessionStorage.removeItem("memo.ask"); load(null); send(ask); }
}

// ------------------------------------------------------------------ Central de IA
async function renderAI() {
  const [providers, conns, routing] = await Promise.all([api("/ai/providers"), api("/ai/connections"), api("/ai/routing")]);
  const P = Object.fromEntries(providers.map((p) => [p.key, p]));
  const byId = Object.fromEntries(conns.map((c) => [c.id, c]));
  const capOf = { transcription: "transcription", analysis: "chat", agent: "chat", embedding: "embedding" };
  view().innerHTML = `
    <div class="page-head"><div><div class="eyebrow">BYOK</div><h1>Central de IA</h1><p class="muted">Suas próprias chaves (BYOK), criptografadas no servidor. Nenhum modelo é fixado no código.</p></div><button class="btn primary" id="add">Nova conexão</button></div>
    <section class="card" style="margin-bottom:16px"><h2>Conexões</h2>${conns.length ? `<table><thead><tr><th>Nome</th><th>Provedor</th><th>Modelo</th><th>Funções</th><th>Status</th><th></th></tr></thead><tbody>
      ${conns.map((c) => `<tr><td>${esc(c.name)}${c.is_active ? "" : ' <span class="badge">inativa</span>'}<div class="muted mono">${esc(c.api_key_hint)}</div></td><td>${esc(P[c.provider]?.label || c.provider)}</td><td class="mono">${esc(c.model)}</td>
        <td>${c.capabilities.map((k) => `<span class="badge">${esc(CAPS[k] || k)}</span>`).join(" ")}</td>
        <td>${c.last_test_ok == null ? '<span class="badge">não testada</span>' : c.last_test_ok ? '<span class="badge ok">ok</span>' : `<span class="badge err" title="${esc(c.last_test_message)}">erro</span>`}</td>
        <td class="row"><button class="btn sm" data-test="${esc(c.id)}">Testar</button><button class="btn sm" data-edit="${esc(c.id)}">Editar</button><button class="btn sm danger" data-rm="${esc(c.id)}">Remover</button></td></tr>`).join("")}</tbody></table>`
      : '<div class="empty">Nenhuma conexão. Exemplos: Groq (transcrição Whisper), OpenAI, Anthropic Claude, Gemini, OpenRouter, Deepgram, Ollama.</div>'}</section>
    <section class="card"><h2>IA por funcionalidade</h2><p class="muted">Ordem de uso e fallback autorizado. Sem regra, o Memo usa as conexões compatíveis por prioridade.</p>
      <div class="grid two" style="margin-top:8px">${Object.entries(FUNCTIONS).map(([f, label]) => {
        const ids = routing[f] || []; const options = conns.filter((c) => c.capabilities.includes(capOf[f]) && !ids.includes(c.id));
        return `<div class="stack" style="gap:6px"><strong>${label}</strong>
          ${ids.length ? `<ol style="margin:0;padding-left:20px">${ids.map((id, i) => `<li class="row between">${esc(byId[id]?.name || "removida")} · <span class="mono muted">${esc(byId[id]?.model || "")}</span><span class="row">${i ? `<button class="btn sm" data-up="${f}:${i}">↑</button>` : ""}<button class="btn sm" data-del="${f}:${i}">×</button></span></li>`).join("")}</ol>` : '<span class="muted" style="font-size:13px">Automático (por prioridade)</span>'}
          ${options.length ? `<div class="row"><select data-addsel="${f}" style="flex:1">${options.map((c) => `<option value="${esc(c.id)}">${esc(c.name)} — ${esc(c.model)}</option>`).join("")}</select><button class="btn sm" data-add="${f}">Adicionar</button></div>` : ""}</div>`;
      }).join("")}</div></section>
    <dialog id="dlg"></dialog>`;
  const saveRouting = guard(async (f, ids) => { await api(`/ai/routing/${f}`, { method: "PUT", body: { connection_ids: ids } }); renderAI(); });
  $$("[data-add]").forEach((b) => (b.onclick = () => saveRouting(b.dataset.add, [...(routing[b.dataset.add] || []), $(`[data-addsel=${b.dataset.add}]`).value])));
  $$("[data-del]").forEach((b) => (b.onclick = () => { const [f, i] = b.dataset.del.split(":"); saveRouting(f, routing[f].filter((_, j) => j !== +i)); }));
  $$("[data-up]").forEach((b) => (b.onclick = () => { const [f, i] = b.dataset.up.split(":"); const a = [...routing[f]]; [a[i - 1], a[i]] = [a[i], a[i - 1]]; saveRouting(f, a); }));
  $$("[data-test]").forEach((b) => (b.onclick = guard(async () => { b.disabled = true; b.textContent = "Testando…"; const r = await api(`/ai/connections/${b.dataset.test}/test`, { method: "POST" }); toast(r.ok ? `Conexão ok: ${r.message}` : `Falhou: ${r.message}`); renderAI(); })));
  $$("[data-rm]").forEach((b) => (b.onclick = guard(async () => { if (!confirm("Remover esta conexão e sua credencial?")) return; await api(`/ai/connections/${b.dataset.rm}`, { method: "DELETE" }); renderAI(); })));
  $$("[data-edit]").forEach((b) => (b.onclick = () => connForm(providers, byId[b.dataset.edit])));
  $("#add").onclick = () => connForm(providers, null);
}
function connForm(providers, c) {
  const dlg = $("#dlg"); const avail = providers.filter((p) => p.available);
  const cur = c?.provider || "openai";
  dlg.innerHTML = `<form method="dialog" class="stack" id="cf"><h2>${c ? "Editar conexão" : "Nova conexão"}</h2>
    <div class="grid two"><label>Provedor<select name="provider">${avail.map((p) => `<option value="${p.key}" ${p.key === cur ? "selected" : ""}>${esc(p.label)}</option>`).join("")}</select></label>
    <label>Nome da conexão<input name="name" required value="${esc(c?.name || "")}"></label></div>
    <p class="muted" id="pnote" style="font-size:13px;margin:0"></p>
    <label>Base URL<input name="base_url" value="${esc(c?.base_url || "")}" placeholder="padrão do provedor"></label>
    <label>API Key<input name="api_key" type="password" autocomplete="off" placeholder="${c ? "deixe em branco para manter " + esc(c.api_key_hint) : ""}"></label>
    <div class="row" style="align-items:end"><label style="flex:1">Modelo<input name="model" required value="${esc(c?.model || "")}" list="mlist" placeholder="ex.: whisper-large-v3"></label>${c ? '<button type="button" class="btn sm" id="fetchm">Buscar modelos</button>' : ""}</div><datalist id="mlist"></datalist>
    <fieldset style="border:1px solid var(--border);border-radius:10px"><legend class="muted" style="font-size:13px">Funções habilitadas</legend><div class="row" id="caps"></div></fieldset>
    <details><summary class="muted">Avançado e preços</summary><div class="grid three" style="margin-top:8px">
      <label>Temperatura<input name="temperature" type="number" step="0.1" min="0" max="2" value="${c?.temperature ?? 0.2}"></label>
      <label>Máx. tokens<input name="max_tokens" type="number" value="${c?.max_tokens ?? 4096}"></label>
      <label>Timeout (s)<input name="timeout_seconds" type="number" value="${c?.timeout_seconds ?? 120}"></label>
      <label>Prioridade<input name="priority" type="number" value="${c?.priority ?? 100}"></label>
      <label>Versão da API<input name="api_version" value="${esc(c?.api_version || "")}"></label>
      <label class="row"><input type="checkbox" name="is_active" ${c?.is_active === false ? "" : "checked"} style="width:auto"> Ativa</label>
      <label>US$ / 1M tokens entrada<input name="price_input_per_mtok" type="number" step="0.0001" value="${c?.price_input_per_mtok ?? 0}"></label>
      <label>US$ / 1M tokens saída<input name="price_output_per_mtok" type="number" step="0.0001" value="${c?.price_output_per_mtok ?? 0}"></label>
      <label>US$ / minuto de áudio<input name="price_audio_per_min" type="number" step="0.0001" value="${c?.price_audio_per_min ?? 0}"></label></div>
      <label style="margin-top:8px">Headers personalizados (JSON)<textarea name="extra_headers" placeholder='{"HTTP-Referer": "https://..."}'></textarea></label>
      <p class="muted" style="font-size:12px">Preços variam: consulte a página oficial do provedor. Eles alimentam o painel de consumo.</p></details>
    <p class="error" id="cferr"></p>
    <div class="row"><button class="btn primary" type="submit">Salvar</button><button class="btn" type="button" id="cfx">Cancelar</button></div></form>`;
  const form = $("#cf");
  const sync = () => {
    const p = providers.find((x) => x.key === form.provider.value);
    form.base_url.placeholder = p.default_base_url || "https://…/v1";
    $("#pnote").textContent = [p.notes, p.needs_key ? "" : "API Key opcional."].filter(Boolean).join(" ");
    const sel = c && c.provider === p.key ? c.capabilities : p.capabilities;
    $("#caps").innerHTML = p.capabilities.map((k) => `<label class="row"><input type="checkbox" name="cap" value="${k}" ${sel.includes(k) ? "checked" : ""} style="width:auto"> ${CAPS[k]}</label>`).join("");
  };
  form.provider.onchange = sync; sync();
  $("#cfx").onclick = () => dlg.close();
  $("#fetchm")?.addEventListener("click", guard(async () => { const r = await api(`/ai/connections/${c.id}/models`); $("#mlist").innerHTML = r.models.map((m) => `<option value="${esc(m)}">`).join(""); toast(`${r.models.length} modelos encontrados`); }));
  form.onsubmit = async (e) => {
    e.preventDefault(); const f = new FormData(form);
    const body = { provider: f.get("provider"), name: f.get("name"), base_url: f.get("base_url"), model: f.get("model"), capabilities: f.getAll("cap"),
      temperature: +f.get("temperature"), max_tokens: +f.get("max_tokens"), timeout_seconds: +f.get("timeout_seconds"), priority: +f.get("priority"),
      api_version: f.get("api_version"), is_active: f.get("is_active") === "on", price_input_per_mtok: +f.get("price_input_per_mtok"),
      price_output_per_mtok: +f.get("price_output_per_mtok"), price_audio_per_min: +f.get("price_audio_per_min") };
    if (f.get("api_key") || !c) body.api_key = f.get("api_key");
    if (f.get("extra_headers").trim()) { try { body.extra_headers = JSON.parse(f.get("extra_headers")); } catch { $("#cferr").textContent = "Headers: JSON inválido"; return; } }
    try { await api(c ? `/ai/connections/${c.id}` : "/ai/connections", { method: c ? "PUT" : "POST", body }); dlg.close(); toast("Conexão salva. Use “Testar” para validar."); renderAI(); }
    catch (err) { $("#cferr").textContent = err.message; }
  };
  dlg.showModal();
}

// ------------------------------------------------------------------ consumo
async function renderUsage() {
  const days = Number(sessionStorage.getItem("memo.usageDays") || 30);
  const u = await api(`/ai/usage?days=${days}`);
  const rows = (list, cols) => list.length ? `<table><thead><tr>${cols.map((c) => `<th>${c[1]}</th>`).join("")}<th>Requisições</th><th>Tokens (entrada/saída)</th><th>Áudio (min)</th><th>Custo</th></tr></thead><tbody>
    ${list.map((r) => `<tr>${cols.map((c) => `<td>${esc(c[0] === "function" ? FUNCTIONS[r[c[0]]] || r[c[0]] : r[c[0]])}</td>`).join("")}<td>${r.requests}</td><td class="mono">${r.input_tokens.toLocaleString("pt-BR")} / ${r.output_tokens.toLocaleString("pt-BR")}</td><td>${r.audio_minutes}</td><td class="mono">US$ ${r.cost_usd.toFixed(4)}</td></tr>`).join("")}</tbody></table>` : '<p class="muted">Sem uso no período.</p>';
  view().innerHTML = `
    <div class="page-head"><div><div class="eyebrow">Custos</div><h1>Consumo de IA</h1></div><select id="days">${[1, 7, 30, 90, 365].map((d) => `<option value="${d}" ${d === days ? "selected" : ""}>Últimos ${d} dia(s)</option>`).join("")}</select></div>
    <div class="grid three" style="margin-bottom:16px">
      <div class="card"><div class="muted">Custo estimado</div><div class="timer" style="font-size:28px">US$ ${u.total_cost_usd.toFixed(2)}</div></div>
      <div class="card"><div class="muted">Em reais</div><div class="timer" style="font-size:28px">R$ ${u.total_cost_brl.toFixed(2)}</div><div class="muted" style="font-size:12px">Cotação usada: R$ ${u.usd_brl_rate.toFixed(2)}</div></div>
      <div class="card"><div class="muted">Requisições</div><div class="timer" style="font-size:28px">${u.by_function.reduce((s, r) => s + r.requests, 0)}</div></div></div>
    <section class="card" style="margin-bottom:16px"><h2>Por funcionalidade</h2>${rows(u.by_function, [["function", "Função"]])}</section>
    <section class="card" style="margin-bottom:16px"><h2>Por provedor e modelo</h2>${rows(u.by_provider, [["provider", "Provedor"], ["model", "Modelo"]])}</section>
    <section class="card"><h2>Requisições recentes</h2>${u.recent.length ? `<table><thead><tr><th>Quando</th><th>Função</th><th>Modelo</th><th>Latência</th><th>Custo</th><th>Resultado</th></tr></thead><tbody>${u.recent.map((r) => `<tr><td>${fmtDate(r.at)}</td><td>${esc(FUNCTIONS[r.function] || r.function)}</td><td class="mono">${esc(r.provider)} / ${esc(r.model)}</td><td>${r.latency_ms} ms</td><td class="mono">US$ ${r.cost_usd.toFixed(4)}</td><td>${r.success ? `<span class="badge ok">ok${r.fallback ? " · fallback" : ""}</span>` : `<span class="badge err" title="${esc(r.error)}">falha</span>`}</td></tr>`).join("")}</tbody></table>` : '<p class="muted">Nenhuma requisição.</p>'}
      <p class="muted" style="font-size:12px">Custos estimados a partir dos preços informados em cada conexão.</p></section>`;
  $("#days").onchange = (e) => { sessionStorage.setItem("memo.usageDays", e.target.value); renderUsage(); };
}

// ------------------------------------------------------------------ configurações
async function renderConfig() {
  state.me = await api("/me"); const p = state.me.profile;
  const list = (a) => (a || []).join(", ");
  view().innerHTML = `
    <div class="page-head"><div><div class="eyebrow">Conta</div><h1>Configurações</h1></div><button class="btn" id="out">Sair</button></div>
    <form class="card stack" id="pf" style="margin-bottom:16px"><h2>Perfil</h2><p class="muted">Usado para identificar atividades destinadas a você nas gravações.</p>
      <div class="grid two"><label>Nome completo<input name="full_name" value="${esc(p.full_name)}"></label><label>Apelidos (separados por vírgula)<input name="nicknames" value="${esc(list(p.nicknames))}"></label>
      <label>Cargo<input name="job_title" value="${esc(p.job_title)}"></label><label>Empresa<input name="company" value="${esc(p.company)}"></label>
      <label>Departamento<input name="department" value="${esc(p.department)}"></label><label>Projetos<input name="projects" value="${esc(list(p.projects))}"></label>
      <label>Pessoas relacionadas<input name="related_people" value="${esc(list(p.related_people))}"></label><label>Termos técnicos<input name="glossary" value="${esc(list(p.glossary))}"></label>
      <label>Fuso horário<input name="timezone" value="${esc(p.timezone)}"></label><label>Idioma das gravações<input name="language" value="${esc(p.language)}"></label>
      <label>Horário de trabalho<input name="work_hours" value="${esc(p.work_hours)}"></label></div>
      <label>Responsabilidades<textarea name="responsibilities">${esc(p.responsibilities)}</textarea></label>
      <h2 style="margin-top:8px">Agente</h2><div class="grid two"><label>Nome do agente<input name="agent_name" value="${esc(p.agent_name)}"></label>
      <label>Nível de autonomia<select name="autonomy_level">${[["observador", "Observador — transcreve e organiza"], ["assistente", "Assistente — sugere e pede confirmação"]].map(([k, v]) => `<option value="${k}" ${k === p.autonomy_level ? "selected" : ""}>${v}</option>`).join("")}</select></label></div>
      <label>Instruções adicionais (tom, formalidade, preferências)<textarea name="agent_instructions">${esc(p.agent_instructions)}</textarea></label>
      <div><button class="btn primary">Salvar perfil</button></div></form>
    <section class="card stack" style="margin-bottom:16px"><h2>Aparência e notificações</h2>
      <div class="row"><label>Tema<select id="theme">${[["dark", "Escuro"], ["light", "Claro"], ["auto", "Automático"]].map(([k, v]) => `<option value="${k}" ${k === (localStorage.getItem("memo.theme") || "dark") ? "selected" : ""}>${v}</option>`).join("")}</select></label>
      <button class="btn" id="notif">${window.Notification?.permission === "granted" ? "Notificações ativadas" : "Ativar notificações de lembretes"}</button></div></section>
    <section class="card stack"><h2>Privacidade e dados (LGPD)</h2><p class="muted">Conta: ${esc(state.me.email)}</p>
      <div class="row"><button class="btn" id="exp">Exportar meus dados (JSON)</button><button class="btn danger solid" id="delacc">Excluir minha conta e todos os dados</button></div></section>
    <dialog id="dlg"></dialog>`;
  $("#out").onclick = logout;
  $("#theme").onchange = (e) => { localStorage.setItem("memo.theme", e.target.value); applyTheme(e.target.value); };
  $("#notif").onclick = async () => { if (!window.Notification) return toast("Navegador sem suporte a notificações"); const r = await Notification.requestPermission(); toast(r === "granted" ? "Notificações ativadas" : "Permissão negada"); renderConfig(); };
  $("#exp").onclick = () => download("/account/export", "memo-meus-dados.json");
  $("#pf").onsubmit = guard(async (e) => {
    e.preventDefault(); const f = Object.fromEntries(new FormData(e.target));
    for (const k of ["nicknames", "projects", "related_people", "glossary"]) f[k] = f[k].split(",").map((s) => s.trim()).filter(Boolean);
    await api("/me/profile", { method: "PUT", body: { ...p, ...f } }); toast("Perfil salvo"); state.me = await api("/me");
  });
  $("#delacc").onclick = () => {
    const dlg = $("#dlg");
    dlg.innerHTML = `<form method="dialog" class="stack" id="df"><h2>Excluir conta</h2><p>Isto apaga <strong>definitivamente</strong> sua conta, gravações, áudios, transcrições, resumos, memórias, atividades, conversas e credenciais de IA. Não há como desfazer.</p>
      <label>Confirme sua senha<input type="password" name="password" required autocomplete="current-password"></label><p class="error" id="dferr"></p>
      <div class="row"><button class="btn danger solid" type="submit">Excluir definitivamente</button><button class="btn" type="button" id="dfx">Cancelar</button></div></form>`;
    dlg.showModal(); $("#dfx").onclick = () => dlg.close();
    $("#df").onsubmit = async (e) => {
      e.preventDefault();
      try { await api("/account/delete", { body: { password: new FormData(e.target).get("password") } }); dlg.close(); await idb.all().then((all) => Promise.all(all.map((x) => idb.del(x.client_id)))); logout(); toast("Conta excluída"); }
      catch (err) { $("#dferr").textContent = err.message; }
    };
  };
}

boot();
