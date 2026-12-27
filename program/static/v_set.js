/* 교회관리 프로그램 — 설정 · 데이터관리 · 처음 시작하기 */
"use strict";

function importResultHTML(d) {
  return `<div class="result ok"><b>✓ 가져오기 완료</b> — 장부 ${fmt(d.장부수)}개 · 거래 ${fmt(d.거래건수)}건 (수입 ${fmt(d.수입합계)}원 / 지출 ${fmt(d.지출합계)}원) · 교인 ${fmt(d.교인수)}명
    <div class="muted mt4">원본 백업과 장부별 건수·금액을 다시 읽어 대조했고 모두 일치합니다. 이전 자료는 백업 폴더의 ${esc(d.이전백업 || "-")}에 있습니다.</div>
    ${d.경고 && d.경고.length ? `<div class="mt8"><b>확인해 주세요</b><ul class="warn-list">${d.경고.map(w => `<li>${esc(w)}</li>`).join("")}</ul></div>` : ""}</div>`;
}

function exportResultHTML(d) {
  const gone = d.변경.some(r => r.삭제);
  return `<div class="result ok"><b>✓ ${esc(d.파일)}을 만들었습니다</b> (${(d.크기 / 1048576).toFixed(1)}MB, 백업 폴더 안의 SC2000 폴더)
    <div class="muted mt4">만든 파일을 다시 풀어 읽어 거래 ${fmt(d.거래건수)}건과 장부별 금액, 교적·출결 자료가 이 프로그램과 같은지 확인했습니다.</div>
    ${d.변경.length ? `<div class="mt8"><b>${esc(d.바탕.이름)}과 달라진 자료</b></div><table class="tbl compact mt4"><thead><tr><th>자료</th><th class="num">추가</th><th class="num">변경</th><th class="num">빠짐</th></tr></thead>
      <tbody>${d.변경.map(r => `<tr><td>${esc(r.자료)}</td><td class="num">${fmt(r.추가)}</td><td class="num">${fmt(r.변경)}</td><td class="num">${fmt(r.삭제)}</td></tr>`).join("")}</tbody></table>`
      : `<div class="mt8">${esc(d.바탕.이름)}과 달라진 자료가 없습니다.</div>`}
    ${gone ? `<div class="mt4">'빠짐'은 SC2000 백업에는 있지만 이 프로그램에는 없는 자료입니다. 이 프로그램으로 옮긴 뒤에 SC2000에서 따로 입력한 것이 있다면 복원할 때 사라지니 먼저 확인하세요.</div>` : ""}
    ${d.안내.length ? `<ul class="warn-list mt8">${d.안내.map(w => `<li>${esc(w)}</li>`).join("")}</ul>` : ""}</div>`;
}

function setupWizardHTML(compact) {
  return `<div class="c-setup">
    <div class="setup-head"><svg class="setup-ic"><use href="#i-church"/></svg><div>
      <h3>처음 시작하기 — 기본자료 만들기</h3><div class="muted">교회 자료가 아직 없습니다. 아래 방법 중 하나로 시작하세요.</div></div></div>
    <div class="grid g2 mt16">
      <div class="setup-card"><div class="setup-badge">SC2000을 쓰던 교회</div>
        <h4>SC2000 백업 가져오기</h4>
        <p class="muted">옛 SC2000의 백업 파일(예: B261108.rar)을 그대로 읽어 교인·헌금·출석·심방을 모두 옮깁니다.
        프로그램 폴더 안의 <b>DB</b> 폴더에 백업 파일을 넣어 두면 목록에 바로 보입니다.</p>
        ${compact ? `<a href="#settings" onclick="sessionStorage.setItem('setTab','데이터관리')" class="btn">데이터관리로 이동</a>` : `<div class="muted">아래 [SC2000 백업 가져오기]에서 진행하세요.</div>`}</div>
      <div class="setup-card"><div class="setup-badge gray">새로 시작하는 교회</div>
        <h4>엑셀 서식으로 만들기</h4>
        <p class="muted">서식을 내려받아 교회정보·구역·교인 명단을 적고 올리면 기본자료가 한 번에 만들어집니다. 헌금·지출 항목은 일반적인 것으로 미리 채워져 있습니다.</p>
        <ol class="setup-steps"><li><a href="/api/setup/template" class="btn btn-line btn-sm">① 엑셀 서식 내려받기</a></li><li>엑셀에서 교회 자료를 입력하고 저장</li><li>그 파일을 골라 올리기</li></ol>
        <div class="setup-upload"><input type="file" id="setupFile" accept=".xlsx,.xlsm"><button id="setupGo">③ 올려서 만들기</button></div>
        <label class="chk mt8"><input type="checkbox" id="setupOver"> 기존 자료를 모두 지우고 새로 만들기</label>
        <div id="setupStat" class="muted mt8"></div><div id="setupResult"></div></div>
    </div></div>`;
}

function bindSetupWizard(afterDone) {
  const btn = $("#setupGo");
  if (!btn) return;
  btn.onclick = async () => {
    const f = $("#setupFile").files[0];
    if (!f) return toast("작성한 엑셀 서식 파일을 고르세요", true);
    const over = $("#setupOver").checked;
    if (over && !(await ask("기존 자료 지우기", "지금 있는 교인·헌금·출석·심방 자료를 모두 지우고 서식 내용으로 새로 만듭니다.<br><span class='muted'>지금 자료는 백업 폴더에 자동 보관됩니다.</span>", { ok: "지우고 새로 만들기", danger: true }))) return;
    btn.disabled = true;
    $("#setupStat").innerHTML = `<span class="spin"></span> 자료를 만드는 중…`;
    $("#setupResult").innerHTML = "";
    try {
      const fd = new FormData(); fd.append("file", f); if (over) fd.append("overwrite", "1");
      const d = await api("POST", "/api/setup/import", fd);
      $("#setupStat").textContent = "";
      $("#setupResult").innerHTML = `<div class="result ok">✓ <b>${esc(d.교회명)}</b> 기본자료를 만들었습니다.
        <div class="mt4">장부 <b>${esc(d.장부)}</b> · ${L("구역")} ${d.구역}개 · 교인 ${d.교인}명 (${d.가족}가정) · 수입계정 ${d.수입계정}개 · 지출계정 ${d.지출계정}개${d.비품 ? ` · 비품 ${d.비품}건` : ""}</div>
        ${d.경고 && d.경고.length ? `<div class="mt8"><b>확인이 필요한 항목 ${d.경고.length}건</b><ul class="warn-list">${d.경고.map(w => `<li>${esc(w)}</li>`).join("")}</ul></div>` : ""}</div>`;
      state.ledgerCache = {};
      await refreshBoot();
      toast("✓ 기본자료를 만들었습니다");
      if (afterDone && !(d.경고 || []).length) setTimeout(afterDone, 1200);
    } catch (e) { $("#setupStat").textContent = ""; $("#setupResult").innerHTML = `<div class="result err">⚠ ${esc(e.message)}</div>`; }
    btn.disabled = false;
  };
}

VIEWS.setup = async () => {
  $("#content").innerHTML = setupWizardHTML(true);
  bindSetupWizard(() => { location.hash = "dashboard"; });
};

VIEWS.settings = async () => {
  const master = isMaster();
  const tabs = master ? ["교회정보", "기초코드", "기념일", "비품", "자동분류", "사용자", "데이터관리"] : ["기초코드", "기념일", "비품", ...(canAny(["entry", "ledger"]) ? ["자동분류"] : [])];
  let tab = sessionStorage.getItem("setTab");
  if (!tabs.includes(tab)) tab = tabs[0];
  const render = async () => {
    sessionStorage.setItem("setTab", tab);
    $("#content").innerHTML = `<div class="card"><div class="tabs">${tabs.map(t => `<button class="${t === tab ? "on" : ""}" data-t="${t}">${t}</button>`).join("")}</div><div id="setBody"><div class="loading"><span class="spin"></span></div></div></div>`;
    $$(".tabs button").forEach(b => b.onclick = () => { tab = b.dataset.t; render(); });
    try { await SET_TABS[tab]($("#setBody"), render); } catch (e) { $("#setBody").innerHTML = `<div class="empty">⚠ ${esc(e.message)}</div>`; }
  };
  render();
};

const SET_TABS = {
  "교회정보": async box => {
    const c = state.cfg;
    const grp = (title, items, note) => `<fieldset class="set-group"><legend>${title}</legend><div class="form-grid">${items.map(([k, lab, ph, w]) =>
      `<div class="${w || ""}"><label class="f" for="cfg_${k}">${lab || k}</label><input id="cfg_${k}" name="${k}" value="${esc(c[k] || "")}" placeholder="${esc(ph || "")}"></div>`).join("")}</div>${note ? `<p class="muted sm mt4">${note}</p>` : ""}</fieldset>`;
    box.innerHTML = `
      ${grp("교회", [["교회명"], ["담임목사"], ["전화"], ["주소", "", "", "w2"], ["고유번호", "고유번호 (사업자등록번호)", "000-00-00000"]], "교회명·주소·담임목사·고유번호는 기부금영수증과 모든 보고서에 인쇄됩니다.")}
      ${grp("부르는 이름", [["교구명칭", "교구 명칭", "교구"], ["구역명칭", "구역 명칭", "구역 / 목장 / 셀"], ["세례명칭", "세례 명칭", "세례 / 침례"]], "화면과 보고서의 '교구·구역' 글자가 이 이름으로 바뀝니다.")}
      ${grp("기부금 영수증", [["기부금단체유형", "단체 유형", "종교단체"], ["기부금코드", "기부금 코드", "41"], ["기부금근거법령", "근거 법령", "소득세법 제34조제3항제1호", "w2"], ["영수증제외관", "영수증에서 뺄 관(쉼표로 구분)", "자본수입", "w2"]],
        "근거 법령·코드는 해마다 바뀔 수 있으니 발급 전에 세무 담당자나 국세청 서식과 확인하세요.")}
      ${grp("보고서", [["결재란", "결재란 직함 (쉼표로 구분)", "담당,회계,감사,담임목사", "w2"]])}
      ${grp("교인 임의 항목 이름", [["사용자1명칭", "임의 항목 1", "사용자1"], ["사용자2명칭", "임의 항목 2", "사용자2"], ["사용자3명칭", "임의 항목 3", "사용자3"]], "교인 화면 [기타] 탭에 이 이름으로 보입니다.")}
      <div class="modal-foot"><button id="cfgSave" data-hotkey="save">설정 저장</button></div>`;
    $("#cfgSave").onclick = async () => {
      const body = {}; $$("#setBody [name]").forEach(el => body[el.name] = el.value);
      try { await api("PUT", "/api/settings", body); await refreshBoot(); toast("✓ 설정을 저장했습니다"); } catch (e) { oops(e); }
    };
  },
  "기초코드": async (box, rerender) => {
    const rows = (await GET("/api/rows/기초코드")).rows;
    const cats = [...new Set(rows.map(c => c.분류명).filter(Boolean))];
    ["기관", "봉사부서", "교육훈련기관", "예배", "직분", "신급", "학력", "직업", "가족관계", "본적"].forEach(c => { if (!cats.includes(c)) cats.push(c); });
    let cat = sessionStorage.getItem("codeCat"); if (!cats.includes(cat)) cat = cats[0];
    const list = rows.filter(c => c.분류명 === cat).sort((a, b) => (+a.코드 || 0) - (+b.코드 || 0));
    box.innerHTML = `<div class="toolbar"><div class="seg wrap">${cats.map(c => `<button class="${c === cat ? "on" : ""}" data-c="${esc(c)}">${esc(c)}</button>`).join("")}</div><span class="sp"></span><button class="btn-sm" id="codeAdd">${icon("plus")} 추가</button></div>
      <table class="tbl"><thead><tr><th style="width:70px">코드</th><th>내용</th><th>${cat === "예배" ? "요일" : "구분"}</th><th>비고</th><th></th></tr></thead>
      <tbody>${list.map(c => `<tr><td class="cen">${esc(c.코드)}</td>
        <td><input value="${esc(c.내용)}" data-id="${c._id}" data-k="내용" class="w100 code-in"></td>
        <td><input value="${esc(c.구분내용 || "")}" data-id="${c._id}" data-k="구분내용" class="w100 code-in"></td>
        <td><input value="${esc(c.비고 || "")}" data-id="${c._id}" data-k="비고" class="w100 code-in"></td>
        <td class="cen"><button class="btn-red btn-xs" data-del="${c._id}">삭제</button></td></tr>`).join("") || `<tr><td colspan="5" class="empty">코드가 없습니다</td></tr>`}</tbody></table>
      <p class="muted mt8">칸을 고치면 바로 저장됩니다. ${cat === "예배" ? "예배(모임)는 출결관리에서 고르는 목록입니다." : "교인 화면의 선택 목록으로 쓰입니다."}</p>`;
    $$("[data-c]", box).forEach(b => b.onclick = () => { sessionStorage.setItem("codeCat", b.dataset.c); rerender(); });
    $$(".code-in", box).forEach(el => el.onchange = async () => {
      try { await api("PUT", `/api/rows/기초코드/${el.dataset.id}`, { [el.dataset.k]: el.value }); el.classList.add("saved"); setTimeout(() => el.classList.remove("saved"), 900); await refreshBoot(); } catch (e) { oops(e); }
    });
    $$("[data-del]", box).forEach(b => b.onclick = async () => {
      if (!(await ask("코드 삭제", "이 코드를 삭제할까요? (이미 교인에게 입력된 값은 그대로 남습니다)", { ok: "삭제", danger: true }))) return;
      try { await api("DELETE", `/api/rows/기초코드/${b.dataset.del}`); await refreshBoot(); rerender(); } catch (e) { oops(e); }
    });
    $("#codeAdd").onclick = () => {
      const pageNo = (rows.find(c => c.분류명 === cat) || {}).분류번호 || (cats.indexOf(cat) + 1);
      const next = Math.max(0, ...list.map(c => +c.코드 || 0)) + 1;
      modal(`기초코드 추가 — ${cat}`, `<div class="form-grid"><div><label class="f">코드</label><input id="ncCode" value="${next}"></div>
        <div class="w2"><label class="f">내용</label><input id="ncName"></div>${cat === "예배" ? `<div><label class="f">요일</label><input id="ncDow" placeholder="주일"></div>` : ""}</div>
        <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="ncSave" data-primary>추가</button></div>`, b2 => {
        $("#ncSave", b2).onclick = async () => {
          if (!$("#ncName").value.trim()) return toast("내용을 입력하세요", true);
          try { await api("POST", "/api/rows/기초코드", { 분류번호: pageNo, 분류명: cat, 코드: +$("#ncCode").value || next, 내용: $("#ncName").value.trim(), 구분내용: $("#ncDow")?.value || "" }); closeModal(); await refreshBoot(); rerender(); } catch (e) { oops(e); }
        };
      }, { narrow: true });
    };
  },
  "기념일": async (box, rerender) => {
    const rows = (await GET("/api/rows/기념일")).rows.sort((a, b) => (+a.월 - +b.월) || (+a.일 - +b.일));
    box.innerHTML = `<div class="toolbar"><span class="muted">교회 창립일·절기 등 해마다 돌아오는 날 (음력 가능) — 일정·생일 달력에 표시됩니다</span><span class="sp"></span><button class="btn-sm" id="gnAdd">${icon("plus")} 추가</button></div>
      <table class="tbl"><thead><tr><th>이름</th><th>양/음</th><th>날짜</th><th>공휴일</th><th></th></tr></thead>
      <tbody>${rows.map(r => `<tr><td><b>${esc(r.이름)}</b></td><td class="cen">${esc(r.양음 || "양")}</td><td class="cen">${esc(r.월)}월 ${esc(r.일)}일</td><td class="cen">${r.공휴일 ? "○" : ""}</td>
        <td class="cen nowrap"><button class="btn-line btn-xs" data-ed="${r._id}">수정</button> <button class="btn-red btn-xs" data-del="${r._id}">삭제</button></td></tr>`).join("") || `<tr><td colspan="5" class="empty">등록된 기념일이 없습니다</td></tr>`}</tbody></table>`;
    const edit = r => modal(r ? "기념일 수정" : "기념일 추가", `<div class="form-grid"><div class="w2"><label class="f">이름</label><input id="gnN" value="${esc(r?.이름 || "")}"></div>
      <div><label class="f">양력/음력</label><select id="gnY">${opts(["양", "음"], r?.양음 || "양")}</select></div>
      <div><label class="f">월</label><input id="gnM" type="number" min="1" max="12" value="${esc(r?.월 || "")}"></div><div><label class="f">일</label><input id="gnD" type="number" min="1" max="31" value="${esc(r?.일 || "")}"></div>
      <div><label class="chk mt24"><input type="checkbox" id="gnH" ${r?.공휴일 ? "checked" : ""}> 공휴일</label></div></div>
      <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="gnSave" data-primary>저장</button></div>`, b2 => {
      $("#gnSave", b2).onclick = async () => {
        const rec = { 이름: $("#gnN").value.trim(), 양음: $("#gnY").value, 월: +$("#gnM").value, 일: +$("#gnD").value, 공휴일: $("#gnH").checked ? "1" : "" };
        if (!rec.이름 || !(rec.월 >= 1 && rec.월 <= 12) || !(rec.일 >= 1 && rec.일 <= 31)) return toast("이름과 날짜를 확인하세요", true);
        try { if (r) await api("PUT", `/api/rows/기념일/${r._id}`, rec); else await api("POST", "/api/rows/기념일", rec); closeModal(); rerender(); } catch (e) { oops(e); }
      };
    }, { narrow: true });
    $("#gnAdd").onclick = () => edit(null);
    $$("[data-ed]", box).forEach(b => b.onclick = () => edit(rows.find(r => r._id === +b.dataset.ed)));
    $$("[data-del]", box).forEach(b => b.onclick = async () => { if (await ask("기념일 삭제", "삭제할까요?", { ok: "삭제", danger: true })) { try { await api("DELETE", `/api/rows/기념일/${b.dataset.del}`); rerender(); } catch (e) { oops(e); } } });
  },
  "자동분류": async (box, rerender) => {
    const rows = (await GET("/api/rows/자동분류")).rows.sort((a, b) => (+b.횟수 || 0) - (+a.횟수 || 0));
    box.innerHTML = `<p class="muted mb10">은행 내역을 올려 확인·등록할 때 기억한 분류입니다. 다음에 같은 이름·거래처가 나오면 이 계정과 교인으로 자동 분류합니다. 잘못 기억한 것은 지우세요.</p>
      <div class="scroll-y" style="max-height:62vh"><table class="tbl"><thead><tr><th>은행 원문</th><th>구분</th><th>계정</th><th>교인</th><th class="num">사용</th><th>최근</th><th></th></tr></thead>
      <tbody>${rows.map(r => `<tr><td><b>${esc(r.원문)}</b></td><td class="cen"><span class="badge ${r.구분 === "수입" ? "in" : "out"}">${esc(r.구분)}</span></td><td>${esc(r.관)} › ${esc(r.목)}</td>
        <td>${r.교인번호 ? esc(memberName(r.교인번호)) : ""}</td><td class="num">${esc(r.횟수)}</td><td class="cen muted">${esc(r.최근 || "")}</td>
        <td class="cen"><button class="btn-red btn-xs" data-del="${r._id}">지우기</button></td></tr>`).join("") || `<tr><td colspan="7" class="empty">아직 기억한 분류가 없습니다</td></tr>`}</tbody></table></div>`;
    $$("[data-del]", box).forEach(b => b.onclick = async () => { try { await api("DELETE", `/api/rows/자동분류/${b.dataset.del}`); rerender(); } catch (e) { oops(e); } });
  },
  "비품": async (box, rerender) => {
    const rows = (await GET("/api/rows/비품")).rows.sort((a, b) => String(a.비품코드).localeCompare(String(b.비품코드)));
    let q = "";
    box.innerHTML = `<div class="toolbar"><div class="search-box">${icon("search")}<input id="eqQ" placeholder="품목 검색"></div><span class="muted" id="eqCnt"></span><span class="sp"></span>
      <button class="btn-line btn-sm" onclick="genReport('equipment',{},'비품대장')">${icon("print")} 비품대장</button><button class="btn-sm" id="eqAdd">${icon("plus")} 비품 추가</button></div><div id="eqBox"></div>`;
    const draw = () => {
      const list = rows.filter(r => !q || (r.품목 + r.비품코드 + r.구입처 + r.기증자).includes(q));
      $("#eqCnt").textContent = `${list.length}건 · ${fmt(list.reduce((s, r) => s + num(r.금액), 0))}원`;
      $("#eqBox").innerHTML = `<div class="scroll-y" style="max-height:62vh"><table class="tbl"><thead><tr><th>코드</th><th>품목</th><th>구입일</th><th class="num">금액</th><th>기증자</th><th>구입처</th><th></th></tr></thead>
        <tbody>${list.map(r => `<tr><td class="cen">${esc(r.비품코드)}</td><td>${esc(r.품목)}</td><td class="cen nowrap">${esc(r.구입일 || "")}</td><td class="num">${fmt(r.금액)}</td><td>${esc(r.기증자)}</td><td>${esc(r.구입처)}</td>
          <td class="cen nowrap"><button class="btn-line btn-xs" data-ed="${r._id}">수정</button> <button class="btn-red btn-xs" data-del="${r._id}">삭제</button></td></tr>`).join("")}</tbody></table></div>`;
      $$("[data-ed]", box).forEach(b => b.onclick = () => edit(rows.find(r => r._id === +b.dataset.ed)));
      $$("[data-del]", box).forEach(b => b.onclick = async () => { if (await ask("비품 삭제", "삭제할까요?", { ok: "삭제", danger: true })) { try { await api("DELETE", `/api/rows/비품/${b.dataset.del}`); rerender(); } catch (e) { oops(e); } } });
    };
    const edit = r => modal(r ? "비품 수정" : "비품 추가", `<div class="form-grid">
        <div><label class="f">비품코드</label><input id="qC" value="${esc(r?.비품코드 || "")}" placeholder="예: 001-01"></div>
        <div class="w2"><label class="f">품목</label><input id="qP" value="${esc(r?.품목 || "")}"></div>
        <div><label class="f">구입일</label><input type="date" id="qD" value="${esc(r?.구입일 || today())}"></div>
        <div><label class="f">금액</label><input id="qA" class="right" value="${fmt(r?.금액)}"></div>
        <div><label class="f">기증자</label><input id="qG" value="${esc(r?.기증자 || "")}"></div>
        <div class="w2"><label class="f">구입처</label><input id="qS" value="${esc(r?.구입처 || "")}"></div>
        <div><label class="f">비고</label><input id="qB" value="${esc(r?.비고 || "")}"></div></div>
      <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="qSave" data-primary>저장</button></div>`, b2 => {
      $("#qA", b2).addEventListener("input", e => { const v0 = num(e.target.value); e.target.value = v0 ? fmt(v0) : ""; });
      $("#qSave", b2).onclick = async () => {
        const rec = { 비품코드: $("#qC").value, 품목: $("#qP").value, 구입일: $("#qD").value, 금액: num($("#qA").value) || "", 기증자: $("#qG").value, 구입처: $("#qS").value, 비고: $("#qB").value };
        if (!rec.품목.trim()) return toast("품목을 입력하세요", true);
        try { if (r) await api("PUT", `/api/rows/비품/${r._id}`, rec); else await api("POST", "/api/rows/비품", rec); closeModal(); toast("✓ 저장했습니다"); rerender(); } catch (e) { oops(e); }
      };
    });
    $("#eqQ").oninput = e => { q = e.target.value.trim(); draw(); };
    $("#eqAdd").onclick = () => edit(null);
    draw();
  },
  "사용자": async (box, rerender) => {
    const r = await GET("/api/users");
    const PRESETS = {
      "재정 담당": ["dashboard", "entry", "ledger", "finview", "accounts", "books", "finstats", "reports"],
      "헌금 입력만": ["entry"],
      "교적 담당": ["dashboard", "members", "family", "attendance", "org", "calendar", "memstats", "reports"],
      "교역자 (심방 포함)": ["dashboard", "members", "family", "attendance", "pastoral", "org", "calendar", "memstats", "reports"],
      "출석 체크만": ["attendance", "calendar"],
      "부서장 (조회 위주)": ["dashboard", "family", "attendance", "calendar", "memstats"],
    };
    const presetSel = id => `<select class="presetSel" data-id="${id}" title="자주 쓰는 권한 묶음"><option value="">권한 묶음 고르기…</option>${Object.keys(PRESETS).map(k => `<option>${esc(k)}</option>`).join("")}</select>`;
    const applyPreset = (sel, cls, scope) => sel.onchange = () => { const v = PRESETS[sel.value]; if (!v) return; $$(`.${cls}`, scope).forEach(c => { if (!sel.dataset.id || c.dataset.id === sel.dataset.id) c.checked = v.includes(c.value); }); toast(`"${esc(sel.value)}" 묶음을 적용했습니다 — [저장]을 누르세요`); };
    const labels = r.메뉴이름;
    const menuBoxes = (sel, cls, id) => Object.entries(labels).map(([k, lab]) => `<label class="perm-chk"><input type="checkbox" value="${k}" class="${cls}" data-id="${id}" ${sel.has(k) ? "checked" : ""}> ${esc(lab)}</label>`).join("");
    box.innerHTML = `<div class="toolbar"><span class="muted"><b>마스터</b>는 모든 메뉴와 설정·사용자 관리를 씁니다. <b>일반</b> 계정은 고른 메뉴만 보이고, 서버에서도 막힙니다.<br>
      재정 메뉴가 없는 계정은 헌금 내역을, 교적 메뉴가 없는 계정은 교인 연락처·심방 기록을 볼 수 없습니다.</span><span class="sp"></span><button class="btn-sm" id="usrAdd">${icon("plus")} 계정 추가</button></div>
      ${r.rows.map(u => `<div class="usr-card">
        <div class="toolbar"><b class="usr-id">${esc(u.아이디)}</b>${u.변경필요 ? `<span class="badge warn">다음 로그인 때 비밀번호 변경</span>` : ""}
          <input value="${esc(u.이름 || "")}" data-id="${u._id}" class="usrName" placeholder="이름" style="width:110px">
          <select data-id="${u._id}" class="usrRole">${opts(["마스터", "일반"], u.권한 === "마스터" ? "마스터" : "일반")}</select>
          <input type="password" data-id="${u._id}" class="usrPw" placeholder="새 비밀번호 (바꿀 때만)" autocomplete="new-password" style="width:180px">
          <span class="sp"></span><button class="btn-sm usrSave" data-id="${u._id}">저장</button><button class="btn-red btn-sm usrDel" data-id="${u._id}">삭제</button></div>
        <div class="perm-wrap ${u.권한 === "마스터" ? "hidden" : ""}" data-perm="${u._id}"><div class="perm-top">${presetSel(u._id)}<span class="muted sm">묶음을 고른 뒤 필요하면 하나씩 더 체크하세요</span></div>
          <div class="perm-grid">${menuBoxes(new Set(String(u.메뉴권한 || "").split(",")), "usrMenu", u._id)}</div></div></div>`).join("")}
      <p class="muted mt8">비밀번호는 암호화되어 저장되므로 아무도 볼 수 없습니다. 잊어버리면 마스터가 여기서 새 비밀번호를 정해 주세요.</p>`;
    $$(".usrRole", box).forEach(s => s.onchange = () => $(`[data-perm="${s.dataset.id}"]`).classList.toggle("hidden", s.value === "마스터"));
    $$(".presetSel", box).forEach(s => applyPreset(s, "usrMenu", box));
    $$(".usrSave", box).forEach(b => b.onclick = async () => {
      const id = b.dataset.id;
      try {
        await api("PUT", `/api/users/${id}`, { 이름: $(`.usrName[data-id="${id}"]`).value, 권한: $(`.usrRole[data-id="${id}"]`).value,
          메뉴권한: $$(`.usrMenu[data-id="${id}"]:checked`).map(c => c.value).join(","), 새비밀번호: $(`.usrPw[data-id="${id}"]`).value });
        toast("✓ 저장했습니다 (그 계정이 다시 로그인할 때 적용)"); rerender();
      } catch (e) { oops(e); }
    });
    $$(".usrDel", box).forEach(b => b.onclick = async () => {
      if (!(await ask("계정 삭제", "이 계정을 삭제할까요?", { ok: "삭제", danger: true }))) return;
      try { await api("DELETE", `/api/users/${b.dataset.id}`); rerender(); } catch (e) { oops(e); }
    });
    $("#usrAdd").onclick = () => modal("계정 추가", `<div class="form-grid">
        <div><label class="f">아이디</label><input id="nuId" autocomplete="off"></div><div><label class="f">이름</label><input id="nuName"></div>
        <div><label class="f">권한</label><select id="nuRole">${opts(["일반", "마스터"])}</select></div>
        <div><label class="f">처음 비밀번호</label><input id="nuPw" type="password" autocomplete="new-password"></div></div>
      <div id="nuPerms"><label class="f">쓸 수 있는 메뉴</label><div class="perm-top">${presetSel("")}<span class="muted sm">묶음을 고르면 아래가 채워집니다</span></div><div class="perm-grid">${menuBoxes(new Set(), "nuMenu", "")}</div></div>
      <p class="muted mt8">처음 로그인할 때 본인이 비밀번호를 바꾸게 됩니다.</p>
      <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="nuSave" data-primary>추가</button></div>`, b2 => {
      $("#nuRole", b2).onchange = e => $("#nuPerms").classList.toggle("hidden", e.target.value === "마스터");
      applyPreset($(".presetSel", b2), "nuMenu", b2);
      $("#nuSave", b2).onclick = async () => {
        try {
          await api("POST", "/api/users", { 아이디: $("#nuId").value.trim(), 이름: $("#nuName").value.trim(), 권한: $("#nuRole").value,
            비밀번호: $("#nuPw").value, 메뉴권한: $$(".nuMenu:checked", b2).map(c => c.value).join(",") });
          closeModal(); toast("✓ 계정을 추가했습니다"); rerender();
        } catch (e) { oops(e); }
      };
    }, { wide: true });
  },
  "데이터관리": async (box, rerender) => {
    const [bk, loc, sc] = await Promise.all([GET("/api/backups"), GET("/api/import/local"), GET("/api/sc2000/base")]);
    box.innerHTML = `
      <div class="grid g2">
        <fieldset class="set-group"><legend>백업</legend>
          <p class="muted">데이터 폴더 전체를 zip 파일로 <b>백업</b> 폴더에 보관합니다. 프로그램을 끌 때와 매주 한 번 자동으로도 백업합니다.</p>
          <div class="toolbar mt8"><button onclick="doBackup().then(()=>setTimeout(()=>route(),300))">${icon("save")} 지금 백업</button>
            <button class="btn-line" id="bkFolder">${icon("folder")} 백업 폴더 열기</button></div>
          <div class="scroll-y" style="max-height:260px"><table class="tbl compact"><thead><tr><th>백업 파일</th><th>만든 때</th><th class="num">크기</th><th></th></tr></thead>
          <tbody>${bk.rows.slice(0, 40).map(f => `<tr><td>${esc(f.파일)}</td><td class="cen nowrap muted">${f.시각}</td><td class="num muted">${(f.크기 / 1048576).toFixed(1)}MB</td>
            <td class="cen"><button class="btn-line btn-xs" data-restore="${esc(f.파일)}">이 시점으로 복원</button></td></tr>`).join("") || `<tr><td colspan="4" class="empty">백업 없음</td></tr>`}</tbody></table></div>
          <div class="toolbar mt8"><input type="file" id="rsFile" accept=".zip"><button class="btn-line btn-sm" id="rsGo">다른 백업 파일로 복원</button></div></fieldset>
        <fieldset class="set-group"><legend>SC2000 백업 가져오기</legend>
          <p class="muted">옛 SC2000의 백업 파일(rar/zip)에서 모든 자료를 옮겨 옵니다. <b>지금 자료는 자동 백업한 뒤 바뀝니다.</b>
          (계정·교회정보 설정·영수증 발급대장은 그대로 둡니다)</p>
          <label class="f">사진 폴더 (선택) — SC2000 교인 사진이 들어 있는 폴더</label>
          <input id="impPhoto" class="w100" placeholder="예: D:\\SC2000\\사진  (비워 두면 사진 없이 가져옴)">
          <label class="f">프로그램 DB 폴더에 있는 백업</label>
          <table class="tbl compact"><tbody>${loc.rows.map(f => `<tr><td>${esc(f.파일.replace("../", ""))}</td><td class="muted cen nowrap">${f.시각}</td><td class="num muted">${(f.크기 / 1048576).toFixed(1)}MB</td>
            <td class="cen"><button class="btn-sm" data-imp="${esc(f.파일)}">가져오기</button></td></tr>`).join("") || `<tr><td class="muted">DB 폴더(${esc(loc.폴더)})에 백업 파일을 넣으면 여기에 보입니다.</td></tr>`}</tbody></table>
          <div class="toolbar mt8"><input type="file" id="impFile" accept=".rar,.zip"><button class="btn-line btn-sm" id="impGo">다른 파일 가져오기</button></div>
          <div id="impStat" class="muted mt8"></div><div id="impResult"></div></fieldset>
      </div>
      <fieldset class="set-group"><legend>SC2000용 백업 만들기 (rar)</legend>
        <p class="muted">지금 자료를 SC2000에서 복원할 수 있는 rar 백업 파일로 만듭니다. SC2000에서 만든 백업을 바탕으로 두고, 이 프로그램에서 달라진 내용만 고쳐 넣습니다. 이 프로그램의 자료는 바뀌지 않습니다.</p>
        <div class="toolbar mt8"><label>바탕이 될 SC2000 백업 <select id="scBase">${opts([...(sc.바탕 ? [["", `보관해 둔 ${sc.바탕.이름} (${sc.바탕.시각})`]] : []), ...loc.rows.map(f => [f.파일, f.파일.replace("../", "")]), ["*", "다른 파일 고르기…"]], sc.바탕 ? "" : loc.rows[0]?.파일 || "*")}</select></label>
          <input type="file" id="scFile" accept=".rar,.zip">
          <button id="scGo">${icon("save")} rar 백업 만들기</button><button class="btn-line" id="scFolder">${icon("folder")} 폴더 열기</button></div>
        <div class="muted mt8">SC2000에서 복원하면 SC2000의 자료가 이 파일의 내용으로 바뀝니다. 복원하기 전에 SC2000에서도 백업을 한 번 해 두세요.</div>
        <div id="scStat" class="muted mt8"></div><div id="scResult"></div></fieldset>
      ${setupWizardHTML(false)}
      <fieldset class="set-group"><legend>그 밖에</legend>
        <div class="toolbar"><button class="btn-line" id="reloadBtn">엑셀에서 다시 읽기</button>
        <span class="muted">엑셀 파일을 직접 고쳤다면 눌러 주세요. 모든 자료는 <b>데이터</b> 폴더의 엑셀 파일(교적DB·재정DB·출결DB·설정DB·비품DB·거래내역)에 있습니다.
        엑셀로 직접 고칠 때는 프로그램을 쓰는 중에 파일을 열어 두지 말고, 첫 줄(제목)은 바꾸지 마세요.</span></div></fieldset>`;
    bindSetupWizard(null);
    const scPick = () => $("#scFile").classList.toggle("hidden", $("#scBase").value !== "*");
    $("#scBase").onchange = scPick; scPick();
    $("#scFolder").onclick = () => api("POST", "/api/sc2000/folder").catch(oops);
    $("#scGo").onclick = async () => {
      const pick = $("#scBase").value, f = $("#scFile").files[0];
      if (pick === "*" && !f) return toast("SC2000에서 만든 백업 파일(rar)을 고르세요", true);
      let data = { file: pick };
      if (pick === "*") { data = new FormData(); data.append("file", f); }
      $("#scGo").disabled = true; $("#scResult").innerHTML = "";
      $("#scStat").innerHTML = `<span class="spin"></span> 백업을 만들고 다시 읽어 확인하는 중입니다… 자료가 많으면 1분쯤 걸립니다.`;
      try { const d = await api("POST", "/api/sc2000/export", data); $("#scResult").innerHTML = exportResultHTML(d); toast(`✓ ${esc(d.파일)}을 만들었습니다`); }
      catch (e) { $("#scResult").innerHTML = `<div class="result err">⚠ ${esc(e.message)}</div>`; }
      $("#scStat").textContent = ""; $("#scGo").disabled = false;
    };
    $("#bkFolder").onclick = () => api("POST", "/api/backups/folder").catch(oops);
    $("#reloadBtn").onclick = async () => {
      try { const r = await api("POST", "/api/reload"); await refreshBoot(); toast("✓ 엑셀에서 다시 읽었습니다" + (r.경고.length ? "<br>⚠ " + r.경고.map(esc).join("<br>") : ""), !!r.경고.length, 8000); }
      catch (e) { oops(e); }
    };
    $$("[data-restore]", box).forEach(b => b.onclick = async () => {
      if (!(await ask("백업으로 복원", `<b>${esc(b.dataset.restore)}</b> 시점으로 모든 자료를 되돌릴까요?<br><span class="muted">지금 자료는 '복원전백업'으로 먼저 보관됩니다.</span>`, { ok: "복원", danger: true }))) return;
      try { const r = await api("POST", "/api/backups/restore", { file: b.dataset.restore }); state.ledgerCache = {}; await refreshBoot(); toast(`✓ 복원했습니다 (이전 자료: ${esc(r.이전백업)})`); rerender(); } catch (e) { oops(e); }
    });
    $("#rsGo").onclick = async () => {
      const f = $("#rsFile").files[0]; if (!f) return toast("백업 zip 파일을 고르세요", true);
      if (!(await ask("백업으로 복원", `<b>${esc(f.name)}</b>의 자료로 모두 되돌릴까요?`, { ok: "복원", danger: true }))) return;
      const fd = new FormData(); fd.append("file", f);
      try { await api("POST", "/api/backups/restore", fd); state.ledgerCache = {}; await refreshBoot(); toast("✓ 복원했습니다"); rerender(); } catch (e) { oops(e); }
    };
    const runImport = async (label, call) => {
      if (!(await ask("SC2000 백업 가져오기", `<b>${esc(label)}</b>을 가져올까요?<br><span class="muted">지금 자료는 백업 폴더에 보관된 뒤 바뀝니다. 수만 건이면 1분쯤 걸립니다.</span>`, { ok: "가져오기" }))) return;
      $$("[data-imp], #impGo", box).forEach(b => b.disabled = true);
      $("#impStat").innerHTML = `<span class="spin"></span> 압축을 풀고 자료를 옮기는 중입니다… 창을 닫지 마세요.`;
      $("#impResult").innerHTML = "";
      try {
        const d = await call();
        $("#impStat").textContent = ""; $("#impResult").innerHTML = importResultHTML(d);
        state.ledgerCache = {}; state.book = ""; await refreshBoot(); toast("✓ 가져오기 완료");
      } catch (e) { $("#impStat").textContent = ""; $("#impResult").innerHTML = `<div class="result err">⚠ ${esc(e.message)}</div>`; }
      $$("[data-imp], #impGo", box).forEach(b => b.disabled = false);
    };
    $$("[data-imp]", box).forEach(b => b.onclick = () => runImport(b.dataset.imp.replace("../", ""), () => api("POST", "/api/import/local", { file: b.dataset.imp, photo_dir: $("#impPhoto").value.trim() })));
    $("#impGo").onclick = () => {
      const f = $("#impFile").files[0]; if (!f) return toast("백업 파일을 고르세요", true);
      const fd = new FormData(); fd.append("file", f); if ($("#impPhoto").value.trim()) fd.append("photo_dir", $("#impPhoto").value.trim());
      runImport(f.name, () => api("POST", "/api/import", fd));
    };
  },
};
