/* 교회관리 프로그램 프런트엔드 */
"use strict";

// ================= 상태/유틸 =================
const state = {
  boot: null, book: localStorage.getItem("book") || "",
  members: [], books: [], codes: [], areas: [], families: [], cfg: {},
  ledgerCache: {}, user: null,
};
const BOOK_VIEWS = ["entry", "ledger", "accounts", "finstats"];
const FIN_ONLY = ["entry", "ledger", "accounts", "books", "finstats", "reports"];
const myViews = () => (state.user && state.user.권한 === "마스터")
  ? null : new Set((state.user && state.user.메뉴) || []);
const canView = v => { const m = myViews(); return !m || m.has(v); };
const isFin = () => { const m = myViews(); return !!m && ![...m].some(v => !FIN_ONLY.includes(v)); };

const $ = (s, el) => (el || document).querySelector(s);
const $$ = (s, el) => [...(el || document).querySelectorAll(s)];
const fmt = n => (n === "" || n == null || isNaN(+n)) ? "" : (+n).toLocaleString("ko-KR");
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const today = () => new Date().toISOString().slice(0, 10);
const num = v => +String(v || "0").replace(/[^\d.-]/g, "") || 0;

async function api(method, path, body) {
  const opt = { method, headers: { "Content-Type": "application/json" } };
  if (body !== undefined) opt.body = JSON.stringify(body);
  const res = await fetch(path, opt);
  let data;
  try { data = await res.json(); } catch (e) { data = { ok: false, error: "서버 응답 오류" }; }
  if (!res.ok || data.ok === false) throw new Error(data.error || `오류 (${res.status})`);
  return data;
}
const GET = p => api("GET", p);

function toast(msg, isErr, ms) {
  const d = document.createElement("div");
  d.className = "toast" + (isErr ? " err" : "");
  d.innerHTML = msg;
  $("#toasts").appendChild(d);
  setTimeout(() => d.remove(), ms || (isErr ? 5200 : 3200));
}
const oops = e => toast("⚠️ " + esc(e.message || e), true);

function modal(title, html, onOpen) {
  $("#modalTitle").textContent = title;
  $("#modalBody").innerHTML = html;
  $("#modalWrap").classList.remove("hidden");
  if (onOpen) onOpen($("#modalBody"));
}
function closeModal() { $("#modalWrap").classList.add("hidden"); $("#modalBody").innerHTML = ""; }
$("#modalWrap")?.addEventListener("click", e => { if (e.target.id === "modalWrap") closeModal(); });

// 날짜/주차 도우미
function weekRange(dstr) { // 해당 날짜가 속한 주 (일~토)
  const d = new Date(dstr + "T00:00:00");
  const s = new Date(d); s.setDate(d.getDate() - d.getDay());
  const f = new Date(s); f.setDate(s.getDate() + 6);
  return [s.toISOString().slice(0, 10), f.toISOString().slice(0, 10)];
}
function weekLabel(dstr) { // "1월 3주"
  const [s] = weekRange(dstr);
  const sd = new Date(s + "T00:00:00");
  return `${sd.getMonth() + 1}월 ${Math.floor((sd.getDate() - 1) / 7) + 1}주`;
}
function yearWeekNo(dstr) { // 연중 주차 (1~53, 일요일 기준)
  const d = new Date(dstr + "T00:00:00");
  const jan1 = new Date(d.getFullYear(), 0, 1);
  const firstSun = new Date(jan1); firstSun.setDate(1 + ((7 - jan1.getDay()) % 7));
  if (d < firstSun) return 1;
  return Math.floor((d - firstSun) / 604800000) + 1;
}

const GUBUNS = ["등록교인", "새신자", "전도대상", "타교회", "불출석", "비등록", "전출자", "사망자"];
const INACTIVE_G = ["전출자", "사망자", "전출", "사망", "타교회"];
const isActive = m => !INACTIVE_G.includes(String(m.재적구분 || "").trim());
const codeList = page => state.codes.filter(c => String(c.분류명) === page).map(c => String(c.내용));
const areaName = ano => { const a = state.areas.find(x => String(x.구역번호) === String(ano)); return a ? `${a.교구}/${a.구역}` : ano || ""; };
const memberName = code => { const m = state.members.find(x => x.교인번호 === code); return m ? m.성명 : ""; };
const bookOf = yno => state.books.find(b => String(b.장부번호) === String(yno));

// select 옵션 빌더
const opts = (arr, sel, empty) => (empty ? `<option value="">${empty}</option>` : "") +
  arr.map(v => `<option value="${esc(v)}"${String(v) === String(sel) ? " selected" : ""}>${esc(v)}</option>`).join("");
const bookOpts = sel => state.books.slice().reverse().map(b =>
  `<option value="${b.장부번호}"${String(b.장부번호) === String(sel) ? " selected" : ""}>[${b.연도}] ${esc(b.장부명)}</option>`).join("");

function accountSelect(accs, gubun, sel) {
  const list = accs.filter(a => a.구분 === gubun);
  const byGwan = {};
  list.forEach(a => { (byGwan[a.관] = byGwan[a.관] || []).push(a); });
  let h = `<option value="">계정과목 선택</option>`;
  for (const g of Object.keys(byGwan)) {
    h += `<optgroup label="${esc(g)}">` + byGwan[g].map(a =>
      `<option value="${esc(a.계정코드)}"${String(a.계정코드) === String(sel) ? " selected" : ""}>${esc(a.목)} (${esc(a.항)})</option>`).join("") + `</optgroup>`;
  }
  return h;
}

// 교인 자동완성
function attachAC(input, onPick) {
  let box = null, idx = -1, items = [];
  const close = () => { box?.remove(); box = null; idx = -1; };
  const render = () => {
    close();
    const q = input.value.trim();
    if (!q) return;
    items = state.members.filter(m => m.재적구분 !== "사망자" && m.재적구분 !== "사망" &&
      (m.성명.includes(q) || m.교인번호.includes(q))).slice(0, 8);
    if (!items.length) return;
    box = document.createElement("div");
    box.className = "ac-list";
    box.innerHTML = items.map((m, i) =>
      `<div data-i="${i}"><b>${esc(m.성명)}</b> <span class="muted">${m.교인번호} · ${esc(m.직분 || "")} ${esc(areaName(m.구역번호))}</span></div>`).join("");
    box.addEventListener("mousedown", e => {
      const d = e.target.closest("[data-i]");
      if (d) { pick(items[+d.dataset.i]); e.preventDefault(); }
    });
    input.parentElement.appendChild(box);
  };
  const pick = m => { close(); onPick(m); };
  input.addEventListener("input", render);
  input.addEventListener("blur", () => setTimeout(close, 150));
  input.addEventListener("keydown", e => {
    if (!box) return;
    const els = $$("div[data-i]", box);
    if (e.key === "ArrowDown") { idx = Math.min(idx + 1, els.length - 1); }
    else if (e.key === "ArrowUp") { idx = Math.max(idx - 1, 0); }
    else if (e.key === "Enter" && idx >= 0) { pick(items[idx]); e.preventDefault(); return; }
    else if (e.key === "Escape") { close(); return; }
    else return;
    els.forEach((el, i) => el.classList.toggle("sel", i === idx));
    e.preventDefault();
  });
}

// SVG 차트
function chartBars(data, opt = {}) { // data: [{label, a, b}] 수입/지출
  const W = 720, H = 220, P = { l: 56, r: 8, t: 12, b: 26 };
  const max = Math.max(1, ...data.map(d => Math.max(d.a, d.b)));
  const iw = (W - P.l - P.r) / data.length;
  const y = v => H - P.b - (v / max) * (H - P.t - P.b);
  let s = `<svg viewBox="0 0 ${W} ${H}" class="chart">`;
  for (let i = 0; i <= 4; i++) {
    const v = max / 4 * i, yy = y(v);
    s += `<line x1="${P.l}" y1="${yy}" x2="${W - P.r}" y2="${yy}" stroke="#e8ecf3"/>`;
    s += `<text x="${P.l - 6}" y="${yy + 4}" font-size="10" fill="#98a2b5" text-anchor="end">${v >= 1e8 ? (v / 1e8).toFixed(1) + "억" : v >= 1e4 ? Math.round(v / 1e4) + "만" : Math.round(v)}</text>`;
  }
  data.forEach((d, i) => {
    const x0 = P.l + i * iw, bw = Math.min(16, iw / 2.6);
    s += `<rect x="${x0 + iw / 2 - bw - 1.5}" y="${y(d.a)}" width="${bw}" height="${H - P.b - y(d.a)}" rx="2.5" fill="#0a8a4a"><title>수입 ${fmt(d.a)}</title></rect>`;
    s += `<rect x="${x0 + iw / 2 + 1.5}" y="${y(d.b)}" width="${bw}" height="${H - P.b - y(d.b)}" rx="2.5" fill="#d64545"><title>지출 ${fmt(d.b)}</title></rect>`;
    s += `<text x="${x0 + iw / 2}" y="${H - 8}" font-size="10.5" fill="#7a8499" text-anchor="middle">${esc(d.label)}</text>`;
  });
  return s + "</svg>";
}
function chartHBar(items, color, totalW) { // items: [label, value]
  const max = Math.max(1, ...items.map(i => i[1]));
  return `<div>` + items.map(([l, v]) => `
    <div style="display:flex;align-items:center;gap:8px;margin:5px 0">
      <div style="width:130px;font-size:12.5px;color:#5a6478;text-align:right;white-space:nowrap;overflow:hidden;text-overflow:ellipsis" title="${esc(l)}">${esc(l)}</div>
      <div style="flex:1;background:#eef1f6;border-radius:5px;height:16px"><div style="width:${Math.max(2, v / max * 100)}%;background:${color};height:100%;border-radius:5px"></div></div>
      <div style="width:95px;font-size:12px;font-weight:700" class="mono">${fmt(v)}</div>
    </div>`).join("") + `</div>`;
}
function chartLine(vals, color, w = 720, h = 190) {
  // 마지막 기록 이후의 0 구간 제거
  let last = -1;
  vals.forEach((v, i) => { if (v) last = i; });
  if (last < 0) return `<div class="empty">기록 없음</div>`;
  const data = vals.slice(0, Math.max(last + 1, 4));
  const n = data.length;
  const max = Math.max(1, ...data);
  const P = { l: 34, r: 14, t: 18, b: 26 };
  const X = i => P.l + (i / (n - 1 || 1)) * (w - P.l - P.r);
  const Y = v => h - P.b - (v / max) * (h - P.t - P.b);
  let s = `<svg viewBox="0 0 ${w} ${h}">`;
  // 가로 눈금 (0, 절반, 최대)
  [0, Math.round(max / 2), max].forEach(v => {
    s += `<line x1="${P.l}" y1="${Y(v)}" x2="${w - P.r}" y2="${Y(v)}" stroke="#e8ecf3"/>`;
    s += `<text x="${P.l - 5}" y="${Y(v) + 3.5}" font-size="10" fill="#98a2b5" text-anchor="end">${v}</text>`;
  });
  // X축 주차 라벨 (5주 간격)
  for (let i = 0; i < n; i++) {
    if (i === 0 || (i + 1) % 5 === 0 || i === n - 1) {
      s += `<text x="${X(i)}" y="${h - 8}" font-size="9.5" fill="#98a2b5" text-anchor="middle">${i + 1}주</text>`;
    }
  }
  const pts = data.map((v, i) => `${X(i)},${Y(v)}`).join(" ");
  s += `<polyline points="${pts}" fill="none" stroke="${color}" stroke-width="2.2"/>`;
  data.forEach((v, i) => {
    s += `<circle cx="${X(i)}" cy="${Y(v)}" r="2.8" fill="${v ? color : "#c6cede"}"><title>${i + 1}주: ${v}명</title></circle>`;
    const showNum = n <= 20 || v === max || (i > 0 && i < n - 1 && (data[i-1] !== v || data[i+1] !== v)) || i === n - 1;
    if (v && showNum) {
      s += `<text x="${X(i)}" y="${Y(v) - 7}" font-size="9.5" font-weight="700" fill="#3a4356" text-anchor="middle">${v}</text>`;
    }
  });
  return s + "</svg>";
}

// ================= 라우터 =================
const VIEWS = {};
const VIEW_LABELS = {
  dashboard: "대시보드", entry: "수입·지출 입력", ledger: "금전출납부", accounts: "계정과목·예산",
  books: "장부관리", members: "교인관리", family: "가족·구역", attendance: "출결관리",
  pastoral: "심방·이력·기도", org: "조직관리", finstats: "재정통계", memstats: "교인·출석통계",
  reports: "보고서 센터", settings: "설정",
};
const TITLES = {
  setup: "처음 시작하기",
  dashboard: "대시보드", entry: "수입·지출 입력", ledger: "금전출납부", accounts: "계정과목·예산",
  books: "장부관리", members: "교인관리", family: "가족·구역", attendance: "출결관리",
  pastoral: "심방·이력·기도", org: "조직관리", finstats: "재정통계", memstats: "교인·출석통계",
  reports: "보고서 센터", settings: "설정·기초코드·비품",
};

function firstAllowed() {
  const order = ["dashboard", "entry", "ledger", "members", "reports", "accounts", "books",
                 "family", "attendance", "pastoral", "org", "finstats", "memstats", "settings"];
  return order.find(canView) || "dashboard";
}

async function route() {
  const v = location.hash.replace("#", "") || firstAllowed();
  let view = VIEWS[v] ? v : firstAllowed();
  if (!canView(view) && view !== "setup") view = firstAllowed();
  // 자료가 하나도 없으면 마스터에게 시작 마법사를 먼저 보여준다
  if (state.user && state.user.권한 === "마스터" && !state.members.length && !state.books.length
      && view !== "settings") view = "setup";
  const tb = $("#topbarBook");
  if (tb) tb.style.display = BOOK_VIEWS.includes(view) ? "" : "none";
  $$("#nav a").forEach(a => a.classList.toggle("active", a.dataset.view === view));
  $("#pageTitle").textContent = TITLES[view];
  $("#content").innerHTML = `<div class="empty">불러오는 중...</div>`;
  try { await VIEWS[view](); } catch (e) { $("#content").innerHTML = `<div class="card"><div class="empty">⚠️ ${esc(e.message)}</div></div>`; }
}
window.addEventListener("hashchange", () => {
  fetch("/api/flush", { method: "POST" }).then(r => r.json())
    .then(d => { if (d.ok === false) toast("⚠️ " + esc(d.error), true); }).catch(() => {});
  route();
});
window.addEventListener("beforeunload", () => { navigator.sendBeacon && navigator.sendBeacon("/api/flush"); });

function showLogin(churchName) {
  $("#loginWrap")?.remove();
  const d = document.createElement("div");
  d.id = "loginWrap";
  d.innerHTML = `
    <div class="login-box">
      <div style="font-size:40px">⛪</div>
      <h2>${esc(churchName || "교회관리 프로그램")}</h2>
      <p class="muted">아이디와 비밀번호를 입력하세요</p>
      <input id="loginId" placeholder="아이디" autocomplete="username">
      <input id="loginPw" type="password" placeholder="비밀번호" autocomplete="current-password">
      <button id="loginGo">로그인</button>
      <div id="loginErr" class="login-err"></div>
    </div>`;
  document.body.appendChild(d);
  const go = async () => {
    try {
      await api("POST", "/api/login", { 아이디: $("#loginId").value.trim(), 비밀번호: $("#loginPw").value });
      location.reload();
    } catch (e) { $("#loginErr").textContent = e.message; $("#loginPw").select(); }
  };
  $("#loginGo").onclick = go;
  $("#loginPw").addEventListener("keydown", e => { if (e.key === "Enter") go(); });
  $("#loginId").addEventListener("keydown", e => { if (e.key === "Enter") $("#loginPw").focus(); });
  $("#loginId").focus();
}

function applyRole() {
  $$("#nav a").forEach(a => { a.style.display = canView(a.dataset.view) ? "" : "none"; });
  // 그룹 라벨: 보이는 항목이 하나도 없으면 숨김
  $$("#nav .nav-group").forEach(g => {
    let el = g.nextElementSibling, any = false;
    while (el && !el.classList.contains("nav-group")) {
      if (el.tagName === "A" && el.style.display !== "none") { any = true; break; }
      el = el.nextElementSibling;
    }
    g.style.display = any ? "" : "none";
  });
  const foot = $("#userFoot");
  if (foot && state.user) {
    foot.innerHTML = `<span class="muted" style="font-size:11.5px">👤 ${esc(state.user.이름 || state.user.아이디)} (${esc(state.user.권한)})</span>
      <button class="btn-ghost btn-sm" onclick="doLogout()" style="margin-left:6px">로그아웃</button>`;
  }
}

window.doLogout = async () => {
  try { await api("POST", "/api/logout"); } catch (e) {}
  location.reload();
};

async function refreshBoot() {
  const b = await GET("/api/bootstrap");
  if (b.로그인필요) { showLogin(b.교회명); throw new Error("__login__"); }
  state.user = b.사용자 || null;
  state.boot = b; state.members = b.교인; state.books = b.장부; state.codes = b.기초코드;
  state.areas = b.구역; state.families = b.가족; state.cfg = b.설정;
  if (!state.book || !bookOf(state.book)) {
    const yr = String(new Date().getFullYear());
    const cand = state.books.filter(x => String(x.연도) === yr && String(x.장부명).includes("예산"));
    state.book = String((cand[cand.length - 1] || state.books[state.books.length - 1] || {}).장부번호 || "");
  }
  $("#churchName").textContent = state.cfg.교회명 || "교회관리";
  document.title = (state.cfg.교회명 || "교회") + " 관리 프로그램";
  $("#globalBook").innerHTML = bookOpts(state.book);
  $("#todayLabel").textContent = today();
  applyRole();
}
function onGlobalBook(v) {
  state.book = v; localStorage.setItem("book", v);
  delete state.ledgerCache[v];
  route();
}
async function doBackup() {
  try { const r = await api("POST", "/api/backup"); toast(`💾 백업 완료: ${esc(r.file)} (백업 폴더)`); }
  catch (e) { oops(e); }
}

// ================= 대시보드 =================
VIEWS.dashboard = async () => {
  const d = await GET("/api/stats/dashboard");
  const f = d.재정;
  const months = f.월별.map(m => ({ label: m.월 + "월", a: m.수입, b: m.지출 }));
  const att = d.주별출석.slice(0, Math.max(d.최근주차, 12));
  $("#content").innerHTML = `
  <div class="grid g4">
    <div class="stat"><div class="lab">활동 교인</div><div class="val navy">${fmt(d.재적교인)}명</div><div class="sub2">전체 ${fmt(d.전체교인)}명 · ${fmt(d.가족수)}가정</div></div>
    <div class="stat"><div class="lab">수입 (${esc(f.장부명)})</div><div class="val green">${fmt(f.수입)}원</div></div>
    <div class="stat"><div class="lab">지출</div><div class="val red">${fmt(f.지출)}원</div></div>
    <div class="stat"><div class="lab">현재 잔액</div><div class="val navy">${fmt(f.잔액)}원</div></div>
  </div>
  <div class="grid g2 mt16">
    <div class="card"><h3>월별 수입·지출 <span class="muted">${esc(f.장부명)}</span></h3>
      <div class="chart-wrap">${chartBars(months)}</div>
      <div class="legend"><span><i style="background:#0a8a4a"></i>수입</span><span><i style="background:#d64545"></i>지출</span></div>
    </div>
    <div class="card"><h3>최근 거래 <a href="#ledger" class="muted">전체보기 →</a></h3>
      <table class="tbl"><tbody>
      ${(f.최근거래 || []).map(t => `<tr>
        <td class="cen muted" style="width:88px">${esc(String(t.날짜))}</td>
        <td>${esc(t.내역)}<div class="muted" style="font-size:11.5px">${esc(t.관)}/${esc(t.목)}</div></td>
        <td class="num ${t.구분 === "수입" ? "in" : "out"}" style="width:110px">${t.구분 === "수입" ? "+" : "-"}${fmt(t.금액)}</td></tr>`).join("") || `<tr><td class="empty">거래 없음</td></tr>`}
      </tbody></table>
    </div>
  </div>
  <div class="grid g3 mt16">
    <div class="card"><h3>이번 달 생일 🎂</h3>
      ${d.생일자.length ? `<table class="tbl"><tbody>${d.생일자.map(b => `<tr><td class="cen muted" style="width:60px">${String(b.생일).slice(5)}</td><td><b>${esc(b.성명)}</b> <span class="muted">${esc(b.직분 || "")}</span></td></tr>`).join("")}</tbody></table>` : `<div class="empty">이번 달 생일자가 없습니다</div>`}
    </div>
    <div class="card"><h3>주별 출석 (올해)</h3>
      ${att.some(v => v) ? chartLine(att, "#2f6fed") : `<div class="empty">올해 출석 기록이 없습니다</div>`}
      <div class="muted right mt8">최근 기록 주차: ${d.최근주차 || "-"}주</div>
    </div>
    <div class="card"><h3>최근 심방</h3>
      ${d.최근심방.length ? `<table class="tbl"><tbody>${d.최근심방.map(v => `<tr><td class="cen muted" style="width:88px">${esc(String(v.심방일))}</td><td>${esc(memberName(v.교인번호) || v.교인번호)} <span class="muted">${esc(v.제목 || "")}</span></td></tr>`).join("")}</tbody></table>` : `<div class="empty">심방 기록 없음</div>`}
    </div>
  </div>`;
};

// ================= 수입·지출 입력 (빠른 일괄입력) =================
function lastSunday() {
  const d = new Date();
  d.setDate(d.getDate() - d.getDay());
  return d.toISOString().slice(0, 10);
}
function parseAmt(s) { // "5만" → 50000, "1,500" → 1500
  s = String(s || "").trim().replace(/,/g, "");
  const m = s.match(/^(\d+(?:\.\d+)?)\s*만$/);
  if (m) return Math.round(parseFloat(m[1]) * 10000);
  return num(s);
}

VIEWS.entry = async () => {
  const yno = state.book;
  const book = bookOf(yno);
  if (!book) { $("#content").innerHTML = `<div class="card empty">장부를 먼저 만들어 주세요 (장부관리 메뉴)</div>`; return; }
  const accs = (await GET(`/api/accounts?book=${yno}`)).rows;
  let all = (await GET(`/api/transactions?book=${yno}`)).rows;
  state.ledgerCache[yno] = all;

  let gubun = sessionStorage.getItem("entGubun") || "수입";
  let selDate = sessionStorage.getItem("entDate") || lastSunday();
  let selAcc = null;
  const recentKey = () => `recent_${yno}_${gubun}`;
  const getRecent = () => JSON.parse(localStorage.getItem(recentKey()) || "[]");
  const addRecent = code => {
    const r = [code, ...getRecent().filter(c => c !== code)].slice(0, 8);
    localStorage.setItem(recentKey(), JSON.stringify(r));
  };

  $("#content").innerHTML = `
  <div class="card entry-top">
    <div class="gubun-big">
      <button id="egIn" class="in">헌금 입력 (수입)</button>
      <button id="egOut" class="out">지출 입력</button>
    </div>
    <div class="entry-date">
      <label class="muted">입력 날짜</label>
      <input type="date" id="eDate" value="${selDate}">
      <button class="btn-line btn-sm" id="eSunday">지난 주일</button>
      <button class="btn-line btn-sm" id="eToday">오늘</button>
      <span class="badge blue" id="eWeekLab"></span>
    </div>
    <div class="sp"></div>
    <span class="muted">[${book.연도}] ${esc(book.장부명)}</span>
  </div>
  <div class="entry-wrap">
    <div class="card acc-panel">
      <input id="accFilter" placeholder="🔍 항목 찾기 (예: 십일조)" style="width:100%;margin-bottom:8px">
      <div id="accBox" class="acc-scroll"></div>
    </div>
    <div class="card entry-main">
      <div id="selAccLab" class="sel-acc">← 왼쪽에서 항목을 선택하세요</div>
      <div class="tabs" style="margin-bottom:10px">
        <button class="on" id="modeOne">한 건씩 (Enter 즉시 등록)</button>
        <button id="modeBatch">일괄등록 (명단 붙여넣기)</button>
      </div>
      <div id="paneBatch" class="hidden">
        <div class="muted" style="margin-bottom:6px">아래 칸에 일괄등록할 <b>명단과 금액</b>을 입력하십시오.
        한 줄에 「이름 금액」 — 엑셀에서 두 열을 복사해 붙여넣어도 됩니다.</div>
        <div style="display:flex;gap:12px;align-items:flex-start">
          <textarea id="batchText" rows="10" style="flex:1;font-size:15px;line-height:1.7" placeholder="김철수 50000&#10;이영희 3만&#10;무명 100,000"></textarea>
          <div style="flex:1"><div id="batchPreview" class="scroll-y" style="max-height:240px"></div>
            <button id="batchGo" class="btn-green mt8" style="width:100%;padding:11px" disabled>일괄등록</button></div>
        </div>
        <hr class="sep">
      </div>
      <div class="entry-line" id="paneOne">
        <div class="ac-wrap" style="flex:1.4">
          <input id="eName" class="big-input" placeholder="" autocomplete="off" disabled>
          <div class="hint" id="eNameHint"></div>
        </div>
        <div style="flex:1">
          <input id="eAmt" class="big-input right" placeholder="금액" inputmode="numeric" disabled>
          <div class="hint">Enter = 등록 · "5만" 도 가능</div>
        </div>
        <button id="eSave" class="btn-green big-btn" disabled>등록<br><span style="font-size:10px;font-weight:400">Enter</span></button>
      </div>
      <div id="dayList"></div>
    </div>
  </div>`;

  const nameEl = $("#eName"), amtEl = $("#eAmt"), saveBtn = $("#eSave");

  // ---------- 헌금종류 패널 ----------
  function renderAccPanel(filter) {
    const list = accs.filter(a => a.구분 === gubun &&
      (!filter || (a.관 + a.항 + a.목).toLowerCase().includes(filter)));
    const recent = getRecent().map(c => list.find(a => String(a.계정코드) === c)).filter(Boolean);
    const daySum = {};
    all.forEach(t => {
      if (String(t.날짜) === selDate && t.구분 === gubun)
        daySum[t.계정코드] = (daySum[t.계정코드] || 0) + t.금액;
    });
    const btn = a => `<button class="acc-btn ${selAcc && String(selAcc.계정코드) === String(a.계정코드) ? "on" : ""}"
        data-code="${esc(a.계정코드)}">${esc(a.목)}
        ${daySum[a.계정코드] ? `<span class="acc-sum">${fmt(daySum[a.계정코드])}</span>` : ""}</button>`;
    let html = "";
    if (recent.length && !filter) {
      html += `<div class="acc-group">⭐ 자주 쓰는 항목</div>` + recent.map(btn).join("");
    }
    const byGwan = {};
    list.forEach(a => { (byGwan[a.관] = byGwan[a.관] || []).push(a); });
    for (const g of Object.keys(byGwan)) {
      html += `<div class="acc-group">${esc(g)}</div>` + byGwan[g].map(btn).join("");
    }
    const keepScroll = $("#accBox") ? $("#accBox").scrollTop : 0;
    $("#accBox").innerHTML = html || `<div class="empty">계정과목이 없습니다.<br>[계정과목·예산]에서 추가하세요.</div>`;
    $("#accBox").scrollTop = keepScroll;
    $$("#accBox .acc-btn").forEach(b => b.onclick = () => {
      selAcc = accs.find(a => a.구분 === gubun && String(a.계정코드) === b.dataset.code);
      $$("#accBox .acc-btn").forEach(x => x.classList.toggle("on", x === b));
      applyAccSelection();
      nameEl.focus();
    });
  }

  function applyAccSelection() {
    if (!selAcc) {
      $("#selAccLab").innerHTML = "← 왼쪽에서 항목을 선택하세요";
      nameEl.disabled = amtEl.disabled = saveBtn.disabled = true;
      return;
    }
    $("#selAccLab").innerHTML =
      `<span class="badge ${gubun === "수입" ? "in" : "out"}">${gubun}</span>
       <b>${esc(selAcc.관)} › ${esc(selAcc.목)}</b> <span class="muted">(${esc(selAcc.항)})</span>`;
    nameEl.disabled = amtEl.disabled = saveBtn.disabled = false;
    if ($("#batchText") && $("#batchText").value) renderBatchPreview0();
    nameEl.placeholder = gubun === "수입" ? "이름 (교인 자동완성) 또는 내용" : "지출 내용";
    $("#eNameHint").textContent = gubun === "수입" ? "이름 입력 → Enter → 금액 → Enter (연속 입력)" : "내용 입력 → Enter → 금액 → Enter";
  }

  // ---------- 날짜/구분 ----------
  const updDateLab = () => { $("#eWeekLab").textContent = `${selDate.slice(0, 4)}년 ${weekLabel(selDate)}`; };
  const setGubun = g => {
    gubun = g;
    sessionStorage.setItem("entGubun", g);
    $("#egIn").classList.toggle("on", g === "수입");
    $("#egOut").classList.toggle("on", g === "지출");
    selAcc = null;
    renderAccPanel($("#accFilter").value.trim().toLowerCase());
    applyAccSelection();
    renderDayList();
  };
  $("#egIn").onclick = () => setGubun("수입");
  $("#egOut").onclick = () => setGubun("지출");
  $("#eDate").onchange = e => { selDate = e.target.value; sessionStorage.setItem("entDate", selDate); updDateLab(); renderAccPanel($("#accFilter").value.trim().toLowerCase()); renderDayList(); };
  $("#eSunday").onclick = () => { $("#eDate").value = lastSunday(); $("#eDate").dispatchEvent(new Event("change")); };
  $("#eToday").onclick = () => { $("#eDate").value = today(); $("#eDate").dispatchEvent(new Event("change")); };
  $("#accFilter").oninput = e => renderAccPanel(e.target.value.trim().toLowerCase());

  // ---------- 입력줄 ----------
  attachAC(nameEl, m => {
    if (gubun !== "수입") return;
    nameEl.value = m.성명;
    nameEl.dataset.code = m.교인번호;
    $("#eNameHint").innerHTML = `<span class="ok-hint">✓ ${esc(m.성명)} (${m.교인번호}) 교인 연결</span>`;
    amtEl.focus();
  });
  nameEl.addEventListener("input", () => {
    delete nameEl.dataset.code;
    if (gubun === "수입") $("#eNameHint").textContent = "이름 입력 → Enter → 금액 → Enter (연속 입력)";
  });
  nameEl.addEventListener("keydown", e => {
    if (e.key === "Enter" && !$(".ac-list")) { amtEl.focus(); e.preventDefault(); }
  });
  amtEl.addEventListener("input", () => {
    const raw = amtEl.value;
    if (/만\s*$/.test(raw)) return; // "5만" 입력 중
    const v = num(raw);
    amtEl.value = v ? fmt(v) : raw.replace(/[^\d,만]/g, "");
  });
  amtEl.addEventListener("keydown", e => { if (e.key === "Enter") { save(); e.preventDefault(); } });
  saveBtn.onclick = () => save();

  let saving = false;
  async function save() {
    if (saving) return;
    if (!selAcc) return toast("헌금 종류(계정)를 먼저 선택하세요", true);
    const v = parseAmt(amtEl.value);
    if (!v) { amtEl.focus(); return toast("금액을 입력하세요", true); }
    const name = nameEl.value.trim();
    saving = true;
    try {
      const r = await api("POST", "/api/transactions", {
        장부번호: yno, 날짜: selDate, 구분: gubun, 계정코드: selAcc.계정코드,
        내역: name, 교인번호: nameEl.dataset.code || "", 금액: v,
      });
      all.push({ 번호: r.번호, 날짜: selDate, 구분: gubun, 유형: nameEl.dataset.code ? "개인" : "일반",
        계정코드: selAcc.계정코드, 관: selAcc.관, 항: selAcc.항, 목: selAcc.목,
        내역: name, 교인번호: nameEl.dataset.code || "", 금액: v, 비고: "" });
      addRecent(String(selAcc.계정코드));
      nameEl.value = ""; amtEl.value = ""; delete nameEl.dataset.code;
      $("#eNameHint").innerHTML = `<span class="ok-hint">✓ 등록됨: ${esc(selAcc.목)} ${fmt(v)}원</span>`;
      renderDayList();
      renderAccPanel($("#accFilter").value.trim().toLowerCase());
      nameEl.focus();
    } catch (e) { oops(e); }
    saving = false;
  }

  function renderBatchPreview0() { try { renderBatchPreview(); } catch (e) {} }

  // ---------- 일괄등록 모드 ----------
  const setMode = mode => {
    $("#modeOne").classList.toggle("on", mode === "one");
    $("#modeBatch").classList.toggle("on", mode === "batch");
    $("#paneOne").classList.toggle("hidden", mode !== "one");
    $("#paneBatch").classList.toggle("hidden", mode !== "batch");
    if (mode === "batch") $("#batchText").focus();
  };
  $("#modeOne").onclick = () => setMode("one");
  $("#modeBatch").onclick = () => setMode("batch");

  function parseBatch() {
    const lines = $("#batchText").value.split("\n");
    const items = [], errs = [];
    lines.forEach((ln, i) => {
      const t0 = ln.trim();
      if (!t0) return;
      const m0 = t0.match(/^(.+?)[\s\t]+([\d,\.]+만?)$/);
      if (!m0) { errs.push(`${i + 1}행: "${t0.slice(0, 20)}"`); return; }
      const nm = m0[1].trim();
      const amt = parseAmt(m0[2]);
      if (!amt) { errs.push(`${i + 1}행: 금액 오류`); return; }
      const mem = state.members.find(x => x.성명 === nm && x.재적구분 !== "사망자" && x.재적구분 !== "사망");
      items.push({ 이름: nm, 금액: amt, 교인번호: mem ? mem.교인번호 : "" });
    });
    return { items, errs };
  }
  function renderBatchPreview() {
    const { items, errs } = parseBatch();
    const total = items.reduce((s, x) => s + x.금액, 0);
    $("#batchPreview").innerHTML = `
      ${errs.length ? `<div style="color:var(--red);font-size:12px;margin-bottom:6px">해석 못한 줄: ${errs.join(", ")}</div>` : ""}
      <table class="tbl"><thead><tr><th>이름</th><th>교인연결</th><th class="num">금액</th></tr></thead>
      <tbody>${items.map(x => `<tr><td>${esc(x.이름)}</td>
        <td class="cen">${x.교인번호 ? `<span class="badge blue">${x.교인번호}</span>` : `<span class="badge gray">무명/일반</span>`}</td>
        <td class="num">${fmt(x.금액)}</td></tr>`).join("")}</tbody>
      <tfoot><tr><td>합계 ${items.length}건</td><td></td><td class="num">${fmt(total)}</td></tr></tfoot></table>`;
    $("#batchGo").disabled = !items.length || !selAcc;
    $("#batchGo").textContent = items.length ? `${items.length}건 · ${fmt(total)}원 일괄등록` : "일괄등록";
  }
  $("#batchText").addEventListener("input", renderBatchPreview);
  $("#batchGo").onclick = async () => {
    if (!selAcc) return toast("헌금 종류(계정)를 먼저 선택하세요", true);
    const { items } = parseBatch();
    if (!items.length) return;
    $("#batchGo").disabled = true;
    let ok = 0;
    for (const x of items) {
      try {
        const r = await api("POST", "/api/transactions", {
          장부번호: yno, 날짜: selDate, 구분: gubun, 계정코드: selAcc.계정코드,
          내역: x.이름, 교인번호: x.교인번호, 금액: x.금액,
        });
        all.push({ 번호: r.번호, 날짜: selDate, 구분: gubun, 유형: x.교인번호 ? "개인" : "일반",
          계정코드: selAcc.계정코드, 관: selAcc.관, 항: selAcc.항, 목: selAcc.목,
          내역: x.이름, 교인번호: x.교인번호, 금액: x.금액, 비고: "" });
        ok++;
      } catch (e) { oops(e); break; }
    }
    addRecent(String(selAcc.계정코드));
    $("#batchText").value = "";
    renderBatchPreview();
    renderDayList();
    renderAccPanel($("#accFilter").value.trim().toLowerCase());
    toast(`✅ ${ok}건 일괄등록 완료 (${esc(selAcc.목)})`);
    $("#batchGo").disabled = false;
  };

  // ---------- 선택 날짜 내역 ----------
  function renderDayList() {
    const rows = all.filter(t => String(t.날짜) === selDate && t.구분 === gubun)
      .sort((a, b) => b.번호 - a.번호);
    const total = rows.reduce((s, t) => s + t.금액, 0);
    const other = all.filter(t => String(t.날짜) === selDate && t.구분 !== gubun)
      .reduce((s, t) => s + t.금액, 0);
    const accSub = selAcc ? rows.filter(t => String(t.계정코드) === String(selAcc.계정코드))
      .reduce((s, t) => s + t.금액, 0) : 0;
    $("#dayList").innerHTML = `
      <div class="day-head">
        <b>${selDate} ${gubun} 내역</b>
        <span class="muted">${rows.length}건 · 합계 <b class="${gubun === "수입" ? "in" : "out"}">${fmt(total)}원</b>
        ${selAcc ? ` · ${esc(selAcc.목)} 소계 ${fmt(accSub)}원` : ""}
        ${other ? ` · (${gubun === "수입" ? "지출" : "수입"} ${fmt(other)}원)` : ""}</span>
      </div>
      ${rows.length ? `<div class="scroll-y" style="max-height:44vh"><table class="tbl">
        <thead><tr><th>항목</th><th>내역</th><th class="num">금액</th><th></th></tr></thead>
        <tbody>${rows.map(t => `<tr>
          <td style="width:32%">${esc(t.관)} › ${esc(t.목)}</td>
          <td>${esc(t.내역)}${t.교인번호 ? ` <span class="badge gray">${esc(t.교인번호)}</span>` : ""}</td>
          <td class="num ${gubun === "수입" ? "in" : "out"}" style="width:120px">${fmt(t.금액)}</td>
          <td class="cen" style="width:104px;white-space:nowrap">
            <button class="btn-line btn-sm" onclick="editTrans('${yno}',${t.번호})">수정</button>
            <button class="btn-red btn-sm" onclick="quickDel('${yno}',${t.번호})">삭제</button></td>
        </tr>`).join("")}</tbody></table></div>`
        : `<div class="empty">이 날짜에 입력된 ${gubun} 내역이 없습니다</div>`}`;
  }
  window.quickDel = async (y, no) => {
    if (!confirm("이 내역을 삭제할까요?")) return;
    try {
      await api("DELETE", `/api/transactions/${y}/${no}`);
      all = all.filter(t => t.번호 !== no);
      state.ledgerCache[y] = all;
      renderDayList();
      renderAccPanel($("#accFilter").value.trim().toLowerCase());
    } catch (e) { oops(e); }
  };

  // 초기 상태
  updDateLab();
  setGubun(gubun);
};

window.delTrans = async (yno, no) => {
  if (!confirm("이 거래를 삭제할까요?")) return;
  try {
    await api("DELETE", `/api/transactions/${yno}/${no}`);
    delete state.ledgerCache[yno];
    toast("🗑️ 삭제되었습니다"); route();
  } catch (e) { oops(e); }
};

window.editTrans = async (yno, no) => {
  const accs = (await GET(`/api/accounts?book=${yno}`)).rows;
  const t = (await GET(`/api/transactions?book=${yno}`)).rows.find(x => x.번호 === no);
  if (!t) return oops(new Error("거래를 찾을 수 없습니다"));
  modal(`거래 수정 (#${no})`, `
    <div class="form-grid">
      <div><label class="f">날짜</label><input type="date" id="mDate" value="${esc(String(t.날짜))}"></div>
      <div><label class="f">구분</label><select id="mGubun">${opts(["수입", "지출"], t.구분)}</select></div>
      <div><label class="f">금액</label><input id="mAmt" class="right" value="${fmt(t.금액)}"></div>
      <div class="w2"><label class="f">계정과목</label><select id="mAcc">${accountSelect(accs, t.구분, t.계정코드)}</select></div>
      <div class="ac-wrap"><label class="f">교인번호</label><input id="mCode" value="${esc(t.교인번호)}" placeholder="선택"></div>
      <div class="w3"><label class="f">내역</label><input id="mCont" value="${esc(t.내역)}"></div>
      <div class="w3"><label class="f">비고</label><input id="mBigo" value="${esc(t.비고 || "")}"></div>
    </div>
    <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="mSave">저장</button></div>
  `, box => {
    $("#mGubun", box).onchange = e => { $("#mAcc", box).innerHTML = accountSelect(accs, e.target.value, ""); };
    $("#mAmt", box).addEventListener("input", e => { const v = num(e.target.value); e.target.value = v ? fmt(v) : ""; });
    $("#mSave", box).onclick = async () => {
      try {
        await api("PUT", `/api/transactions/${yno}/${no}`, {
          날짜: $("#mDate").value, 구분: $("#mGubun").value, 계정코드: $("#mAcc").value,
          내역: $("#mCont").value, 교인번호: $("#mCode").value.trim(), 금액: num($("#mAmt").value),
          비고: $("#mBigo").value,
        });
        delete state.ledgerCache[yno];
        closeModal(); toast("✅ 수정되었습니다"); route();
      } catch (e) { oops(e); }
    };
  });
};

// ================= 금전출납부 =================
VIEWS.ledger = async () => {
  const yno = state.book;
  const book = bookOf(yno);
  if (!book) { $("#content").innerHTML = `<div class="card empty">장부가 없습니다</div>`; return; }
  if (!state.ledgerCache[yno]) state.ledgerCache[yno] = (await GET(`/api/transactions?book=${yno}`)).rows;
  const all = state.ledgerCache[yno].slice().sort((a, b) => String(a.날짜).localeCompare(String(b.날짜)) || a.번호 - b.번호);
  let bal = 0;
  const balMap = {};
  all.forEach(t => { bal += t.구분 === "수입" ? t.금액 : -t.금액; balMap[t.번호] = bal; });

  const f = { from: "", to: "", gubun: "", q: "" };
  $("#content").innerHTML = `
  <div class="card">
    <div class="toolbar">
      <span class="chip" data-p="week">이번 주</span><span class="chip on" data-p="month">이번 달</span><span class="chip" data-p="all">전체</span>
      <input type="date" id="lFrom"><span class="muted">~</span><input type="date" id="lTo">
      <select id="lGubun"><option value="">수입+지출</option><option>수입</option><option>지출</option></select>
      <input id="lQ" placeholder="내역/계정/교인 검색" style="width:190px">
      <span class="sp"></span>
      <label class="muted">기준일</label><input type="date" id="lStd" value="${today()}">
      <button class="btn-line" id="lExport">📄 엑셀로 출력</button>
    </div>
    <div id="lSummary"></div>
    <div id="lBox" class="scroll-y"></div>
  </div>`;

  const renderSummary = () => {
    const std = $("#lStd").value || today();
    const [ws0, we0] = weekRange(std);
    const mFrom = std.slice(0, 8) + "01";
    const mTo = std.slice(0, 7) + "-31";
    const carryIn = all.filter(t => t.유형 === "일반" && t.내역.includes("이월") && t.구분 === "수입")
      .reduce((s, t) => s + t.금액, 0);
    const calc = (from, to) => {
      let i = 0, o = 0, balEnd = 0;
      all.forEach(t => {
        const d0 = String(t.날짜);
        if ((!from || d0 >= from) && (!to || d0 <= to)) { t.구분 === "수입" ? i += t.금액 : o += t.금액; }
        if (!to || d0 <= to) balEnd += t.구분 === "수입" ? t.금액 : -t.금액;
      });
      return [i, o, balEnd];
    };
    const rows = [
      ["총 계", `${esc(String(book.시작일))} ~ ${esc(String(book.종료일))}`, ...calc("", "")],
      ["일 계", std, ...calc(std, std)],
      ["주 계", `${ws0} ~ ${we0}`, ...calc(ws0, we0)],
      ["월 계", `${mFrom} ~ ${std.slice(0, 7)}월말`, ...calc(mFrom, mTo)],
    ];
    $("#lSummary").innerHTML = `<table class="tbl" style="margin-bottom:10px">
      <thead><tr><th style="width:70px"></th><th>기간</th><th class="num">수입</th><th class="num">지출</th><th class="num">잔액(누계)</th></tr></thead>
      <tbody>${rows.map(r => `<tr>
        <td class="cen" style="font-weight:800">${r[0]}</td><td class="cen muted">${r[1]}</td>
        <td class="num in">${fmt(r[2])}</td><td class="num out">${fmt(r[3])}</td><td class="num mono" style="font-weight:700">${fmt(r[4])}</td>
      </tr>`).join("")}</tbody></table>
      <div class="muted" style="margin:-4px 0 10px 2px">전년이월금 ${fmt(carryIn)}원 포함 · 기준일을 바꾸면 일/주/월계가 다시 계산됩니다</div>`;
  };

  const render = () => {
    const rows = all.filter(t => (!f.from || String(t.날짜) >= f.from) && (!f.to || String(t.날짜) <= f.to)
      && (!f.gubun || t.구분 === f.gubun)
      && (!f.q || (t.내역 + t.관 + t.항 + t.목 + t.교인번호).toLowerCase().includes(f.q)));
    let tin = 0, tout = 0;
    rows.forEach(t => { t.구분 === "수입" ? tin += t.금액 : tout += t.금액; });
    $("#lBox").innerHTML = `<table class="tbl">
      <thead><tr><th>번호</th><th>날짜</th><th>주차</th><th>구분</th><th>계정과목</th><th>내역</th><th class="num">수입</th><th class="num">지출</th><th class="num">잔액</th><th></th></tr></thead>
      <tbody>${rows.map(t => `<tr>
        <td class="cen muted">${t.번호}</td>
        <td class="cen">${esc(String(t.날짜))}</td>
        <td class="cen muted">${weekLabel(String(t.날짜))}</td>
        <td class="cen"><span class="badge ${t.구분 === "수입" ? "in" : "out"}">${t.구분}</span></td>
        <td>${esc(t.관)}/${esc(t.항)}/${esc(t.목)}</td>
        <td>${esc(t.내역)}${t.교인번호 ? ` <span class="badge gray">${esc(memberName(t.교인번호) || t.교인번호)}</span>` : ""}</td>
        <td class="num in">${t.구분 === "수입" ? fmt(t.금액) : ""}</td>
        <td class="num out">${t.구분 === "지출" ? fmt(t.금액) : ""}</td>
        <td class="num mono">${fmt(balMap[t.번호])}</td>
        <td class="cen" style="white-space:nowrap"><button class="btn-line btn-sm" onclick="editTrans('${yno}',${t.번호})">수정</button> <button class="btn-red btn-sm" onclick="delTrans('${yno}',${t.번호})">삭제</button></td>
      </tr>`).join("")}</tbody>
      <tfoot><tr><td colspan="6">합계 (${fmt(rows.length)}건)</td><td class="num in">${fmt(tin)}</td><td class="num out">${fmt(tout)}</td><td class="num">${fmt(tin - tout)}</td><td></td></tr></tfoot>
    </table>` + (rows.length ? "" : `<div class="empty">조건에 맞는 거래가 없습니다</div>`);
  };
  const setRange0 = () => { const t0 = today(); f.from = t0.slice(0, 8) + "01"; f.to = t0; $("#lFrom").value = f.from; $("#lTo").value = f.to; };
  setRange0();
  renderSummary();
  $("#lStd").onchange = renderSummary;
  render();

  const setRange = (from, to, chip) => {
    f.from = from; f.to = to;
    $("#lFrom").value = from; $("#lTo").value = to;
    $$(".chip").forEach(c => c.classList.toggle("on", c.dataset.p === chip));
    render();
  };
  $$(".chip").forEach(c => c.onclick = () => {
    if (c.dataset.p === "week") { const [s, e] = weekRange(today()); setRange(s, e, "week"); }
    else if (c.dataset.p === "month") { const t = today(); setRange(t.slice(0, 8) + "01", t, "month"); }
    else setRange("", "", "all");
  });
  $("#lFrom").onchange = e => { f.from = e.target.value; render(); };
  $("#lTo").onchange = e => { f.to = e.target.value; render(); };
  $("#lGubun").onchange = e => { f.gubun = e.target.value; render(); };
  $("#lQ").oninput = e => { f.q = e.target.value.trim().toLowerCase(); render(); };
  $("#lExport").onclick = () => genReport("ledger", { book: yno, from: f.from || undefined, to: f.to || undefined });
};

// ================= 계정과목·예산 =================
VIEWS.accounts = async () => {
  const yno = state.book;
  const book = bookOf(yno);
  if (!book) { $("#content").innerHTML = `<div class="card empty">장부가 없습니다</div>`; return; }
  const accs = (await GET(`/api/accounts?book=${yno}`)).rows;
  const trans = state.ledgerCache[yno] || (state.ledgerCache[yno] = (await GET(`/api/transactions?book=${yno}`)).rows);
  const used = {};
  trans.forEach(t => { const k = t.구분 + t.계정코드; used[k] = (used[k] || 0) + t.금액; });

  const panel = gubun => {
    const list = accs.filter(a => a.구분 === gubun).sort((a, b) => String(a.계정코드).localeCompare(String(b.계정코드)));
    let curG = null, html = "", tb = 0, ta = 0;
    list.forEach(a => {
      const bud = num(a.예산액), act = used[gubun + a.계정코드] || 0;
      tb += bud; ta += act;
      if (a.관 !== curG) { curG = a.관; html += `<tr style="background:#f4f7fc"><td colspan="5" style="font-weight:800">${esc(curG)}</td></tr>`; }
      const rate = bud ? Math.round(act / bud * 100) : 0;
      html += `<tr>
        <td class="cen muted" style="width:70px">${esc(a.계정코드)}</td>
        <td>${esc(a.목)} <span class="muted">(${esc(a.항)})</span></td>
        <td class="num" style="width:130px"><input class="right mono" style="width:118px;padding:4px 8px" value="${fmt(a.예산액)}" data-code="${esc(a.계정코드)}" data-gubun="${gubun}" onchange="updBudget(this)"></td>
        <td style="width:150px"><div class="pbar"><i class="${rate > 100 ? "over" : ""}" style="width:${Math.min(100, rate)}%"></i></div><div class="muted" style="font-size:11px">${fmt(act)} (${bud ? rate + "%" : "-"})</div></td>
        <td class="cen" style="width:92px;white-space:nowrap"><button class="btn-line btn-sm" onclick="renameAccount('${gubun}','${esc(a.계정코드)}')">수정</button> <button class="btn-red btn-sm" onclick="delAccount('${gubun}','${esc(a.계정코드)}')">삭제</button></td>
      </tr>`;
    });
    return `<div class="card"><h3>${gubun} 계정 <span><button class="btn-sm" onclick="addAccount('${gubun}')">+ 계정 추가</button></span></h3>
      <div class="scroll-y"><table class="tbl">
      <thead><tr><th>코드</th><th>계정과목 (관별)</th><th class="num">예산액</th><th>집행/실적</th><th></th></tr></thead>
      <tbody>${html || `<tr><td colspan="5" class="empty">계정이 없습니다</td></tr>`}</tbody>
      <tfoot><tr><td colspan="2">합계</td><td class="num">${fmt(tb)}</td><td>${fmt(ta)}</td><td></td></tr></tfoot>
      </table></div></div>`;
  };
  $("#content").innerHTML = `
    <div class="muted" style="margin-bottom:10px">장부: <b>[${book.연도}] ${esc(book.장부명)}</b> — 예산액 칸을 고치면 바로 저장됩니다. 계정 이름 변경은 코드를 눌러 수정하세요.</div>
    <div class="grid g2">${panel("수입")}${panel("지출")}</div>`;

  window.updBudget = async el => {
    try {
      await api("POST", "/api/accounts/update", { 장부번호: yno, 구분: el.dataset.gubun, 계정코드: el.dataset.code, 예산액: num(el.value) });
      el.value = fmt(num(el.value));
      toast("✅ 예산 저장");
    } catch (e) { oops(e); }
  };
  window.delAccount = async (gubun, code) => {
    if (!confirm(`${gubun} 계정 ${code}를 삭제할까요?`)) return;
    try { await api("POST", "/api/accounts/update", { 장부번호: yno, 구분: gubun, 계정코드: code, 삭제: 1 }); toast("🗑️ 삭제됨"); route(); }
    catch (e) { oops(e); }
  };
  window.addAccount = gubun => {
    const gwans = [...new Set(accs.filter(a => a.구분 === gubun).map(a => a.관))];
    modal(`${gubun} 계정 추가`, `
      <div class="form-grid">
        <div><label class="f">관 (대분류)</label><input id="aGwan" list="gwanList" placeholder="예: 주일헌금"><datalist id="gwanList">${gwans.map(g => `<option value="${esc(g)}">`).join("")}</datalist></div>
        <div><label class="f">항 (코드/중분류)</label><input id="aHang" placeholder="예: 1-1"></div>
        <div><label class="f">목 (이름)</label><input id="aMok" placeholder="예: 주일대예배"></div>
        <div><label class="f">예산액</label><input id="aBud" class="right" placeholder="0"></div>
        <div><label class="f">계정코드 (비우면 자동)</label><input id="aCode" placeholder="자동"></div>
      </div>
      <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="aSave">추가</button></div>
    `, box => {
      $("#aSave", box).onclick = async () => {
        try {
          await api("POST", "/api/accounts", {
            장부번호: yno, 구분: gubun, 관: $("#aGwan").value.trim(), 항: $("#aHang").value.trim(),
            목: $("#aMok").value.trim(), 예산액: num($("#aBud").value) || "", 계정코드: $("#aCode").value.trim(),
          });
          closeModal(); toast("✅ 계정 추가됨"); route();
        } catch (e) { oops(e); }
      };
    });
  };
  window.renameAccount = (gubun, code) => {
      const a = accs.find(x => x.구분 === gubun && String(x.계정코드) === String(code));
      if (!a) return;
      modal("계정 수정", `
        <div class="form-grid">
          <div><label class="f">관</label><input id="eGwan" value="${esc(a.관)}"></div>
          <div><label class="f">항</label><input id="eHang" value="${esc(a.항)}"></div>
          <div><label class="f">목</label><input id="eMok" value="${esc(a.목)}"></div>
        </div>
        <div class="muted mt8">이름을 바꾸면 이 계정으로 입력된 거래의 관/항/목도 함께 바뀝니다.</div>
        <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="eSaveA">저장</button></div>
      `, box => {
        $("#eSaveA", box).onclick = async () => {
          try {
            await api("POST", "/api/accounts/update", { 장부번호: yno, 구분: gubun, 계정코드: code, 관: $("#eGwan").value, 항: $("#eHang").value, 목: $("#eMok").value });
            delete state.ledgerCache[yno];
            closeModal(); toast("✅ 저장됨"); route();
          } catch (e) { oops(e); }
        };
      });
  };
};

// ================= 장부관리 =================
VIEWS.books = async () => {
  const rows = state.books.slice().reverse();
  $("#content").innerHTML = `
  <div class="card">
    <h3>장부 목록 (${rows.length}개) <button onclick="newBook()">+ 새 장부 만들기</button></h3>
    <div class="scroll-y"><table class="tbl">
      <thead><tr><th>장부번호</th><th>연도</th><th>장부명</th><th>기간</th><th class="num">수입</th><th class="num">지출</th><th class="num">잔액</th><th></th></tr></thead>
      <tbody>${rows.map(b => `<tr data-yno="${b.장부번호}">
        <td class="cen muted">${b.장부번호}</td><td class="cen">${b.연도}</td>
        <td><b>${esc(b.장부명)}</b>${b.비고 ? ` <span class="muted">${esc(b.비고)}</span>` : ""}</td>
        <td class="cen muted">${esc(String(b.시작일))} ~ ${esc(String(b.종료일))}</td>
        <td class="num in sIn">·</td><td class="num out sOut">·</td><td class="num sBal">·</td>
        <td class="cen" style="white-space:nowrap">
          <button class="btn-line btn-sm" onclick="useBook('${b.장부번호}')">선택</button>
          <button class="btn-line btn-sm" onclick="editBook('${b.장부번호}')">수정</button>
          <button class="btn-red btn-sm" onclick="delBook('${b.장부번호}')">삭제</button></td>
      </tr>`).join("")}</tbody>
    </table></div>
    <div class="muted mt8">잔액은 행에 마우스를 올리면 계산됩니다. 새해가 되면 "새 장부 만들기"로 전년 계정과목을 복사해 시작하세요.</div>
  </div>`;

  $$("#content tr[data-yno]").forEach(tr => {
    tr.addEventListener("mouseenter", async () => {
      if (tr.dataset.done) return;
      tr.dataset.done = "1";
      try {
        const s = await GET(`/api/books/${tr.dataset.yno}/summary`);
        tr.querySelector(".sIn").textContent = fmt(s.수입);
        tr.querySelector(".sOut").textContent = fmt(s.지출);
        tr.querySelector(".sBal").textContent = fmt(s.잔액);
      } catch (e) {}
    });
  });

  window.useBook = yno => { onGlobalBook(String(yno)); $("#globalBook").value = String(yno); toast("📚 장부 선택됨"); };
  window.newBook = () => {
    const yr = new Date().getFullYear();
    modal("새 장부 만들기", `
      <div class="form-grid">
        <div><label class="f">연도</label><input id="bYear" value="${yr}"></div>
        <div class="w2"><label class="f">장부명</label><input id="bTitle" value="${yr}년도 예산"></div>
        <div><label class="f">시작일</label><input type="date" id="bS" value="${yr}-01-01"></div>
        <div><label class="f">종료일</label><input type="date" id="bF" value="${yr}-12-31"></div>
        <div></div>
        <div class="w2"><label class="f">계정과목 복사할 장부</label><select id="bCopy"><option value="">(복사 안 함)</option>${bookOpts(state.book)}</select></div>
        <div><label class="f">전년이월 금액</label><input id="bCarry" class="right" placeholder="0"></div>
      </div>
      <label class="f"><input type="checkbox" id="bKeep" style="width:auto"> 예산액도 그대로 복사</label>
      <div class="muted mt8">이월 금액을 입력하면 시작일에 "전년이월" 수입 거래가 자동 생성됩니다.</div>
      <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="bSave">만들기</button></div>
    `, box => {
      $("#bCopy", box).onchange = async e => {
        if (!e.target.value) return;
        try {
          const s = await GET(`/api/books/${e.target.value}/summary`);
          $("#bCarry").value = fmt(Math.max(0, s.잔액));
        } catch (er) {}
      };
      $("#bCarry", box).addEventListener("input", e => { const v = num(e.target.value); e.target.value = v ? fmt(v) : ""; });
      $("#bSave", box).onclick = async () => {
        try {
          const r = await api("POST", "/api/books", {
            연도: $("#bYear").value.trim(), 장부명: $("#bTitle").value.trim(),
            시작일: $("#bS").value, 종료일: $("#bF").value,
            계정복사장부: $("#bCopy").value || undefined, 예산유지: $("#bKeep").checked,
            이월금액: num($("#bCarry").value) || undefined,
          });
          closeModal(); await refreshBoot();
          onGlobalBook(r.장부번호); $("#globalBook").value = r.장부번호;
          toast(`📚 새 장부가 만들어졌습니다 (${r.장부번호})`);
          location.hash = "accounts";
        } catch (e) { oops(e); }
      };
    });
  };
  window.editBook = yno => {
    const b = bookOf(yno);
    modal("장부 수정", `
      <div class="form-grid">
        <div class="w2"><label class="f">장부명</label><input id="bTitle" value="${esc(b.장부명)}"></div>
        <div><label class="f">연도</label><input id="bYear" value="${esc(b.연도)}"></div>
        <div><label class="f">시작일</label><input type="date" id="bS" value="${esc(String(b.시작일))}"></div>
        <div><label class="f">종료일</label><input type="date" id="bF" value="${esc(String(b.종료일))}"></div>
      </div>
      <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="bSave">저장</button></div>
    `, box => {
      $("#bSave", box).onclick = async () => {
        try {
          await api("PUT", `/api/books/${yno}`, { 장부명: $("#bTitle").value, 연도: $("#bYear").value, 시작일: $("#bS").value, 종료일: $("#bF").value });
          closeModal(); await refreshBoot(); toast("✅ 저장됨"); route();
        } catch (e) { oops(e); }
      };
    });
  };
  window.delBook = async yno => {
    if (!confirm(`장부 ${yno}를 삭제할까요? (거래가 있으면 삭제되지 않습니다)`)) return;
    try { await api("DELETE", `/api/books/${yno}`); await refreshBoot(); toast("🗑️ 삭제됨"); route(); }
    catch (e) { oops(e); }
  };
};

// ================= 교인관리 =================
const MEMBER_TABS = {
  "기본": [["성명", "text"], ["가족관계", "code:가족관계"], ["재적구분", "sel:등록교인,새신자,전도대상,타교회,불출석,비등록,전출자,사망자"], ["구역번호", "area"], ["등록일", "date"], ["인도자", "text"], ["성별", "sel:남,여"], ["양음", "sel:양,음"], ["생일", "date"], ["결혼기념일", "date"], ["본적", "code:본적"]],
  "연락처": [["휴대폰", "text"], ["이메일", "text"], ["주소", "text2"], ["우편번호", "text"], ["자택전화", "text"], ["직장명", "text"], ["직장전화", "text"], ["직장주소", "text2"], ["직장우편번호", "text"]],
  "신앙": [["직분", "code:직분"], ["임직일", "date"], ["임직자", "text"], ["신급", "code:신급"], ["신급일", "date"], ["신급자", "text"], ["학력", "code:학력"], ["출신학교", "text"], ["직업", "code:직업"], ["직책", "text"], ["전공", "text"]],
  "소속·봉사": [["소속기관", "code:기관"], ["소속일", "date"], ["기관직책", "text"], ["기관직책임명일", "date"], ["봉사부서1", "code:봉사부서"], ["부서직책1", "text"], ["부서임명일1", "date"], ["봉사부서2", "code:봉사부서"], ["부서직책2", "text"], ["부서임명일2", "date"], ["봉사부서3", "code:봉사부서"], ["부서직책3", "text"], ["부서임명일3", "date"]],
  "교육": [["교육과정1", "code:교육훈련기관"], ["년차1", "text"], ["입학일1", "date"], ["졸업일1", "date"], ["교육과정2", "code:교육훈련기관"], ["년차2", "text"], ["입학일2", "date"], ["졸업일2", "date"], ["교육과정3", "code:교육훈련기관"], ["년차3", "text"], ["입학일3", "date"], ["졸업일3", "date"]],
  "기타": [["차량종류", "text"], ["차량번호", "text"], ["차량색상", "text"], ["전출일", "date"], ["사망일", "date"], ["사진경로", "text2"], ["메모", "textarea"]],
};

function fieldInput(name, type, value) {
  const v = esc(String(value ?? ""));
  if (type === "date") return `<input type="date" name="${name}" value="${v}">`;
  if (type === "textarea") return `<textarea name="${name}" rows="3">${v}</textarea>`;
  if (type.startsWith("sel:")) return `<select name="${name}">${opts(["", ...type.slice(4).split(",")], String(value ?? ""))}</select>`;
  if (type.startsWith("code:")) {
    const list = codeList(type.slice(5));
    return `<input name="${name}" value="${v}" list="dl_${name}"><datalist id="dl_${name}">${list.map(c => `<option value="${esc(c)}">`).join("")}</datalist>`;
  }
  if (type === "area") return `<select name="${name}"><option value="">구역 선택</option>${state.areas.map(a => `<option value="${esc(a.구역번호)}"${String(a.구역번호) === String(value) ? " selected" : ""}>${esc(a.교구)}/${esc(a.구역)} (${esc(a.구역번호)})</option>`).join("")}</select>`;
  return `<input name="${name}" value="${v}">`;
}

VIEWS.members = async () => {
  const all = (await GET("/api/members")).rows;
  const f = { q: "", 재적: "활동교인", 구역: "", 직분: "" };
  let curCode = sessionStorage.getItem("memSel") || "";
  let curTab = "기본";
  let draft = null;   // 현재 편집 중인 값 (null=선택 없음, {}=새 교인)
  let isNew = false;

  $("#content").innerHTML = `
  <div class="mem-split">
    <div class="card" style="padding:12px">
      <div class="toolbar" style="margin-bottom:8px">
        <input id="mQ" placeholder="이름/번호/전화 검색" style="flex:1;min-width:0">
        <button class="btn-sm" id="mNew">+ 새 교인</button>
      </div>
      <div class="toolbar" style="margin-bottom:8px">
        <select id="mJ" style="flex:1">${opts(["활동교인", "전체", ...GUBUNS], "활동교인")}</select>
        <select id="mA" style="flex:1"><option value="">전체 구역</option>${state.areas.map(a => `<option value="${esc(a.구역번호)}">${esc(a.교구)}/${esc(a.구역)}</option>`).join("")}</select>
        <select id="mJik" style="flex:1"><option value="">전체 직분</option>${codeList("직분").map(c => `<option>${esc(c)}</option>`).join("")}</select>
      </div>
      <div id="mList" class="mem-list"></div>
      <div class="toolbar mt8"><span class="muted" id="mCount"></span><span class="sp"></span>
        <button class="btn-line btn-sm" onclick="genReport('members',{gubun:$('#mJ').value})">📄 명부 출력</button></div>
    </div>
    <div class="card" id="mDetail"><div class="empty">왼쪽 목록에서 교인을 선택하세요 (↑↓ 키 이동 가능)</div></div>
  </div>`;

  const filtered = () => all.filter(m =>
    (f.재적 === "전체" || (f.재적 === "활동교인" ? isActive(m) : m.재적구분 === f.재적)) &&
    (!f.구역 || String(m.구역번호) === f.구역) &&
    (!f.직분 || m.직분 === f.직분) &&
    (!f.q || (m.성명 + m.교인번호 + (m.휴대폰 || "")).toLowerCase().includes(f.q)));

  const renderList = () => {
    const rows = filtered();
    $("#mCount").textContent = `${rows.length}명`;
    $("#mList").innerHTML = `<table class="tbl">
      <thead><tr><th>번호</th><th>성명</th><th>관계</th><th>직분</th></tr></thead>
      <tbody>${rows.map(m => `<tr data-code="${m.교인번호}" class="clickable ${m.교인번호 === curCode ? "sel-row" : ""}">
        <td class="cen muted">${m.교인번호}</td><td><b>${esc(m.성명)}</b></td>
        <td class="cen">${esc(m.가족관계)}</td><td class="cen">${esc(m.직분)}</td>
      </tr>`).join("")}</tbody></table>`;
    $$("#mList tr[data-code]").forEach(tr => tr.onclick = () => select(tr.dataset.code));
  };

  const collect = () => {
    if (!draft) return;
    $$("#mDetail [name]").forEach(el => { draft[el.name] = el.value; });
    if (isNew) draft.가족번호 = ($("#nmF")?.value || "").trim();
  };

  let dirty = false;
  async function select(code) {
    if (dirty && !confirm("저장하지 않은 변경사항이 있습니다. 저장 없이 이동할까요?")) return;
    dirty = false;
    curCode = code;
    sessionStorage.setItem("memSel", code);
    isNew = false;
    draft = { ...(await GET(`/api/members/${code}`)).row };
    $$("#mList tr[data-code]").forEach(tr => tr.classList.toggle("sel-row", tr.dataset.code === code));
    renderDetail();
  }

  function renderDetail() {
    if (!draft) { $("#mDetail").innerHTML = `<div class="empty">왼쪽 목록에서 교인을 선택하세요</div>`; return; }
    const m = draft;
    $("#mDetail").innerHTML = `
      <div class="toolbar" style="margin-bottom:4px">
        <div style="font-size:17px;font-weight:800">${isNew ? "새 교인 등록" : `${esc(m.성명 || "")} <span class="muted" style="font-size:12px">${esc(m.교인번호 || "")} · 가족 ${esc(m.가족번호 || "")}</span>`}</div>
        <span class="sp"></span>
        ${!isNew ? `<button class="btn-line btn-sm" id="mdCard">📄 교적카드</button>
        <button class="btn-line btn-sm" id="mdBunga">분가</button>
        <button class="btn-red btn-sm" id="mdDel">삭제</button>` : ""}
        <button class="btn-green" id="mdSave" style="padding:8px 22px">${isNew ? "등록" : "저장"}</button>
      </div>
      ${isNew ? `<div class="toolbar" style="background:#f4f8ff;border-radius:8px;padding:8px 10px">
        <label class="muted">가족번호 (비우면 새 가족)</label>
        <input id="nmF" placeholder="예: 0001" list="famDl" style="width:160px">
        <datalist id="famDl">${state.families.map(fm => `<option value="${esc(fm.가족번호)}">${esc(fm.대표성도)} 가정</option>`).join("")}</datalist>
      </div>` : ""}
      <div class="tabs">${Object.keys(MEMBER_TABS).map(t => `<button class="${t === curTab ? "on" : ""}" data-t="${t}">${t}</button>`).join("")}</div>
      <div class="form-grid" style="grid-template-columns:repeat(2,1fr)">
        ${MEMBER_TABS[curTab].map(([n, ty]) => `<div class="${ty === "text2" || ty === "textarea" ? "w2" : ""}"><label class="f">${n}</label>${fieldInput(n, ty, m[n])}</div>`).join("")}
      </div>`;
    $$("#mDetail .tabs button").forEach(b => b.onclick = () => { collect(); curTab = b.dataset.t; renderDetail(); });
    $$("#mDetail [name]").forEach(el => el.addEventListener("input", () => { dirty = true; }));
    $("#mdSave").onclick = save;
    if (!isNew) {
      $("#mdCard").onclick = () => genReport("member_card", { code: m.교인번호 });
      $("#mdBunga").onclick = () => doBunga(m.교인번호, m.성명);
      $("#mdDel").onclick = async () => {
        if (!confirm(`${m.성명} 교인을 삭제할까요? (헌금 기록은 남습니다)\n전출/사망은 삭제 대신 재적구분 변경을 권합니다.`)) return;
        try {
          await api("DELETE", `/api/members/${m.교인번호}`);
          await refreshBoot(); toast("🗑️ 삭제됨"); route();
        } catch (e) { oops(e); }
      };
    }
  }

  async function save() {
    collect();
    try {
      if (isNew) {
        const r = await api("POST", "/api/members", draft);
        toast(`✅ ${esc(draft.성명 || "")} 등록 (${r.교인번호})`);
        curCode = r.교인번호;
        sessionStorage.setItem("memSel", curCode);
      } else {
        await api("PUT", `/api/members/${draft.교인번호}`, draft);
        toast("✅ 저장되었습니다");
      }
      await refreshBoot();
      const fresh = (await GET("/api/members")).rows;
      all.length = 0; all.push(...fresh);
      isNew = false;
      dirty = false;
      draft = { ...fresh.find(x => x.교인번호 === curCode) };
      renderList(); renderDetail();
    } catch (e) { oops(e); }
  }

  $("#mNew").onclick = () => {
    isNew = true; curCode = "";
    draft = Object.fromEntries(Object.values(MEMBER_TABS).flat().map(([n]) => [n, ""]));
    draft.재적구분 = "등록교인"; draft.등록일 = today();
    curTab = "기본";
    renderDetail();
    $("#mDetail [name='성명']")?.focus();
  };

  // 키보드 ↑↓ 이동
  $("#mList").addEventListener("keydown", e => {});
  document.onkeydown = e => {
    if (location.hash.replace("#", "") !== "members") { document.onkeydown = null; return; }
    if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA" || e.target.tagName === "SELECT") return;
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    const rows = filtered();
    const idx = rows.findIndex(m => m.교인번호 === curCode);
    const next = rows[idx + (e.key === "ArrowDown" ? 1 : -1)];
    if (next) { select(next.교인번호); e.preventDefault(); }
  };

  $("#mQ").oninput = e => { f.q = e.target.value.trim().toLowerCase(); renderList(); };
  $("#mJ").onchange = e => { f.재적 = e.target.value; renderList(); };
  $("#mA").onchange = e => { f.구역 = e.target.value; renderList(); };
  $("#mJik").onchange = e => { f.직분 = e.target.value; renderList(); };

  renderList();
  if (curCode && all.some(m => m.교인번호 === curCode)) select(curCode);
};

window.editMember = code => { sessionStorage.setItem("memSel", code); location.hash = "members"; if (location.hash === "#members") route(); };

window.doBunga = (code, name) => {
  const fam = state.members.filter(x => x.가족번호 === code.slice(0, 4) && x.교인번호 !== code);
  modal(`분가 처리 — ${esc(name)}`, `
    <p class="muted">분가하면 새 가족번호가 생성되고 교인번호가 바뀝니다. 함께 이동할 가족을 선택하세요.</p>
    <div class="mt8">${fam.map(x => `<label style="display:block;margin:4px 0"><input type="checkbox" value="${x.교인번호}" class="bgChk" style="width:auto"> ${esc(x.성명)} (${esc(x.가족관계)})</label>`).join("") || "<span class='muted'>함께 이동할 가족 없음</span>"}</div>
    <label class="f">분가일</label><input type="date" id="bgDate" value="${today()}">
    <label class="f">비고</label><input id="bgBigo" placeholder="예: 결혼">
    <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="bgGo">분가 실행</button></div>
  `, box => {
    $("#bgGo", box).onclick = async () => {
      try {
        const r = await api("POST", "/api/bunga", {
          교인번호: code, 함께: $$(".bgChk:checked", box).map(c => c.value),
          분가일: $("#bgDate").value, 비고: $("#bgBigo").value,
        });
        closeModal(); await refreshBoot();
        toast(`🏠 분가 완료 — 새 교인번호 ${r.새교인번호}`); route();
      } catch (e) { oops(e); }
    };
  });
};

// ================= 가족·구역 =================
VIEWS.family = async () => {
  const byFam = {};
  state.members.forEach(m => { (byFam[m.가족번호] = byFam[m.가족번호] || []).push(m); });
  $("#content").innerHTML = `
  <div class="grid g2">
    <div class="card"><h3>가족 카드 (${state.families.length}가정) <button class="btn-line btn-sm" onclick="genReport('families',{})">📄 가족명부</button></h3>
      <div class="scroll-y"><table class="tbl"><thead><tr><th>번호</th><th>대표성도</th><th>구성원</th><th class="cen">인원</th><th></th></tr></thead>
      <tbody>${state.families.slice().sort((a, b) => String(a.가족번호).localeCompare(String(b.가족번호))).map(fm => {
        const mem = byFam[fm.가족번호] || [];
        return `<tr><td class="cen muted">${esc(fm.가족번호)}</td><td><b>${esc(fm.대표성도)}</b></td>
          <td>${mem.map(x => `${esc(x.성명)}<span class="muted">(${esc(x.가족관계)})</span>`).join(", ")}</td>
          <td class="cen">${mem.length}</td>
          <td class="cen"><button class="btn-line btn-sm" onclick="genReport('family_card',{fcode:'${esc(fm.가족번호)}'})">카드</button></td></tr>`;
      }).join("")}</tbody></table></div>
    </div>
    <div class="card"><h3>구역 관리 <span><button class="btn-line btn-sm" onclick="genReport('areas',{})">📄 편성표</button> <button class="btn-sm" onclick="editArea(null)">+ 구역 추가</button></span></h3>
      <table class="tbl"><thead><tr><th>번호</th><th>교구</th><th>구역</th><th class="cen">인원</th><th></th></tr></thead>
      <tbody>${state.areas.map((a, i) => `<tr>
        <td class="cen muted">${esc(a.구역번호)}</td><td>${esc(a.교구)}</td><td>${esc(a.구역)}</td>
        <td class="cen">${state.members.filter(m => String(m.구역번호) === String(a.구역번호) && isActive(m)).length}</td>
        <td class="cen"><button class="btn-line btn-sm" onclick="editArea(${i})">수정</button> <button class="btn-red btn-sm" onclick="delArea(${i})">삭제</button></td>
      </tr>`).join("")}</tbody></table>
    </div>
  </div>`;
  window.editArea = i => {
    const a = i == null ? { 구역번호: "", 교구: "", 구역: "", 구역명: "" } : state.areas[i];
    modal(i == null ? "구역 추가" : "구역 수정", `
      <div class="form-grid">
        <div><label class="f">구역번호 (6자리)</label><input id="arNo" value="${esc(a.구역번호)}" ${i != null ? "disabled" : ""} placeholder="예: 010301"></div>
        <div><label class="f">교구</label><input id="arG" value="${esc(a.교구)}"></div>
        <div><label class="f">구역명</label><input id="arN" value="${esc(a.구역)}"></div>
      </div>
      <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="arSave">저장</button></div>
    `, box => {
      $("#arSave", box).onclick = async () => {
        try {
          const rec = { 구역번호: $("#arNo").value.trim(), 교구: $("#arG").value.trim(), 구역: $("#arN").value.trim(), 구역명: $("#arN").value.trim() };
          if (i == null) await api("POST", "/api/rows/구역", rec);
          else await api("PUT", `/api/rows/구역/${i}`, rec);
          closeModal(); await refreshBoot(); toast("✅ 저장됨"); route();
        } catch (e) { oops(e); }
      };
    });
  };
  window.delArea = async i => {
    if (!confirm("구역을 삭제할까요?")) return;
    try { await api("DELETE", `/api/rows/구역/${i}`); await refreshBoot(); toast("🗑️ 삭제됨"); route(); }
    catch (e) { oops(e); }
  };
};

// ================= 조직관리 =================
VIEWS.org = async () => {
  let tab = sessionStorage.getItem("orgTab") || "기관";
  const conf = {
    "기관": { code: "기관", fields: ["소속기관"] },
    "봉사부서": { code: "봉사부서", fields: ["봉사부서1", "봉사부서2", "봉사부서3"] },
    "교육훈련기관": { code: "교육훈련기관", fields: ["교육과정1", "교육과정2", "교육과정3"] },
  };
  const HIST_MAP = {
    "구역변경": { field: "구역번호", dateField: null, kind: "area" },
    "학력변경": { field: "학력", dateField: null, kind: "code:학력" },
    "신급변경": { field: "신급", dateField: "신급일", kind: "code:신급" },
    "직분임명": { field: "직분", dateField: "임직일", kind: "code:직분" },
    "기관임명": { field: "소속기관", dateField: "소속일", kind: "code:기관" },
    "봉사부서임명": { field: "봉사부서", dateField: "부서임명일", kind: "code:봉사부서", slot: true },
    "교육훈련기관임명": { field: "교육과정", dateField: "입학일", kind: "code:교육훈련기관", slot: true },
  };
  const render = async () => {
    sessionStorage.setItem("orgTab", tab);
    const c = conf[tab];
    const members = (await GET("/api/members")).rows.filter(isActive);
    const groups = {};
    const values = codeList(c.code);
    values.forEach(v => groups[v] = []);
    const unassigned = [];
    members.forEach(m => {
      const mine = c.fields.map(f => String(m[f] || "").trim()).filter(Boolean);
      if (!mine.length) { unassigned.push(m); return; }
      let hit = false;
      mine.forEach(v => { (groups[v] = groups[v] || []).push(m); hit = true; });
      if (!hit) unassigned.push(m);
    });
    $("#content").innerHTML = `
    <div class="card">
      <div class="tabs">${Object.keys(conf).map(t => `<button class="${t === tab ? "on" : ""}" data-t="${t}">${t}</button>`).join("")}</div>
      <div class="toolbar">
        <span class="muted">활동 교인(전출·사망·타교회 제외)의 ${tab} 소속 현황입니다.</span>
        <span class="sp"></span>
        <button class="btn-line" onclick="genReport('history_log',{})">📄 경력변경일지</button>
        <button onclick="orgAssign()">+ 임명·변경 처리</button>
      </div>
      <div class="grid g3">
        ${Object.entries(groups).map(([name, list]) => `
          <div style="border:1px solid var(--line);border-radius:10px;padding:12px">
            <b>${esc(name)}</b> <span class="badge blue">${list.length}명</span><hr class="sep">
            <div style="font-size:13px;line-height:1.9">${list.map(m =>
              `<span style="display:inline-block;width:49%">${esc(m.성명)} <span class="muted">${esc(m.직분 || "")}</span></span>`).join("") || "<span class='muted'>없음</span>"}</div>
          </div>`).join("")}
        <div style="border:1px dashed var(--line);border-radius:10px;padding:12px">
          <b class="muted">미배정</b> <span class="badge gray">${unassigned.length}명</span><hr class="sep">
          <div style="font-size:13px;line-height:1.9">${unassigned.map(m =>
            `<span style="display:inline-block;width:49%">${esc(m.성명)}</span>`).join("") || "<span class='muted'>없음</span>"}</div>
        </div>
      </div>
    </div>`;
    $$(".tabs button").forEach(b => b.onclick = () => { tab = b.dataset.t; render(); });

    window.orgAssign = () => {
      modal("임명·변경 처리", `
        <p class="muted">처리하면 교적카드의 해당 항목이 바뀌고, 경력 이력에 자동 기록됩니다.</p>
        <div class="form-grid">
          <div><label class="f">처리 종류</label><select id="ogType">${opts(Object.keys(HIST_MAP), tab + "임명")}</select></div>
          <div class="ac-wrap"><label class="f">교인</label><input id="ogMem" placeholder="이름 검색" autocomplete="off"></div>
          <div><label class="f">일자</label><input type="date" id="ogDate" value="${today()}"></div>
          <div class="w2" id="ogValWrap"></div>
          <div id="ogSlotWrap"></div>
          <div class="w3"><label class="f">비고</label><input id="ogBigo"></div>
        </div>
        <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="ogSave">처리</button></div>
      `, box => {
        const mem = $("#ogMem", box);
        attachAC(mem, m => { mem.value = m.성명; mem.dataset.code = m.교인번호; });
        const renderVal = () => {
          const t2 = $("#ogType").value;
          const h = HIST_MAP[t2];
          if (h.kind === "area") {
            $("#ogValWrap").innerHTML = `<label class="f">새 구역</label><select id="ogVal">${state.areas.map(a =>
              `<option value="${esc(a.구역번호)}">${esc(a.교구)}/${esc(a.구역)} (${esc(a.구역번호)})</option>`).join("")}</select>`;
          } else {
            const list = codeList(h.kind.slice(5));
            $("#ogValWrap").innerHTML = `<label class="f">새 값</label><input id="ogVal" list="ogDl">
              <datalist id="ogDl">${list.map(v => `<option value="${esc(v)}">`).join("")}</datalist>`;
          }
          $("#ogSlotWrap").innerHTML = h.slot ? `<label class="f">슬롯</label><select id="ogSlot"><option>1</option><option>2</option><option>3</option></select>` : "";
        };
        renderVal();
        $("#ogType", box).onchange = renderVal;
        $("#ogSave", box).onclick = async () => {
          try {
            const code = mem.dataset.code;
            if (!code) throw new Error("교인을 선택하세요");
            const t2 = $("#ogType").value;
            const h = HIST_MAP[t2];
            const val = $("#ogVal").value.trim();
            if (!val) throw new Error("새 값을 입력하세요");
            const d0 = $("#ogDate").value;
            const upd = {};
            let fieldName = h.field;
            if (h.slot) {
              const slot = $("#ogSlot").value;
              fieldName = h.field + slot;
              upd[fieldName] = val;
              if (h.dateField) upd[h.dateField + slot] = d0;
            } else {
              upd[fieldName] = val;
              if (h.dateField) upd[h.dateField] = d0;
            }
            await api("PUT", `/api/members/${code}`, upd);
            const label = h.kind === "area" ? (areaName(val) || val) : val;
            await api("POST", "/api/rows/이력", { 일자: d0, 교인번호: code, 구분: t2,
              내용: label, 비고: $("#ogBigo").value });
            closeModal(); await refreshBoot();
            toast(`✅ ${t2} 처리 완료 (${esc(label)})`); render();
          } catch (e) { oops(e); }
        };
      });
    };
  };
  render();
};

// ================= 출결관리 =================
VIEWS.attendance = async () => {
  const year = +(sessionStorage.getItem("attYear") || new Date().getFullYear());
  const week = +(sessionStorage.getItem("attWeek") || yearWeekNo(today()));
  const data = await GET(`/api/attendance?year=${year}`);
  const attMap = {};
  data.rows.forEach(r => attMap[r.교인번호] = r);
  const withRec = new Set(data.rows.map(r => r.교인번호));
  const active = state.members.filter(m => isActive(m) || withRec.has(m.교인번호))
    .sort((a, b) => a.교인번호.localeCompare(b.교인번호));
  const years = []; for (let y = new Date().getFullYear() + 1; y >= 2000; y--) years.push(y);

  $("#content").innerHTML = `
  <div class="card">
    <div class="toolbar">
      <select id="atYear">${years.map(y => `<option ${y === year ? "selected" : ""}>${y}</option>`).join("")}</select>
      <div class="tabs" style="border:none;margin:0">
        <button class="on" id="tabWeek">주간 출석 점검</button><button id="tabGrid">연간 출석표</button>
      </div>
      <span class="sp"></span>
      <button class="btn-line" onclick="genReport('attendance',{year:$('#atYear').value})">📄 출석현황 출력</button>
    </div>
    <div id="atBox"></div>
  </div>`;

  const weekView = () => {
    const grpBy = sessionStorage.getItem("attGrp") || "구역";
    const keyOf = m => grpBy === "기관" ? (m.소속기관 || "(기관없음)") : (areaName(m.구역번호) || "(구역없음)");
    const byArea = {};
    active.forEach(m => { (byArea[keyOf(m)] = byArea[keyOf(m)] || []).push(m); });
    $("#atBox").innerHTML = `
      <div class="toolbar"><label>주차</label><select id="atWeek">${Array.from({ length: 53 }, (_, i) => `<option ${i + 1 === week ? "selected" : ""}>${i + 1}</option>`).join("")}</select>
      <select id="atGrp">${opts(["구역", "기관"], grpBy)}</select>
      <span class="muted">주를 선택하고 출석자를 체크한 뒤 저장하세요</span>
      <span class="sp"></span><span id="atCount" class="badge blue"></span>
      <button class="btn-green" id="atSave">이번 주 출석 저장</button></div>
      <div class="grid g3">${Object.entries(byArea).map(([an, list]) => `
        <div class="att-grp" style="border:1px solid var(--line);border-radius:10px;padding:12px">
          <div style="display:flex;align-items:center;gap:6px;margin-bottom:2px">
            <b style="font-size:13px;flex:1">${esc(an)} <span class="muted" style="font-weight:400">(${list.length})</span></b>
            <button class="btn-line btn-sm grpAll" type="button">전체</button>
            <button class="btn-line btn-sm grpNone" type="button">해제</button>
          </div><hr class="sep">
          ${list.map(m => {
            const on = attMap[m.교인번호] && String(attMap[m.교인번호][`주${week}`] || "").trim();
            return `<label style="display:inline-block;width:49%;margin:3px 0"><input type="checkbox" class="atChk" value="${m.교인번호}" ${on ? "checked" : ""} style="width:auto"> ${esc(m.성명)}</label>`;
          }).join("")}
        </div>`).join("")}
      </div>`;
    const updCount = () => $("#atCount").textContent = `출석 ${$$(".atChk:checked").length}명 / ${active.length}명`;
    updCount();
    $$(".atChk").forEach(c => c.onchange = updCount);
    $$(".grpAll, .grpNone").forEach(b => b.onclick = () => {
      const on = b.classList.contains("grpAll");
      $$(".atChk", b.closest(".att-grp")).forEach(c => { c.checked = on; });
      updCount();
    });
    $("#atWeek").onchange = e => { sessionStorage.setItem("attWeek", e.target.value); route(); };
    $("#atGrp").onchange = e => { sessionStorage.setItem("attGrp", e.target.value); weekView(); };
    $("#atSave").onclick = async () => {
      try {
        await api("POST", "/api/attendance/week", { 연도: year, 주: +$("#atWeek").value, 출석: $$(".atChk:checked").map(c => c.value) });
        toast(`✅ ${year}년 ${$("#atWeek").value}주 출석 저장 (${$$(".atChk:checked").length}명)`);
      } catch (e) { oops(e); }
    };
  };

  const gridView = () => {
    const rows = active.map(m => ({ m, r: attMap[m.교인번호] }));
    $("#atBox").innerHTML = `<div class="att-grid" style="max-height:64vh;overflow:auto"><table>
      <thead><tr><th style="text-align:left">성명</th>${Array.from({ length: 53 }, (_, i) => `<th>${i + 1}</th>`).join("")}<th>계</th></tr></thead>
      <tbody>${rows.map(({ m, r }) => `<tr>
        <td class="name">${esc(m.성명)}</td>
        ${Array.from({ length: 53 }, (_, i) => {
          const on = r && String(r[`주${i + 1}`] || "").trim();
          return `<td class="mark ${on ? "on" : ""}" data-c="${m.교인번호}" data-w="${i + 1}">${on ? "○" : ""}</td>`;
        }).join("")}
        <td class="tot" data-tc="${m.교인번호}">${r ? r.출석계 || 0 : 0}</td>
      </tr>`).join("")}</tbody></table></div>
      <div class="muted mt8">칸을 클릭하면 출석/결석이 바로 저장됩니다.</div>`;
    $("#atBox").addEventListener("click", async e => {
      const td = e.target.closest("td.mark");
      if (!td) return;
      const on = !td.classList.contains("on");
      td.classList.toggle("on", on); td.textContent = on ? "○" : "";
      try {
        const r = await api("POST", "/api/attendance/mark", { 교인번호: td.dataset.c, 연도: year, 주: +td.dataset.w, 값: on ? "1" : "" });
        $(`[data-tc="${td.dataset.c}"]`).textContent = r.출석계;
        if (!attMap[td.dataset.c]) attMap[td.dataset.c] = { 교인번호: td.dataset.c };
        attMap[td.dataset.c][`주${td.dataset.w}`] = on ? "1" : "";
      } catch (er) { oops(er); td.classList.toggle("on"); }
    });
  };

  $("#atYear").onchange = e => { sessionStorage.setItem("attYear", e.target.value); route(); };
  $("#tabWeek").onclick = () => { $("#tabWeek").classList.add("on"); $("#tabGrid").classList.remove("on"); weekView(); };
  $("#tabGrid").onclick = () => { $("#tabGrid").classList.add("on"); $("#tabWeek").classList.remove("on"); gridView(); };
  weekView();
};

// ================= 심방·이력·기도 =================
VIEWS.pastoral = async () => {
  let tab = sessionStorage.getItem("pasTab") || "심방";
  const conf = {
    "심방": { sheet: "심방", cols: ["심방일", "교인번호", "제목", "예배내용", "비고"], date: "심방일", rpt: "visits" },
    "이력": { sheet: "이력", cols: ["일자", "교인번호", "구분", "내용", "비고"], date: "일자" },
    "기도": { sheet: "기도", cols: ["일자", "교인번호", "제목", "내용", "비고"], date: "일자" },
  };
  const render = async () => {
    sessionStorage.setItem("pasTab", tab);
    const c = conf[tab];
    const rows = (await GET(`/api/rows/${c.sheet}`)).rows.slice().reverse();
    $("#content").innerHTML = `
    <div class="card">
      <div class="tabs">${Object.keys(conf).map(t => `<button class="${t === tab ? "on" : ""}" data-t="${t}">${t} 관리</button>`).join("")}</div>
      <div class="toolbar">
        <input id="pQ" placeholder="검색" style="width:180px">
        <span class="sp"></span>
        ${c.rpt ? `<button class="btn-line" onclick="genReport('visits',{from:'2000-01-01',to:'${today()}'})">📄 심방일지 출력</button>` : ""}
        <button onclick="editPas(null)">+ ${tab} 기록 추가</button>
      </div>
      <div id="pBox" class="scroll-y"></div>
    </div>`;
    const draw = q => {
      const list = rows.filter(r => !q || JSON.stringify(r).toLowerCase().includes(q));
      $("#pBox").innerHTML = `<table class="tbl"><thead><tr>${c.cols.map(h => `<th>${h}</th>`).join("")}<th></th></tr></thead>
        <tbody>${list.map(r => `<tr>
          ${c.cols.map(h => `<td>${h === "교인번호" ? esc(memberName(r[h]) || r[h]) : esc(String(r[h] ?? "")).slice(0, 60)}</td>`).join("")}
          <td class="cen" style="white-space:nowrap"><button class="btn-line btn-sm" onclick="editPas(${r._idx})">수정</button> <button class="btn-red btn-sm" onclick="delPas(${r._idx})">삭제</button></td>
        </tr>`).join("")}</tbody></table>` + (list.length ? "" : `<div class="empty">기록 없음</div>`);
    };
    draw("");
    $("#pQ").oninput = e => draw(e.target.value.trim().toLowerCase());
    $$(".tabs button").forEach(b => b.onclick = () => { tab = b.dataset.t; render(); });

    window.editPas = idx => {
      const r = idx == null ? Object.fromEntries(c.cols.map(h => [h, h === c.date ? today() : ""])) : rows.find(x => x._idx === idx);
      const histTypes = ["구역변경", "학력변경", "신급변경", "직분임명", "기관임명", "봉사부서임명", "교육훈련기관임명"];
      modal(`${tab} ${idx == null ? "추가" : "수정"}`, `
        <div class="form-grid">
          <div><label class="f">${c.date}</label><input type="date" id="pD" value="${esc(String(r[c.date]))}"></div>
          <div class="ac-wrap"><label class="f">교인</label><input id="pM" value="${esc(memberName(r.교인번호) || r.교인번호 || "")}" placeholder="이름 검색" autocomplete="off"></div>
          ${tab === "이력" ? `<div><label class="f">구분</label><select id="pG">${opts(histTypes, r.구분)}</select></div>` : `<div><label class="f">제목</label><input id="pT" value="${esc(r.제목 || "")}"></div>`}
          <div class="w3"><label class="f">${tab === "심방" ? "예배내용" : "내용"}</label><textarea id="pC" rows="4">${esc(r.예배내용 || r.내용 || "")}</textarea></div>
          <div class="w3"><label class="f">비고</label><input id="pB" value="${esc(r.비고 || "")}"></div>
        </div>
        <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="pSave">저장</button></div>
      `, box => {
        const pm = $("#pM", box);
        pm.dataset.code = r.교인번호 || "";
        attachAC(pm, m => { pm.value = m.성명; pm.dataset.code = m.교인번호; });
        $("#pSave", box).onclick = async () => {
          try {
            const rec = { [c.date]: $("#pD").value, 교인번호: pm.dataset.code || pm.value.trim(), 비고: $("#pB").value };
            if (tab === "이력") { rec.구분 = $("#pG").value; rec.내용 = $("#pC").value; }
            else if (tab === "심방") { rec.제목 = $("#pT").value; rec.예배내용 = $("#pC").value; }
            else { rec.제목 = $("#pT").value; rec.내용 = $("#pC").value; }
            if (idx == null) await api("POST", `/api/rows/${c.sheet}`, rec);
            else await api("PUT", `/api/rows/${c.sheet}/${idx}`, rec);
            closeModal(); toast("✅ 저장됨"); render();
          } catch (e) { oops(e); }
        };
      });
    };
    window.delPas = async idx => {
      if (!confirm("삭제할까요?")) return;
      try { await api("DELETE", `/api/rows/${c.sheet}/${idx}`); toast("🗑️ 삭제됨"); render(); }
      catch (e) { oops(e); }
    };
  };
  render();
};

// ================= 재정통계 =================
VIEWS.finstats = async () => {
  const yno = state.book;
  if (!bookOf(yno)) { $("#content").innerHTML = `<div class="card empty">장부가 없습니다</div>`; return; }
  const s = await GET(`/api/stats/finance?book=${yno}`);
  const months = s.월별.map(m => ({ label: m.월.slice(5) + "월", a: m.수입, b: m.지출 }));
  const budOut = s.예산대비.filter(b => b.구분 === "지출" && b.예산).sort((a, b) => b.실적 - a.실적).slice(0, 12);
  $("#content").innerHTML = `
  <div class="card"><h3>월별 수입·지출 <span class="muted">[${esc(s.장부.연도)}] ${esc(s.장부.장부명)}</span></h3>
    <div class="chart-wrap">${chartBars(months)}</div>
    <div class="legend"><span><i style="background:#0a8a4a"></i>수입</span><span><i style="background:#d64545"></i>지출</span></div>
  </div>
  <div class="grid g2">
    <div class="card"><h3>수입 구성 (관별)</h3>${chartHBar(s.수입관별.slice(0, 10), "#0a8a4a")}</div>
    <div class="card"><h3>지출 구성 (관별)</h3>${chartHBar(s.지출관별.slice(0, 10), "#d64545")}</div>
  </div>
  <div class="card"><h3>지출 예산 집행 현황 <button class="btn-line btn-sm" onclick="genReport('budget',{book:'${yno}',gubun:'전체'})">📄 예산대비표 출력</button></h3>
    <table class="tbl"><thead><tr><th>계정</th><th class="num">예산</th><th class="num">실적</th><th style="width:30%">집행률</th></tr></thead>
    <tbody>${budOut.map(b => {
      const r = Math.round(b.실적 / b.예산 * 100);
      return `<tr><td>${esc(b.관)} / ${esc(b.목)}</td><td class="num">${fmt(b.예산)}</td><td class="num">${fmt(b.실적)}</td>
        <td><div class="pbar"><i class="${r > 100 ? "over" : ""}" style="width:${Math.min(100, r)}%"></i></div><span class="muted" style="font-size:11px">${r}%</span></td></tr>`;
    }).join("")}</tbody></table>
  </div>`;
};

// ================= 교인·출석통계 =================
VIEWS.memstats = async () => {
  const s = await GET("/api/stats/members");
  const year = new Date().getFullYear();
  const at = await GET(`/api/stats/attendance?year=${year}`);
  $("#content").innerHTML = `
  <div class="grid g3">
    <div class="card"><h3>연령대 분포 (재적)</h3>${chartHBar(s.연령.filter(x => x[1]), "#2f6fed")}</div>
    <div class="card"><h3>직분 분포</h3>${chartHBar(s.직분.slice(0, 10), "#7c58d3")}</div>
    <div class="card"><h3>신급 분포</h3>${chartHBar(s.신급.slice(0, 8), "#0a8a4a")}</div>
  </div>
  <div class="grid g3 mt16">
    <div class="card"><h3>성별</h3>${chartHBar(s.성별, "#d98b00")}</div>
    <div class="card"><h3>구역별 인원</h3>${chartHBar(s.구역.slice(0, 10).map(([k, v]) => [areaName(k) || k, v]), "#178f8f")}</div>
    <div class="card"><h3>재적 구분</h3>${chartHBar(s.재적, "#5a6478")}</div>
  </div>
  <div class="grid g2 mt16">
    <div class="card"><h3>${year}년 주별 출석 인원</h3>${at.주별.some(v => v) ? chartLine(at.주별, "#2f6fed") : `<div class="empty">기록 없음</div>`}</div>
    <div class="card"><h3>출석 순위 (상위 15명)</h3>
      <table class="tbl"><tbody>${at.순위.slice(0, 15).map((r, i) => `<tr><td class="cen muted" style="width:36px">${i + 1}</td><td>${esc(r.성명 || r.교인번호)}</td><td class="num">${r.출석계}회</td></tr>`).join("") || `<tr><td class="empty">기록 없음</td></tr>`}</tbody></table>
    </div>
  </div>`;
};

// ================= 보고서 센터 =================
async function genReport(rtype, params) {
  try {
    toast("⏳ 엑셀 보고서 생성 중...");
    const r = await api("POST", `/api/reports/${rtype}`, params);
    toast(`📄 <b>${esc(r.file)}</b> 생성 완료 — <a href="/download/${encodeURIComponent(r.file)}">다운로드</a> (보고서 폴더에도 저장됨)`, false, 8000);
    return r.file;
  } catch (e) { oops(e); }
}
window.genReport = genReport;

VIEWS.reports = async () => {
  const yno = state.book;
  const thisY = new Date().getFullYear();
  const [ws, we] = weekRange(today());
  const t = today();
  const card = (title, desc, formHtml, id) => `
    <div class="rep-card"><h4>${title}</h4><p>${desc}</p><div class="rep-form" id="${id}">${formHtml}</div></div>`;
  const bookSel = id => `<select id="${id}">${bookOpts(yno)}</select>`;

  $("#content").innerHTML = `
  <div class="muted" style="margin-bottom:12px">모든 보고서는 <b>엑셀(xlsx)</b>로 생성되어 <b>보고서 폴더</b>에 저장되고, 바로 다운로드할 수도 있습니다.</div>
  <div class="grid g3">
    <div class="rep-sec">💰 재정 보고서</div>
    ${card("주간 출납보고서", "한 주간 수입·지출 내역과 이월잔액/잔고 (SC2000 주간보고 양식)", `
      ${bookSel("rWb")}<input type="date" id="rWd" value="${t}"><button class="btn-sm" id="rWgo">생성</button>`, "fW")}
    ${card("월간 출납보고서", "한 달간 수입·지출 내역과 잔고", `
      ${bookSel("rMb")}<input type="month" id="rMd" value="${t.slice(0, 7)}"><button class="btn-sm" id="rMgo">생성</button>`, "fM")}
    ${card("기간 출납보고서", "원하는 기간의 출납 내역", `
      ${bookSel("rPb")}<input type="date" id="rPf" value="${t.slice(0, 4)}-01-01"><input type="date" id="rPt" value="${t}"><button class="btn-sm" id="rPgo">생성</button>`, "fP")}
    ${card("계표 (일/주/월/연)", "계정과목별 집계표 — 수입부/지출부/잔고", `
      ${bookSel("rSb")}<input type="date" id="rSf" value="${t.slice(0, 4)}-01-01"><input type="date" id="rSt" value="${t}"><button class="btn-sm" id="rSgo">생성</button>`, "fS")}
    ${card("금전출납부", "전체 거래와 누계 잔액", `
      ${bookSel("rLb")}<button class="btn-sm" id="rLgo">생성</button>`, "fL")}
    ${card("예산대비 보고서", "계정별 예산·실적·집행률", `
      ${bookSel("rBb")}<select id="rBg"><option>전체</option><option>수입</option><option>지출</option></select><button class="btn-sm" id="rBgo">생성</button>`, "fB")}
    ${card("전년대비 보고서", "두 장부의 계정별 증감 비교", `
      ${bookSel("rYb")}<select id="rYp">${bookOpts("")}</select><button class="btn-sm" id="rYgo">생성</button>`, "fY")}
    ${card("개인별 헌금현황", "교인별 × 헌금종류 집계", `
      ${bookSel("rDb")}<button class="btn-sm" id="rDgo">생성</button>`, "fD")}
    ${card("기부금 영수증", "공식 서식(별지 45호의2) · A4 인쇄용 · 교인별 시트", `
      <select id="rRy">${Array.from({ length: 27 }, (_, i) => `<option ${i === 1 ? "selected" : ""}>${thisY - i}</option>`).join("")}</select>
      <select id="rRd"><option value="건별">건별 내역</option><option value="월별">월별 합산</option></select>
      <div class="ac-wrap" style="flex:1;min-width:110px"><input id="rRm" placeholder="교인 (비우면 전체)" autocomplete="off"></div>
      <input id="rRrn" placeholder="주민번호 (선택)" style="width:130px">
      <button class="btn-sm" id="rRgo">생성</button>`, "fR")}
    ${isFin() ? "" : `<div class="rep-sec">👥 교적·명부</div>
    ${card("교인명부", "재적구분별 명부", `
      <select id="rNg"><option>활동교인</option><option>등록교인</option>${GUBUNS.slice(1).map(g => `<option>${g}</option>`).join("")}<option>전체</option></select><button class="btn-sm" id="rNgo">생성</button>`, "fN")}
    ${card("가족명부 / 구역편성표", "가정별 명부와 구역 편성표", `
      <button class="btn-sm" onclick="genReport('families',{})">가족명부</button><button class="btn-sm" onclick="genReport('areas',{})">구역편성표</button>`, "fF")}
    ${card("생일자 / 결혼기념일 명부", "월별 축하 명단", `
      <select id="rGm">${Array.from({ length: 12 }, (_, i) => `<option ${i + 1 === new Date().getMonth() + 1 ? "selected" : ""}>${i + 1}</option>`).join("")}</select>
      <button class="btn-sm" id="rGgo">생일</button><button class="btn-sm btn-line" id="rGgo2">결혼기념일</button>`, "fG")}
    ${card("새신자 명부", "기간 내 등록 교인", `
      <input type="date" id="rCf" value="${thisY}-01-01"><input type="date" id="rCt" value="${t}"><button class="btn-sm" id="rCgo">생성</button>`, "fC")}
    ${card("출석현황 / 심방일지", "연간 출석표와 심방 기록", `
      <select id="rAy">${Array.from({ length: 27 }, (_, i) => `<option>${thisY - i}</option>`).join("")}</select><button class="btn-sm" id="rAgo">출석현황</button>
      <button class="btn-sm btn-line" id="rVgo">심방일지(올해)</button>`, "fA")}
    ${card("비품대장", "교회 비품 목록", `<button class="btn-sm" onclick="genReport('equipment',{})">생성</button>`, "fE")}`}
    <div class="rep-sec">📑 재정 상세 (SC2000 보고서)</div>
    ${card("주일통계서", "주차별 수입·지출·잔액 흐름", `
      ${bookSel("rSSb")}<input type="date" id="rSSf" value="${t.slice(0, 4)}-01-01"><input type="date" id="rSSt" value="${t}"><button class="btn-sm" id="rSSgo">생성</button>`, "fSS")}
    ${card("재정부 지출내역", "관별 지출 상세 보고서", `
      ${bookSel("rEDb")}<input type="date" id="rEDf" value="${t.slice(0, 4)}-01-01"><input type="date" id="rEDt" value="${t}"><button class="btn-sm" id="rEDgo">생성</button>`, "fED")}
    ${card("주일헌금자명단", "해당 주일의 헌금자 전체 명단", `
      ${bookSel("rSDb")}<input type="date" id="rSDd" value="${t}"><button class="btn-sm" id="rSDgo">생성</button>`, "fSD")}
    ${card("결석자명부", "최근 N주 연속 결석자", `
      <select id="rABy">${Array.from({ length: 27 }, (_, i) => `<option>${thisY - i}</option>`).join("")}</select>
      <select id="rABn"><option value="2">2주</option><option value="3">3주</option><option value="4" selected>4주</option><option value="8">8주</option></select>
      <button class="btn-sm" id="rABgo">생성</button>`, "fAB")}
    ${isFin() ? "" : `<div class="rep-sec">🗂️ 카드·조직·기타</div>
    ${card("교적카드 / 개인경력카드", "교인 한 명의 카드 출력", `
      <div class="ac-wrap" style="flex:1;min-width:120px"><input id="rMCm" placeholder="교인 검색" autocomplete="off"></div>
      <button class="btn-sm" id="rMCgo">교적카드</button><button class="btn-sm btn-line" id="rPCgo">경력카드</button>`, "fMC")}
    ${card("가족카드", "가정 단위 카드 출력", `
      <select id="rFCf">${state.families.map(fm => `<option value="${fm.가족번호}">${esc(fm.대표성도)} 가정 (${fm.가족번호})</option>`).join("")}</select>
      <button class="btn-sm" id="rFCgo">생성</button>`, "fFC")}
    ${card("경력변경일지", "직분·신급·소속 변경 이력", `
      <input type="date" id="rHLf" value="${thisY}-01-01"><input type="date" id="rHLt" value="${t}"><button class="btn-sm" id="rHLgo">생성</button>`, "fHL")}
    ${card("인도자명부 / 기초코드", "순위별 인도자 · 기초코드 목록", `
      <button class="btn-sm" onclick="genReport('leaders',{})">인도자명부</button>
      <button class="btn-sm btn-line" onclick="genReport('codes',{})">기초코드</button>`, "fLD")}
    ${card("월간 일정표", "행사 + 생일 + 결혼기념일", `
      <select id="rSCm">${Array.from({ length: 12 }, (_, i) => `<option ${i + 1 === new Date().getMonth() + 1 ? "selected" : ""}>${i + 1}</option>`).join("")}</select>
      <button class="btn-sm" id="rSCgo">생성</button>`, "fSC")}`}
  </div>
  <div class="card mt16"><h3>최근 생성된 보고서 <button class="btn-line btn-sm" id="rRefresh">새로고침</button></h3><div id="rList"></div></div>`;

  $("#rWgo").onclick = () => { const d = $("#rWd").value; const [s, e] = weekRange(d); genReport("cashbook", { book: $("#rWb").value, from: s, to: e, label: `${d.slice(0, 4)}년 ${weekLabel(d)} (${s} ~ ${e})` }); };
  $("#rMgo").onclick = () => { const m = $("#rMd").value; const last = new Date(+m.slice(0, 4), +m.slice(5, 7), 0).getDate(); genReport("cashbook", { book: $("#rMb").value, from: m + "-01", to: `${m}-${String(last).padStart(2, "0")}`, label: `${m.slice(0, 4)}년 ${+m.slice(5, 7)}월` }); };
  $("#rPgo").onclick = () => genReport("cashbook", { book: $("#rPb").value, from: $("#rPf").value, to: $("#rPt").value });
  $("#rSgo").onclick = () => genReport("summary", { book: $("#rSb").value, from: $("#rSf").value, to: $("#rSt").value });
  $("#rLgo").onclick = () => genReport("ledger", { book: $("#rLb").value });
  $("#rBgo").onclick = () => genReport("budget", { book: $("#rBb").value, gubun: $("#rBg").value });
  $("#rYgo").onclick = () => genReport("yoy", { book: $("#rYb").value, prev: $("#rYp").value });
  $("#rDgo").onclick = () => genReport("personal", { book: $("#rDb").value });
  const rRm = $("#rRm");
  attachAC(rRm, m => { rRm.value = m.성명; rRm.dataset.code = m.교인번호; });
  rRm.addEventListener("input", () => delete rRm.dataset.code);
  $("#rRgo").onclick = () => genReport("receipt", { year: $("#rRy").value, detail: $("#rRd").value,
    codes: rRm.dataset.code ? [rRm.dataset.code] : [], rrn: $("#rRrn").value.trim() });
  if ($("#rNgo")) $("#rNgo").onclick = () => genReport("members", { gubun: $("#rNg").value });
  if ($("#rGgo")) $("#rGgo").onclick = () => genReport("birthdays", { month: +$("#rGm").value, kind: "생일" });
  if ($("#rGgo2")) $("#rGgo2").onclick = () => genReport("birthdays", { month: +$("#rGm").value, kind: "결혼기념일" });
  if ($("#rCgo")) $("#rCgo").onclick = () => genReport("newcomers", { from: $("#rCf").value, to: $("#rCt").value });
  if ($("#rAgo")) $("#rAgo").onclick = () => genReport("attendance", { year: +$("#rAy").value });
  if ($("#rVgo")) $("#rVgo").onclick = () => genReport("visits", { from: `${thisY}-01-01`, to: t });
  $("#rSSgo").onclick = () => genReport("sunday_stats", { book: $("#rSSb").value, from: $("#rSSf").value, to: $("#rSSt").value });
  $("#rEDgo").onclick = () => genReport("expense_detail", { book: $("#rEDb").value, from: $("#rEDf").value, to: $("#rEDt").value });
  $("#rSDgo").onclick = () => genReport("sunday_donors", { book: $("#rSDb").value, date: $("#rSDd").value });
  if ($("#rABgo")) {
    $("#rABgo").onclick = () => genReport("absentees", { year: +$("#rABy").value, n: +$("#rABn").value });
    const rMCm = $("#rMCm");
    attachAC(rMCm, m => { rMCm.value = m.성명; rMCm.dataset.code = m.교인번호; });
    const needMem = () => { if (!rMCm.dataset.code) { toast("교인을 검색해 선택하세요", true); return null; } return rMCm.dataset.code; };
    $("#rMCgo").onclick = () => { const c = needMem(); if (c) genReport("member_card", { code: c }); };
    $("#rPCgo").onclick = () => { const c = needMem(); if (c) genReport("personal_card", { code: c }); };
    $("#rFCgo").onclick = () => genReport("family_card", { fcode: $("#rFCf").value });
    $("#rHLgo").onclick = () => genReport("history_log", { from: $("#rHLf").value, to: $("#rHLt").value });
    $("#rSCgo").onclick = () => genReport("schedule", { year: thisY, month: +$("#rSCm").value });
  }

  const loadList = async () => {
    const r = await GET("/api/reports/list");
    $("#rList").innerHTML = r.rows.length ? `<table class="tbl"><tbody>${r.rows.slice(0, 15).map(f => `
      <tr><td>${esc(f.파일)}</td><td class="cen muted" style="width:130px">${f.시각}</td>
      <td class="cen" style="width:90px"><a href="/download/${encodeURIComponent(f.파일)}">다운로드</a></td></tr>`).join("")}</tbody></table>`
      : `<div class="empty">아직 생성된 보고서가 없습니다</div>`;
  };
  $("#rRefresh").onclick = loadList;
  loadList();
};

// ================= 처음 시작하기 (초기 설정) =================
function setupWizardHTML(compact) {
  return `
  <div class="c-setup">
    <div class="setup-head">
      <div style="font-size:34px">🚀</div>
      <div>
        <h3 style="margin:0">처음 시작하기 — 기본자료 만들기</h3>
        <div class="muted">교회 자료가 아직 없습니다. 아래 두 가지 방법 중 하나로 시작하세요.</div>
      </div>
    </div>
    <div class="grid g2 mt16">
      <div class="setup-card">
        <div class="setup-badge">방법 1 · 권장</div>
        <h4>📄 엑셀 서식으로 만들기</h4>
        <p class="muted">서식을 내려받아 교회정보·구역·교인 명단을 적고 올리면 기본자료가 한 번에 만들어집니다.
        헌금·지출 항목(계정과목)은 일반적인 것으로 <b>미리 채워져</b> 있습니다.</p>
        <ol class="setup-steps">
          <li><a href="/api/setup/template" class="btn" style="text-decoration:none;display:inline-block">① 엑셀 서식 내려받기</a></li>
          <li>엑셀에서 열어 교회 자료를 입력하고 저장</li>
          <li>아래에서 그 파일을 올리기</li>
        </ol>
        <div class="setup-upload">
          <input type="file" id="setupFile" accept=".xlsx,.xlsm">
          <button id="setupGo">③ 올려서 만들기</button>
        </div>
        <label class="muted" style="display:block;margin-top:7px"><input type="checkbox" id="setupOver" style="width:auto"> 기존 자료를 지우고 새로 만들기</label>
        <div id="setupStat" class="muted mt8"></div>
        <div id="setupResult"></div>
      </div>
      <div class="setup-card">
        <div class="setup-badge gray">방법 2</div>
        <h4>📥 SC2000 백업 가져오기</h4>
        <p class="muted">옛 SC2000 프로그램을 쓰던 교회라면, 백업 파일(rar/zip)을 그대로 읽어옵니다.
        교인·헌금·출석 등 지난 자료가 모두 넘어옵니다.</p>
        ${compact ? `<a href="#settings" class="btn btn-line" style="text-decoration:none;display:inline-block">설정 → 데이터관리로 이동</a>`
          : `<div class="muted">아래 [SC2000 백업 가져오기]에서 진행하세요.</div>`}
        <hr class="sep">
        <h4>✏️ 빈 상태로 시작하기</h4>
        <p class="muted">아무것도 올리지 않고 프로그램에서 직접 하나씩 입력해도 됩니다.
        (계정과목·장부를 직접 만들어야 하므로 방법 1을 권합니다)</p>
      </div>
    </div>
  </div>`;
}

function bindSetupWizard(afterDone) {
  const btn = $("#setupGo");
  if (!btn) return;
  btn.onclick = async () => {
    const f = $("#setupFile").files[0];
    if (!f) return toast("작성한 엑셀 서식 파일을 선택하세요", true);
    const over = $("#setupOver").checked;
    if (over && !confirm("기존 교인·계정과목 자료를 지우고 새로 만듭니다.\n(직전 자료는 백업 폴더에 보관됩니다) 계속할까요?")) return;
    btn.disabled = true;
    $("#setupStat").textContent = "⏳ 자료를 만드는 중입니다...";
    $("#setupResult").innerHTML = "";
    try {
      const fd = new FormData();
      fd.append("file", f);
      if (over) fd.append("overwrite", "1");
      const res = await fetch("/api/setup/import", { method: "POST", body: fd });
      const d = await res.json();
      if (!res.ok || d.ok === false) throw new Error(d.error || "만들기 실패");
      $("#setupStat").textContent = "";
      $("#setupResult").innerHTML = `<div class="setup-ok">
        ✅ <b>${esc(d.교회명)}</b> 기본자료가 만들어졌습니다.
        <div class="mt8" style="font-size:13px">
          장부 <b>${esc(d.장부)}</b> · 구역 ${d.구역}개 · 교인 ${d.교인}명 (${d.가족}가정)
          · 수입계정 ${d.수입계정}개 · 지출계정 ${d.지출계정}개${d.비품 ? ` · 비품 ${d.비품}건` : ""}
        </div>
        ${d.경고 && d.경고.length ? `<div class="mt8" style="font-size:12.5px;color:#b5750a">
          ⚠️ 확인이 필요한 항목 ${d.경고.length}건<br>${d.경고.map(w => "· " + esc(w)).join("<br>")}</div>` : ""}
        <div class="mt8 muted" style="font-size:12px">${d.이전백업 ? "이전 자료: 백업 폴더의 " + esc(d.이전백업) : ""}</div>
      </div>`;
      state.ledgerCache = {};
      await refreshBoot();
      toast("🚀 기본자료가 만들어졌습니다");
      if (afterDone) setTimeout(afterDone, 1200);
    } catch (e) {
      $("#setupStat").textContent = "";
      $("#setupResult").innerHTML = `<div class="setup-err">⚠️ ${esc(e.message)}</div>`;
    }
    btn.disabled = false;
  };
}

VIEWS.setup = async () => {
  $("#content").innerHTML = setupWizardHTML(true);
  bindSetupWizard(() => { location.hash = "entry"; });
};

// ================= 설정 =================
VIEWS.settings = async () => {
  let tab = sessionStorage.getItem("setTab") || "교회정보";
  const render = async () => {
    sessionStorage.setItem("setTab", tab);
    const master = state.user && state.user.권한 === "마스터";
    const tabs = master ? ["교회정보", "기초코드", "비품", "행사연혁", "사용자", "데이터관리"]
                        : ["교회정보", "기초코드", "비품", "행사연혁"];
    if (!tabs.includes(tab)) tab = tabs[0];
    let inner = "";
    if (tab === "교회정보") {
      const keys = ["교회명", "담임목사", "주소", "전화", "고유번호", "집례자", "직위", "교구명칭", "구역명칭", "기부금단체유형", "기부금코드"];
      inner = `<div class="form-grid">${keys.map(k => `<div class="${k === "주소" ? "w2" : ""}"><label class="f">${k}</label><input name="${k}" value="${esc(state.cfg[k] || "")}"></div>`).join("")}</div>
        <div class="muted mt8">고유번호·주소·담임목사는 기부금영수증에 인쇄됩니다.</div>
        <div class="modal-foot"><button id="cfgSave">설정 저장</button></div>`;
    } else if (tab === "기초코드") {
      const cats = [...new Set(state.codes.map(c => c.분류명))];
      const cat = sessionStorage.getItem("codeCat") || cats[0];
      const list = state.codes.map((c, i) => ({ ...c, _idx: i })).filter(c => c.분류명 === cat);
      inner = `<div class="toolbar"><select id="codeCat">${opts(cats, cat)}</select><span class="sp"></span><button class="btn-sm" id="codeAdd">+ 코드 추가</button></div>
        <table class="tbl"><thead><tr><th>코드</th><th>내용</th><th>비고</th><th></th></tr></thead>
        <tbody>${list.map(c => `<tr>
          <td class="cen" style="width:70px">${esc(c.코드)}</td>
          <td><input value="${esc(c.내용)}" data-i="${c._idx}" class="codeName" style="width:100%"></td>
          <td><input value="${esc(c.비고 || "")}" data-i="${c._idx}" class="codeBigo" style="width:100%"></td>
          <td class="cen" style="width:100px"><button class="btn-line btn-sm codeSave" data-i="${c._idx}">저장</button> <button class="btn-red btn-sm codeDel" data-i="${c._idx}">삭제</button></td>
        </tr>`).join("")}</tbody></table>
        <div class="muted mt8">기초코드는 교적카드의 직분/신급/기관 등 선택 목록으로 사용됩니다.</div>`;
    } else if (tab === "비품") {
      const rows = (await GET("/api/rows/비품")).rows;
      inner = `<div class="toolbar"><span class="muted">${rows.length}건</span><span class="sp"></span>
        <button class="btn-line btn-sm" onclick="genReport('equipment',{})">📄 비품대장 출력</button><button class="btn-sm" id="eqAdd">+ 비품 추가</button></div>
        <div class="scroll-y"><table class="tbl"><thead><tr><th>코드</th><th>품목</th><th>구입일</th><th class="num">금액</th><th>구입처</th><th></th></tr></thead>
        <tbody>${rows.map(r => `<tr>
          <td class="cen">${esc(r.비품코드)}</td><td>${esc(r.품목)}</td><td class="cen">${esc(String(r.구입일 || ""))}</td>
          <td class="num">${fmt(r.금액)}</td><td>${esc(r.구입처)}</td>
          <td class="cen"><button class="btn-line btn-sm eqEdit" data-i="${r._idx}">수정</button> <button class="btn-red btn-sm eqDel" data-i="${r._idx}">삭제</button></td>
        </tr>`).join("")}</tbody></table></div>`;
    } else if (tab === "행사연혁") {
      const rows = (await GET("/api/rows/행사연혁")).rows.slice().reverse();
      inner = `<div class="toolbar"><span class="muted">교회의 주요 행사·연혁 기록</span><span class="sp"></span><button class="btn-sm" id="evAdd">+ 기록 추가</button></div>
        <table class="tbl"><thead><tr><th>일자</th><th>내용</th><th>요약</th><th></th></tr></thead>
        <tbody>${rows.map(r => `<tr>
          <td class="cen" style="width:100px">${esc(String(r.일자 || ""))}</td><td>${esc(r.내용)}</td><td>${esc(r.요약)}</td>
          <td class="cen" style="width:100px"><button class="btn-line btn-sm evEdit" data-i="${r._idx}">수정</button> <button class="btn-red btn-sm evDel" data-i="${r._idx}">삭제</button></td>
        </tr>`).join("")}</tbody></table>`;
    } else if (tab === "사용자") {
      const rows = (await GET("/api/rows/사용자")).rows;
      const menuBoxes = (u) => {
        const mine = new Set(String(u.메뉴권한 || "").split(",").map(s => s.trim()).filter(Boolean));
        if (!mine.size && String(u.권한).trim() === "재정")
          ["entry", "ledger", "accounts", "books", "finstats", "reports"].forEach(v => mine.add(v));
        return Object.entries(VIEW_LABELS).map(([k, lab]) =>
          `<label class="perm-chk"><input type="checkbox" value="${k}" data-i="${u._idx}" class="usrMenu"
             ${mine.has(k) ? "checked" : ""} style="width:auto"> ${lab}</label>`).join("");
      };
      inner = `<div class="toolbar"><span class="muted">계정마다 사용할 메뉴를 지정합니다.
        <b>마스터</b>는 전체 메뉴 + 사용자·설정 관리, <b>일반</b>은 체크한 메뉴만 보이고 서버에서도 차단됩니다.</span>
        <span class="sp"></span><button class="btn-sm" id="usrAdd">+ 계정 추가</button></div>
        ${rows.map(u => `
        <div class="usr-card" data-i="${u._idx}">
          <div class="toolbar" style="margin-bottom:6px">
            <b style="font-size:15px">${esc(u.아이디)}</b>
            <input value="${esc(u.이름 || "")}" data-i="${u._idx}" class="usrName" placeholder="이름" style="width:110px">
            <select data-i="${u._idx}" class="usrRole">${opts(["마스터", "일반"],
              String(u.권한).trim() === "마스터" ? "마스터" : "일반")}</select>
            <label class="muted">비밀번호</label>
            <input value="${esc(u.비밀번호 || "")}" data-i="${u._idx}" class="usrPw" style="width:110px">
            <span class="sp"></span>
            <button class="btn-sm usrSave" data-i="${u._idx}">저장</button>
            <button class="btn-red btn-sm usrDel" data-i="${u._idx}">삭제</button>
          </div>
          <div class="perm-grid" data-perm="${u._idx}" style="${String(u.권한).trim() === "마스터" ? "display:none" : ""}">
            ${menuBoxes(u)}
          </div>
        </div>`).join("")}
        <div class="muted mt8">계정은 데이터/설정DB.xlsx의 [사용자] 시트에 저장됩니다. 마스터 계정은 최소 1개 남겨두세요.</div>`;
    } else {
      inner = `
        <div class="grid g2">
          <div style="border:1px solid var(--line);border-radius:10px;padding:16px">
            <h4>💾 백업</h4><p class="muted mt8">데이터 폴더 전체(엑셀 파일)를 zip으로 압축해 <b>백업 폴더</b>에 저장합니다.</p>
            <button class="mt8" onclick="doBackup()">지금 백업하기</button>
          </div>
          <div style="border:1px solid var(--line);border-radius:10px;padding:16px">
            <h4>🔄 데이터 다시 읽기</h4><p class="muted mt8">엑셀 파일을 직접 수정했다면 프로그램에 다시 불러오세요.</p>
            <button class="mt8 btn-line" id="reloadBtn">엑셀에서 다시 읽기</button>
          </div>
        </div>
        ${setupWizardHTML(false)}
        <div class="mt16" style="border:2px solid var(--accent);border-radius:10px;padding:16px;background:#f7faff">
          <h4>📥 SC2000 백업 가져오기 (rar/zip)</h4>
          <p class="muted mt8">옛 SC2000 프로그램의 백업 파일(예: B260705.rar)을 선택하면
          모든 자료를 읽어 엑셀 DB로 변환합니다. <b>현재 데이터는 자동으로 백업된 뒤 교체</b>됩니다.</p>
          <div class="toolbar mt8">
            <input type="file" id="impFile" accept=".rar,.zip">
            <button id="impGo">가져오기 시작</button>
            <span id="impStat" class="muted"></span>
          </div>
          <div id="impResult"></div>
        </div>
        <div class="mt16" style="border:1px solid var(--line);border-radius:10px;padding:16px">
          <h4>📁 데이터 위치 안내</h4>
          <p class="muted mt8">
          · 모든 자료는 <b>데이터</b> 폴더의 엑셀 파일에 저장됩니다 — 교적DB, 재정DB, 출결DB, 설정DB, 비품DB, 거래내역 폴더(장부별 파일)<br>
          · 엑셀에서 직접 열어 편집해도 됩니다. 단, <b>프로그램 사용 중에는 엑셀 파일을 닫아 두세요</b> (저장 충돌 방지).<br>
          · 시트의 열(컬럼) 이름과 순서는 바꾸지 마세요.</p>
        </div>`;
    }
    $("#content").innerHTML = `<div class="card">
      <div class="tabs">${tabs.map(tb => `<button class="${tb === tab ? "on" : ""}" data-t="${tb}">${tb}</button>`).join("")}</div>
      ${inner}</div>`;
    $$(".tabs button").forEach(b => b.onclick = () => { tab = b.dataset.t; render(); });

    if (tab === "교회정보") $("#cfgSave").onclick = async () => {
      try {
        const body = {};
        $$("#content [name]").forEach(el => body[el.name] = el.value);
        await api("PUT", "/api/settings", body);
        await refreshBoot(); toast("✅ 설정이 저장되었습니다");
      } catch (e) { oops(e); }
    };
    if (tab === "기초코드") {
      $("#codeCat").onchange = e => { sessionStorage.setItem("codeCat", e.target.value); render(); };
      $$(".codeSave").forEach(b => b.onclick = async () => {
        const i = +b.dataset.i;
        try {
          await api("PUT", `/api/rows/기초코드/${i}`, { 내용: $(`.codeName[data-i="${i}"]`).value, 비고: $(`.codeBigo[data-i="${i}"]`).value });
          await refreshBoot(); toast("✅ 저장됨");
        } catch (e) { oops(e); }
      });
      $$(".codeDel").forEach(b => b.onclick = async () => {
        if (!confirm("코드를 삭제할까요?")) return;
        try { await api("DELETE", `/api/rows/기초코드/${+b.dataset.i}`); await refreshBoot(); render(); toast("🗑️"); }
        catch (e) { oops(e); }
      });
      $("#codeAdd").onclick = () => {
        const cat = $("#codeCat").value;
        const pageNo = (state.codes.find(c => c.분류명 === cat) || {}).분류번호 || "";
        const maxCode = Math.max(0, ...state.codes.filter(c => c.분류명 === cat).map(c => +c.코드 || 0));
        modal(`기초코드 추가 — ${cat}`, `
          <div class="form-grid">
            <div><label class="f">코드</label><input id="ncCode" value="${maxCode + 1}"></div>
            <div class="w2"><label class="f">내용</label><input id="ncName"></div>
          </div>
          <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="ncSave">추가</button></div>
        `, box => {
          $("#ncSave", box).onclick = async () => {
            try {
              await api("POST", "/api/rows/기초코드", { 분류번호: pageNo, 분류명: cat, 코드: +$("#ncCode").value, 내용: $("#ncName").value.trim() });
              closeModal(); await refreshBoot(); render(); toast("✅ 추가됨");
            } catch (e) { oops(e); }
          };
        });
      };
    }
    if (tab === "비품") {
      const rows = (await GET("/api/rows/비품")).rows;
      const openEq = idx => {
        const r = idx == null ? {} : rows.find(x => x._idx === idx);
        modal(idx == null ? "비품 추가" : "비품 수정", `
          <div class="form-grid">
            <div><label class="f">비품코드</label><input id="qC" value="${esc(r.비품코드 || "")}" placeholder="예: 001-01"></div>
            <div class="w2"><label class="f">품목</label><input id="qP" value="${esc(r.품목 || "")}"></div>
            <div><label class="f">구입일</label><input type="date" id="qD" value="${esc(String(r.구입일 || today()))}"></div>
            <div><label class="f">금액</label><input id="qA" class="right" value="${fmt(r.금액)}"></div>
            <div><label class="f">기증자</label><input id="qG" value="${esc(r.기증자 || "")}"></div>
            <div class="w2"><label class="f">구입처</label><input id="qS" value="${esc(r.구입처 || "")}"></div>
            <div><label class="f">비고</label><input id="qB" value="${esc(r.비고 || "")}"></div>
          </div>
          <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="qSave">저장</button></div>
        `, box => {
          $("#qA", box).addEventListener("input", e => { const v = num(e.target.value); e.target.value = v ? fmt(v) : ""; });
          $("#qSave", box).onclick = async () => {
            try {
              const rec = { 비품코드: $("#qC").value, 품목: $("#qP").value, 구입일: $("#qD").value, 금액: num($("#qA").value), 기증자: $("#qG").value, 구입처: $("#qS").value, 비고: $("#qB").value };
              if (idx == null) await api("POST", "/api/rows/비품", rec);
              else await api("PUT", `/api/rows/비품/${idx}`, rec);
              closeModal(); render(); toast("✅ 저장됨");
            } catch (e) { oops(e); }
          };
        });
      };
      $("#eqAdd").onclick = () => openEq(null);
      $$(".eqEdit").forEach(b => b.onclick = () => openEq(+b.dataset.i));
      $$(".eqDel").forEach(b => b.onclick = async () => {
        if (!confirm("비품을 삭제할까요?")) return;
        try { await api("DELETE", `/api/rows/비품/${+b.dataset.i}`); render(); toast("🗑️"); } catch (e) { oops(e); }
      });
    }
    if (tab === "행사연혁") {
      const rows = (await GET("/api/rows/행사연혁")).rows;
      const openEv = idx => {
        const r = idx == null ? {} : rows.find(x => x._idx === idx);
        modal(idx == null ? "행사·연혁 추가" : "수정", `
          <div class="form-grid">
            <div><label class="f">일자</label><input type="date" id="vD" value="${esc(String(r.일자 || today()))}"></div>
            <div class="w2"><label class="f">내용</label><input id="vC" value="${esc(r.내용 || "")}"></div>
            <div class="w3"><label class="f">요약</label><input id="vS" value="${esc(r.요약 || "")}"></div>
            <div class="w3"><label class="f">상세</label><textarea id="vT" rows="3">${esc(r.상세 || "")}</textarea></div>
          </div>
          <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="vSave">저장</button></div>
        `, box => {
          $("#vSave", box).onclick = async () => {
            try {
              const rec = { 일자: $("#vD").value, 내용: $("#vC").value, 요약: $("#vS").value, 상세: $("#vT").value };
              if (idx == null) await api("POST", "/api/rows/행사연혁", rec);
              else await api("PUT", `/api/rows/행사연혁/${idx}`, rec);
              closeModal(); render(); toast("✅ 저장됨");
            } catch (e) { oops(e); }
          };
        });
      };
      $("#evAdd").onclick = () => openEv(null);
      $$(".evEdit").forEach(b => b.onclick = () => openEv(+b.dataset.i));
      $$(".evDel").forEach(b => b.onclick = async () => {
        if (!confirm("삭제할까요?")) return;
        try { await api("DELETE", `/api/rows/행사연혁/${+b.dataset.i}`); render(); toast("🗑️"); } catch (e) { oops(e); }
      });
    }
    if (tab === "사용자") {
      $$(".usrRole").forEach(sel => sel.onchange = () => {
        const grid = $(`[data-perm="${sel.dataset.i}"]`);
        if (grid) grid.style.display = sel.value === "마스터" ? "none" : "";
      });
      $$(".usrSave").forEach(b => b.onclick = async () => {
        const i = +b.dataset.i;
        try {
          const role = $(`.usrRole[data-i="${i}"]`).value;
          const menus = $$(`.usrMenu[data-i="${i}"]:checked`).map(c => c.value).join(",");
          if (role !== "마스터" && !menus) throw new Error("일반 계정은 메뉴를 1개 이상 체크하세요");
          await api("PUT", `/api/rows/사용자/${i}`, {
            이름: $(`.usrName[data-i="${i}"]`).value, 권한: role,
            비밀번호: $(`.usrPw[data-i="${i}"]`).value, 메뉴권한: role === "마스터" ? "" : menus });
          toast("✅ 저장됨 (해당 계정의 다음 로그인부터 적용)");
        } catch (e) { oops(e); }
      });
      $$(".usrDel").forEach(b => b.onclick = async () => {
        if (!confirm("이 계정을 삭제할까요?")) return;
        try { await api("DELETE", `/api/rows/사용자/${+b.dataset.i}`); render(); toast("🗑️"); }
        catch (e) { oops(e); }
      });
      $("#usrAdd").onclick = () => {
        modal("계정 추가", `
          <div class="form-grid">
            <div><label class="f">아이디</label><input id="nuId"></div>
            <div><label class="f">이름</label><input id="nuName"></div>
            <div><label class="f">권한</label><select id="nuRole"><option>일반</option><option>마스터</option></select></div>
            <div><label class="f">비밀번호</label><input id="nuPw"></div>
          </div>
          <div id="nuPerms"><label class="f">사용할 메뉴 선택</label>
            <div class="perm-grid">${Object.entries(VIEW_LABELS).map(([k, lab]) =>
              `<label class="perm-chk"><input type="checkbox" value="${k}" class="nuMenu" style="width:auto"> ${lab}</label>`).join("")}
            </div></div>
          <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="nuSave">추가</button></div>
        `, box => {
          $("#nuRole", box).onchange = e => { $("#nuPerms").style.display = e.target.value === "마스터" ? "none" : ""; };
          $("#nuSave", box).onclick = async () => {
            try {
              if (!$("#nuId").value.trim() || !$("#nuPw").value) throw new Error("아이디와 비밀번호를 입력하세요");
              const role = $("#nuRole").value;
              const menus = $$(".nuMenu:checked", box).map(c => c.value).join(",");
              if (role !== "마스터" && !menus) throw new Error("메뉴를 1개 이상 체크하세요");
              await api("POST", "/api/rows/사용자", { 아이디: $("#nuId").value.trim(), 이름: $("#nuName").value.trim(),
                권한: role, 비밀번호: $("#nuPw").value, 메뉴권한: role === "마스터" ? "" : menus });
              closeModal(); render(); toast("✅ 계정 추가됨");
            } catch (e) { oops(e); }
          };
        });
      };
    }
    if (tab === "데이터관리") {
      bindSetupWizard(null);
      $("#reloadBtn").onclick = async () => {
        try { await api("POST", "/api/reload"); await refreshBoot(); toast("🔄 엑셀 데이터를 다시 불러왔습니다"); }
        catch (e) { oops(e); }
      };
      $("#impGo").onclick = async () => {
        const f = $("#impFile").files[0];
        if (!f) return toast("백업 파일을 먼저 선택하세요", true);
        if (!confirm(`'${f.name}' 백업을 가져올까요?\n현재 데이터는 백업 폴더에 저장된 뒤 교체됩니다.`)) return;
        $("#impGo").disabled = true;
        $("#impStat").textContent = "⏳ 변환 중입니다... (수만 건이면 1~2분 걸릴 수 있습니다)";
        try {
          const fd = new FormData();
          fd.append("file", f);
          const res = await fetch("/api/import", { method: "POST", body: fd });
          const d = await res.json();
          if (!res.ok || d.ok === false) throw new Error(d.error || "가져오기 실패");
          $("#impStat").textContent = "";
          $("#impResult").innerHTML = `<div class="mt8" style="background:#eaf6ef;border-radius:8px;padding:12px">
            ✅ <b>가져오기 완료</b> — 거래 ${fmt(d.거래건수)}건 (수입 ${fmt(d.수입합계)}원 / 지출 ${fmt(d.지출합계)}원)
            <div class="muted" style="margin-top:6px">원본과 대조 검증을 통과했습니다.
            이전 데이터: 백업 폴더의 ${esc(d.이전백업 || "-")}</div></div>`;
          state.ledgerCache = {};
          await refreshBoot();
          toast("📥 백업 가져오기 완료");
        } catch (e) {
          $("#impStat").textContent = "";
          $("#impResult").innerHTML = `<div class="mt8" style="background:#fdeeee;border-radius:8px;padding:12px">⚠️ ${esc(e.message)}</div>`;
        }
        $("#impGo").disabled = false;
      };
    }
  };
  render();
};

// ================= 시작 =================
(async function init() {
  try {
    await refreshBoot();
    route();
  } catch (e) {
    if (e.message === "__login__") return;
    $("#content").innerHTML = `<div class="card"><div class="empty">서버 연결 실패: ${esc(e.message)}<br>프로그램을 다시 실행해 주세요.</div></div>`;
  }
})();
// EOF-app
