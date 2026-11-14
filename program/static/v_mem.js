/* 교회관리 프로그램 — 교적 화면 */
"use strict";

const ufield = i => state.cfg[`사용자${i}명칭`] || `사용자${i}`;
const MEMBER_TABS = () => ({
  "기본": [["성명", "text"], ["가족관계", "code:가족관계"], ["재적구분", "gubun"], ["구역번호", "area"], ["등록일", "date"], ["인도자", "text"],
    ["성별", "sel:남,여"], ["양음", "sel:양,음"], ["생일", "date"], ["결혼기념일", "date"], ["본적", "code:본적"]],
  "연락처": [["휴대폰", "tel"], ["자택전화", "tel"], ["이메일", "text"], ["우편번호", "text"], ["주소", "text2"],
    ["직장명", "text"], ["직장전화", "tel"], ["직장주소", "text2"], ["직장우편번호", "text"], ["직책", "text"]],
  "신앙": [["직분", "code:직분"], ["임직일", "date"], ["임직자", "text"], ["신급", "code:신급"], ["신급일", "date"], ["신급자", "text"],
    ["학력", "code:학력"], ["출신학교", "text"], ["직업", "code:직업"], ["전공", "text"]],
  "소속·봉사": [["소속기관", "code:기관"], ["소속일", "date"], ["기관직책", "text"], ["기관직책임명일", "date"],
    ...[1, 2, 3].flatMap(i => [[`봉사부서${i}`, "code:봉사부서"], [`부서직책${i}`, "text"], [`부서임명일${i}`, "date"], [`부서직책임명일${i}`, "date"]])],
  "교육": [1, 2, 3].flatMap(i => [[`교육과정${i}`, "code:교육훈련기관"], [`년차${i}`, "text"], [`입학일${i}`, "date"], [`졸업일${i}`, "date"]]),
  "기타": [["차량종류", "text"], ["차량번호", "text"], ["차량색상", "text"], ["전출일", "date"], ["사망일", "date"],
    ["사용자1", "text", ufield(1)], ["사용자2", "text", ufield(2)], ["사용자3", "text", ufield(3)], ["메모", "textarea"]],
});
const FIELD_LABEL = { 구역번호: () => L("구역"), 년차1: "기수1", 년차2: "기수2", 년차3: "기수3", 부서직책임명일1: "직책임명일1", 부서직책임명일2: "직책임명일2", 부서직책임명일3: "직책임명일3", 기관직책임명일: "직책임명일" };
const flabel = (n, custom) => custom || (typeof FIELD_LABEL[n] === "function" ? FIELD_LABEL[n]() : FIELD_LABEL[n]) || n;

function fieldInput(name, type, value) {
  const v = esc(String(value ?? ""));
  if (type === "date") return `<input type="date" name="${name}" value="${v}">`;
  if (type === "textarea") return `<textarea name="${name}" rows="4">${v}</textarea>`;
  if (type === "tel") return `<input name="${name}" value="${v}" inputmode="tel" placeholder="010-0000-0000">`;
  if (type === "gubun") return `<select name="${name}">${opts(GUBUNS, value || "등록교인")}</select>`;
  if (type.startsWith("sel:")) return `<select name="${name}">${opts(type.slice(4).split(","), value, "")}</select>`;
  if (type.startsWith("code:")) return `<input name="${name}" value="${v}" list="dl_${type.slice(5)}" autocomplete="off">`;
  if (type === "area") return `<select name="${name}">${opts(state.areas.map(a => [a.구역번호, `${a.교구} / ${a.구역}`]), value, `${L("구역")} 선택`)}</select>`;
  return `<input name="${name}" value="${v}">`;
}
const codeDatalists = () => ["가족관계", "본적", "직분", "신급", "학력", "직업", "기관", "봉사부서", "교육훈련기관"]
  .map(p => `<datalist id="dl_${p}">${codeList(p).map(c => `<option value="${esc(c)}">`).join("")}</datalist>`).join("");
const ageOf = b => { const d = parseYmd(b); if (!d) return null; const t = new Date(); return t.getFullYear() - d.getFullYear() - ((t.getMonth() < d.getMonth() || (t.getMonth() === d.getMonth() && t.getDate() < d.getDate())) ? 1 : 0); };
const phoneFmt = s => { const d = String(s || "").replace(/\D/g, ""); if (d.length === 11) return `${d.slice(0, 3)}-${d.slice(3, 7)}-${d.slice(7)}`; if (d.length === 10) return d.startsWith("02") ? `02-${d.slice(2, 6)}-${d.slice(6)}` : `${d.slice(0, 3)}-${d.slice(3, 6)}-${d.slice(6)}`; return s; };

// ================= 교인관리 =================
VIEWS.members = async () => {
  let all = (await GET("/api/members")).rows;
  let saved0 = {}; try { saved0 = JSON.parse(sessionStorage.getItem("memFilter") || "{}") || {}; } catch (e) { }
  const f = Object.assign({ q: "", 재적: "활동교인", 구역: "", 직분: "", 신급: "", 기관: "", 성별: "", age0: "", age1: "", more: false, 빠짐: "" }, saved0);
  let curCode = sessionStorage.getItem("memSel") || "";
  let curTab = sessionStorage.getItem("memTab") || "기본";
  let draft = null, orig = null, rel = null, isNew = false, dirty = false;
  const saveF = () => sessionStorage.setItem("memFilter", JSON.stringify(f));
  const directs = [...new Set(all.map(m => m.직분).filter(Boolean))].sort();

  $("#content").innerHTML = `${codeDatalists()}
  <div class="mem-split">
    <div class="card mem-left">
      <div class="toolbar">
        <div class="search-box">${icon("search")}<input id="mQ" placeholder="이름·번호·전화·주소" data-hotkey="search" value="${esc(f.q)}"></div>
        <button class="btn-sm" id="mNew">${icon("plus")} 새 교인</button>
      </div>
      <div class="filter-row">
        <select id="mJ">${opts(["활동교인", "전체", ...GUBUNS], f.재적)}</select>
        <select id="mA">${opts(state.areas.map(a => [a.구역번호, `${a.교구}/${a.구역}`]).concat([["_none", `${L("구역")} 미지정`]]), f.구역, `전체 ${L("구역")}`)}</select>
        <select id="mJik">${opts(directs, f.직분, "전체 직분")}</select>
        <button class="btn-line btn-xs" id="mMore">${f.more ? "간단히" : "상세 검색"}</button>
      </div>
      <div class="filter-row ${f.more ? "" : "hidden"}" id="mMoreBox">
        <select id="mSin">${opts(codeList("신급"), f.신급, "전체 신급")}</select>
        <select id="mOrg">${opts(codeList("기관"), f.기관, "전체 기관")}</select>
        <select id="mSex">${opts(["남", "여"], f.성별, "성별")}</select>
        <span class="age-range"><input id="mAge0" placeholder="나이" value="${esc(f.age0)}" inputmode="numeric">~<input id="mAge1" placeholder="나이" value="${esc(f.age1)}" inputmode="numeric"></span>
        <select id="mMiss">${opts([["생일", "생일 없음"], ["휴대폰", "휴대폰 없음"], ["주소", "주소 없음"], ["구역", "구역 없음"], ["성별", "성별 없음"]], f.빠짐, "빠진 정보로 찾기")}</select>
      </div>
      <div id="mList" class="mem-list" tabindex="0"></div>
      <div class="toolbar mt8"><span class="muted" id="mCount"></span><span class="sp"></span>
        <button class="btn-line btn-xs" id="mImport">${icon("excel")} 엑셀 올리기</button>
        <button class="btn-line btn-xs" id="mExport">${icon("excel")} 내보내기</button></div>
    </div>
    <div class="card" id="mDetail"><div class="empty">왼쪽 목록에서 교인을 고르세요<br><span class="muted">↑↓ 키로 이동, Ctrl+S 저장</span></div></div>
  </div>`;

  const filtered = () => {
    const q = f.q.trim().toLowerCase(), qd = q.replace(/\D/g, "");
    return all.filter(m =>
      (f.재적 === "전체" ? isPerson(m) : f.재적 === "활동교인" ? isActive(m) : m.재적구분 === f.재적) &&
      (!f.구역 || (f.구역 === "_none" ? !areaOf(m.구역번호) : String(m.구역번호) === f.구역)) &&
      (!f.직분 || m.직분 === f.직분) && (!f.신급 || m.신급 === f.신급) && (!f.성별 || m.성별 === f.성별) &&
      (!f.기관 || m.소속기관 === f.기관) &&
      (!(f.age0 || f.age1) || (a => a !== null && (!f.age0 || a >= +f.age0) && (!f.age1 || a <= +f.age1))(ageOf(m.생일))) &&
      (!f.빠짐 || (f.빠짐 === "구역" ? !areaOf(m.구역번호) : !String(m[f.빠짐] || "").trim())) &&
      (!q || (m.성명 + m.교인번호 + (m.주소 || "")).toLowerCase().includes(q) || (qd.length >= 3 && String(m.휴대폰 + m.자택전화).replace(/\D/g, "").includes(qd))));
  };
  const renderList = () => {
    const rows = filtered();
    $("#mCount").textContent = `${rows.length}명`;
    $("#mList").innerHTML = `<table class="tbl compact"><thead><tr><th>번호</th><th>성명</th><th>관계</th><th>직분</th><th>${L("구역")}</th></tr></thead>
      <tbody>${rows.map(m => `<tr data-code="${m.교인번호}" class="clickable ${m.교인번호 === curCode ? "sel-row" : ""}">
        <td class="cen muted">${m.교인번호}</td><td><b>${esc(m.성명)}</b>${isActive(m) ? "" : ` <span class="badge gray">${esc(m.재적구분)}</span>`}</td>
        <td class="cen">${esc(m.가족관계)}</td><td class="cen">${esc(m.직분)}</td><td class="muted nowrap">${esc(areaOf(m.구역번호)?.구역 || "")}</td></tr>`).join("")}</tbody></table>
      ${rows.length ? "" : `<div class="empty">조건에 맞는 교인이 없습니다</div>`}`;
    $$("#mList tr[data-code]").forEach(tr => tr.onclick = () => select(tr.dataset.code));
    $("#mList tr.sel-row")?.scrollIntoView({ block: "nearest" });
  };
  const confirmLeave = async () => !dirty || await ask("저장하지 않은 변경", `<b>${esc(draft?.성명 || "새 교인")}</b>의 바뀐 내용을 저장하지 않았습니다. 저장하지 않고 넘어갈까요?`, { ok: "저장 안 함", danger: true });
  leaveGuard = async () => confirmLeave();

  async function select(code) {
    if (!(await confirmLeave())) return;
    dirty = false; curCode = code; isNew = false;
    sessionStorage.setItem("memSel", code);
    $$("#mList tr[data-code]").forEach(tr => tr.classList.toggle("sel-row", tr.dataset.code === code));
    try {
      const r = await GET(`/api/members/${code}`);
      draft = { ...r.row }; orig = { ...r.row }; rel = r.관련;
    } catch (e) { oops(e); return; }
    renderDetail();
  }
  const collect = () => { if (!draft) return; $$("#mDetail [name]").forEach(el => { draft[el.name] = el.value; }); if (isNew) draft.가족번호 = ($("#nmF")?.value || "").trim(); };

  function relTab(t) {
    if (!rel) return `<div class="empty">새 교인은 먼저 등록하세요</div>`;
    if (t === "가족") return `<table class="tbl compact"><thead><tr><th>번호</th><th>성명</th><th>관계</th><th>생일</th><th>직분</th><th>신급</th><th>구분</th></tr></thead><tbody>
      ${rel.가족.map(x => `<tr class="clickable" data-go="${x.교인번호}"><td class="cen muted">${x.교인번호}</td><td><b>${esc(x.성명)}</b></td><td class="cen">${esc(x.가족관계)}</td><td class="cen">${esc(x.생일)}</td><td class="cen">${esc(x.직분)}</td><td class="cen">${esc(x.신급)}</td><td class="cen">${esc(x.재적구분)}</td></tr>`).join("")}</tbody></table>
      <p class="muted mt8">가족번호 ${esc(draft.가족번호)} · 이름을 누르면 그 교인으로 이동합니다.</p>`;
    if (t === "심방") return rel.심방 === null ? `<div class="empty">심방 기록을 볼 권한이 없습니다</div>` : `<div class="toolbar"><span class="muted">${rel.심방.length}건</span><span class="sp"></span><button class="btn-sm" id="relAddVisit">${icon("plus")} 심방 기록</button></div>
      ${rel.심방.map(v => `<div class="note-card"><div class="note-head"><b>${esc(v.심방일)}</b> ${esc(v.제목)}</div>${v.예배내용 ? `<div class="pre">${esc(v.예배내용)}</div>` : ""}${v.비고 ? `<div class="pre muted">${esc(v.비고)}</div>` : ""}</div>`).join("") || `<div class="empty">심방 기록 없음</div>`}`;
    if (t === "기도") return rel.기도 === null ? `<div class="empty">권한이 없습니다</div>` : `<div class="toolbar"><span class="muted">교역자만 보는 기도 제목·응답</span><span class="sp"></span><button class="btn-sm" id="relAddPray">${icon("plus")} 기도 제목</button></div>
      ${rel.기도.map(v => `<div class="note-card"><div class="note-head"><b>${esc(v.일자)}</b> ${esc(v.제목)}</div>${v.내용 ? `<div class="pre">${esc(v.내용)}</div>` : ""}${v.비고 ? `<div class="pre muted">응답: ${esc(v.비고)}</div>` : ""}</div>`).join("") || `<div class="empty">기도 제목 없음</div>`}`;
    if (t === "경력") return `<table class="tbl compact"><thead><tr><th>일자</th><th>구분</th><th>내용</th><th>비고</th></tr></thead><tbody>
      ${rel.이력.map(v => `<tr><td class="cen nowrap">${esc(v.일자)}</td><td class="cen">${esc(v.구분)}</td><td>${esc(v.내용)}</td><td class="muted">${esc(v.비고)}</td></tr>`).join("") || `<tr><td colspan="4" class="empty">경력 기록 없음</td></tr>`}</tbody></table>
      <p class="muted mt8">직분·신급·${L("구역")}·소속 등을 바꿔 저장하면 경력이 자동으로 기록됩니다.</p>`;
    if (t === "출결") {
      const yrs = [...new Set(rel.출결.map(x => x.연도))];
      return yrs.length ? `<table class="tbl compact"><thead><tr><th>연도</th><th>모임</th><th class="num">출석</th><th style="width:40%"></th></tr></thead><tbody>
        ${rel.출결.map(x => `<tr><td class="cen">${x.연도}</td><td>${esc(x.모임)}</td><td class="num">${x.출석}회</td><td><div class="pbar"><i style="width:${Math.min(100, x.출석 / 52 * 100)}%"></i></div></td></tr>`).join("")}</tbody></table>`
        : `<div class="empty">출결 기록 없음</div>`;
    }
    if (t === "헌금") return rel.헌금 === null ? `<div class="empty">헌금 내역을 볼 권한이 없습니다</div>` : `<div class="grid g2-1"><div><table class="tbl compact"><thead><tr><th>연도</th><th class="num">건수</th><th class="num">합계</th></tr></thead><tbody>
      ${rel.헌금.map(x => `<tr class="clickable" data-year="${x.연도}"><td class="cen">${x.연도}년</td><td class="num">${x.건수}</td><td class="num in">${fmt(x.합계)}</td></tr>`).join("") || `<tr><td colspan="3" class="empty">헌금 기록 없음</td></tr>`}</tbody></table></div>
      <div id="offList" class="muted">연도를 누르면 내역이 보입니다</div></div>`;
    return "";
  }

  function renderDetail() {
    if (!draft) { $("#mDetail").innerHTML = `<div class="empty">왼쪽 목록에서 교인을 고르세요</div>`; return; }
    const m = draft, tabs = MEMBER_TABS();
    const relTabs = isNew ? [] : ["가족", "심방", "출결", "경력", ...(canFin() ? ["헌금"] : []), ...(canPastoral() ? ["기도"] : [])];
    if (!tabs[curTab] && !relTabs.includes(curTab)) curTab = "기본";
    const age = ageOf(m.생일);
    $("#mDetail").innerHTML = `
      <div class="card-head">
        <div class="photo-box" title="${isNew ? "" : "누르면 사진을 바꿀 수 있습니다"}">${m.사진경로 && /^사진\//.test(m.사진경로) ? `<img src="/photo/${encodeURIComponent(m.사진경로.slice(3))}?t=${Date.now()}" alt="">` : `<span>${esc((m.성명 || "?").slice(-2))}</span>`}
          ${isNew ? "" : `<input type="file" id="mPhoto" accept="image/*">`}</div>
        <div class="card-title">
          <div class="nm">${isNew ? "새 교인 등록" : esc(m.성명)} ${!isNew && m.직분 ? `<span class="muted">${esc(m.직분)}</span>` : ""}</div>
          ${isNew ? "" : `<div class="muted">${esc(m.교인번호)} · 가족 ${esc(m.가족번호)} · ${esc(m.가족관계 || "-")} ${age !== null ? `· 만 ${age}세` : ""} ${areaName(m.구역번호) ? "· " + esc(areaName(m.구역번호)) : ""}</div>
            <div class="mt4"><span class="badge ${isActive(m) ? "blue" : "gray"}">${esc(m.재적구분)}</span> ${m.휴대폰 ? `<span class="muted">${esc(phoneFmt(m.휴대폰))}</span>` : ""}</div>`}
        </div>
        <span class="sp"></span>
        <div class="card-actions">
          ${!isNew ? `<button class="btn-line btn-sm" id="mdFam">${icon("plus")} 가족 추가</button>
          <button class="btn-line btn-sm" id="mdCard">${icon("print")} 교적카드</button>
          <button class="btn-line btn-sm" id="mdMore">더보기 ▾</button>` : ""}
          <button class="btn-green" id="mdSave" data-hotkey="save">${isNew ? "등록" : "저장"}</button>
        </div>
      </div>
      <div class="more-menu hidden" id="mdMenu">
        <button id="mdBunga">분가 (새 가정으로 분리)</button><button id="mdRecode">교인번호 바꾸기</button>
        <button id="mdVisitCard">심방카드 출력</button><button id="mdAttCard">출결카드 출력</button><button id="mdPCard">개인경력카드 출력</button>
        <hr><button id="mdDel" class="danger">교인 삭제…</button></div>
      ${isNew ? `<div class="notice"><label class="muted" for="nmF">가족번호 (비우면 새 가정)</label>
        <input id="nmF" placeholder="예: 0012" list="famDl" style="width:150px"> <span class="muted">기존 가정에 넣으려면 가족번호나 대표성도를 고르세요</span>
        <datalist id="famDl">${state.families.map(fm => `<option value="${esc(fm.가족번호)}">${esc(fm.대표성도)} 가정</option>`).join("")}</datalist></div>` : ""}
      <div class="tabs mem-tabs">${Object.keys(tabs).map(t => `<button class="${t === curTab ? "on" : ""}" data-t="${t}">${t}</button>`).join("")}
        ${relTabs.length ? `<span class="tab-sep"></span>` + relTabs.map(t => `<button class="${t === curTab ? "on" : ""} rel" data-t="${t}">${t}${t === "심방" && rel?.심방 ? ` <small>${rel.심방.length}</small>` : t === "경력" ? ` <small>${rel.이력.length}</small>` : ""}</button>`).join("") : ""}</div>
      <div id="mTabBody">${tabs[curTab] ? `<div class="form-grid fg2">${tabs[curTab].map(([n, ty, lab]) => `<div class="${ty === "text2" || ty === "textarea" ? "w2" : ""}"><label class="f">${esc(flabel(n, lab))}</label>${fieldInput(n, ty, m[n])}</div>`).join("")}</div>` : relTab(curTab)}</div>`;
    $$("#mDetail .tabs button").forEach(b => b.onclick = () => { collect(); curTab = b.dataset.t; sessionStorage.setItem("memTab", curTab); renderDetail(); });
    $$("#mDetail [name]").forEach(el => el.addEventListener("input", () => { dirty = true; $("#mdSave").classList.add("pulse"); }));
    $$("#mDetail input[inputmode=tel]").forEach(el => el.addEventListener("blur", () => { const v = phoneFmt(el.value); if (v !== el.value) { el.value = v; dirty = true; } }));
    $("#mdSave").onclick = save;
    $$("#mTabBody [data-go]").forEach(tr => tr.onclick = () => select(tr.dataset.go));
    $$("#mTabBody [data-year]").forEach(tr => tr.onclick = async () => {
      try {
        const r = await GET(`/api/members/${m.교인번호}/offerings?year=${tr.dataset.year}`);
        $("#offList").innerHTML = `<div class="scroll-y" style="max-height:300px"><table class="tbl compact"><thead><tr><th>날짜</th><th>항목</th><th class="num">금액</th></tr></thead><tbody>
          ${r.rows.map(x => `<tr><td class="cen nowrap">${esc(x.날짜)}</td><td>${esc(x.목)} <span class="muted sm">${esc(x.장부)}</span></td><td class="num">${fmt(x.금액)}</td></tr>`).join("")}</tbody>
          <tfoot><tr><td colspan="2">${tr.dataset.year}년 합계</td><td class="num">${fmt(r.합계)}</td></tr></tfoot></table></div>`;
      } catch (e) { oops(e); }
    });
    $("#relAddVisit") && ($("#relAddVisit").onclick = () => editPastoral("심방", null, m.교인번호, () => select(m.교인번호)));
    $("#relAddPray") && ($("#relAddPray").onclick = () => editPastoral("기도", null, m.교인번호, () => select(m.교인번호)));
    if (!isNew) {
      $("#mPhoto").onchange = async e => {
        const file = e.target.files[0]; if (!file) return;
        const fd = new FormData(); fd.append("file", file);
        try { const r = await api("POST", `/api/members/${m.교인번호}/photo`, fd); draft.사진경로 = orig.사진경로 = r.사진경로; renderDetail(); toast("✓ 사진을 바꿨습니다"); } catch (er) { oops(er); }
      };
      $("#mdCard").onclick = () => genReport("member_card", { code: m.교인번호 }, "교적카드");
      $("#mdFam").onclick = async () => {
        if (!(await confirmLeave())) return;
        const base = { ...draft };
        isNew = true; dirty = false; curCode = ""; rel = null;
        draft = Object.fromEntries(Object.values(MEMBER_TABS()).flat().map(([n]) => [n, ""]));
        Object.assign(draft, { 재적구분: isActive(base) && base.재적구분 !== "단체" ? base.재적구분 : "등록교인", 등록일: today(),
          주소: base.주소, 우편번호: base.우편번호, 자택전화: base.자택전화, 구역번호: base.구역번호, 인도자: base.인도자 });
        orig = { ...draft }; curTab = "기본"; renderDetail();
        $("#nmF").value = base.가족번호;
        $("#mDetail .notice").insertAdjacentHTML("beforeend", `<span class="badge blue">${esc(base.성명)} 가정에 추가 · 주소·자택전화·${L("구역")}를 미리 채웠습니다</span>`);
        $("#mDetail [name=성명]").focus();
      };
      $("#mdMore").onclick = e => { e.stopPropagation(); $("#mdMenu").classList.toggle("hidden"); };
      document.addEventListener("click", () => $("#mdMenu")?.classList.add("hidden"), { once: true });
      $("#mdBunga").onclick = () => doBunga(m.교인번호, m.성명);
      $("#mdVisitCard").onclick = () => genReport("visit_card", { code: m.교인번호 }, "심방카드");
      $("#mdAttCard").onclick = () => genReport("attendance_card", { code: m.교인번호 }, "출결카드");
      $("#mdPCard").onclick = () => genReport("personal_card", { code: m.교인번호 }, "개인경력카드");
      $("#mdRecode").onclick = () => recodeDialog(m);
      $("#mdDel").onclick = async () => {
        if (!(await ask("교인 삭제", `<b>${esc(m.성명)}</b>(${m.교인번호})을 교인 명단에서 지울까요?<br><br>
          <span class="muted">헌금·심방·출결 기록은 남지만 이름 대신 '삭제된 교인'으로 보입니다.<br>
          전출·사망은 삭제 대신 <b>재적구분</b>을 바꾸는 것을 권합니다.</span>`, { ok: "삭제", danger: true }))) return;
        try { await api("DELETE", `/api/members/${m.교인번호}`); dirty = false; await refreshBoot(); toast("삭제했습니다"); curCode = ""; draft = null; all = (await GET("/api/members")).rows; renderList(); renderDetail(); } catch (e) { oops(e); }
      };
    }
  }

  async function save() {
    collect();
    if (!String(draft.성명 || "").trim()) return toast("성명을 입력하세요", true);
    try {
      if (isNew) {
        const r = await api("POST", "/api/members", draft);
        toast(`✓ ${esc(draft.성명)} 등록 (${r.교인번호})`);
        curCode = r.교인번호;
      } else {
        const body = {};
        Object.keys(draft).forEach(k => { if (String(draft[k] ?? "") !== String(orig[k] ?? "")) body[k] = draft[k]; });
        if (!Object.keys(body).length) { dirty = false; return toast("바뀐 내용이 없습니다"); }
        const famN = rel ? rel.가족.length : 0;
        if (famN > 1 && draft.가족관계 === "본인" && ["주소", "우편번호", "자택전화"].some(k => k in body)) {
          body._가족반영 = await ask("가족 주소 함께 바꾸기", `가족 ${famN - 1}명의 주소·우편번호·자택전화도 똑같이 바꿀까요?`, { ok: "함께 바꾸기", cancel: "이 교인만" });
        }
        const r = await api("PUT", `/api/members/${draft.교인번호}`, body);
        toast(`✓ 저장했습니다${r.이력추가 ? ` · 경력 ${r.이력추가}건 자동 기록` : ""}${r.가족반영 ? ` · 가족 ${r.가족반영}명 주소 반영` : ""}`);
      }
      dirty = false; isNew = false;
      sessionStorage.setItem("memSel", curCode);
      await refreshBoot();
      all = (await GET("/api/members")).rows;
      renderList();
      dirty = false;
      await select(curCode);
    } catch (e) { oops(e); }
  }

  function recodeDialog(m) {
    modal("교인번호 바꾸기", `<p>현재 번호: <b>${m.교인번호}</b> (가족번호 4자리 + 순번 2자리)</p>
      <label class="f">새 교인번호</label><input id="rcNew" maxlength="6" inputmode="numeric" value="${m.교인번호}">
      <p class="muted mt8">헌금·출결·심방·경력·기도·영수증 기록의 번호도 모두 함께 바뀝니다.</p>
      <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="rcGo" data-primary>바꾸기</button></div>`, box => {
      $("#rcGo", box).onclick = async () => {
        try { const r = await api("POST", `/api/members/${m.교인번호}/recode`, { 새번호: $("#rcNew").value.trim() }); closeModal(); toast(`✓ ${r.교인번호}로 바꿨습니다`); dirty = false; curCode = r.교인번호; sessionStorage.setItem("memSel", curCode); await refreshBoot(); all = (await GET("/api/members")).rows; renderList(); select(curCode); }
        catch (e) { oops(e); }
      };
    }, { narrow: true });
  }

  $("#mNew").onclick = async () => {
    if (!(await confirmLeave())) return;
    isNew = true; dirty = false; curCode = ""; rel = null;
    draft = Object.fromEntries(Object.values(MEMBER_TABS()).flat().map(([n]) => [n, ""]));
    draft.재적구분 = "새신자"; draft.등록일 = today(); orig = { ...draft };
    curTab = "기본"; renderDetail(); $("#mDetail [name='성명']")?.focus();
  };
  $("#mExport").onclick = () => exportMembers(filtered().map(m => m.교인번호));
  $("#mList").addEventListener("keydown", e => {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    const rows = filtered(), i = rows.findIndex(m => m.교인번호 === curCode);
    const next = rows[i + (e.key === "ArrowDown" ? 1 : -1)];
    if (next) { select(next.교인번호); e.preventDefault(); }
  });
  const bind = (id, key, ev = "onchange") => { $(id)[ev] = e => { f[key] = e.target.value; saveF(); renderList(); }; };
  bind("#mQ", "q", "oninput"); bind("#mJ", "재적"); bind("#mA", "구역"); bind("#mJik", "직분"); bind("#mSin", "신급"); bind("#mOrg", "기관");
  bind("#mSex", "성별"); bind("#mAge0", "age0", "oninput"); bind("#mAge1", "age1", "oninput"); bind("#mMiss", "빠짐");
  if (f.빠짐) { f.more = true; $("#mMoreBox").classList.remove("hidden"); }
  $("#mImport").onclick = () => importMembers(async () => { await refreshBoot(); all = (await GET("/api/members")).rows; renderList(); if (curCode) select(curCode); });
  $("#mMore").onclick = () => { f.more = !f.more; saveF(); $("#mMoreBox").classList.toggle("hidden", !f.more); $("#mMore").textContent = f.more ? "간단히" : "상세 검색"; };
  renderList();
  if (curCode && all.some(m => m.교인번호 === curCode)) select(curCode);
};

function exportMembers(codes) {
  const groups = MEMBER_TABS();
  const saved = (() => { try { return JSON.parse(localStorage.getItem("expFields") || "null"); } catch (e) { return null; } })() || ["교인번호", "성명", "가족관계", "직분", "휴대폰", "주소"];
  modal(`엑셀로 내보내기 · ${codes.length}명`, `<p class="muted">내보낼 항목을 고르세요 (지금 목록에 보이는 교인만 나갑니다)</p>
    ${Object.entries(groups).map(([g, fs]) => `<div class="exp-group"><b>${g}</b>${(g === "기본" ? [["교인번호"], ["가족번호"], ...fs] : fs).map(([n, , lab]) => `<label class="chk"><input type="checkbox" value="${n}" ${saved.includes(n) ? "checked" : ""}> ${esc(flabel(n, lab))}</label>`).join("")}</div>`).join("")}
    <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="expGo" data-primary>내보내기</button></div>`, box => {
    $("#expGo", box).onclick = async () => {
      const fields = $$("input:checked", box).map(c => c.value);
      try { localStorage.setItem("expFields", JSON.stringify(fields)); } catch (e) { }
      closeModal();
      try { const r = await api("POST", "/api/members/export", { fields, codes }); reportReady(r.file); } catch (e) { oops(e); }
    };
  }, { wide: true });
}

window.editMember = code => { sessionStorage.setItem("memSel", code); if (location.hash === "#members") route(); else location.hash = "members"; };

window.doBunga = (code, name) => {
  const m = memberOf(code);
  const fam = state.members.filter(x => x.가족번호 === m.가족번호 && x.교인번호 !== code && x.재적구분 !== "과거교인");
  modal(`분가 — ${name}`, `<p class="muted">새 가족번호가 생기고, 교인번호가 바뀝니다. 헌금·출결·심방 기록의 번호도 함께 바뀝니다.<br>함께 옮길 가족을 고르세요.</p>
    <div class="mt8">${fam.map(x => `<label class="chk"><input type="checkbox" value="${x.교인번호}" class="bgChk"> ${esc(x.성명)} (${esc(x.가족관계)})</label>`).join("") || "<span class='muted'>함께 옮길 가족 없음</span>"}</div>
    <div class="form-grid mt8"><div><label class="f">분가일</label><input type="date" id="bgDate" value="${today()}"></div>
    <div class="w2"><label class="f">비고</label><input id="bgBigo" placeholder="예: 결혼"></div></div>
    <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="bgGo" data-primary>분가하기</button></div>`, box => {
    $("#bgGo", box).onclick = async () => {
      try {
        const r = await api("POST", "/api/bunga", { 교인번호: code, 함께: $$(".bgChk:checked", box).map(c => c.value), 분가일: $("#bgDate").value, 비고: $("#bgBigo").value });
        closeModal(); await refreshBoot(); sessionStorage.setItem("memSel", r.새교인번호);
        toast(`✓ 분가했습니다 — 새 교인번호 ${r.새교인번호}`); route();
      } catch (e) { oops(e); }
    };
  });
};

// ================= 가족·구역 =================
VIEWS.family = async () => {
  const byFam = {};
  state.members.filter(m => m.재적구분 !== "과거교인").forEach(m => { (byFam[m.가족번호] = byFam[m.가족번호] || []).push(m); });
  let q = "";
  $("#content").innerHTML = `
  <div class="grid g2">
    <div class="card"><h3>가정 <span><input id="fQ" placeholder="이름 검색" data-hotkey="search" style="width:140px"> <button class="btn-line btn-sm" onclick="genReport('families',{},'가족명부')">${icon("print")} 가족명부</button></span></h3>
      <div class="scroll-y" style="max-height:70vh" id="famBox"></div></div>
    <div class="card"><h3>${L("구역")} 편성 <span><button class="btn-line btn-sm" onclick="genReport('areas',{},'${L("구역")}편성표')">${icon("print")} 편성표</button>
      <button class="btn-line btn-sm" onclick="genReport('labels',{target:'가족'},'주소 라벨')">주소 라벨</button>
      <button class="btn-sm" onclick="editArea(null)">${icon("plus")} ${L("구역")} 추가</button></span></h3>
      <table class="tbl"><thead><tr><th>번호</th><th>${L("교구")}</th><th>${L("구역")}</th><th class="num">인원</th><th></th></tr></thead>
      <tbody>${state.areas.map(a => `<tr><td class="cen muted">${esc(a.구역번호)}</td><td>${esc(a.교구)}</td><td><b>${esc(a.구역)}</b></td>
        <td class="num">${state.members.filter(m => String(m.구역번호) === String(a.구역번호) && isActive(m)).length}</td>
        <td class="cen nowrap"><button class="btn-line btn-xs" onclick="editArea(${a._id})">수정</button> <button class="btn-red btn-xs" onclick="delArea(${a._id})">삭제</button></td></tr>`).join("")}
        <tr class="muted"><td class="cen">-</td><td colspan="2">${L("구역")} 미지정 (활동 교인)</td><td class="num">${state.members.filter(m => isActive(m) && !areaOf(m.구역번호)).length}</td><td></td></tr></tbody></table></div>
  </div>`;
  const renderFam = () => {
    const fams = state.families.slice().sort((a, b) => String(a.가족번호).localeCompare(String(b.가족번호)))
      .map(fm => ({ fm, mem: (byFam[fm.가족번호] || []).filter(isActive) })).filter(x => x.mem.length && (!q || x.mem.some(m => m.성명.includes(q))));
    $("#famBox").innerHTML = `<table class="tbl compact"><thead><tr><th>번호</th><th>대표</th><th>구성원</th><th class="num">인원</th><th></th></tr></thead>
      <tbody>${fams.map(({ fm, mem }) => `<tr><td class="cen muted">${esc(fm.가족번호)}</td><td class="nowrap"><b>${esc(fm.대표성도)}</b></td>
        <td>${mem.map(x => `<a href="javascript:editMember('${x.교인번호}')" class="plain">${esc(x.성명)}</a><span class="muted">(${esc(x.가족관계 || "-")})</span>`).join(", ")}</td>
        <td class="num">${mem.length}</td><td class="cen"><button class="btn-line btn-xs" onclick="genReport('family_card',{fcode:'${esc(fm.가족번호)}'},'가족카드')">카드</button></td></tr>`).join("")}</tbody></table>
      <p class="muted mt8">${fams.length}가정 (활동 교인이 있는 가정)</p>`;
  };
  $("#fQ").oninput = e => { q = e.target.value.trim(); renderFam(); };
  renderFam();
  window.editArea = id => {
    const a = id == null ? { 구역번호: "", 교구: "", 구역: "" } : state.areas.find(x => x._id === id);
    modal(id == null ? `${L("구역")} 추가` : `${L("구역")} 수정`, `<div class="form-grid">
      <div><label class="f">번호 (6자리)</label><input id="arNo" value="${esc(a.구역번호)}" ${id != null ? "disabled" : ""} placeholder="예: 010301" maxlength="6"></div>
      <div><label class="f">${L("교구")}</label><input id="arG" value="${esc(a.교구)}"></div>
      <div><label class="f">${L("구역")} 이름</label><input id="arN" value="${esc(a.구역)}"></div></div>
      <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="arSave" data-primary>저장</button></div>`, box => {
      $("#arSave", box).onclick = async () => {
        try {
          const rec = { 구역번호: $("#arNo").value.trim(), 교구: $("#arG").value.trim(), 구역: $("#arN").value.trim(), 구역명: $("#arN").value.trim() };
          if (id == null) await api("POST", "/api/rows/구역", rec); else await api("PUT", `/api/rows/구역/${id}`, rec);
          closeModal(); await refreshBoot(); toast("✓ 저장했습니다"); route();
        } catch (e) { oops(e); }
      };
    }, { narrow: true });
  };
  window.delArea = async id => {
    const a = state.areas.find(x => x._id === id);
    if (!(await ask(`${L("구역")} 삭제`, `<b>${esc(a.교구)} / ${esc(a.구역)}</b>을 삭제할까요?`, { ok: "삭제", danger: true }))) return;
    try { await api("DELETE", `/api/rows/구역/${id}`); await refreshBoot(); toast("삭제했습니다"); route(); } catch (e) { oops(e); }
  };
};

// ================= 출결관리 =================
VIEWS.attendance = async () => {
  const now = new Date();
  const year = +(sessionStorage.getItem("attYear") || now.getFullYear());
  const meeting = sessionStorage.getItem("attMeet") || state.meetings[0] || "";
  const curWeek = year === now.getFullYear() ? yearWeekNo(lastSunday()) : 1;
  const week = +(sessionStorage.getItem(`attWeek_${year}`) || curWeek);
  const data = await GET(`/api/attendance?${qs({ year, meeting })}`);
  const attMap = {};
  data.rows.forEach(r => attMap[r.교인번호] = r);
  const withRec = new Set(data.rows.map(r => r.교인번호));
  const people = state.members.filter(m => isPerson(m) && (isActive(m) || withRec.has(m.교인번호)))
    .sort((a, b) => a.교인번호.localeCompare(b.교인번호));
  const years = []; for (let y = now.getFullYear() + 1; y >= 2000; y--) years.push(y);
  const tab = sessionStorage.getItem("attTab") || "week";
  $("#content").innerHTML = `
  <div class="card">
    <div class="toolbar">
      <select id="atYear">${opts(years, year)}</select>
      <select id="atMeet">${opts(state.meetings, meeting)}</select>
      <div class="seg"><button class="${tab === "week" ? "on" : ""}" data-tab="week">주간 출석 점검</button><button class="${tab === "grid" ? "on" : ""}" data-tab="grid">연간 출석표</button></div>
      <span class="sp"></span>
      <button class="btn-line" onclick="genReport('attendance',{year:${year},meeting:$('#atMeet').value},'출석현황')">${icon("print")} 출석현황</button>
      <button class="btn-line" onclick="genReport('absentees',{year:${year},meeting:$('#atMeet').value,n:4},'결석자명부')">결석자명부</button>
    </div>
    <div id="atBox"></div>
  </div>`;
  let changed = false;
  leaveGuard = async () => !changed || await ask("저장하지 않은 출석", "체크한 출석을 저장하지 않았습니다. 저장하지 않고 넘어갈까요?", { ok: "저장 안 함", danger: true });

  const weekView = () => {
    const grpBy = sessionStorage.getItem("attGrp") || "구역";
    const keyOf = m => grpBy === "기관" ? (m.소속기관 || "(기관 없음)") : (areaName(m.구역번호) || `(${L("구역")} 미지정)`);
    const orderOf = m => grpBy === "기관" ? keyOf(m) : (areaOf(m.구역번호) ? String(m.구역번호) : "999999");
    const groups = {};
    people.forEach(m => { const k = keyOf(m); (groups[k] = groups[k] || { order: orderOf(m), list: [] }).list.push(m); });
    const keys = Object.keys(groups).sort((a, b) => groups[a].order.localeCompare(groups[b].order));
    const maxW = year === now.getFullYear() ? Math.max(curWeek, 1) : 53;
    $("#atBox").innerHTML = `
      <div class="toolbar att-bar">
        <label>주차</label><select id="atWeek">${Array.from({ length: 53 }, (_, i) => i + 1).map(w => `<option value="${w}" ${w === week ? "selected" : ""}>${w}주 · ${shortDate(weekSunday(year, w))}(일)${w > maxW ? " (예정)" : ""}</option>`).join("")}</select>
        <button class="btn-line btn-xs" id="atPrev">${icon("left")}</button><button class="btn-line btn-xs" id="atNext">${icon("right")}</button>
        <select id="atGrp">${opts([["구역", `${L("구역")}별`], ["기관", "기관별"]], grpBy)}</select>
        <span class="sp"></span><span id="atCount" class="badge blue"></span>
        <button class="btn-green" id="atSave" data-hotkey="save">이 주 출석 저장</button></div>
      <div class="grid g3">${keys.map(k => `<div class="att-grp">
          <div class="att-grp-head"><b>${esc(k)}</b> <span class="muted">${groups[k].list.length}명</span><span class="sp"></span>
            <button class="btn-line btn-xs grpAll" type="button">모두</button><button class="btn-line btn-xs grpNone" type="button">해제</button></div>
          <div class="att-names">${groups[k].list.map(m => {
            const on = attMap[m.교인번호] && attMap[m.교인번호][`주${week}`];
            return `<label class="att-name ${isActive(m) ? "" : "inactive"}"><input type="checkbox" class="atChk" value="${m.교인번호}" ${on ? "checked" : ""}> ${esc(m.성명)}</label>`;
          }).join("")}</div></div>`).join("")}</div>`;
    const upd = () => { $("#atCount").textContent = `출석 ${$$(".atChk:checked").length} / ${people.length}명`; };
    upd();
    $$(".atChk").forEach(c => c.onchange = () => { changed = true; upd(); });
    $$(".grpAll, .grpNone").forEach(b => b.onclick = () => { $$(".atChk", b.closest(".att-grp")).forEach(c => { c.checked = b.classList.contains("grpAll"); }); changed = true; upd(); });
    const goWeek = async w => { if (w < 1 || w > 53) return; if (changed && !(await leaveGuard())) { $("#atWeek").value = week; return; } changed = false; sessionStorage.setItem(`attWeek_${year}`, w); route(); };
    $("#atWeek").onchange = e => goWeek(+e.target.value);
    $("#atPrev").onclick = () => goWeek(week - 1);
    $("#atNext").onclick = () => goWeek(week + 1);
    $("#atGrp").onchange = e => { sessionStorage.setItem("attGrp", e.target.value); weekView(); };
    $("#atSave").onclick = async () => {
      try {
        const present = $$(".atChk:checked").map(c => c.value);
        await api("POST", "/api/attendance/week", { 연도: year, 주: week, 모임: meeting, 출석: present, 대상: people.map(m => m.교인번호) });
        people.forEach(m => { attMap[m.교인번호] = attMap[m.교인번호] || { 교인번호: m.교인번호 }; attMap[m.교인번호][`주${week}`] = present.includes(m.교인번호) ? "1" : ""; });
        changed = false; toast(`✓ ${year}년 ${week}주(${shortDate(weekSunday(year, week))}) ${esc(meeting)} 출석 ${present.length}명 저장`);
      } catch (e) { oops(e); }
    };
  };
  const gridView = () => {
    $("#atBox").innerHTML = `<div class="att-grid"><table>
      <thead><tr><th class="name">성명</th>${Array.from({ length: 53 }, (_, i) => `<th title="${weekSunday(year, i + 1)}">${i + 1}</th>`).join("")}<th>계</th></tr></thead>
      <tbody>${people.map(m => { const r = attMap[m.교인번호]; return `<tr><td class="name">${esc(m.성명)}</td>
        ${Array.from({ length: 53 }, (_, i) => { const on = r && r[`주${i + 1}`]; return `<td class="mark ${on ? "on" : ""}" data-c="${m.교인번호}" data-w="${i + 1}">${on ? "○" : ""}</td>`; }).join("")}
        <td class="tot" data-tc="${m.교인번호}">${r ? (r.출석계 || 0) : 0}</td></tr>`; }).join("")}</tbody></table></div>
      <p class="muted mt8">칸을 누르면 출석/결석이 바로 저장됩니다. 주차 번호에 마우스를 올리면 날짜가 보입니다.</p>`;
    $("#atBox").onclick = async e => {
      const td = e.target.closest("td.mark"); if (!td) return;
      const on = !td.classList.contains("on");
      td.classList.toggle("on", on); td.textContent = on ? "○" : "";
      try {
        const r = await api("POST", "/api/attendance/mark", { 교인번호: td.dataset.c, 연도: year, 모임: meeting, 주: +td.dataset.w, 값: on ? "1" : "" });
        $(`[data-tc="${td.dataset.c}"]`).textContent = r.출석계;
        attMap[td.dataset.c] = attMap[td.dataset.c] || { 교인번호: td.dataset.c }; attMap[td.dataset.c][`주${td.dataset.w}`] = on ? "1" : "";
      } catch (er) { oops(er); td.classList.toggle("on"); td.textContent = td.classList.contains("on") ? "○" : ""; }
    };
  };
  $("#atYear").onchange = async e => { if (changed && !(await leaveGuard())) return; changed = false; sessionStorage.setItem("attYear", e.target.value); route(); };
  $("#atMeet").onchange = async e => { if (changed && !(await leaveGuard())) { e.target.value = meeting; return; } changed = false; sessionStorage.setItem("attMeet", e.target.value); route(); };
  $$("[data-tab]").forEach(b => b.onclick = () => { sessionStorage.setItem("attTab", b.dataset.tab); $$("[data-tab]").forEach(x => x.classList.toggle("on", x === b)); b.dataset.tab === "week" ? weekView() : gridView(); });
  tab === "week" ? weekView() : gridView();
};

// ================= 심방·이력·기도 =================
const PAS = {
  "심방": { cols: ["심방일", "교인번호", "제목", "예배내용", "비고"], date: "심방일", t: "심방사유", c: "예배내용", b: "특기사항" },
  "이력": { cols: ["일자", "교인번호", "구분", "내용", "비고"], date: "일자", t: "구분", c: "내용", b: "비고" },
  "기도": { cols: ["일자", "교인번호", "제목", "내용", "비고"], date: "일자", t: "기도 제목", c: "상세 내용", b: "기도 응답" },
};
function editPastoral(tab, r, code, after) {
  const c = PAS[tab];
  r = r || { [c.date]: today(), 교인번호: code || "" };
  const hist = ["구역변경", "학력변경", "신급변경", "직분임명", "기관임명", "봉사부서임명", "교육훈련기관임명", "기타"];
  modal(`${tab} ${r._id ? "수정" : "기록"}`, `<div class="form-grid">
      <div><label class="f">${c.date}</label><input type="date" id="pD" value="${esc(r[c.date])}"></div>
      <div class="ac-wrap"><label class="f">교인</label><input id="pM" value="${esc(r.교인번호 ? memberName(r.교인번호) : "")}" placeholder="이름 검색" autocomplete="off"></div>
      ${tab === "이력" ? `<div><label class="f">구분</label><select id="pT">${opts(hist, r.구분)}</select></div>` : `<div><label class="f">${c.t}</label><input id="pT" value="${esc(r.제목 || "")}"></div>`}
      <div class="w3"><label class="f">${c.c}</label><textarea id="pC" rows="6">${esc(r.예배내용 || r.내용 || "")}</textarea></div>
      <div class="w3"><label class="f">${c.b}</label><textarea id="pB" rows="3">${esc(r.비고 || "")}</textarea></div></div>
    <div class="modal-foot">${r._id ? `<button class="btn-red" id="pDel">삭제</button><span class="sp"></span>` : ""}<button class="btn-line" onclick="closeModal()">취소</button><button id="pSave" data-primary>저장</button></div>`, box => {
    const pm = $("#pM", box);
    pm.dataset.code = r.교인번호 || "";
    attachAC(pm, m => { pm.value = m.성명; pm.dataset.code = m.교인번호; }, { all: true });
    pm.addEventListener("input", () => { pm.dataset.code = ""; });
    $("#pSave", box).onclick = async () => {
      if (!pm.dataset.code) return toast("교인을 목록에서 고르세요", true);
      const rec = { [c.date]: $("#pD").value, 교인번호: pm.dataset.code, 비고: $("#pB").value };
      if (tab === "이력") { rec.구분 = $("#pT").value; rec.내용 = $("#pC").value; }
      else if (tab === "심방") { rec.제목 = $("#pT").value; rec.예배내용 = $("#pC").value; }
      else { rec.제목 = $("#pT").value; rec.내용 = $("#pC").value; }
      try {
        if (r._id) await api("PUT", `/api/rows/${tab}/${r._id}`, rec); else await api("POST", `/api/rows/${tab}`, rec);
        closeModal(); toast("✓ 저장했습니다"); after && after();
      } catch (e) { oops(e); }
    };
    $("#pDel") && ($("#pDel").onclick = async () => {
      closeModal();
      if (!(await ask(`${tab} 삭제`, "이 기록을 삭제할까요?", { ok: "삭제", danger: true }))) return;
      try { await api("DELETE", `/api/rows/${tab}/${r._id}`); toast("삭제했습니다"); after && after(); } catch (e) { oops(e); }
    });
  }, { wide: true });
}
VIEWS.pastoral = async () => {
  let tab = sessionStorage.getItem("pasTab") || "심방";
  const render = async () => {
    sessionStorage.setItem("pasTab", tab);
    const c = PAS[tab];
    const rows = (await GET(`/api/rows/${tab}`)).rows.slice().sort((a, b) => String(b[c.date]).localeCompare(String(a[c.date])));
    const y0 = new Date().getFullYear();
    $("#content").innerHTML = `<div class="card">
      <div class="tabs">${Object.keys(PAS).map(t => `<button class="${t === tab ? "on" : ""}" data-t="${t}">${t}</button>`).join("")}</div>
      <div class="toolbar">
        <div class="search-box">${icon("search")}<input id="pQ" placeholder="이름·내용 검색" data-hotkey="search"></div>
        <input type="date" id="pF"> ~ <input type="date" id="pTo">
        <span class="sp"></span>
        ${tab === "심방" ? `<button class="btn-line" onclick="genReport('visits',{from:$('#pF').value||'${y0}-01-01',to:$('#pTo').value||'${today()}'},'심방일지')">${icon("print")} 심방일지</button>` : ""}
        ${tab === "이력" ? `<button class="btn-line" onclick="genReport('history_log',{from:$('#pF').value,to:$('#pTo').value},'경력변경일지')">${icon("print")} 경력변경일지</button>` : ""}
        <button id="pAdd">${icon("plus")} ${tab} 기록</button></div>
      <div id="pBox"></div></div>`;
    let limit = 200;
    const draw = () => {
      const q = $("#pQ").value.trim().toLowerCase(), f0 = $("#pF").value, t0 = $("#pTo").value;
      const list = rows.filter(r => (!f0 || r[c.date] >= f0) && (!t0 || r[c.date] <= t0) && (!q || (memberName(r.교인번호) + JSON.stringify(r)).toLowerCase().includes(q)));
      $("#pBox").innerHTML = `<div class="scroll-y" style="max-height:66vh"><table class="tbl pas-tbl"><thead><tr><th>${c.date}</th><th>교인</th><th>${c.t}</th><th>${c.c}</th><th>${c.b}</th></tr></thead>
        <tbody>${list.slice(0, limit).map(r => `<tr class="clickable" data-id="${r._id}">
          <td class="cen nowrap">${esc(r[c.date])}</td><td class="nowrap"><b>${esc(memberName(r.교인번호))}</b></td>
          <td>${esc(r.제목 || r.구분 || "")}</td><td><div class="clamp2">${esc(r.예배내용 || r.내용 || "")}</div></td><td><div class="clamp2 muted">${esc(r.비고 || "")}</div></td></tr>`).join("")}</tbody></table></div>
        <div class="toolbar mt8"><span class="muted">${list.length}건 · 줄을 누르면 전체 내용을 보고 고칠 수 있습니다</span><span class="sp"></span>
        ${list.length > limit ? `<button class="btn-line btn-sm" id="pMore">더 보기</button>` : ""}</div>`;
      $$("#pBox tr[data-id]").forEach(tr => tr.onclick = () => editPastoral(tab, rows.find(x => x._id === +tr.dataset.id), null, render));
      $("#pMore") && ($("#pMore").onclick = () => { limit += 200; draw(); });
    };
    draw();
    ["#pQ", "#pF", "#pTo"].forEach(s => $(s).addEventListener("input", draw));
    $("#pAdd").onclick = () => editPastoral(tab, null, null, render);
    $$(".tabs button").forEach(b => b.onclick = () => { tab = b.dataset.t; render(); });
  };
  render();
};

// ================= 조직관리 =================
VIEWS.org = async () => {
  let tab = sessionStorage.getItem("orgTab") || "기관";
  const conf = { "기관": { code: "기관", fields: ["소속기관"] }, "봉사부서": { code: "봉사부서", fields: ["봉사부서1", "봉사부서2", "봉사부서3"] },
    "교육훈련기관": { code: "교육훈련기관", fields: ["교육과정1", "교육과정2", "교육과정3"] } };
  const HIST = {
    "구역변경": { field: "구역번호", kind: "area" }, "학력변경": { field: "학력", kind: "code:학력" },
    "신급변경": { field: "신급", dateField: "신급일", kind: "code:신급" }, "직분임명": { field: "직분", dateField: "임직일", kind: "code:직분" },
    "기관임명": { field: "소속기관", dateField: "소속일", kind: "code:기관" },
    "봉사부서임명": { field: "봉사부서", dateField: "부서임명일", kind: "code:봉사부서", slot: true },
    "교육훈련기관임명": { field: "교육과정", dateField: "입학일", kind: "code:교육훈련기관", slot: true },
  };
  const render = async () => {
    sessionStorage.setItem("orgTab", tab);
    const c = conf[tab];
    const members = (await GET("/api/members")).rows.filter(isActive);
    const groups = {};
    codeList(c.code).forEach(v => groups[v] = []);
    const unassigned = [];
    members.forEach(m => {
      const mine = c.fields.map(f => String(m[f] || "").trim()).filter(Boolean);
      if (!mine.length) return unassigned.push(m);
      mine.forEach(v => (groups[v] = groups[v] || []).push(m));
    });
    $("#content").innerHTML = `<div class="card">
      <div class="tabs">${Object.keys(conf).map(t => `<button class="${t === tab ? "on" : ""}" data-t="${t}">${t}</button>`).join("")}</div>
      <div class="toolbar"><span class="muted">활동 교인의 ${tab} 소속 현황 · 이름을 누르면 교인 화면으로 갑니다</span><span class="sp"></span>
        <button class="btn-line" onclick="genReport('history_log',{},'경력변경일지')">${icon("print")} 경력변경일지</button>
        <button onclick="orgAssign()">${icon("plus")} 임명·변경 처리</button></div>
      <div class="grid g3">${Object.entries(groups).map(([name, list]) => `<div class="org-box"><div class="org-head"><b>${esc(name)}</b> <span class="badge blue">${list.length}명</span></div>
          <div class="org-names">${list.map(m => `<a href="javascript:editMember('${m.교인번호}')" class="plain">${esc(m.성명)} <span class="muted">${esc(m.직분 || "")}</span></a>`).join("") || "<span class='muted'>없음</span>"}</div></div>`).join("")}
        <div class="org-box dashed"><div class="org-head"><b class="muted">소속 없음</b> <span class="badge gray">${unassigned.length}명</span></div>
          <div class="org-names">${unassigned.map(m => `<a href="javascript:editMember('${m.교인번호}')" class="plain">${esc(m.성명)}</a>`).join("") || "<span class='muted'>없음</span>"}</div></div></div></div>`;
    $$(".tabs button").forEach(b => b.onclick = () => { tab = b.dataset.t; render(); });
    window.orgAssign = () => {
      modal("임명·변경 처리", `<p class="muted">처리하면 교적의 해당 항목이 바뀌고 경력에 자동으로 기록됩니다.</p>
        <div class="form-grid">
          <div><label class="f">처리 종류</label><select id="ogType">${opts(Object.keys(HIST), tab + "임명")}</select></div>
          <div class="ac-wrap"><label class="f">교인</label><input id="ogMem" placeholder="이름 검색" autocomplete="off"></div>
          <div><label class="f">일자</label><input type="date" id="ogDate" value="${today()}"></div>
          <div class="w2" id="ogValWrap"></div><div id="ogSlotWrap"></div>
          <div class="w3"><label class="f">비고</label><input id="ogBigo"></div></div>
        <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="ogSave" data-primary>처리</button></div>`, box => {
        const mem = $("#ogMem", box);
        attachAC(mem, m => { mem.value = m.성명; mem.dataset.code = m.교인번호; });
        const renderVal = () => {
          const h = HIST[$("#ogType").value];
          $("#ogValWrap").innerHTML = h.kind === "area" ? `<label class="f">새 ${L("구역")}</label><select id="ogVal">${opts(state.areas.map(a => [a.구역번호, `${a.교구}/${a.구역}`]))}</select>`
            : `<label class="f">새 값</label><input id="ogVal" list="ogDl"><datalist id="ogDl">${codeList(h.kind.slice(5)).map(v => `<option value="${esc(v)}">`).join("")}</datalist>`;
          $("#ogSlotWrap").innerHTML = h.slot ? `<label class="f">칸</label><select id="ogSlot"><option>1</option><option>2</option><option>3</option></select>` : "";
        };
        renderVal();
        $("#ogType", box).onchange = renderVal;
        $("#ogSave", box).onclick = async () => {
          try {
            const code = mem.dataset.code; if (!code) throw new Error("교인을 목록에서 고르세요");
            const h = HIST[$("#ogType").value], val = $("#ogVal").value.trim(); if (!val) throw new Error("새 값을 입력하세요");
            const d0 = $("#ogDate").value, upd = { _이력일자: d0, _이력비고: $("#ogBigo").value };
            const slot = h.slot ? $("#ogSlot").value : "";
            upd[h.field + slot] = val;
            if (h.dateField) upd[h.dateField + slot] = d0;
            const r = await api("PUT", `/api/members/${code}`, upd);
            closeModal(); await refreshBoot(); toast(`✓ 처리했습니다${r.이력추가 ? " · 경력 기록됨" : " (이미 같은 값)"}`); render();
          } catch (e) { oops(e); }
        };
      });
    };
  };
  render();
};

// ================= 일정·생일 =================
VIEWS.calendar = async () => {
  const now = new Date();
  let y = +(sessionStorage.getItem("calY") || now.getFullYear()), mo = +(sessionStorage.getItem("calM") || now.getMonth() + 1);
  const render = async () => {
    sessionStorage.setItem("calY", y); sessionStorage.setItem("calM", mo);
    const [cal, bd] = await Promise.all([GET(`/api/calendar?year=${y}&month=${mo}`), GET("/api/birthdays?before=0&after=30")]);
    const byDay = {};
    cal.rows.forEach(e => (byDay[e.날짜] = byDay[e.날짜] || []).push(e));
    const first = new Date(y, mo - 1, 1), start = new Date(first); start.setDate(1 - first.getDay());
    const last = new Date(y, mo, 0);
    let cells = "", d = new Date(start);
    while (d <= last || d.getDay() !== 0) {
      const k = ymd(d), inM = d.getMonth() === mo - 1, evs = byDay[k] || [];
      cells += `<div class="cal-cell ${inM ? "" : "out"} ${k === today() ? "today" : ""} ${d.getDay() === 0 ? "sun" : ""}" data-d="${k}">
        <div class="cal-d">${d.getDate()}</div>${inM ? evs.slice(0, 5).map(e => `<div class="ev ev-${e.종류}" ${e._id ? `data-ev="${e._id}"` : ""} ${e.교인번호 ? `data-m="${e.교인번호}"` : ""} title="${esc(e.종류)}: ${esc(e.제목)}">${esc(e.제목)}</div>`).join("") + (evs.length > 5 ? `<div class="muted sm">+${evs.length - 5}</div>` : "") : ""}</div>`;
      d.setDate(d.getDate() + 1);
      if (d > last && d.getDay() === 0) break;
    }
    $("#content").innerHTML = `<div class="cal-wrap">
      <div class="card cal-main">
        <div class="toolbar"><button class="btn-line btn-sm" id="cPrev">${icon("left")}</button><h3 class="cal-title">${y}년 ${mo}월</h3><button class="btn-line btn-sm" id="cNext">${icon("right")}</button>
          <button class="btn-line btn-sm" id="cToday">이번 달</button><span class="sp"></span>
          <span class="legend"><span><i class="ev-생일"></i>생일</span><span><i class="ev-결혼기념일"></i>결혼기념일</span><span><i class="ev-기념일"></i>기념일</span><span><i class="ev-행사"></i>행사</span>${canPastoral() ? `<span><i class="ev-심방"></i>심방</span>` : ""}</span>
          <button class="btn-line btn-sm" onclick="genReport('schedule',{year:${y},month:${mo}},'월간 일정표')">${icon("print")} 일정표</button></div>
        <div class="cal-grid">${DOW.map((w, i) => `<div class="cal-h ${i === 0 ? "sun" : ""}">${w}</div>`).join("")}${cells}</div>
        <p class="muted mt8">날짜를 누르면 행사를 추가합니다. 음력 생일은 올해 양력 날짜로 바꿔 보여 줍니다.</p></div>
      <div class="card cal-side"><h3>앞으로 30일 생일</h3>
        ${bd.rows.length ? `<table class="tbl compact"><tbody>${bd.rows.map(x => `<tr class="${x.남은날 === 0 ? "today-row" : ""}"><td class="cen nowrap">${shortDate(x.날짜)}<span class="muted">(${DOW[parseYmd(x.날짜).getDay()]})</span></td>
          <td><a class="plain" href="javascript:editMember('${x.교인번호}')"><b>${esc(x.성명)}</b></a> <span class="muted">${esc(x.직분 || "")}${x.음력 ? " · 음" : ""}</span></td><td class="muted right">${x.나이 ?? ""}세</td></tr>`).join("")}</tbody></table>` : `<div class="empty">없음</div>`}
        <div class="mt8"><button class="btn-line btn-sm w100" onclick="genReport('birthdays',{year:${y},month:${mo}},'생일 명부')">${mo}월 생일 명부 출력</button>
        <button class="btn-line btn-sm w100 mt4" onclick="genReport('birthdays',{year:${y},month:${mo},kind:'결혼기념일'},'결혼기념일 명부')">${mo}월 결혼기념일 명부</button></div></div></div>`;
    $("#cPrev").onclick = () => { mo--; if (mo < 1) { mo = 12; y--; } render(); };
    $("#cNext").onclick = () => { mo++; if (mo > 12) { mo = 1; y++; } render(); };
    $("#cToday").onclick = () => { y = now.getFullYear(); mo = now.getMonth() + 1; render(); };
    $$(".cal-cell").forEach(c => c.onclick = e => {
      const ev = e.target.closest("[data-ev]"), mm = e.target.closest("[data-m]");
      if (mm && !ev) return editMember(mm.dataset.m);
      if (!canView("calendar") && !canView("settings")) return;
      editEvent(ev ? cal.rows.find(x => x._id === +ev.dataset.ev) : { 날짜: c.dataset.d });
    });
  };
  const editEvent = ev => {
    modal(ev._id ? "행사 수정" : "행사 추가", `<div class="form-grid">
      <div><label class="f">날짜</label><input type="date" id="evD" value="${esc(ev.날짜)}"></div>
      <div class="w2"><label class="f">내용</label><input id="evC" value="${esc(ev.제목 || "")}" placeholder="예: 추수감사주일 연합예배"></div>
      <div class="w3"><label class="f">상세</label><textarea id="evT" rows="3">${esc(ev.상세 || "")}</textarea></div></div>
      <div class="modal-foot">${ev._id ? `<button class="btn-red" id="evDel">삭제</button><span class="sp"></span>` : ""}<button class="btn-line" onclick="closeModal()">취소</button><button id="evSave" data-primary>저장</button></div>`, box => {
      $("#evSave", box).onclick = async () => {
        const rec = { 일자: $("#evD").value, 내용: $("#evC").value.trim(), 상세: $("#evT").value };
        if (!rec.내용) return toast("내용을 입력하세요", true);
        try { if (ev._id) await api("PUT", `/api/rows/행사연혁/${ev._id}`, rec); else await api("POST", "/api/rows/행사연혁", rec); closeModal(); render(); } catch (e) { oops(e); }
      };
      $("#evDel") && ($("#evDel").onclick = async () => { try { await api("DELETE", `/api/rows/행사연혁/${ev._id}`); closeModal(); render(); } catch (e) { oops(e); } });
    });
  };
  render();
};

// ================= 교인·출석통계 =================
VIEWS.memstats = async () => {
  const year = new Date().getFullYear();
  const meeting = sessionStorage.getItem("statMeet") || state.meetings[0] || "";
  const [s, at] = await Promise.all([GET("/api/stats/members"), GET(`/api/stats/attendance?${qs({ year, meeting })}`)]);
  $("#content").innerHTML = `
  <div class="grid g3">
    <div class="card"><h3>연령대 (활동 교인)</h3>${chartHBar(s.연령.filter(x => x[1]), "#2f6fed")}</div>
    <div class="card"><h3>직분</h3>${chartHBar(s.직분.slice(0, 12), "#7c58d3")}</div>
    <div class="card"><h3>신급</h3>${chartHBar(s.신급.slice(0, 8), "#0a8a4a")}</div></div>
  <div class="grid g3 mt16">
    <div class="card"><h3>성별</h3>${chartHBar(s.성별, "#d98b00")}</div>
    <div class="card"><h3>${L("구역")}별 인원</h3>${chartHBar(s.구역.slice(0, 14), "#178f8f")}</div>
    <div class="card"><h3>재적 구분</h3>${chartHBar(s.재적, "#5a6478")}</div></div>
  <div class="grid g2 mt16">
    <div class="card"><h3>${year}년 주별 출석 <select id="stMeet" class="sm">${opts(state.meetings, meeting)}</select></h3>${chartLine(at.주별, "#2f6fed")}</div>
    <div class="card"><h3>출석 많은 교인 (상위 15명)</h3>
      <table class="tbl compact"><tbody>${at.순위.slice(0, 15).map((r, i) => `<tr><td class="cen muted">${i + 1}</td><td>${esc(r.성명 || r.교인번호)}</td><td class="num">${r.출석계}회</td></tr>`).join("") || `<tr><td class="empty">기록 없음</td></tr>`}</tbody></table></div></div>
  <div class="card mt16"><h3>연도별 등록 인원</h3>${chartHBar(s.등록추이.slice(-15).reverse(), "#2f6fed")}</div>`;
  $("#stMeet").onchange = e => { sessionStorage.setItem("statMeet", e.target.value); route(); };
};


// ---------- 교인 엑셀 올리기 ----------
function importMembers(after) {
  let rows = [];
  modal("교인 엑셀 올리기", `
    <div class="upload-box">
      <div class="up-step"><span class="step-no">1</span><div><b>서식 받기</b><div class="muted sm">새 교인 서식 — 또는 [내보내기]로 받은 파일을 고쳐서 올려도 됩니다</div></div>
        <a class="btn btn-line btn-sm" href="/api/members/import/template">${icon("excel")} 서식 내려받기</a></div>
      <div class="up-step"><span class="step-no">2</span><div><b>파일 고르기</b><div class="muted sm">xlsx 또는 CSV · 첫 줄은 열 이름</div></div><input type="file" id="miFile" accept=".xlsx,.xlsm,.csv"></div>
      <div class="up-step"><span class="step-no">3</span><div><b>미리보기</b><div class="muted sm">바뀌는 내용을 확인한 뒤 반영합니다</div></div><button id="miGo">미리보기</button></div>
    </div><div id="miPrev"></div>`, box => {
    const draw = () => {
      const sel = rows.filter(r => r.선택 && !r.done);
      $("#miPrev", box).innerHTML = rows.length ? `
        <div class="toolbar up-sum"><span class="muted">새 교인 ${rows.filter(r => r.모드 === "new").length}명 · 고치기 ${rows.filter(r => r.모드 === "update").length}명 · 확인 필요 ${rows.filter(r => r.상태 === "확인필요").length}명</span>
          <span class="sp"></span><button class="btn-green" id="miCommit" ${sel.length ? "" : "disabled"}>고른 ${sel.length}명 반영</button></div>
        <div class="scroll-y" style="max-height:52vh"><table class="tbl compact"><thead><tr><th></th><th>행</th><th>처리</th><th>성명</th><th>내용</th><th>확인할 점</th></tr></thead><tbody>
        ${rows.map((r, i) => `<tr data-i="${i}" class="${r.done ? "done-row" : r.상태 === "확인필요" ? "need-row" : ""}">
          <td class="cen"><input type="checkbox" class="miSel" ${r.선택 ? "checked" : ""} ${r.done || r.상태 === "확인필요" ? "disabled" : ""}></td>
          <td class="cen muted">${r.행}</td>
          <td>${r.후보 && r.후보.length && !r.done ? `<select class="miCand missing"><option value="">고르세요</option><option value="__new">새 교인으로 추가</option>${r.후보.map(c => `<option value="${c.교인번호}">${c.교인번호} 고치기 · ${esc(c.설명)}</option>`).join("")}</select>`
            : `<span class="badge ${r.모드 === "new" ? "blue" : "gray"}">${r.done ? "반영됨" : r.모드 === "new" ? "새 교인" : `고치기 ${r.교인번호}`}</span>`}</td>
          <td class="nowrap"><b>${esc(r.성명)}</b></td>
          <td class="sm">${r.모드 === "update" && Object.keys(r.변경).length ? Object.entries(r.변경).map(([k, v]) => `${esc(flabel(k))}: <s class="muted">${esc(v.전 || "-")}</s> → <b>${esc(v.후)}</b>`).join("<br>")
            : r.모드 === "update" ? `<span class="muted">${r.상태 === "변경없음" ? "바뀌는 내용 없음" : "선택한 교인을 올린 내용으로 고칩니다"}</span>`
            : Object.entries(r.자료).filter(([k, v]) => v && k !== "성명").slice(0, 6).map(([k, v]) => `${esc(flabel(k))} ${esc(k === "구역번호" ? areaName(v) : v)}`).join(" · ")}</td>
          <td class="sm">${r.메시지.map(esc).join("<br>")}</td></tr>`).join("")}</tbody></table></div>` : "";
      $$("#miPrev tr[data-i]", box).forEach(tr => {
        const r = rows[+tr.dataset.i];
        $(".miSel", tr).onchange = e => { r.선택 = e.target.checked; draw(); };
        const c = $(".miCand", tr);
        if (c) c.onchange = e => { const v = e.target.value; if (!v) return; if (v === "__new") { r.모드 = "new"; r.교인번호 = ""; } else { r.모드 = "update"; r.교인번호 = v; r.변경 = {}; } r.후보 = []; r.상태 = "확인됨"; r.선택 = true; draw(); };
      });
      const cm = $("#miCommit", box);
      if (cm) cm.onclick = async () => {
        const list = rows.filter(r => r.선택 && !r.done);
        try {
          const d = await api("POST", "/api/members/import/commit", { items: list.map(r => ({ 행: r.행, 모드: r.모드, 교인번호: r.교인번호, 자료: r.자료 })) });
          list.forEach(r => { r.done = true; r.선택 = false; });
          toast(`✓ 새 교인 ${d.추가}명 · 고친 교인 ${d.수정}명${d.이력 ? ` · 경력 ${d.이력}건 기록` : ""}`);
          draw(); after && after();
        } catch (e) { oops(e); }
      };
    };
    $("#miGo", box).onclick = async () => {
      const file = $("#miFile", box).files[0];
      if (!file) return toast("엑셀 파일을 고르세요", true);
      const fd = new FormData(); fd.append("file", file);
      $("#miPrev", box).innerHTML = `<div class="loading"><span class="spin"></span>읽는 중…</div>`;
      try { rows = (await api("POST", "/api/members/import/preview", fd)).rows; draw(); }
      catch (e) { $("#miPrev", box).innerHTML = `<div class="result err">⚠ ${esc(e.message)}</div>`; }
    };
  }, { wide: true });
}