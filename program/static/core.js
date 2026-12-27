/* 교회관리 프로그램 — 공통 (상태·도우미·대화상자·라우터) */
"use strict";

const state = {
  boot: null, book: "", members: [], books: [], codes: [], areas: [], families: [], cfg: {},
  meetings: [], user: null, labels: {}, ledgerCache: {},
};
const VIEWS = {};
const FIN_VIEWS = ["entry", "ledger", "accounts", "books", "finview", "finstats"];
const MEM_VIEWS = ["members", "family", "attendance", "pastoral", "org", "memstats", "calendar"];
const BOOK_VIEWS = ["entry", "ledger", "accounts", "finstats"];
const GUBUNS = ["등록교인", "새신자", "전도대상", "타교회", "불출석", "비등록", "전출자", "사망자", "과거교인", "단체"];
const INACTIVE_G = ["전출자", "사망자", "전출", "사망", "타교회", "과거교인", "단체"];

const $ = (s, el) => (el || document).querySelector(s);
const $$ = (s, el) => [...(el || document).querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = n => (n === "" || n == null || isNaN(+n)) ? "" : (+n).toLocaleString("ko-KR");
const num = v => { const s = String(v ?? "").replace(/[^\d.-]/g, ""); return s && s !== "-" ? (+s || 0) : 0; };
const icon = (id, cls = "ic") => `<svg class="${cls}"><use href="#i-${id}"/></svg>`;

// ---------- 날짜 (모두 이 PC의 현지 시각 기준) ----------
const pad2 = n => String(n).padStart(2, "0");
const ymd = d => `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
const parseYmd = s => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(s || "")); return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null; };
const today = () => ymd(new Date());
const addDays = (s, n) => { const d = parseYmd(s); d.setDate(d.getDate() + n); return ymd(d); };
function weekRange(s) { const d = parseYmd(s) || new Date(); const st = new Date(d); st.setDate(d.getDate() - d.getDay()); const en = new Date(st); en.setDate(st.getDate() + 6); return [ymd(st), ymd(en)]; }
function lastSunday(s) { return weekRange(s || today())[0]; }
function weekLabel(s) { const [st] = weekRange(s); const d = parseYmd(st); return `${d.getMonth() + 1}월 ${Math.floor((d.getDate() - 1) / 7) + 1}주`; }
function firstSunday(y) { const j = new Date(y, 0, 1); j.setDate(1 + ((7 - j.getDay()) % 7)); return j; }
function yearWeekNo(s) { const d = parseYmd(s); const fs = firstSunday(d.getFullYear()); if (d < fs) return 1; return Math.min(53, Math.floor((d - fs) / 864e5 / 7) + 1); }
function weekSunday(y, w) { const fs = firstSunday(+y); fs.setDate(fs.getDate() + 7 * (w - 1)); return ymd(fs); }
const monthEnd = ym => { const [y, m] = ym.split("-").map(Number); return `${ym}-${pad2(new Date(y, m, 0).getDate())}`; };
const shortDate = s => s ? `${+String(s).slice(5, 7)}/${+String(s).slice(8, 10)}` : "";
const DOW = ["일", "월", "화", "수", "목", "금", "토"];

// ---------- 권한 ----------
const isMaster = () => state.user && state.user.권한 === "마스터";
const canView = v => isMaster() || (state.user && (state.user.메뉴 || []).includes(v));
const canAny = list => list.some(canView);
const canFin = () => canAny(FIN_VIEWS);
const canMem = () => canAny(MEM_VIEWS);
const canPastoral = () => canAny(["pastoral", "members"]);

// ---------- 명칭 ----------
const L = k => ({ 교구: state.cfg.교구명칭 || "교구", 구역: state.cfg.구역명칭 || "구역", 세례: state.cfg.세례명칭 || "세례" }[k] || k);
const isActive = m => !INACTIVE_G.includes(String(m.재적구분 || "").trim());
const isPerson = m => !["단체", "과거교인"].includes(m.재적구분);
const codeList = page => state.codes.filter(c => String(c.분류명) === page).sort((a, b) => (+a.코드 || 0) - (+b.코드 || 0)).map(c => String(c.내용)).filter(Boolean);
const areaOf = ano => state.areas.find(x => String(x.구역번호) === String(ano));
const areaName = ano => { const a = areaOf(ano); return a ? `${a.교구}/${a.구역}` : ""; };
const memberOf = code => state.members.find(x => x.교인번호 === code);
const memberName = code => { if (!code) return ""; const m = memberOf(code); return m ? m.성명 : `삭제된 교인(${code})`; };
const bookOf = yno => state.books.find(b => String(b.장부번호) === String(yno));

// ---------- 서버 호출 ----------
async function api(method, path, body) {
  const opt = { method, headers: {} };
  if (body instanceof FormData) opt.body = body;
  else if (body !== undefined) { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
  let res;
  try { res = await fetch(path, opt); }
  catch (e) { throw new Error("프로그램 서버에 연결할 수 없습니다. 프로그램이 실행 중인지 확인하세요."); }
  let data;
  try { data = await res.json(); } catch (e) { data = { ok: false, error: `서버 응답 오류 (${res.status})` }; }
  if (res.status === 401 && path !== "/api/login") { setTimeout(() => location.reload(), 600); }
  if (!res.ok || data.ok === false) throw new Error(data.error || `오류 (${res.status})`);
  if (method !== "GET" && !path.startsWith("/api/receipt/")) pollSave(true);   // 영수증 검토는 저장하는 것이 없음
  return data;
}
const GET = p => api("GET", p);
const qs = o => Object.entries(o).filter(([, v]) => v !== undefined && v !== null && v !== "").map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v)}`).join("&");

// ---------- 저장 상태 표시 ----------
let saveTimer = null;
async function pollSave(soon) {
  clearTimeout(saveTimer);
  if (soon) { $("#saveState").className = "save-state busy"; $("#saveState").textContent = "저장 중…"; }
  saveTimer = setTimeout(async () => {
    try {
      const s = await (await fetch("/api/status")).json();
      const el = $("#saveState");
      if (s.오류 && s.오류.length) { el.className = "save-state err"; el.textContent = "⚠ 저장 실패"; el.title = s.오류.join("\n"); saveTimer = setTimeout(() => pollSave(), 4000); }
      else if (s.대기) { el.className = "save-state busy"; el.textContent = "저장 중…"; saveTimer = setTimeout(() => pollSave(), 900); }
      else { el.className = "save-state ok"; el.textContent = "✓ 저장됨"; el.title = "모든 변경 내용이 엑셀 파일에 저장되었습니다"; }
    } catch (e) { }
  }, soon ? 700 : 0);
}

// ---------- 알림 ----------
function toast(msg, isErr, ms) {
  const d = document.createElement("div");
  d.className = "toast" + (isErr ? " err" : "");
  d.innerHTML = msg;
  d.onclick = e => { if (e.target.tagName !== "A" && e.target.tagName !== "BUTTON") d.remove(); };
  $("#toasts").appendChild(d);
  setTimeout(() => d.remove(), ms || (isErr ? 6500 : 3200));
  return d;
}
const oops = e => toast("⚠ " + esc(e.message || e), true);

// ---------- 대화상자 ----------
let modalStack = 0, modalOnClose = null;
function modal(title, html, onOpen, opt = {}) {
  $("#modalTitle").textContent = title;
  $("#modalBody").innerHTML = html;
  $("#modalBox").className = opt.wide ? "wide" : (opt.narrow ? "narrow" : "");
  $("#modalWrap").classList.remove("hidden");
  modalOnClose = opt.onClose || null;
  if (onOpen) onOpen($("#modalBody"));
  const first = $("#modalBody input:not([type=hidden]):not([disabled]):not([type=checkbox]), #modalBody select, #modalBody textarea");
  if (first && !opt.noFocus) setTimeout(() => first.focus(), 30);
}
function closeModal() {
  $("#modalWrap").classList.add("hidden");
  $("#modalBody").innerHTML = "";
  const f = modalOnClose; modalOnClose = null;
  if (f) f();
}
document.addEventListener("keydown", e => {
  const open = !$("#modalWrap").classList.contains("hidden");
  if (open && e.key === "Escape") { e.preventDefault(); closeModal(); return; }
  if (open && e.key === "Enter" && e.target.tagName === "INPUT" && !e.isComposing && !e.target.closest(".ac-wrap")) {
    const p = $("#modalBody [data-primary]");
    if (p && !p.disabled) { e.preventDefault(); p.click(); }
    return;
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
    const b = open ? $("#modalBody [data-primary]") : $("#content [data-hotkey=save]");
    if (b) { e.preventDefault(); b.click(); }
  }
  if (!open && e.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName)) {
    const s = $("#content [data-hotkey=search]");
    if (s) { e.preventDefault(); s.focus(); }
  }
});
$("#modalWrap").addEventListener("mousedown", e => { if (e.target.id === "modalWrap") closeModal(); });

function ask(title, msg, opt = {}) {
  return new Promise(resolve => {
    let done = false;
    modal(title, `<div class="ask-msg">${msg}</div>
      <div class="modal-foot"><button class="btn-line" id="askNo">${esc(opt.cancel || "취소")}</button>
      <button id="askYes" data-primary class="${opt.danger ? "btn-danger" : ""}">${esc(opt.ok || "확인")}</button></div>`,
      box => {
        $("#askNo", box).onclick = () => { done = true; closeModal(); resolve(false); };
        $("#askYes", box).onclick = () => { done = true; closeModal(); resolve(true); };
        setTimeout(() => $("#askYes", box).focus(), 30);
      }, { narrow: true, noFocus: true, onClose: () => { if (!done) resolve(false); } });
  });
}

// ---------- select 도우미 ----------
const opts = (arr, sel, empty) => (empty !== undefined ? `<option value="">${esc(empty)}</option>` : "") +
  arr.map(v => { const [val, lab] = Array.isArray(v) ? v : [v, v]; return `<option value="${esc(val)}"${String(val) === String(sel ?? "") ? " selected" : ""}>${esc(lab)}</option>`; }).join("");

function bookOpts(sel, filter) {
  const groups = {};
  state.books.filter(b => !filter || filter(b)).forEach(b => { (groups[b.연도] = groups[b.연도] || []).push(b); });
  return Object.keys(groups).sort().reverse().map(y => `<optgroup label="${y}년">` +
    groups[y].map(b => `<option value="${b.장부번호}"${String(b.장부번호) === String(sel) ? " selected" : ""}>${esc(b.장부명)}${b.구분 && b.구분 !== "일반예산" ? ` · ${esc(b.구분)}` : ""}</option>`).join("") + `</optgroup>`).join("");
}

function accountSelect(accs, gubun, sel) {
  const byGwan = {};
  accs.filter(a => a.구분 === gubun).forEach(a => { (byGwan[a.관] = byGwan[a.관] || []).push(a); });
  return `<option value="">계정과목 선택</option>` + Object.keys(byGwan).map(g => `<optgroup label="${esc(g)}">` +
    byGwan[g].map(a => `<option value="${esc(a.계정코드)}"${String(a.계정코드) === String(sel) ? " selected" : ""}>${esc(a.목)} (${esc(a.항)})</option>`).join("") + `</optgroup>`).join("");
}

// ---------- 교인 자동완성 ----------
function memberSearch(q, all) {
  q = String(q || "").trim();
  if (!q) return [];
  const list = state.members.filter(m => (all || m.재적구분 !== "사망자") && (m.성명.includes(q) || m.교인번호.startsWith(q)));
  list.sort((a, b) => (b.성명 === q) - (a.성명 === q) || isActive(b) - isActive(a) || a.성명.localeCompare(b.성명, "ko"));
  return list.slice(0, 12);
}
function attachAC(input, onPick, opt = {}) {
  if (!input) return;
  let box = null, idx = -1, items = [];
  const close = () => { box?.remove(); box = null; idx = -1; };
  const render = () => {
    close();
    items = memberSearch(input.value, opt.all);
    if (!items.length) return;
    box = document.createElement("div");
    box.className = "ac-list";
    box.innerHTML = items.map((m, i) => `<div data-i="${i}"><b>${esc(m.성명)}</b>
      <span class="muted">${m.교인번호} · ${esc(m.직분 || "")} ${esc(areaName(m.구역번호))}${isActive(m) ? "" : ` · <i>${esc(m.재적구분)}</i>`}</span></div>`).join("");
    box.addEventListener("mousedown", e => { const d = e.target.closest("[data-i]"); if (d) { pick(items[+d.dataset.i]); e.preventDefault(); } });
    (input.closest(".ac-wrap") || input.parentElement).appendChild(box);
    if (items.length === 1 || items.filter(m => m.성명 === input.value.trim()).length === 1) {
      idx = items.findIndex(m => m.성명 === input.value.trim());
      if (idx < 0) idx = 0;
      $$("div[data-i]", box)[idx]?.classList.add("sel");
    }
  };
  const pick = m => { close(); onPick(m); };
  input.addEventListener("input", render);
  input.addEventListener("blur", () => setTimeout(close, 160));
  input.addEventListener("keydown", e => {
    if (!box) return;
    const els = $$("div[data-i]", box);
    if (e.key === "ArrowDown") idx = Math.min(idx + 1, els.length - 1);
    else if (e.key === "ArrowUp") idx = Math.max(idx - 1, 0);
    else if (e.key === "Enter" && !e.isComposing && idx >= 0) { pick(items[idx]); e.preventDefault(); e.stopPropagation(); return; }
    else if (e.key === "Escape") { close(); e.stopPropagation(); return; }
    else return;
    els.forEach((el, i) => el.classList.toggle("sel", i === idx));
    els[idx]?.scrollIntoView({ block: "nearest" });
    e.preventDefault();
  });
  input._acClose = close;
}

// ---------- 차트 (SVG) ----------
const fmtAxis = v => v >= 1e8 ? (v / 1e8).toFixed(1) + "억" : v >= 1e4 ? Math.round(v / 1e4) + "만" : Math.round(v);
function chartBars(data) {
  const W = 720, H = 230, P = { l: 52, r: 8, t: 12, b: 28 };
  const max = Math.max(1, ...data.map(d => Math.max(d.a, d.b)));
  const iw = (W - P.l - P.r) / Math.max(1, data.length);
  const y = v => H - P.b - (Math.max(0, v) / max) * (H - P.t - P.b);
  let s = `<svg viewBox="0 0 ${W} ${H}" class="chart" role="img">`;
  for (let i = 0; i <= 4; i++) { const v = max / 4 * i, yy = y(v); s += `<line x1="${P.l}" y1="${yy}" x2="${W - P.r}" y2="${yy}" class="grid"/><text x="${P.l - 6}" y="${yy + 4}" class="ax" text-anchor="end">${fmtAxis(v)}</text>`; }
  data.forEach((d, i) => {
    const x0 = P.l + i * iw, bw = Math.min(18, iw / 2.6);
    s += `<rect x="${x0 + iw / 2 - bw - 1.5}" y="${y(d.a)}" width="${bw}" height="${H - P.b - y(d.a)}" rx="2.5" class="bar-in"><title>${esc(d.label)} 수입 ${fmt(d.a)}원</title></rect>`;
    s += `<rect x="${x0 + iw / 2 + 1.5}" y="${y(d.b)}" width="${bw}" height="${H - P.b - y(d.b)}" rx="2.5" class="bar-out"><title>${esc(d.label)} 지출 ${fmt(d.b)}원</title></rect>`;
    s += `<text x="${x0 + iw / 2}" y="${H - 9}" class="ax lab" text-anchor="middle">${esc(d.label)}</text>`;
  });
  return s + "</svg>";
}
function chartHBar(items, color) {
  if (!items.length) return `<div class="empty">자료 없음</div>`;
  const max = Math.max(1, ...items.map(i => i[1]));
  return `<div class="hbars">` + items.map(([l, v]) => `
    <div class="hb"><div class="hb-l" title="${esc(l)}">${esc(l)}</div>
    <div class="hb-t"><div style="width:${Math.max(2, v / max * 100)}%;background:${color}"></div></div>
    <div class="hb-v">${fmt(v)}</div></div>`).join("") + `</div>`;
}
function chartLine(vals, color, labels) {
  let last = -1; vals.forEach((v, i) => { if (v) last = i; });
  if (last < 0) return `<div class="empty">기록 없음</div>`;
  const data = vals.slice(0, Math.max(last + 1, 4)), n = data.length, max = Math.max(1, ...data);
  const w = 720, h = 200, P = { l: 34, r: 14, t: 18, b: 28 };
  const X = i => P.l + (i / (n - 1 || 1)) * (w - P.l - P.r), Y = v => h - P.b - (v / max) * (h - P.t - P.b);
  let s = `<svg viewBox="0 0 ${w} ${h}" class="chart">`;
  [0, Math.round(max / 2), max].forEach(v => { s += `<line x1="${P.l}" y1="${Y(v)}" x2="${w - P.r}" y2="${Y(v)}" class="grid"/><text x="${P.l - 5}" y="${Y(v) + 4}" class="ax" text-anchor="end">${v}</text>`; });
  for (let i = 0; i < n; i++) if (i === 0 || (i + 1) % 4 === 0 || i === n - 1) s += `<text x="${X(i)}" y="${h - 9}" class="ax" text-anchor="middle">${labels ? labels[i] : (i + 1) + "주"}</text>`;
  s += `<polyline points="${data.map((v, i) => `${X(i)},${Y(v)}`).join(" ")}" fill="none" stroke="${color}" stroke-width="2.4"/>`;
  data.forEach((v, i) => { s += `<circle cx="${X(i)}" cy="${Y(v)}" r="3" fill="${v ? color : "#c6cede"}"><title>${labels ? labels[i] : (i + 1) + "주"}: ${v}명</title></circle>`; });
  return s + "</svg>";
}

// ---------- 라우터 ----------
const TITLES = {
  setup: "처음 시작하기", dashboard: "대시보드", entry: "수입·지출 입력", ledger: "금전출납부", finview: "재정 현황",
  accounts: "계정과목·예산", books: "장부관리", finstats: "재정통계", members: "교인관리", family: "가족·구역",
  attendance: "출결관리", pastoral: "심방·이력·기도", org: "조직관리", calendar: "일정·생일", memstats: "교인·출석통계",
  reports: "보고서 센터", settings: "설정·기초자료",
};
const ORDER = ["dashboard", "entry", "members", "ledger", "finview", "attendance", "reports", "accounts", "books",
  "family", "pastoral", "org", "calendar", "finstats", "memstats", "settings"];
const firstAllowed = () => ORDER.find(canView) || "dashboard";
let leaveGuard = null;   // 화면을 떠나기 전 확인 (저장 안 한 변경)
let currentView = null;

async function route() {
  let v = location.hash.replace("#", "").split("?")[0] || firstAllowed();
  if (!VIEWS[v] || (!canView(v) && v !== "setup")) v = firstAllowed();
  if (isMaster() && !state.members.length && !state.books.length && !["settings", "setup"].includes(v)) v = "setup";
  currentView = v;
  leaveGuard = null;
  document.onkeydown = null;
  $("#topbarBook").classList.toggle("hidden", !BOOK_VIEWS.includes(v) || !state.books.length);
  $$("#nav a").forEach(a => a.classList.toggle("active", a.dataset.view === v));
  $("#pageTitle").textContent = TITLES[v] || "";
  $("#content").innerHTML = `<div class="loading"><span class="spin"></span>불러오는 중…</div>`;
  $("#content").scrollTop = 0;
  try { await VIEWS[v](); }
  catch (e) { $("#content").innerHTML = `<div class="card"><div class="empty">⚠ ${esc(e.message)}</div></div>`; }
}
window.addEventListener("hashchange", async () => {
  if (leaveGuard && !(await leaveGuard())) { history.back(); return; }
  leaveGuard = null;
  route();
});
window.addEventListener("beforeunload", e => { if (leaveGuard) { e.preventDefault(); e.returnValue = ""; } });

// ---------- 로그인 ----------
function showLogin(churchName) {
  $("#loginWrap")?.remove();
  const d = document.createElement("div");
  d.id = "loginWrap";
  d.innerHTML = `
    <form class="login-box" autocomplete="on">
      <svg class="login-icon"><use href="#i-church"/></svg>
      <h2>${esc(churchName || "교회관리 프로그램")}</h2>
      <p class="muted">아이디와 비밀번호를 입력하세요</p>
      <input id="loginId" placeholder="아이디" autocomplete="username" required>
      <input id="loginPw" type="password" placeholder="비밀번호" autocomplete="current-password" required>
      <button id="loginGo" type="submit">로그인</button>
      <div id="loginErr" class="login-err"></div>
    </form>`;
  document.body.appendChild(d);
  $("form", d).onsubmit = async e => {
    e.preventDefault();
    try {
      await api("POST", "/api/login", { 아이디: $("#loginId").value.trim(), 비밀번호: $("#loginPw").value });
      location.reload();
    } catch (er) { $("#loginErr").textContent = er.message; $("#loginPw").select(); }
  };
  $("#loginId").focus();
}

function passwordDialog(forced) {
  modal(forced ? "처음 로그인 — 비밀번호를 바꿔 주세요" : "내 비밀번호 바꾸기", `
    ${forced ? `<p class="notice">기본 비밀번호를 쓰고 있습니다. 교인 정보와 헌금 내역을 지키기 위해 새 비밀번호로 바꾼 뒤 사용하세요.</p>` : ""}
    <label class="f">현재 비밀번호</label><input type="password" id="pwOld" autocomplete="current-password">
    <label class="f">새 비밀번호 (4자 이상)</label><input type="password" id="pwNew" autocomplete="new-password">
    <label class="f">새 비밀번호 확인</label><input type="password" id="pwNew2" autocomplete="new-password">
    <div class="modal-foot">${forced ? `<button class="btn-line" onclick="doLogout()">로그아웃</button>` : `<button class="btn-line" onclick="closeModal()">취소</button>`}
    <button id="pwGo" data-primary>바꾸기</button></div>`, box => {
    $("#pwGo", box).onclick = async () => {
      if ($("#pwNew").value !== $("#pwNew2").value) return toast("새 비밀번호 확인이 다릅니다", true);
      try {
        await api("POST", "/api/password", { 현재: $("#pwOld").value, 새비밀번호: $("#pwNew").value });
        state.user.변경필요 = false;
        closeModal(); toast("✓ 비밀번호를 바꿨습니다");
        if (forced) route();
      } catch (e) { oops(e); }
    };
  }, { narrow: true, onClose: forced ? () => { if (state.user && state.user.변경필요) setTimeout(() => passwordDialog(true), 50); } : null });
}

function applyRole() {
  $$("#nav a").forEach(a => { a.style.display = canView(a.dataset.view) ? "" : "none"; a.title = a.textContent.trim(); });
  $$("#nav .nav-group").forEach(g => {
    let el = g.nextElementSibling, any = false;
    while (el && !el.classList.contains("nav-group")) { if (el.tagName === "A" && el.style.display !== "none") { any = true; break; } el = el.nextElementSibling; }
    g.style.display = any ? "" : "none";
  });
  if (state.user) {
    $("#userFoot").innerHTML = `<div class="user-line"><span>${esc(state.user.이름 || state.user.아이디)} <small>${esc(state.user.권한)}</small></span>
      <span><button class="btn-ghost btn-xs" onclick="passwordDialog(false)" title="비밀번호 바꾸기">${icon("key")}</button>
      <button class="btn-ghost btn-xs" onclick="doLogout()" title="로그아웃">${icon("logout")}</button></span></div>`;
  }
}
window.doLogout = async () => { try { await api("POST", "/api/logout"); } catch (e) { } location.reload(); };

async function refreshBoot() {
  const b = await GET("/api/bootstrap");
  if (b.로그인필요) { showLogin(b.교회명); throw new Error("__login__"); }
  state.user = b.사용자; state.boot = b; state.members = b.교인; state.books = b.장부; state.codes = b.기초코드;
  state.areas = b.구역; state.families = b.가족; state.cfg = b.설정; state.meetings = b.모임 || []; state.labels = b.메뉴이름 || {};
  let saved = ""; try { saved = localStorage.getItem("book") || ""; } catch (e) { }
  if (!state.book) state.book = saved;
  if (!bookOf(state.book)) {
    const yr = String(new Date().getFullYear());
    const cand = state.books.filter(x => String(x.연도) === yr && x.구분 === "일반예산");
    state.book = String((cand[cand.length - 1] || state.books.filter(x => x.구분 === "일반예산").pop() || state.books[state.books.length - 1] || {}).장부번호 || "");
  }
  $("#churchName").textContent = state.cfg.교회명 || "교회관리";
  document.title = (state.cfg.교회명 || "교회") + " 관리 프로그램";
  $("#globalBook").innerHTML = bookOpts(state.book);
  const t = new Date();
  $("#todayLabel").textContent = `${t.getFullYear()}년 ${t.getMonth() + 1}월 ${t.getDate()}일 (${DOW[t.getDay()]})`;
  applyRole();
}
function onGlobalBook(v) {
  state.book = v; try { localStorage.setItem("book", v); } catch (e) { }
  delete state.ledgerCache[v];
  route();
}
async function doBackup() {
  try { const r = await api("POST", "/api/backup"); toast(`✓ 백업했습니다: ${esc(r.file)} (백업 폴더)`); }
  catch (e) { oops(e); }
}

// ---------- 보고서 만들기 (공통) ----------
async function genReport(rtype, params, label) {
  const t = toast(`<span class="spin"></span> ${esc(label || "보고서")} 만드는 중…`, false, 60000);
  try {
    const r = await api("POST", `/api/reports/${rtype}`, params);
    t.remove();
    printReport(r.file);          // 만들자마자 인쇄 미리보기 (엑셀 파일은 보고서 폴더에 함께 저장됨)
    if (window.onReportMade) window.onReportMade();
    return r.file;
  } catch (e) { t.remove(); oops(e); }
}
function reportReady(file) {
  const d = toast(`<div class="rep-done"><b>✓ 파일이 만들어졌습니다</b><div class="muted">${esc(file)}</div>
    <div class="rep-done-btns"><button class="btn-sm" data-act="print">${icon("print")} 인쇄 미리보기</button>
    <button class="btn-sm btn-line" data-act="open">${icon("excel")} 엑셀로 열기</button>
    <a class="btn btn-sm btn-line" href="/download/${encodeURIComponent(file)}">내려받기</a></div></div>`, false, 15000);
  d.querySelector("[data-act=print]").onclick = () => { d.remove(); printReport(file); };
  d.querySelector("[data-act=open]").onclick = () => openReport(file);
}
async function openReport(file) {
  try { await api("POST", "/api/reports/open", { file }); toast("엑셀에서 여는 중…"); }
  catch (e) { location.href = "/download/" + encodeURIComponent(file); }
}
// ---------- 인쇄 미리보기 (A4 쪽 나눔 · 바로 인쇄) ----------
function printReport(file) {
  closePrint();
  const w = document.createElement("div");
  w.id = "printWrap";
  w.innerHTML = `<div class="print-loading"><span class="spin"></span> 인쇄 화면을 준비하는 중…</div>
    <iframe title="인쇄 미리보기" src="/print/${encodeURIComponent(file)}?embed=1"></iframe>`;
  document.body.appendChild(w);
  const f = w.querySelector("iframe");
  f.onload = () => { w.classList.add("ready"); try { f.contentWindow.focus(); } catch (e) { } };
  document.addEventListener("keydown", printEsc, true);
}
function printEsc(e) { if (e.key === "Escape" && $("#printWrap")) { e.preventDefault(); e.stopPropagation(); closePrint(); } }
function closePrint() {
  const w = $("#printWrap");
  if (w) w.remove();
  document.removeEventListener("keydown", printEsc, true);
}
window.genReport = genReport;
window.printReport = printReport;
window.closePrint = closePrint;

// ---------- 시작 ----------
let heartbeat = null;
async function startApp() {
  // 브라우저 창 모드에서는 서버가 이 신호로 '화면이 열려 있음'을 안다 (창을 닫으면 몇 분 뒤 스스로 종료)
  if (!heartbeat) heartbeat = setInterval(() => { fetch("/api/ping", { cache: "no-store" }).catch(() => { }); }, 30000);
  try {
    await refreshBoot();
    if (state.boot.경고 && state.boot.경고.length) toast("⚠ " + state.boot.경고.map(esc).join("<br>"), true, 9000);
    route();
    pollSave();
    if (state.user.변경필요) passwordDialog(true);
  } catch (e) {
    if (e.message === "__login__") return;
    $("#content").innerHTML = `<div class="card"><div class="empty">서버 연결 실패: ${esc(e.message)}<br>프로그램을 다시 실행해 주세요.</div></div>`;
  }
}
