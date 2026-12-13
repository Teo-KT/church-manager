/* 교회관리 프로그램 — 대시보드 · 재정 화면 */
"use strict";

// ================= 대시보드 =================
VIEWS.dashboard = async () => {
  const d = await GET("/api/stats/dashboard");
  const f = d.재정;
  const cards = [];
  if (d.등록교인 !== undefined) cards.push(`<div class="stat"><div class="lab">등록교인</div><div class="val navy">${fmt(d.등록교인)}명</div><div class="sub2">출석 대상(활동) ${fmt(d.활동교인)}명 · ${fmt(d.가족수)}가정</div></div>`);
  if (f) {
    cards.push(`<div class="stat"><div class="lab">이번 주 수입 / 지출</div><div class="val green">${fmt(f.이번주수입)}<small>원</small></div><div class="sub2">지출 ${fmt(f.이번주지출)}원</div></div>`);
    cards.push(`<div class="stat"><div class="lab">올해 수입 · ${esc(f.장부명)}</div><div class="val green">${fmt(f.수입)}<small>원</small></div><div class="sub2">지출 ${fmt(f.지출)}원</div></div>`);
    cards.push(`<div class="stat"><div class="lab">현재 잔액</div><div class="val navy">${fmt(f.잔액)}<small>원</small></div><div class="sub2">${esc(f.장부명)} 기준</div></div>`);
  }
  let html = `<div class="grid g4">${cards.join("")}</div>`;
  if (f) {
    html += `<div class="grid g2 mt16">
      <div class="card"><h3>월별 수입·지출 <span class="muted">${esc(f.장부명)}</span></h3>
        <div class="chart-wrap">${chartBars(f.월별.map(m => ({ label: m.월 + "월", a: m.수입, b: m.지출 })))}</div>
        <div class="legend"><span><i class="lg-in"></i>수입</span><span><i class="lg-out"></i>지출</span></div></div>
      <div class="card"><h3>최근 거래 ${canView("ledger") ? `<a href="#ledger" class="muted">금전출납부 →</a>` : ""}</h3>
        <table class="tbl"><tbody>${(f.최근거래 || []).map(t => `<tr>
          <td class="cen muted nowrap">${shortDate(t.날짜)}</td>
          <td>${esc(t.내역 || memberName(t.교인번호) || "-")}<div class="muted sm">${esc(t.관)} · ${esc(t.목)}</div></td>
          <td class="num ${t.구분 === "수입" ? "in" : "out"}">${t.구분 === "수입" ? "+" : "−"}${fmt(t.금액)}</td></tr>`).join("") || `<tr><td class="empty">거래 없음</td></tr>`}
        </tbody></table></div></div>`;
  }
  if (d.생일자 !== undefined) {
    const b = d.생일자;
    html += `<div class="grid g3 mt16">
      <div class="card"><h3>다가오는 생일 <a href="#calendar" class="muted">일정 →</a></h3>
        ${b.length ? `<table class="tbl"><tbody>${b.map(x => `<tr class="${x.남은날 === 0 ? "today-row" : ""}">
          <td class="cen nowrap">${shortDate(x.날짜)} <span class="muted">(${DOW[parseYmd(x.날짜).getDay()]})</span></td>
          <td><b>${esc(x.성명)}</b> <span class="muted">${esc(x.직분 || "")}${x.음력 ? " · 음력" : ""}</span></td>
          <td class="muted right nowrap">${x.남은날 === 0 ? "<b class='in'>오늘</b>" : x.남은날 > 0 ? `${x.남은날}일 후` : `${-x.남은날}일 전`}</td></tr>`).join("")}</tbody></table>`
        : `<div class="empty">2주 안에 생일인 교인이 없습니다</div>`}</div>
      <div class="card"><h3>주별 출석 <span class="muted">${esc(d.출석모임 || "")} · ${new Date().getFullYear()}년</span></h3>
        ${d.주별출석.some(v => v) ? chartLine(d.주별출석.slice(0, Math.max(d.최근주차, 8)), "#2f6fed") : `<div class="empty">올해 출석 기록이 없습니다</div>`}
        <div class="muted right mt8">최근 기록: ${d.최근주차 ? `${d.최근주차}주 (${shortDate(weekSunday(new Date().getFullYear(), d.최근주차))})` : "-"}</div></div>
      <div class="card"><h3>최근 심방</h3>
        ${d.최근심방 ? (d.최근심방.length ? `<table class="tbl"><tbody>${d.최근심방.map(v => `<tr><td class="cen muted nowrap">${shortDate(v.심방일)}</td><td>${esc(memberName(v.교인번호))} <div class="muted sm clamp1">${esc(v.제목 || "")}</div></td></tr>`).join("")}</tbody></table>` : `<div class="empty">심방 기록 없음</div>`) : `<div class="empty">심방 기록을 볼 권한이 없습니다</div>`}</div>
    </div>`;
  }
  $("#content").innerHTML = html;
};

// ================= 수입·지출 입력 =================
function parseAmt(s) {
  s = String(s || "").trim().replace(/[,\s원]/g, "");
  const neg = s.startsWith("-");
  s = s.replace(/^-/, "");
  let v;
  const m = s.match(/^(\d+(?:\.\d+)?)만(\d*)$/);
  if (m) v = Math.round(parseFloat(m[1]) * 10000) + (+m[2] || 0);
  else v = /^\d+(\.\d+)?$/.test(s) ? Math.round(+s) : 0;
  return neg ? -v : v;
}

VIEWS.entry = async () => {
  const yno = state.book, book = bookOf(yno);
  if (!book) { $("#content").innerHTML = `<div class="card empty">장부가 없습니다. [장부관리]에서 장부를 먼저 만드세요.</div>`; return; }
  const [accR, trR] = await Promise.all([GET(`/api/accounts?book=${yno}`), GET(`/api/transactions?book=${yno}`)]);
  const accs = accR.rows;
  let all = trR.rows;
  state.ledgerCache[yno] = all;
  let gubun = sessionStorage.getItem("entGubun") || "수입";
  let selDate = sessionStorage.getItem("entDate") || lastSunday();
  let selAcc = null;
  const recentKey = () => `recent_${yno}_${gubun}`;
  const getRecent = () => { try { return JSON.parse(localStorage.getItem(recentKey()) || "[]"); } catch (e) { return []; } };
  const addRecent = code => { try { localStorage.setItem(recentKey(), JSON.stringify([code, ...getRecent().filter(c => c !== code)].slice(0, 8))); } catch (e) { } };

  $("#content").innerHTML = `
  <div class="card entry-top">
    <div class="gubun-big"><button id="egIn" class="in">헌금·수입</button><button id="egOut" class="out">지출</button></div>
    <div class="entry-date">
      <label class="muted" for="eDate">날짜</label><input type="date" id="eDate" value="${selDate}">
      <button class="btn-line btn-sm" id="eSunday">지난 주일</button><button class="btn-line btn-sm" id="eToday">오늘</button>
      <span class="badge blue" id="eWeekLab"></span><span id="eRangeWarn"></span>
    </div>
    <span class="sp"></span><span class="muted">${esc(book.장부명)}</span>
  </div>
  <div class="entry-wrap">
    <div class="card acc-panel">
      <input id="accFilter" placeholder="항목 찾기 (예: 십일조)" class="w100">
      <div id="accBox" class="acc-scroll"></div>
    </div>
    <div class="card entry-main">
      <div id="selAccLab" class="sel-acc">먼저 항목 목록에서 헌금·지출 항목을 고르세요</div>
      <div class="tabs"><button class="on" id="modeOne">한 건씩 입력</button><button id="modeBatch">명단 붙여넣기</button><button id="modeExcel">엑셀 파일로 올리기</button></div>
      <div id="paneExcel" class="hidden">
        <div class="upload-box">
          <div class="up-step"><span class="step-no">1</span><div><b>서식 받기</b><div class="muted sm">이 장부의 계정 목록이 들어 있는 엑셀 서식</div></div>
            <a class="btn btn-line btn-sm" href="/api/fin/import/template?book=${yno}">${icon("excel")} 서식 내려받기</a></div>
          <div class="up-step"><span class="step-no">2</span><div><b>파일 고르기</b><div class="muted sm"><b>은행 입출금 내역</b>(인터넷뱅킹에서 받은 xls·xlsx·CSV 그대로) 또는 서식</div></div>
            <input type="file" id="upFile" accept=".xlsx,.xlsm,.xls,.csv,.htm,.html"></div>
          <div class="up-step"><span class="step-no">3</span><div><b>기본값</b><div class="muted sm">구분이 없으면 <select id="upGubun" class="sm"><option>수입</option><option>지출</option></select>, 계정이 없으면 <select id="upAcc" class="sm"></select></div></div>
            <button id="upGo">다시 읽기</button></div>
          <p class="muted sm mt8">은행 파일은 입금=수입, 출금=지출로 나누고, 보낸분 이름을 교인과 연결합니다. "김철수십일조"처럼 적힌 것은 이름과 헌금 종류로 나눕니다.
          한 번 확인해 등록한 이름·거래처는 기억해서 다음부터 같은 계정으로 자동 분류합니다. ([설정 → 자동분류]에서 지울 수 있음)<br>
          파일을 고르면 <b>한 줄씩 확인 창</b>이 차례로 뜹니다. 이름·계정·금액을 확인하고 고칠 것은 고친 뒤 <b>Enter</b>(등록하고 다음)를 누르세요. 애매한 줄은 [건너뛰기]로 넘기면 아래 표에 남습니다. 이미 등록된 것과 같은 거래는 <b>중복 의심</b>으로 표시됩니다.</p>
        </div>
        <div id="upPrev"></div>
      </div>
      <div id="paneBatch" class="hidden">
        <div class="muted mb6">한 줄에 <b>「이름 금액」</b>을 적거나, 엑셀에서 두 칸(이름·금액)을 복사해 붙여 넣으세요.
          동명이인은 「이름 교인번호 금액」, 무명은 금액만 적습니다.</div>
        <div class="batch-grid">
          <textarea id="batchText" rows="11" placeholder="김철수 50000&#10;이영희 3만&#10;홍길동 000101 100,000&#10;20000"></textarea>
          <div><div id="batchPreview" class="scroll-y" style="max-height:250px"></div>
            <button id="batchGo" class="btn-green mt8 w100" disabled>등록</button></div>
        </div>
      </div>
      <div id="paneOne">
        <div class="entry-line">
          <div class="ac-wrap" style="flex:1.4"><input id="eName" class="big-input" autocomplete="off" disabled>
            <div class="hint" id="eNameHint"></div></div>
          <div style="flex:1"><input id="eAmt" class="big-input right" placeholder="금액" inputmode="numeric" disabled>
            <div class="hint">"5만", "3.5만" 가능 · 정정은 "-" 붙여 입력</div></div>
          <button id="eSave" class="btn-green big-btn" disabled>등록<br><small>Enter</small></button>
        </div>
      </div>
      <div id="dayList"></div>
    </div>
  </div>`;
  const nameEl = $("#eName"), amtEl = $("#eAmt"), saveBtn = $("#eSave");

  function renderAccPanel() {
    const filter = $("#accFilter").value.trim().toLowerCase();
    const list = accs.filter(a => a.구분 === gubun && (!filter || (a.관 + a.항 + a.목).toLowerCase().includes(filter)));
    const recent = getRecent().map(c => list.find(a => String(a.계정코드) === c)).filter(Boolean);
    const daySum = {};
    all.forEach(t => { if (t.날짜 === selDate && t.구분 === gubun) daySum[t.계정코드] = (daySum[t.계정코드] || 0) + t.금액; });
    const btn = a => `<button class="acc-btn ${selAcc && selAcc.계정코드 === a.계정코드 ? "on" : ""}" data-code="${esc(a.계정코드)}">
      <span>${esc(a.목)}</span>${daySum[a.계정코드] ? `<span class="acc-sum">${fmt(daySum[a.계정코드])}</span>` : ""}</button>`;
    let html = recent.length && !filter ? `<div class="acc-group">★ 자주 쓰는 항목</div>` + recent.map(btn).join("") : "";
    const byGwan = {};
    list.forEach(a => { (byGwan[a.관] = byGwan[a.관] || []).push(a); });
    for (const g of Object.keys(byGwan)) html += `<div class="acc-group">${esc(g)}</div>` + byGwan[g].map(btn).join("");
    const box = $("#accBox"), keep = box.scrollTop;
    box.innerHTML = html || `<div class="empty">계정과목이 없습니다.<br>[계정과목·예산]에서 추가하세요.</div>`;
    box.scrollTop = keep;
    $$(".acc-btn", box).forEach(b => b.onclick = () => {
      selAcc = accs.find(a => a.구분 === gubun && String(a.계정코드) === b.dataset.code);
      $$(".acc-btn", box).forEach(x => x.classList.toggle("on", x.dataset.code === b.dataset.code));
      applyAcc(); nameEl.focus();
    });
  }
  function applyAcc() {
    const on = !!selAcc;
    nameEl.disabled = amtEl.disabled = saveBtn.disabled = !on;
    if (!on) { $("#selAccLab").innerHTML = "먼저 항목 목록에서 헌금·지출 항목을 고르세요"; return; }
    $("#selAccLab").innerHTML = `<span class="badge ${gubun === "수입" ? "in" : "out"}">${gubun}</span> <b>${esc(selAcc.관)} › ${esc(selAcc.목)}</b> <span class="muted">(${esc(selAcc.항)})</span>`;
    nameEl.placeholder = gubun === "수입" ? "이름 (교인 자동 연결) — 비우면 무명" : "지출 내용";
    $("#eNameHint").textContent = gubun === "수입" ? "이름 → Enter → 금액 → Enter 로 연속 입력" : "내용 → Enter → 금액 → Enter";
    if ($("#batchText").value) renderBatchPreview();
  }
  const updDate = () => {
    $("#eWeekLab").textContent = `${selDate.slice(0, 4)}년 ${weekLabel(selDate)}`;
    const out = selDate < String(book.시작일) || selDate > String(book.종료일);
    $("#eRangeWarn").innerHTML = out ? `<span class="badge warn">장부 기간(${book.시작일}~${book.종료일}) 밖의 날짜</span>` : "";
  };
  const setGubun = g => {
    gubun = g; sessionStorage.setItem("entGubun", g);
    $("#egIn").classList.toggle("on", g === "수입"); $("#egOut").classList.toggle("on", g === "지출");
    selAcc = null; renderAccPanel(); applyAcc(); renderDayList();
  };
  $("#egIn").onclick = () => setGubun("수입");
  $("#egOut").onclick = () => setGubun("지출");
  $("#eDate").onchange = e => { if (!e.target.value) return; selDate = e.target.value; sessionStorage.setItem("entDate", selDate); updDate(); renderAccPanel(); renderDayList(); };
  $("#eSunday").onclick = () => { $("#eDate").value = lastSunday(); $("#eDate").dispatchEvent(new Event("change")); };
  $("#eToday").onclick = () => { $("#eDate").value = today(); $("#eDate").dispatchEvent(new Event("change")); };
  $("#accFilter").oninput = renderAccPanel;

  attachAC(nameEl, m => {
    if (gubun !== "수입") return;
    nameEl.value = m.성명; nameEl.dataset.code = m.교인번호;
    $("#eNameHint").innerHTML = `<span class="ok-hint">✓ ${esc(m.성명)} (${m.교인번호}${m.직분 ? " · " + esc(m.직분) : ""}) 연결됨</span>`;
    amtEl.focus();
  });
  nameEl.addEventListener("input", () => {
    delete nameEl.dataset.code;
    if (gubun !== "수입") return;
    const q = nameEl.value.trim();
    const same = state.members.filter(m => m.성명 === q);
    $("#eNameHint").innerHTML = !q ? "이름을 비우면 <b>무명</b>으로 등록됩니다"
      : same.length > 1 ? `<span class="warn-hint">동명이인 ${same.length}명 — 목록에서 고르세요</span>`
      : same.length ? "Enter = 교인 연결" : "교인이 아니면 <b>방문</b>(비교인)으로 등록됩니다";
  });
  nameEl.addEventListener("keydown", e => { if (e.key === "Enter" && !e.isComposing && !$(".ac-list")) { amtEl.focus(); e.preventDefault(); } });
  amtEl.addEventListener("input", () => {
    const raw = amtEl.value;
    if (/만[\d,]*$/.test(raw) || raw === "-") return;
    const v = num(raw);
    amtEl.value = v ? (v < 0 ? "-" : "") + fmt(Math.abs(v)) : raw.replace(/[^\d,만.-]/g, "");
  });
  amtEl.addEventListener("keydown", e => { if (e.key === "Enter" && !e.isComposing) { save(); e.preventDefault(); } });
  saveBtn.onclick = save;

  let saving = false;
  async function save() {
    if (saving || !selAcc) return;
    const v = parseAmt(amtEl.value);
    if (!v) { amtEl.focus(); return toast("금액을 입력하세요", true); }
    const name = nameEl.value.trim();
    if (gubun === "수입" && name && !nameEl.dataset.code && state.members.filter(m => m.성명 === name && isActive(m)).length === 1) {
      nameEl.dataset.code = state.members.find(m => m.성명 === name && isActive(m)).교인번호;
    }
    saving = true; saveBtn.disabled = true;
    try {
      const r = await api("POST", "/api/transactions", { 장부번호: yno, 날짜: selDate, 구분: gubun, 계정코드: selAcc.계정코드,
        내역: name, 교인번호: gubun === "수입" ? (nameEl.dataset.code || "") : "", 금액: v });
      all.push(r.row); addRecent(String(selAcc.계정코드));
      nameEl.value = ""; amtEl.value = ""; delete nameEl.dataset.code;
      $("#eNameHint").innerHTML = `<span class="ok-hint">✓ 등록: ${esc(r.row.내역 || r.row.유형)} ${fmt(v)}원 (${esc(r.row.유형 || gubun)})</span>`;
      renderDayList(); renderAccPanel();
    } catch (e) { oops(e); }
    saving = false; saveBtn.disabled = false; nameEl.focus();
  }

  // ---------- 명단 일괄 ----------
  const setMode = mode => {
    $("#modeOne").classList.toggle("on", mode === "one"); $("#modeBatch").classList.toggle("on", mode === "batch"); $("#modeExcel").classList.toggle("on", mode === "excel");
    $("#paneOne").classList.toggle("hidden", mode !== "one"); $("#paneBatch").classList.toggle("hidden", mode !== "batch"); $("#paneExcel").classList.toggle("hidden", mode !== "excel");
    $("#selAccLab").classList.toggle("hidden", mode === "excel"); $("#dayList").classList.toggle("hidden", mode === "excel");
    $(".acc-panel").classList.toggle("hidden", mode === "excel"); $(".entry-wrap").classList.toggle("single", mode === "excel");
    sessionStorage.setItem("entMode", mode);
    if (mode === "batch") $("#batchText").focus(); else if (mode === "one") nameEl.focus();
  };
  $("#modeOne").onclick = () => setMode("one");
  $("#modeBatch").onclick = () => setMode("batch");
  $("#modeExcel").onclick = () => setMode("excel");
  setupExcelUpload(yno, accs, rows => { all.push(...rows); state.ledgerCache[yno] = all; renderAccPanel(); renderDayList(); });
  function parseBatch() {
    const items = [], errs = [];
    $("#batchText").value.split("\n").forEach((ln, i) => {
      const t0 = ln.trim().replace(/\t+/g, " ");
      if (!t0) return;
      let m0 = t0.match(/^(.*?)\s*(\d{6})?\s+(-?[\d,.]+만?[\d,]*)\s*원?$/) || t0.match(/^()()(-?[\d,.]+만?[\d,]*)\s*원?$/);
      if (!m0) { errs.push(`${i + 1}줄`); return; }
      const nm = (m0[1] || "").trim(), code = m0[2] || "", amt = parseAmt(m0[3]);
      if (!amt) { errs.push(`${i + 1}줄(금액)`); return; }
      let mem = code ? memberOf(code) : null, warn = "";
      if (code && !mem) warn = "번호 없음";
      if (!code && nm && gubun === "수입") {
        const same = state.members.filter(x => x.성명 === nm && x.재적구분 !== "사망자");
        const act = same.filter(isActive);
        if (act.length === 1 || same.length === 1) mem = act[0] || same[0];
        else if (same.length > 1) warn = `동명이인 ${same.length}명`;
      }
      items.push({ 이름: nm, 금액: amt, 교인번호: mem && gubun === "수입" ? mem.교인번호 : "", warn });
    });
    return { items, errs };
  }
  function renderBatchPreview() {
    const { items, errs } = parseBatch();
    const total = items.reduce((s, x) => s + x.금액, 0);
    const bad = items.filter(x => x.warn).length;
    $("#batchPreview").innerHTML = `${errs.length ? `<div class="warn-hint mb6">읽지 못한 줄: ${errs.join(", ")}</div>` : ""}
      <table class="tbl compact"><thead><tr><th>이름</th><th>연결</th><th class="num">금액</th></tr></thead>
      <tbody>${items.map(x => `<tr><td>${esc(x.이름 || "(무명)")}</td><td class="cen">${x.warn ? `<span class="badge warn">${esc(x.warn)}</span>` : x.교인번호 ? `<span class="badge blue">${x.교인번호}</span>` : `<span class="badge gray">${x.이름 ? "방문" : "무명"}</span>`}</td><td class="num">${fmt(x.금액)}</td></tr>`).join("")}</tbody>
      <tfoot><tr><td>${items.length}건</td><td></td><td class="num">${fmt(total)}</td></tr></tfoot></table>`;
    $("#batchGo").disabled = !items.length || !selAcc || bad > 0;
    $("#batchGo").textContent = bad ? `확인이 필요한 줄 ${bad}개` : items.length ? `${items.length}건 · ${fmt(total)}원 등록` : "등록";
  }
  $("#batchText").addEventListener("input", renderBatchPreview);
  $("#batchGo").onclick = async () => {
    const { items } = parseBatch();
    if (!items.length || !selAcc) return;
    $("#batchGo").disabled = true;
    try {
      const r = await api("POST", "/api/transactions/batch", { 장부번호: yno, 날짜: selDate, 구분: gubun, 계정코드: selAcc.계정코드,
        items: items.map(x => ({ 내역: x.이름, 교인번호: x.교인번호, 금액: x.금액 })) });
      all.push(...r.rows); addRecent(String(selAcc.계정코드));
      $("#batchText").value = ""; renderBatchPreview(); renderDayList(); renderAccPanel();
      toast(`✓ ${r.건수}건 · ${fmt(r.합계)}원 등록 (${esc(selAcc.목)})`);
    } catch (e) { oops(e); $("#batchGo").disabled = false; }
  };

  function renderDayList() {
    const rows = all.filter(t => t.날짜 === selDate && t.구분 === gubun).sort((a, b) => b.번호 - a.번호);
    const total = rows.reduce((s, t) => s + t.금액, 0);
    const other = all.filter(t => t.날짜 === selDate && t.구분 !== gubun).reduce((s, t) => s + t.금액, 0);
    const accSub = selAcc ? rows.filter(t => t.계정코드 === selAcc.계정코드).reduce((s, t) => s + t.금액, 0) : 0;
    $("#dayList").innerHTML = `
      <div class="day-head"><b>${selDate} (${DOW[parseYmd(selDate).getDay()]}) ${gubun} 내역</b>
        <span class="muted">${rows.length}건 · 합계 <b class="${gubun === "수입" ? "in" : "out"}">${fmt(total)}원</b>
        ${selAcc ? ` · ${esc(selAcc.목)} ${fmt(accSub)}원` : ""}${other ? ` · (${gubun === "수입" ? "지출" : "수입"} ${fmt(other)}원)` : ""}</span></div>
      ${rows.length ? `<div class="scroll-y" style="max-height:42vh"><table class="tbl">
        <thead><tr><th>항목</th><th>내역</th><th>구분</th><th class="num">금액</th><th></th></tr></thead>
        <tbody>${rows.map(t => `<tr>
          <td>${esc(t.관)} › ${esc(t.목)}</td>
          <td>${esc(t.내역 || (t.교인번호 ? memberName(t.교인번호) : ""))}${t.교인번호 ? ` <span class="badge gray">${esc(t.교인번호)}</span>` : ""}</td>
          <td class="cen">${t.유형 ? `<span class="badge ${t.유형 === "성도" ? "blue" : "gray"}">${esc(t.유형)}</span>` : ""}</td>
          <td class="num ${gubun === "수입" ? "in" : "out"}">${fmt(t.금액)}</td>
          <td class="cen nowrap"><button class="btn-line btn-xs" onclick="editTrans('${yno}',${t.번호})">수정</button>
            <button class="btn-red btn-xs" onclick="delTrans('${yno}',${t.번호},true)">삭제</button></td></tr>`).join("")}</tbody></table></div>`
        : `<div class="empty">이 날짜에 입력된 ${gubun} 내역이 없습니다</div>`}`;
  }
  window._entryRefresh = (removedNo, updated) => {
    if (removedNo) all = all.filter(t => t.번호 !== removedNo);
    if (updated) { const i = all.findIndex(t => t.번호 === updated.번호); if (i >= 0) all[i] = updated; }
    state.ledgerCache[yno] = all; renderDayList(); renderAccPanel();
  };
  updDate(); setGubun(gubun);
  if (sessionStorage.getItem("entMode") === "excel") setMode("excel");
};

// ---------- 엑셀 파일로 올리기 (미리보기 → 확인 → 등록) ----------
function setupExcelUpload(yno, accs, onAdded) {
  let rows = [], filter = "";
  const accOpts = (g, sel) => accountSelect(accs, g, sel);
  const fillDefault = () => { $("#upAcc").innerHTML = `<option value="">(화면에서 고르기)</option>` + accs.filter(a => a.구분 === $("#upGubun").value).map(a => `<option value="${esc(a.계정코드)}">${esc(a.관)} › ${esc(a.목)}</option>`).join(""); };
  $("#upGubun").onchange = fillDefault; fillDefault();
  const recheck = r => {
    const m = [];
    if (!r.날짜) m.push("날짜");
    if (!r.계정코드) m.push("계정");
    if (!r.금액) m.push("금액");
    if (r.후보 && r.후보.length && !r.교인번호 && !r.교인아님) m.push("교인");
    r.부족 = m;
    if (!m.length && r.상태 === "확인필요") r.상태 = "확인됨";
    if (m.length && r.상태 !== "확인필요") r.상태 = "확인필요";
  };
  const STATUS = { 정상: "in", 확인됨: "in", 주의: "warn", 중복의심: "warn", 확인필요: "out", 등록됨: "gray" };
  function draw() {
    if (!rows.length) { $("#upPrev").innerHTML = ""; return; }
    const cnt = s => rows.filter(r => r.상태 === s).length;
    const sel = rows.filter(r => r.선택 && !r.done && !r.부족.length);
    const vis = rows.filter(r => !filter || r.상태 === filter || (filter === "남은것" && !r.done));
    $("#upPrev").innerHTML = `
      <div class="toolbar up-sum">
        ${[["", `전체 ${rows.length}`], ["정상", `정상 ${cnt("정상") + cnt("확인됨")}`], ["주의", `주의 ${cnt("주의")}`], ["중복의심", `중복 의심 ${cnt("중복의심")}`], ["확인필요", `확인 필요 ${cnt("확인필요")}`], ["등록됨", `등록됨 ${cnt("등록됨")}`]]
          .map(([k, lab]) => `<span class="chip ${filter === k ? "on" : ""}" data-f="${k}">${lab}</span>`).join("")}
        <span class="sp"></span>${rows.some(r => !r.done) ? `<button class="btn-sm" id="upReview">한 줄씩 확인</button>` : ""}<label class="chk"><input type="checkbox" id="upAll"> 등록할 수 있는 줄 모두 고르기</label>
        <button class="btn-green" id="upCommit" ${sel.length ? "" : "disabled"}>고른 ${sel.length}건 · ${fmt(sel.reduce((s, r) => s + r.금액, 0))}원 등록</button></div>
      <div class="scroll-y" style="max-height:60vh"><table class="tbl compact up-tbl"><thead><tr><th></th><th>행</th><th>날짜</th><th>구분</th><th>계정</th><th>이름 / 내역</th><th class="num">금액</th><th>확인할 점</th><th></th></tr></thead>
      <tbody>${vis.map(r => { const i = rows.indexOf(r); return `<tr class="${r.done ? "done-row" : r.상태 === "확인필요" ? "need-row" : ""}" data-i="${i}">
        <td class="cen"><input type="checkbox" class="upSel" ${r.선택 ? "checked" : ""} ${r.done || r.부족.length ? "disabled" : ""}></td>
        <td class="cen muted">${r.행}</td>
        <td><input type="date" class="upDate" value="${esc(r.날짜)}" ${r.done ? "disabled" : ""}></td>
        <td><select class="upGub" ${r.done ? "disabled" : ""}>${opts(["수입", "지출"], r.구분)}</select></td>
        <td><select class="upAccSel ${r.계정코드 ? "" : "missing"}" ${r.done ? "disabled" : ""}>${accOpts(r.구분, r.계정코드)}</select></td>
        <td><div class="ac-wrap"><input class="upName" value="${esc(r.내역)}" ${r.done ? "disabled" : ""} autocomplete="off"></div>
          ${r.후보 && r.후보.length && !r.done ? `<select class="upCand ${r.교인번호 || r.교인아님 ? "" : "missing"}"><option value="">동명이인 — 누구인가요?</option>${r.후보.map(c => `<option value="${c.교인번호}" ${c.교인번호 === r.교인번호 ? "selected" : ""}>${esc(c.성명)} ${c.교인번호} · ${esc(c.설명)}</option>`).join("")}<option value="__none" ${r.교인아님 ? "selected" : ""}>교인 아님 (방문)</option></select>` : ""}
          ${r.교인번호 && !(r.후보 && r.후보.length) ? `<span class="badge blue">${r.교인번호}</span>` : r.구분 === "수입" && !r.교인번호 ? `<span class="badge gray">${r.내역 ? "방문" : "무명"}</span>` : ""}
          ${(r.원문 && r.원문 !== r.내역) || r.적요 ? `<div class="muted sm" title="은행 파일에 적힌 내용">원문: ${esc(r.원문 || "")}${r.적요 ? ` · ${esc(r.적요)}` : ""}</div>` : ""}</td>
        <td><input class="upAmt right" value="${fmt(r.금액)}" ${r.done ? "disabled" : ""}></td>
        <td class="up-msg"><span class="badge ${STATUS[r.상태] || "gray"}">${r.상태}</span> ${esc((r.메시지 || []).join(" · "))}${(r.안내 || []).length ? `<div class="muted sm">${esc(r.안내.join(" · "))}</div>` : ""}</td>
        <td class="cen">${r.done ? "✓" : `<button class="btn-xs btn-line upOne" ${r.부족.length ? "disabled" : ""}>등록</button>`}</td></tr>`; }).join("")}</tbody></table></div>`;
    $$("[data-f]").forEach(c => c.onclick = () => { filter = c.dataset.f; draw(); });
    const rv = $("#upReview"); if (rv) rv.onclick = () => review();
    $("#upAll").onchange = e => { rows.forEach(r => { if (!r.done && !r.부족.length) r.선택 = e.target.checked; }); draw(); };
    $("#upCommit").onclick = () => commit(rows.filter(r => r.선택 && !r.done && !r.부족.length));
    $$("#upPrev tr[data-i]").forEach(tr => {
      const r = rows[+tr.dataset.i];
      const upd = () => { recheck(r); draw(); };
      $(".upSel", tr).onchange = e => { r.선택 = e.target.checked; draw(); };
      $(".upDate", tr).onchange = e => { r.날짜 = e.target.value; upd(); };
      $(".upGub", tr).onchange = e => { r.구분 = e.target.value; r.계정코드 = ""; if (r.구분 === "지출") { r.교인번호 = ""; r.후보 = []; } upd(); };
      $(".upAccSel", tr).onchange = e => { r.계정코드 = e.target.value; r.선택 = !!r.계정코드; upd(); };
      $(".upAmt", tr).onchange = e => { r.금액 = parseAmt(e.target.value); upd(); };
      const nm = $(".upName", tr);
      nm.onchange = () => { r.내역 = nm.value.trim(); if (!nm.dataset.picked) { r.교인번호 = ""; } delete nm.dataset.picked; upd(); };
      if (r.구분 === "수입") attachAC(nm, m => { nm.dataset.picked = "1"; r.내역 = m.성명; r.교인번호 = m.교인번호; r.후보 = []; r.선택 = true; upd(); });
      const cd = $(".upCand", tr);
      if (cd) cd.onchange = e => { r.교인아님 = e.target.value === "__none"; r.교인번호 = r.교인아님 ? "" : e.target.value; r.선택 = !!(r.교인번호 || r.교인아님); upd(); };
      const one = $(".upOne", tr); if (one) one.onclick = () => commit([r]);
    });
  }
  // ---------- 한 줄씩 확인 (대화상자) ----------
  function review(startAt) {
    const todo = () => rows.map((r, i) => i).filter(i => !rows[i].done && !rows[i].건너뜀);
    let cur = startAt ?? todo()[0];
    if (cur === undefined) { rows.forEach(r => delete r.건너뜀); cur = todo()[0]; }
    if (cur === undefined) return toast("확인할 줄이 남아 있지 않습니다");
    const startDone = rows.filter(r => r.done).length;
    let busy = false;
    const nextIdx = from => { for (let i = from + 1; i < rows.length; i++) if (!rows[i].done && !rows[i].건너뜀) return i; return undefined; };
    const prevIdx = from => { for (let i = from - 1; i >= 0; i--) if (!rows[i].done) return i; return undefined; };
    const finish = () => {
      const reg = rows.filter(r => r.done).length - startDone, skip = rows.filter(r => !r.done).length;
      rows.forEach(r => delete r.건너뜀);
      $("#rvBox").innerHTML = `<div class="rv-end"><div class="rv-end-ic">✓</div>
        <b>확인을 마쳤습니다</b><p>이번에 <b>${reg}건</b>을 등록했습니다.${skip ? `<br>건너뛴 <b>${skip}건</b>은 아래 표에 남아 있습니다. 표에서 고치거나 [한 줄씩 확인]을 다시 누르세요.` : ""}</p></div>
        <div class="modal-foot"><button data-primary id="rvClose">닫기</button></div>`;
      $("#rvClose").onclick = closeModal; setTimeout(() => $("#rvClose").focus(), 30);
    };
    const go = i => { if (i === undefined) return finish(); cur = i; render(); };
    // 자주 쓰는 계정: 이 파일에서 많이 나온 것 → 흔한 헌금 이름 순으로 8개
    const COMMON = ["주일헌금", "십일조", "감사헌금", "주정헌금", "건축헌금", "선교헌금", "구제헌금", "특별헌금"];
    const quick = g => {
      const cnt = {};
      rows.forEach(x => { if (x.구분 === g && x.계정코드) cnt[x.계정코드] = (cnt[x.계정코드] || 0) + 1; });
      const list = accs.filter(a => a.구분 === g);
      const rank = a => (cnt[a.계정코드] || 0) * 100 + (COMMON.includes(a.목) ? 50 - COMMON.indexOf(a.목) : 0);
      return list.filter(a => rank(a) > 0).sort((a, b) => rank(b) - rank(a)).slice(0, 8);
    };
    function render() {
      const r = rows[cur];
      recheck(r);
      const pos = rows.filter(x => x.done).length;
      const easy = rows.filter(x => !x.done && x !== r && !x.부족.length && (x.상태 === "정상" || x.상태 === "확인됨"));
      const amtCls = r.구분 === "수입" ? "in" : "out";
      const who = r.교인번호 && !(r.후보 && r.후보.length) ? `<span class="badge blue">교인 ${esc(r.교인번호)} · ${esc(memberName(r.교인번호))}</span>`
        : r.구분 === "수입" && !(r.후보 && r.후보.length) ? `<span class="badge gray">${r.내역 ? "교인 아님 → 방문" : "이름 없음 → 무명"}</span>` : "";
      const need = { 날짜: "날짜를 넣으세요", 계정: "계정(헌금 종류)을 고르세요", 금액: "금액을 넣으세요", 교인: "동명이인 중 누구인지 고르세요" };
      $("#rvBox").innerHTML = `
        <div class="rv-prog"><div style="width:${Math.round(pos / rows.length * 100)}%"></div></div>
        <div class="rv-top"><span><b class="rv-no">${rows.indexOf(r) + 1}</b> / ${rows.length}줄</span>
          <span class="muted sm">등록 ${pos} · 남음 ${rows.length - pos}</span>
          <span class="badge ${STATUS[r.상태] || "gray"}">${esc(r.상태)}</span></div>
        <div class="rv-src"><div class="muted sm">은행 파일 원래 내용 (${r.행}행)</div>
          <div class="rv-src-line"><b>${esc(r.원문 || r.내역 || "(이름 없음)")}</b>${r.적요 ? ` <span class="muted">· ${esc(r.적요)}</span>` : ""}
          <span class="rv-src-amt ${amtCls}">${r.구분 === "지출" ? "출금" : "입금"} ${fmt(r.금액)}원</span></div>
          ${(r.메시지 || []).length || (r.안내 || []).length ? `<div class="rv-note">${esc([...(r.메시지 || []), ...(r.안내 || [])].join(" · "))}</div>` : ""}</div>
        <div class="rv-form">
          <label>날짜</label><input type="date" id="rvDate" value="${esc(r.날짜)}" class="${r.날짜 ? "" : "missing"}">
          <label>구분</label><div class="seg" id="rvGub"><button class="${r.구분 === "수입" ? "on" : ""}" data-g="수입">수입</button><button class="${r.구분 === "지출" ? "on" : ""}" data-g="지출">지출</button></div>
          <label>계정</label><div><select id="rvAcc" class="${r.계정코드 ? "" : "missing"}">${accOpts(r.구분, r.계정코드)}</select>
            <div class="rv-quick">${quick(r.구분).map((a, k) => `<button class="chip ${String(a.계정코드) === String(r.계정코드) ? "on" : ""}" data-acc="${esc(a.계정코드)}"><kbd>${k + 1}</kbd>${esc(a.목)}</button>`).join("")}</div></div>
          <label>${r.구분 === "수입" ? "이름" : "내용"}</label><div><div class="ac-wrap"><input id="rvName" value="${esc(r.내역)}" autocomplete="off" placeholder="${r.구분 === "수입" ? "비우면 무명" : "지출 내용"}"></div>
            ${r.후보 && r.후보.length ? `<select id="rvCand" class="mt6 ${r.교인번호 || r.교인아님 ? "" : "missing"}"><option value="">동명이인 — 누구인가요?</option>${r.후보.map(c => `<option value="${c.교인번호}" ${c.교인번호 === r.교인번호 ? "selected" : ""}>${esc(c.성명)} ${c.교인번호} · ${esc(c.설명)}</option>`).join("")}<option value="__none" ${r.교인아님 ? "selected" : ""}>교인 아님 (방문)</option></select>` : ""}
            <div class="mt6">${who}</div></div>
          <label>금액</label><input id="rvAmt" class="right rv-amt" value="${fmt(r.금액)}" inputmode="numeric">
        </div>
        ${r.부족.length ? `<div class="rv-need">⚠ ${esc(r.부족.map(k => need[k]).join(" · "))}</div>` : ""}
        <div class="modal-foot rv-foot">
          <button class="btn-line" id="rvPrev" ${prevIdx(cur) === undefined ? "disabled" : ""}>‹ 이전</button>
          <button class="btn-line" id="rvSkip">건너뛰기</button>
          ${easy.length ? `<button class="btn-line" id="rvEasy" title="확인할 점이 없는 줄만 한꺼번에 등록합니다">정상 ${easy.length}건 한꺼번에</button>` : ""}
          <span class="sp"></span>
          <button class="btn-green" data-primary id="rvOk" ${r.부족.length ? "disabled" : ""}>등록하고 다음 › <small>Enter</small></button>
        </div>`;
      const box = $("#rvBox");
      const upd = () => { recheck(r); render(); draw(); };
      $("#rvDate", box).onchange = e => { r.날짜 = e.target.value; upd(); };
      $$("#rvGub button", box).forEach(b => b.onclick = () => { if (r.구분 === b.dataset.g) return; r.구분 = b.dataset.g; r.계정코드 = ""; if (r.구분 === "지출") { r.교인번호 = ""; r.후보 = []; } upd(); });
      const pickAcc = code => { r.계정코드 = code; r.선택 = !!code; upd(); setTimeout(() => $("#rvOk")?.focus(), 20); };
      $("#rvAcc", box).onchange = e => pickAcc(e.target.value);
      $$(".rv-quick [data-acc]", box).forEach(b => b.onclick = () => pickAcc(b.dataset.acc));
      box.onkeydown = e => {
        if (!/^[1-9]$/.test(e.key) || ["INPUT", "TEXTAREA"].includes(e.target.tagName)) return;
        const b = $$(".rv-quick [data-acc]", box)[+e.key - 1];
        if (b) { e.preventDefault(); b.click(); }
      };
      $("#rvAmt", box).onchange = e => { r.금액 = parseAmt(e.target.value); upd(); };
      const nm = $("#rvName", box);
      nm.onchange = () => { if (nm.dataset.picked) return; r.내역 = nm.value.trim(); r.교인번호 = ""; r.후보 = [];
        if (r.구분 === "수입" && r.내역) { const same = state.members.filter(m => m.성명 === r.내역 && m.재적구분 !== "사망자"); const act = same.filter(isActive);
          if (act.length === 1 || same.length === 1) r.교인번호 = (act[0] || same[0]).교인번호; }
        upd(); };
      if (r.구분 === "수입") attachAC(nm, m => { nm.dataset.picked = "1"; r.내역 = m.성명; r.교인번호 = m.교인번호; r.후보 = []; r.교인아님 = false; upd(); });
      const cd = $("#rvCand", box);
      if (cd) cd.onchange = e => { r.교인아님 = e.target.value === "__none"; r.교인번호 = r.교인아님 ? "" : e.target.value; upd(); };
      $("#rvPrev", box).onclick = () => go(prevIdx(cur));
      $("#rvSkip", box).onclick = () => { r.건너뜀 = true; go(nextIdx(cur)); };
      const ez = $("#rvEasy", box);
      if (ez) ez.onclick = async () => {
        if (!await askInline(`확인할 점이 없는 <b>${easy.length}건 · ${fmt(easy.reduce((s, x) => s + x.금액, 0))}원</b>을 한꺼번에 등록할까요?<br><span class="muted sm">중복 의심·주의·확인 필요 줄은 빼고 등록합니다.</span>`)) return render();
        if (await commit(easy)) go(rows[cur].done ? nextIdx(cur) : cur); else render();
      };
      $("#rvOk", box).onclick = async () => {
        if (busy || r.부족.length) return;
        busy = true; $("#rvOk").disabled = true;
        const ok = await commit([r], true);
        busy = false;
        if (ok) go(nextIdx(cur)); else render();
      };
      const first = r.부족.includes("계정") ? $("#rvAcc", box) : r.부족.includes("교인") ? cd : r.부족.includes("금액") ? $("#rvAmt", box) : $("#rvOk", box);
      setTimeout(() => first?.focus(), 30);
    }
    function askInline(msg) {
      return new Promise(res => {
        $("#rvBox").innerHTML = `<div class="ask-msg">${msg}</div><div class="modal-foot"><button class="btn-line" id="aiNo">돌아가기</button><button class="btn-green" id="aiYes">등록</button></div>`;
        $("#aiNo").onclick = () => res(false); $("#aiYes").onclick = () => res(true); setTimeout(() => $("#aiYes").focus(), 30);
      });
    }
    modal("은행 내역 한 줄씩 확인", `<div id="rvBox"></div>`, null, { noFocus: true, onClose: () => { rows.forEach(r => delete r.건너뜀); draw(); } });
    $("#modalBox").classList.add("rv-modal");
    render();
  }
  async function commit(list, quiet) {
    if (!list.length) return false;
    try {
      const res = await api("POST", "/api/transactions/bulk", { 장부번호: yno, items: list.map(r => ({ 행: r.행, 날짜: r.날짜, 구분: r.구분, 계정코드: r.계정코드,
        내역: r.내역, 교인번호: r.구분 === "수입" ? r.교인번호 : "", 금액: r.금액, 비고: r.비고, 원문: r.원문 })) });
      list.forEach(r => { r.done = true; r.선택 = false; r.상태 = "등록됨"; });
      onAdded(res.rows);
      if (!quiet) toast(`✓ ${res.건수}건 · ${fmt(res.합계)}원을 등록했습니다${res.기억 ? ` · 분류 ${res.기억}건 기억` : ""}`);
      draw();
      return true;
    } catch (e) { oops(e); return false; }
  }
  $("#upFile").onchange = () => { if ($("#upFile").files[0]) $("#upGo").click(); };
  $("#upGo").onclick = async () => {
    const f = $("#upFile").files[0];
    if (!f) return toast("올릴 엑셀 파일을 고르세요", true);
    const fd = new FormData(); fd.append("file", f); fd.append("book", yno); fd.append("gubun", $("#upGubun").value); fd.append("account", $("#upAcc").value);
    $("#upPrev").innerHTML = `<div class="loading"><span class="spin"></span>읽는 중…</div>`;
    try {
      const d = await api("POST", "/api/fin/import/preview", fd);
      rows = d.rows; rows.forEach(recheck); filter = rows.some(r => r.상태 === "확인필요") ? "확인필요" : "";
      draw();
      if (rows.length) review(); else toast("읽은 줄이 없습니다", true);
    } catch (e) { $("#upPrev").innerHTML = `<div class="result err">⚠ ${esc(e.message)}</div>`; }
  };
}

window.delTrans = async (yno, no, inEntry) => {
  if (!(await ask("거래 삭제", "이 거래를 삭제할까요?<br><span class='muted'>삭제한 뒤에는 되돌릴 수 없습니다. (자동 백업에는 남습니다)</span>", { ok: "삭제", danger: true }))) return;
  try {
    const r = await api("DELETE", `/api/transactions/${yno}/${no}`);
    delete state.ledgerCache[yno];
    toast(`삭제했습니다: ${esc(r.row.목)} ${fmt(r.row.금액)}원`);
    if (inEntry && window._entryRefresh && currentView === "entry") window._entryRefresh(no); else route();
  } catch (e) { oops(e); }
};

window.editTrans = async (yno, no) => {
  const [accR, trR] = await Promise.all([GET(`/api/accounts?book=${yno}`), GET(`/api/transactions?book=${yno}`)]);
  const accs = accR.rows, t = trR.rows.find(x => x.번호 === no);
  if (!t) return oops(new Error("거래를 찾을 수 없습니다"));
  modal(`거래 수정 · ${t.날짜}`, `
    <div class="form-grid">
      <div><label class="f">날짜</label><input type="date" id="mDate" value="${esc(t.날짜)}"></div>
      <div><label class="f">구분</label><select id="mGubun">${opts(["수입", "지출"], t.구분)}</select></div>
      <div><label class="f">금액</label><input id="mAmt" class="right" value="${t.금액 < 0 ? "-" : ""}${fmt(Math.abs(t.금액))}"></div>
      <div class="w2"><label class="f">계정과목</label><select id="mAcc">${accountSelect(accs, t.구분, t.계정코드)}</select></div>
      <div class="ac-wrap"><label class="f">교인 (헌금자)</label><input id="mMem" value="${esc(t.교인번호 ? memberName(t.교인번호) : "")}" placeholder="이름 검색" autocomplete="off"></div>
      <div class="w3"><label class="f">내역</label><input id="mCont" value="${esc(t.내역)}"></div>
      <div class="w3"><label class="f">비고</label><input id="mBigo" value="${esc(t.비고 || "")}"></div>
    </div>
    <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="mSave" data-primary>저장</button></div>`, box => {
    const mem = $("#mMem", box);
    mem.dataset.code = t.교인번호 || "";
    attachAC(mem, m => { mem.value = m.성명; mem.dataset.code = m.교인번호; if (!$("#mCont").value) $("#mCont").value = m.성명; });
    mem.addEventListener("input", () => { if (!mem.value.trim()) mem.dataset.code = ""; });
    $("#mGubun", box).onchange = e => { $("#mAcc", box).innerHTML = accountSelect(accs, e.target.value, ""); };
    $("#mSave", box).onclick = async () => {
      try {
        const r = await api("PUT", `/api/transactions/${yno}/${no}`, { 날짜: $("#mDate").value, 구분: $("#mGubun").value,
          계정코드: $("#mAcc").value, 내역: $("#mCont").value, 교인번호: $("#mGubun").value === "수입" ? (mem.value.trim() ? mem.dataset.code : "") : "",
          금액: parseAmt($("#mAmt").value), 비고: $("#mBigo").value });
        delete state.ledgerCache[yno];
        closeModal(); toast("✓ 수정했습니다");
        if (currentView === "entry" && window._entryRefresh) window._entryRefresh(r.row.날짜 !== t.날짜 ? null : null, r.row); else route();
      } catch (e) { oops(e); }
    };
  });
};

// ================= 금전출납부 =================
VIEWS.ledger = async () => {
  const yno = state.book, book = bookOf(yno);
  if (!book) { $("#content").innerHTML = `<div class="card empty">장부가 없습니다</div>`; return; }
  if (!state.ledgerCache[yno]) state.ledgerCache[yno] = (await GET(`/api/transactions?book=${yno}`)).rows;
  const all = state.ledgerCache[yno].slice().sort((a, b) => String(a.날짜).localeCompare(String(b.날짜)) || a.번호 - b.번호);
  let bal = 0;
  const balMap = {};
  all.forEach(t => { bal += t.구분 === "수입" ? t.금액 : -t.금액; balMap[t.번호] = bal; });
  const last = all.length ? all[all.length - 1].날짜 : today();
  const std0 = today() > String(book.종료일) ? last : today();
  const f = { from: "", to: "", gubun: "", q: "" };
  let limit = 300;
  $("#content").innerHTML = `
  <div class="card">
    <div class="ledger-top">
      <div id="lSummary"></div>
      <div class="ledger-std"><label class="muted" for="lStd">기준일</label><input type="date" id="lStd" value="${std0}">
        <div class="muted sm">기준일의 일·주·월 합계를 계산합니다</div></div>
    </div>
  </div>
  <div class="card">
    <div class="toolbar">
      <span class="chip" data-p="week">이번 주</span><span class="chip on" data-p="month">이번 달</span><span class="chip" data-p="year">전체</span>
      <input type="date" id="lFrom"><span class="muted">~</span><input type="date" id="lTo">
      <select id="lGubun"><option value="">수입+지출</option><option>수입</option><option>지출</option></select>
      <input id="lQ" placeholder="내역·계정·이름 검색" data-hotkey="search" style="width:190px">
      <span class="sp"></span>
      <button class="btn-line" id="lExport">${icon("excel")} 엑셀로 출력</button>
    </div>
    <div id="lBox"></div>
  </div>`;
  const carryIn = all.filter(t => t.구분 === "수입" && /이월/.test(t.목 + t.내역)).reduce((s, t) => s + t.금액, 0);
  const calc = (from, to) => {
    let i = 0, o = 0, e = 0;
    all.forEach(t => {
      const d = t.날짜;
      if ((!from || d >= from) && (!to || d <= to)) t.구분 === "수입" ? i += t.금액 : o += t.금액;
      if (!to || d <= to) e += t.구분 === "수입" ? t.금액 : -t.금액;
    });
    return [i, o, e];
  };
  const renderSummary = () => {
    const std = $("#lStd").value || today();
    const [w0, w1] = weekRange(std), mFrom = std.slice(0, 8) + "01", mTo = monthEnd(std.slice(0, 7));
    const rows = [["총 계", `${book.시작일} ~ ${book.종료일}`, ...calc("", "")], ["일 계", std, ...calc(std, std)],
      ["주 계", `${w0} ~ ${w1}`, ...calc(w0, w1)], ["월 계", `${mFrom.slice(0, 7)}월`, ...calc(mFrom, mTo)]];
    $("#lSummary").innerHTML = `<table class="tbl compact sum-tbl">
      <thead><tr><th></th><th>기간</th><th class="num">수입</th><th class="num">지출</th><th class="num">잔액(그날까지 누계)</th></tr></thead>
      <tbody>${rows.map(r => `<tr><td class="cen b">${r[0]}</td><td class="cen muted">${r[1]}</td><td class="num in">${fmt(r[2])}</td><td class="num out">${fmt(r[3])}</td><td class="num b">${fmt(r[4])}</td></tr>`).join("")}</tbody></table>
      <div class="muted sm mt8">전년이월금 ${fmt(carryIn)}원 포함</div>`;
  };
  const render = () => {
    const rows = all.filter(t => (!f.from || t.날짜 >= f.from) && (!f.to || t.날짜 <= f.to) && (!f.gubun || t.구분 === f.gubun)
      && (!f.q || (t.내역 + t.관 + t.항 + t.목 + t.교인번호 + memberName(t.교인번호)).toLowerCase().includes(f.q)));
    let tin = 0, tout = 0;
    rows.forEach(t => { t.구분 === "수입" ? tin += t.금액 : tout += t.금액; });
    const shown = rows.slice(0, limit);
    $("#lBox").innerHTML = `<div class="scroll-y" style="max-height:58vh"><table class="tbl">
      <thead><tr><th>날짜</th><th>주차</th><th>계정과목</th><th>내역</th><th class="num">수입</th><th class="num">지출</th><th class="num" title="장부 처음부터 이 거래까지의 잔액">누계잔액</th><th></th></tr></thead>
      <tbody>${shown.map(t => `<tr>
        <td class="cen nowrap">${esc(t.날짜)}</td><td class="cen muted nowrap">${weekLabel(t.날짜)}</td>
        <td><span class="badge ${t.구분 === "수입" ? "in" : "out"}">${t.구분}</span> ${esc(t.관)} › ${esc(t.목)}</td>
        <td>${esc(t.내역 || (t.교인번호 ? memberName(t.교인번호) : ""))}${t.교인번호 && t.내역 !== memberName(t.교인번호) ? ` <span class="badge gray">${esc(memberName(t.교인번호))}</span>` : ""}</td>
        <td class="num in">${t.구분 === "수입" ? fmt(t.금액) : ""}</td><td class="num out">${t.구분 === "지출" ? fmt(t.금액) : ""}</td>
        <td class="num">${fmt(balMap[t.번호])}</td>
        <td class="cen nowrap"><button class="btn-line btn-xs" onclick="editTrans('${yno}',${t.번호})">수정</button> <button class="btn-red btn-xs" onclick="delTrans('${yno}',${t.번호})">삭제</button></td></tr>`).join("")}</tbody>
      <tfoot><tr><td colspan="4">합계 ${fmt(rows.length)}건</td><td class="num in">${fmt(tin)}</td><td class="num out">${fmt(tout)}</td><td class="num">${fmt(tin - tout)}</td><td></td></tr></tfoot>
      </table></div>${rows.length > limit ? `<div class="center mt8"><button class="btn-line" id="lMore">${fmt(Math.min(300, rows.length - limit))}건 더 보기 (남은 ${fmt(rows.length - limit)}건)</button></div>` : ""}
      ${rows.length ? "" : `<div class="empty">조건에 맞는 거래가 없습니다</div>`}`;
    $("#lMore") && ($("#lMore").onclick = () => { limit += 300; render(); });
  };
  const setRange = (from, to, chip) => {
    f.from = from; f.to = to; limit = 300;
    $("#lFrom").value = from; $("#lTo").value = to;
    $$(".chip").forEach(c => c.classList.toggle("on", c.dataset.p === chip));
    render();
  };
  $$(".chip").forEach(c => c.onclick = () => {
    const std = $("#lStd").value || today();
    if (c.dataset.p === "week") { const [s, e] = weekRange(std); setRange(s, e, "week"); }
    else if (c.dataset.p === "month") setRange(std.slice(0, 8) + "01", monthEnd(std.slice(0, 7)), "month");
    else setRange("", "", "year");
  });
  $("#lStd").onchange = () => { renderSummary(); $$(".chip.on")[0]?.click(); };
  $("#lFrom").onchange = e => { f.from = e.target.value; $$(".chip").forEach(c => c.classList.remove("on")); render(); };
  $("#lTo").onchange = e => { f.to = e.target.value; $$(".chip").forEach(c => c.classList.remove("on")); render(); };
  $("#lGubun").onchange = e => { f.gubun = e.target.value; render(); };
  $("#lQ").oninput = e => { f.q = e.target.value.trim().toLowerCase(); limit = 300; render(); };
  $("#lExport").onclick = () => genReport("ledger", { book: yno, from: f.from || undefined, to: f.to || undefined }, "금전출납부");
  renderSummary();
  setRange(std0.slice(0, 8) + "01", monthEnd(std0.slice(0, 7)), "month");
};

// ================= 재정 현황 (계표 · 예산대비 · 전년대비) =================
VIEWS.finview = async () => {
  if (!state.books.length) { $("#content").innerHTML = `<div class="card empty">장부가 없습니다</div>`; return; }
  const st = JSON.parse(sessionStorage.getItem("finview") || "null") || {};
  let tab = st.tab || "계표", yno = bookOf(st.book) ? st.book : state.book, level = st.level || "목", period = st.period || "연계";
  let std = st.std || today(), from = st.from || "", to = st.to || "", prev = st.prev || "";
  const prevGuess = y => {
    const b = bookOf(y);
    const cands = state.books.filter(x => +x.연도 === +b.연도 - 1);
    const same = cands.find(x => x.장부명.replace(/^\d{4}년도?\s*/, "") === b.장부명.replace(/^\d{4}년도?\s*/, ""));
    return (same || cands.find(x => x.구분 === b.구분) || cands[0] || {}).장부번호 || "";
  };
  const save = () => sessionStorage.setItem("finview", JSON.stringify({ tab, book: yno, level, period, std, from, to, prev }));
  const range = () => {
    const b = bookOf(yno);
    if (period === "일계") return [std, std];
    if (period === "주계") return weekRange(std);
    if (period === "월계") return [std.slice(0, 8) + "01", monthEnd(std.slice(0, 7))];
    if (period === "기간") return [from || String(b.시작일), to || String(b.종료일)];
    if (tab === "전년대비" && today() >= String(b.시작일) && today() < String(b.종료일)) return [String(b.시작일), today()];
    return [String(b.시작일), String(b.종료일)];
  };
  const shell = () => {
    $("#content").innerHTML = `
    <div class="card">
      <div class="tabs">${["계표", "예산대비", "전년대비"].map(t => `<button class="${t === tab ? "on" : ""}" data-t="${t}">${t}</button>`).join("")}</div>
      <div class="toolbar">
        <label class="muted">장부</label><select id="fvBook">${bookOpts(yno)}</select>
        ${tab !== "예산대비" ? `<div class="seg">${["일계", "주계", "월계", "연계", "기간"].map(p => `<button class="${p === period ? "on" : ""}" data-p="${p}">${p}</button>`).join("")}</div>
        <span id="fvDates"></span>` : ""}
        ${tab === "전년대비" ? `<label class="muted">비교 장부</label><select id="fvPrev">${bookOpts(prev || prevGuess(yno))}</select>` : ""}
        <div class="seg">${["관", "항", "목"].map(l => `<button class="${l === level ? "on" : ""}" data-l="${l}">${l}</button>`).join("")}</div>
        <span class="sp"></span><button class="btn-line" id="fvExcel">${icon("excel")} 엑셀로 출력</button>
      </div>
      <div id="fvBody"><div class="loading"><span class="spin"></span>계산 중…</div></div>
    </div>`;
    const dates = () => {
      const el = $("#fvDates");
      if (!el) return;
      el.innerHTML = period === "기간" ? `<input type="date" id="fvFrom" value="${range()[0]}"> ~ <input type="date" id="fvTo" value="${range()[1]}">`
        : period === "연계" ? `<span class="muted">${range().join(" ~ ")}</span>`
        : `<label class="muted">기준일</label> <input type="date" id="fvStd" value="${std}"> <span class="muted">${range().join(" ~ ")}</span>`;
      $("#fvStd") && ($("#fvStd").onchange = e => { std = e.target.value || today(); save(); dates(); load(); });
      $("#fvFrom") && ($("#fvFrom").onchange = e => { from = e.target.value; save(); load(); });
      $("#fvTo") && ($("#fvTo").onchange = e => { to = e.target.value; save(); load(); });
    };
    dates();
    $$(".tabs button").forEach(b => b.onclick = () => { tab = b.dataset.t; save(); shell(); });
    $("#fvBook").onchange = e => { yno = e.target.value; prev = ""; save(); shell(); };
    $("#fvPrev") && ($("#fvPrev").onchange = e => { prev = e.target.value; save(); load(); });
    $$("[data-p]").forEach(b => b.onclick = () => { period = b.dataset.p; save(); shell(); });
    $$("[data-l]").forEach(b => b.onclick = () => { level = b.dataset.l; save(); $$("[data-l]").forEach(x => x.classList.toggle("on", x === b)); load(); });
    $("#fvExcel").onclick = () => {
      const [a, z] = range(), label = `${period} ${a}${a !== z ? " ~ " + z : ""}`;
      if (tab === "계표") genReport("summary", { book: yno, from: a, to: z, level, label, title: `${period === "기간" ? "기간별" : period} 수입·지출 계표` }, "계표");
      else if (tab === "예산대비") genReport("budget", { book: yno, level, gubun: "전체" }, "예산대비표");
      else genReport("yoy", { book: yno, prev: $("#fvPrev").value, from: a, to: z, level }, "전년대비표");
    };
    load();
  };
  const sideTable = (title, rows, cols, foot) => `<div class="fv-side"><h4>${title}</h4>
    <table class="tbl compact"><thead><tr>${cols.map(c => `<th class="${c.n ? "num" : ""}">${c.h}</th>`).join("")}</tr></thead>
    <tbody>${rows.map(r => `<tr>${cols.map(c => `<td class="${c.n ? "num" : ""}${c.cls ? " " + c.cls(r) : ""}">${c.v(r)}</td>`).join("")}</tr>`).join("") || `<tr><td colspan="${cols.length}" class="empty">자료 없음</td></tr>`}</tbody>
    <tfoot><tr>${foot}</tr></tfoot></table></div>`;
  const nameCol = { h: "계정", v: r => `${esc(r.관)}${level !== "관" && r.목 ? ` › ${esc(r.목)}` : level === "항" ? ` <span class="muted">${esc(r.항)}</span>` : ""}` };
  const pct = (a, b) => b ? `${(a / b * 100).toFixed(1)}%` : "-";
  async function load() {
    const [a, z] = range();
    try {
      if (tab === "계표") {
        const d = await GET(`/api/fin/summary?${qs({ book: yno, from: a, to: z, level })}`);
        const side = g => sideTable(`${g}부`, d[g].filter(r => r.금액), [nameCol, { h: `${g}금액`, n: 1, v: r => fmt(r.금액) },
          { h: "구성비", n: 1, v: r => pct(r.금액, d[g + "계"]) }], `<td>${g} 합계</td><td class="num">${fmt(d[g + "계"])}</td><td></td>`);
        $("#fvBody").innerHTML = `<div class="fv-grid">${side("수입")}${side("지출")}</div>
          <div class="fv-total"><div><span>전기 이월</span><b>${fmt(d.이월)}</b></div><div><span>+ 수입</span><b class="in">${fmt(d.수입계)}</b></div>
          <div><span>− 지출</span><b class="out">${fmt(d.지출계)}</b></div><div><span>= 잔고</span><b>${fmt(d.잔액)}</b></div></div>`;
      } else if (tab === "예산대비") {
        const d = await GET(`/api/fin/summary?${qs({ book: yno, level })}`);
        const side = g => sideTable(`${g} 예산 대비 ${g === "수입" ? "실적" : "집행"}`, d[g].filter(r => r.예산 || r.금액), [nameCol,
          { h: "예산", n: 1, v: r => fmt(r.예산) }, { h: g === "수입" ? "수입액" : "지출액", n: 1, v: r => fmt(r.금액) },
          { h: g === "수입" ? "실적률" : "집행률", n: 1, v: r => r.예산 ? `<div class="pbar sm"><i class="${r.금액 > r.예산 ? "over" : ""}" style="width:${Math.min(100, r.금액 / r.예산 * 100)}%"></i></div>${pct(r.금액, r.예산)}` : "-" }],
          `<td>합계</td><td class="num">${fmt(d["예산" + g + "계"])}</td><td class="num">${fmt(d[g + "계"])}</td><td class="num">${pct(d[g + "계"], d["예산" + g + "계"])}</td>`);
        $("#fvBody").innerHTML = `<div class="fv-grid">${side("수입")}${side("지출")}</div>`;
      } else {
        const p = $("#fvPrev").value;
        if (!p) { $("#fvBody").innerHTML = `<div class="empty">비교할 전년 장부를 고르세요</div>`; return; }
        const d = await GET(`/api/fin/yoy?${qs({ book: yno, prev: p, from: a, to: z, level })}`);
        const side = g => {
          const rows = d[g].filter(r => r.금액 || r.전년);
          const s0 = rows.reduce((s, r) => s + r.전년, 0), s1 = rows.reduce((s, r) => s + r.금액, 0);
          return sideTable(g, rows, [nameCol, { h: `전년(${d.전년장부.연도})`, n: 1, v: r => fmt(r.전년) }, { h: `금년(${d.장부.연도})`, n: 1, v: r => fmt(r.금액) },
            { h: "증감", n: 1, v: r => fmt(r.금액 - r.전년), cls: r => r.금액 - r.전년 < 0 ? "out" : "in" }, { h: "달성률", n: 1, v: r => r.전년 ? pct(r.금액, r.전년) : (r.금액 ? "신규" : "-") }],
            `<td>합계</td><td class="num">${fmt(s0)}</td><td class="num">${fmt(s1)}</td><td class="num">${fmt(s1 - s0)}</td><td class="num">${pct(s1, s0)}</td>`);
        };
        $("#fvBody").innerHTML = `<div class="muted mb6">금년 ${d.기간[0] || d.장부.시작일} ~ ${d.기간[1] || d.장부.종료일} ↔ 전년 같은 기간 ${d.전년기간[0] || d.전년장부.시작일} ~ ${d.전년기간[1] || d.전년장부.종료일}</div>
          <div class="fv-grid">${side("수입")}${side("지출")}</div>`;
      }
    } catch (e) { $("#fvBody").innerHTML = `<div class="empty">⚠ ${esc(e.message)}</div>`; }
  }
  shell();
};

// ================= 계정과목·예산 =================
VIEWS.accounts = async () => {
  const yno = state.book, book = bookOf(yno);
  if (!book) { $("#content").innerHTML = `<div class="card empty">장부가 없습니다</div>`; return; }
  const accs = (await GET(`/api/accounts?book=${yno}`)).rows;
  const sum = await GET(`/api/fin/summary?book=${yno}&level=목`);
  const used = {};
  ["수입", "지출"].forEach(g => sum[g].forEach(r => { used[g + r.계정코드] = r.금액; }));
  const panel = gubun => {
    const list = accs.filter(a => a.구분 === gubun).sort((a, b) => String(a.계정코드).localeCompare(String(b.계정코드)));
    let curG = null, html = "", tb = 0, ta = 0;
    list.forEach(a => {
      const bud = num(a.예산액), act = used[gubun + a.계정코드] || 0;
      tb += bud; ta += act;
      if (a.관 !== curG) { curG = a.관; html += `<tr class="grp-row"><td colspan="5">${esc(curG)}</td></tr>`; }
      const rate = bud ? Math.round(act / bud * 100) : 0;
      html += `<tr>
        <td class="cen muted">${esc(a.계정코드)}</td>
        <td>${esc(a.목)} <span class="muted">${esc(a.항)}</span></td>
        <td class="num"><input class="right budget-in" value="${fmt(a.예산액)}" data-code="${esc(a.계정코드)}" data-gubun="${gubun}" aria-label="${esc(a.목)} 예산액"></td>
        <td><div class="pbar"><i class="${rate > 100 ? "over" : ""}" style="width:${Math.min(100, rate)}%"></i></div><div class="muted sm">${fmt(act)} (${bud ? rate + "%" : "-"})</div></td>
        <td class="cen nowrap"><button class="btn-line btn-xs" onclick="renameAccount('${gubun}','${esc(a.계정코드)}')">수정</button> <button class="btn-red btn-xs" onclick="delAccount('${gubun}','${esc(a.계정코드)}')">삭제</button></td></tr>`;
    });
    return `<div class="card"><h3>${gubun} 계정 <button class="btn-sm" onclick="addAccount('${gubun}')">${icon("plus")} 계정 추가</button></h3>
      <div class="scroll-y" style="max-height:66vh"><table class="tbl acc-tbl">
      <thead><tr><th>코드</th><th>계정 (목)</th><th class="num">예산액</th><th>${gubun === "수입" ? "실적" : "집행"}</th><th></th></tr></thead>
      <tbody>${html || `<tr><td colspan="5" class="empty">계정이 없습니다</td></tr>`}</tbody>
      <tfoot><tr><td colspan="2">합계</td><td class="num">${fmt(tb)}</td><td>${fmt(ta)}</td><td></td></tr></tfoot></table></div></div>`;
  };
  $("#content").innerHTML = `<div class="muted mb10">장부 <b>${esc(book.장부명)}</b> — 예산액 칸을 고치고 다른 칸으로 옮기면 바로 저장됩니다.</div>
    <div class="grid acc-grid">${panel("수입")}${panel("지출")}</div>`;
  $$(".budget-in").forEach(el => {
    el.addEventListener("focus", () => el.select());
    el.addEventListener("keydown", e => { if (e.key === "Enter") el.blur(); });
    el.addEventListener("change", async () => {
      try {
        await api("POST", "/api/accounts/update", { 장부번호: yno, 구분: el.dataset.gubun, 계정코드: el.dataset.code, 예산액: el.value.trim() === "" ? "" : num(el.value) });
        el.value = el.value.trim() === "" ? "" : fmt(num(el.value)); el.classList.add("saved"); setTimeout(() => el.classList.remove("saved"), 900);
      } catch (e) { oops(e); }
    });
  });
  window.delAccount = async (gubun, code) => {
    const a = accs.find(x => x.구분 === gubun && x.계정코드 === code);
    if (!(await ask("계정 삭제", `${gubun} 계정 <b>${esc(a.목)}</b>을 삭제할까요?`, { ok: "삭제", danger: true }))) return;
    try { await api("POST", "/api/accounts/update", { 장부번호: yno, 구분: gubun, 계정코드: code, 삭제: 1 }); toast("삭제했습니다"); route(); } catch (e) { oops(e); }
  };
  window.addAccount = gubun => {
    const gwans = [...new Set(accs.filter(a => a.구분 === gubun).map(a => a.관))];
    modal(`${gubun} 계정 추가`, `<div class="form-grid">
        <div><label class="f">관 (큰 분류)</label><input id="aGwan" list="gwanList" placeholder="예: 주일헌금"><datalist id="gwanList">${gwans.map(g => `<option value="${esc(g)}">`).join("")}</datalist></div>
        <div><label class="f">항 (번호)</label><input id="aHang" placeholder="예: 1-5"></div>
        <div><label class="f">목 (이름)</label><input id="aMok" placeholder="예: 새벽기도회"></div>
        <div><label class="f">예산액</label><input id="aBud" class="right" placeholder="0"></div>
        <div><label class="f">계정코드 (비우면 자동)</label><input id="aCode" placeholder="자동"></div></div>
      <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="aSave" data-primary>추가</button></div>`, box => {
      $("#aSave", box).onclick = async () => {
        try {
          await api("POST", "/api/accounts", { 장부번호: yno, 구분: gubun, 관: $("#aGwan").value.trim(), 항: $("#aHang").value.trim(),
            목: $("#aMok").value.trim(), 예산액: $("#aBud").value.trim() ? num($("#aBud").value) : "", 계정코드: $("#aCode").value.trim() });
          closeModal(); toast("✓ 계정을 추가했습니다"); route();
        } catch (e) { oops(e); }
      };
    });
  };
  window.renameAccount = (gubun, code) => {
    const a = accs.find(x => x.구분 === gubun && x.계정코드 === code);
    modal("계정 수정", `<div class="form-grid">
        <div><label class="f">관</label><input id="eGwan" value="${esc(a.관)}"></div>
        <div><label class="f">항</label><input id="eHang" value="${esc(a.항)}"></div>
        <div><label class="f">목</label><input id="eMok" value="${esc(a.목)}"></div></div>
      <p class="muted mt8">이름을 바꾸면 이 계정으로 입력된 거래의 관·항·목도 함께 바뀝니다.</p>
      <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="eSaveA" data-primary>저장</button></div>`, box => {
      $("#eSaveA", box).onclick = async () => {
        try {
          await api("POST", "/api/accounts/update", { 장부번호: yno, 구분: gubun, 계정코드: code, 관: $("#eGwan").value, 항: $("#eHang").value, 목: $("#eMok").value });
          delete state.ledgerCache[yno]; closeModal(); toast("✓ 저장했습니다"); route();
        } catch (e) { oops(e); }
      };
    });
  };
};

// ================= 장부관리 =================
VIEWS.books = async () => {
  const rows = (await GET("/api/books")).rows.slice().reverse();
  const years = [...new Set(rows.map(b => b.연도))];
  const showAll = sessionStorage.getItem("booksAll") === "1";
  const visYears = showAll ? years : years.slice(0, 3);
  $("#content").innerHTML = `
  <div class="card">
    <h3>장부 ${rows.length}개 <span><button class="btn-line btn-sm" id="bkAll">${showAll ? "최근 3년만" : `전체 ${years.length}년 보기`}</button> <button class="btn-sm" onclick="newBook()">${icon("plus")} 새 장부</button></span></h3>
    <div class="tbl-wrap"><table class="tbl"><thead><tr><th>장부번호</th><th>장부명</th><th>구분</th><th>기간</th><th class="num">거래</th><th class="num">수입</th><th class="num">지출</th><th class="num">잔액</th><th></th></tr></thead>
    <tbody>${visYears.map(y => `<tr class="grp-row"><td colspan="9">${y}년</td></tr>` + rows.filter(b => b.연도 === y).map(b => `<tr class="${String(b.장부번호) === String(state.book) ? "sel-row" : ""}">
      <td class="cen muted">${b.장부번호}</td><td><b>${esc(b.장부명)}</b>${b.비고 ? `<div class="muted sm">${esc(b.비고)}</div>` : ""}</td>
      <td class="cen"><span class="badge ${b.구분 === "일반예산" ? "blue" : "gray"}">${esc(b.구분 || "")}</span></td>
      <td class="cen muted">${esc(b.시작일)}<br>~ ${esc(b.종료일)}</td><td class="num muted">${fmt(b.건수)}</td>
      <td class="num in">${fmt(b.수입)}</td><td class="num out">${fmt(b.지출)}</td><td class="num b">${fmt(b.잔액)}</td>
      <td class="cen nowrap"><button class="btn-line btn-xs" onclick="useBook('${b.장부번호}')">선택</button>
        <button class="btn-line btn-xs" onclick="editBook('${b.장부번호}')">수정</button>
        ${b.건수 ? "" : `<button class="btn-red btn-xs" onclick="delBook('${b.장부번호}')">삭제</button>`}</td></tr>`).join("")).join("")}</tbody></table></div>
    <p class="muted mt8">새해에는 [새 장부]에서 지난해 장부의 계정과목을 복사하고, 잔액을 전년이월로 넘겨 시작하세요.</p>
  </div>`;
  $("#bkAll").onclick = () => { sessionStorage.setItem("booksAll", showAll ? "0" : "1"); route(); };
  window.useBook = yno => { onGlobalBook(String(yno)); $("#globalBook").value = String(yno); toast("장부를 바꿨습니다"); };
  window.newBook = () => {
    const yr = new Date().getFullYear() + (new Date().getMonth() >= 10 ? 1 : 0);
    const src = rows.find(b => +b.연도 === yr - 1 && b.구분 === "일반예산") || rows[0];
    modal("새 장부 만들기", `<div class="form-grid">
        <div><label class="f">연도</label><input id="bYear" value="${yr}"></div>
        <div class="w2"><label class="f">장부명</label><input id="bTitle" value="${yr}년도 예산"></div>
        <div><label class="f">구분</label><select id="bGubun">${opts(["일반예산", "목적헌금", "건축헌금"], "일반예산")}</select></div>
        <div><label class="f">시작일</label><input type="date" id="bS" value="${yr}-01-01"></div>
        <div><label class="f">종료일</label><input type="date" id="bF" value="${yr}-12-31"></div>
        <div class="w2"><label class="f">계정과목 복사할 장부</label><select id="bCopy"><option value="">(복사 안 함)</option>${bookOpts(src ? src.장부번호 : "")}</select></div>
        <div><label class="f">전년이월 금액</label><input id="bCarry" class="right" value="${src ? fmt(Math.max(0, src.잔액)) : ""}"></div></div>
      <label class="chk"><input type="checkbox" id="bKeep"> 예산액도 그대로 복사</label>
      <p class="muted mt8">이월 금액을 넣으면 시작일에 "전년이월" 수입이 자동으로 들어갑니다.</p>
      <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="bSave" data-primary>만들기</button></div>`, box => {
      $("#bYear", box).oninput = e => { const y = e.target.value.trim(); if (/^\d{4}$/.test(y)) { $("#bS").value = `${y}-01-01`; $("#bF").value = `${y}-12-31`; $("#bTitle").value = $("#bTitle").value.replace(/^\d{4}/, y); } };
      $("#bCopy", box).onchange = e => { const b = rows.find(x => String(x.장부번호) === e.target.value); $("#bCarry").value = b ? fmt(Math.max(0, b.잔액)) : ""; };
      $("#bCarry", box).addEventListener("input", e => { const v = num(e.target.value); e.target.value = v ? fmt(v) : ""; });
      $("#bSave", box).onclick = async () => {
        try {
          const r = await api("POST", "/api/books", { 연도: $("#bYear").value.trim(), 장부명: $("#bTitle").value.trim(), 구분: $("#bGubun").value,
            시작일: $("#bS").value, 종료일: $("#bF").value, 계정복사장부: $("#bCopy").value || undefined, 예산유지: $("#bKeep").checked,
            이월금액: num($("#bCarry").value) || undefined });
          closeModal(); await refreshBoot(); onGlobalBook(r.장부번호); $("#globalBook").value = r.장부번호;
          toast(`✓ 새 장부를 만들었습니다 (${r.장부번호})`); location.hash = "accounts";
        } catch (e) { oops(e); }
      };
    });
  };
  window.editBook = yno => {
    const b = rows.find(x => String(x.장부번호) === String(yno));
    modal("장부 수정", `<div class="form-grid">
        <div class="w2"><label class="f">장부명</label><input id="bTitle" value="${esc(b.장부명)}"></div>
        <div><label class="f">구분</label><select id="bGubun">${opts(["일반예산", "목적헌금", "건축헌금"], b.구분)}</select></div>
        <div><label class="f">시작일</label><input type="date" id="bS" value="${esc(b.시작일)}"></div>
        <div><label class="f">종료일</label><input type="date" id="bF" value="${esc(b.종료일)}"></div>
        <div class="w3"><label class="f">비고</label><input id="bBigo" value="${esc(b.비고 || "")}"></div></div>
      <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="bSave" data-primary>저장</button></div>`, box => {
      $("#bSave", box).onclick = async () => {
        try {
          await api("PUT", `/api/books/${yno}`, { 장부명: $("#bTitle").value, 구분: $("#bGubun").value, 시작일: $("#bS").value, 종료일: $("#bF").value, 비고: $("#bBigo").value });
          closeModal(); await refreshBoot(); toast("✓ 저장했습니다"); route();
        } catch (e) { oops(e); }
      };
    });
  };
  window.delBook = async yno => {
    if (!(await ask("장부 삭제", `장부 ${yno}를 삭제할까요? (계정과목도 함께 지워집니다)`, { ok: "삭제", danger: true }))) return;
    try { await api("DELETE", `/api/books/${yno}`); await refreshBoot(); toast("삭제했습니다"); route(); } catch (e) { oops(e); }
  };
};

// ================= 재정통계 =================
VIEWS.finstats = async () => {
  const yno = state.book;
  if (!bookOf(yno)) { $("#content").innerHTML = `<div class="card empty">장부가 없습니다</div>`; return; }
  const s = await GET(`/api/stats/finance?book=${yno}`);
  const budOut = s.예산대비.filter(b => b.구분 === "지출" && b.예산).sort((a, b) => b.금액 / b.예산 - a.금액 / a.예산).slice(0, 15);
  $("#content").innerHTML = `
  <div class="card"><h3>월별 수입·지출 <span class="muted">${esc(s.장부.장부명)}</span></h3>
    <div class="chart-wrap">${chartBars(s.월별.map(m => ({ label: +m.월.slice(5) + "월", a: m.수입, b: m.지출 })))}</div>
    <div class="legend"><span><i class="lg-in"></i>수입</span><span><i class="lg-out"></i>지출</span></div></div>
  <div class="grid g2">
    <div class="card"><h3>수입 구성 (관별)</h3>${chartHBar(s.수입관별.slice(0, 10), "#0a8a4a")}</div>
    <div class="card"><h3>지출 구성 (관별)</h3>${chartHBar(s.지출관별.slice(0, 10), "#d64545")}</div></div>
  <div class="card"><h3>지출 예산 집행률 (높은 순) <button class="btn-line btn-sm" onclick="location.hash='finview'">예산대비 전체 보기 →</button></h3>
    <table class="tbl"><thead><tr><th>계정</th><th class="num">예산</th><th class="num">집행</th><th style="width:32%">집행률</th></tr></thead>
    <tbody>${budOut.map(b => { const r = Math.round(b.금액 / b.예산 * 100); return `<tr><td>${esc(b.관)} › ${esc(b.목)}</td><td class="num">${fmt(b.예산)}</td><td class="num">${fmt(b.금액)}</td>
      <td><div class="pbar"><i class="${r > 100 ? "over" : ""}" style="width:${Math.min(100, r)}%"></i></div><span class="muted sm">${r}%</span></td></tr>`; }).join("") || `<tr><td colspan="4" class="empty">예산이 입력된 지출 계정이 없습니다</td></tr>`}</tbody></table></div>`;
};
