/* 교회관리 프로그램 — 보고서 센터 */
"use strict";

VIEWS.reports = async () => {
  const yno = state.book, thisY = new Date().getFullYear(), t = today();
  const tabs = [];
  if (canFin()) tabs.push("재정");
  if (canMem()) tabs.push("명부·출석");
  if (canMem()) tabs.push("카드·일지");
  if (canView("settings") || canFin()) tabs.push("기타");
  let tab = sessionStorage.getItem("repTab");
  if (!tabs.includes(tab)) tab = tabs[0];
  const years = Array.from({ length: 30 }, (_, i) => thisY + 1 - i);
  const bookSel = id => state.books.length ? `<select id="${id}" class="grow">${bookOpts(yno)}</select>` : `<span class="muted">장부 없음</span>`;
  const periodSel = id => `<select id="${id}">${opts(["일일", "주간", "월간", "연간", "기간별"], "주간")}</select>`;
  const lvl = id => `<select id="${id}" title="집계 단계">${opts([["목", "목까지"], ["항", "항까지"], ["관", "관만"]], "목")}</select>`;
  const card = (title, desc, body, id) => `<div class="rep-card" id="${id}"><h4>${title}</h4><p>${desc}</p><div class="rep-form">${body}</div></div>`;
  const memberPick = id => `<div class="ac-wrap grow"><input id="${id}" placeholder="교인 이름" autocomplete="off"></div>`;
  const D = id => `<input type="date" id="${id}" value="${t}">`;

  const sections = {
    "재정": () => `
      ${card("출납보고서", "기간 안의 모든 수입·지출과 이월잔액·잔고 (SC2000 일일/주간/월간/연간/기간별 출납보고서)",
        `${bookSel("cbB")}${periodSel("cbK")}<span id="cbD"></span><button class="btn-sm" id="cbGo">만들기</button>`, "rCB")}
      ${card("계표", "계정과목별 집계 — 수입부·지출부·잔고 (일계표·주계표·월계표·연계표·기간별집계)",
        `${bookSel("smB")}${periodSel("smK")}<span id="smD"></span>${lvl("smL")}<button class="btn-sm" id="smGo">만들기</button>`, "rSM")}
      ${card("수지보고서", "관별 수입·지출을 나란히, 전기잔고와 차기잔고",
        `${bookSel("blB")}<input type="date" id="blF" value="${thisY}-01-01"><input type="date" id="blT" value="${t}"><button class="btn-sm" id="blGo">만들기</button>`, "rBL")}
      ${card("예산서 (예산내역)", "수입지부 / 지출지부 예산표",
        `${bookSel("blsB")}${lvl("blsL")}<button class="btn-sm" id="blsGo">만들기</button>`, "rBLS")}
      ${card("예산대비 보고서", "계정별 예산·실적·미집행액·집행률",
        `${bookSel("bdB")}<select id="bdG">${opts(["전체", "수입", "지출"])}</select>${lvl("bdL")}<button class="btn-sm" id="bdGo">만들기</button>`, "rBD")}
      ${card("전년대비 보고서", "올해와 지난해의 같은 기간을 계정별로 비교",
        `${bookSel("yyB")}<select id="yyP" class="grow">${bookOpts("")}</select><input type="date" id="yyF" value="${thisY}-01-01"><input type="date" id="yyT" value="${t}">
         <select id="yyG">${opts(["전체", "수입", "지출"])}</select><button class="btn-sm" id="yyGo">만들기</button>`, "rYY")}
      ${card("개인별 헌금현황", "교인별 × 헌금 종류 합계 (가정별로 묶을 수 있음)",
        `<select id="psS">${opts([["book", "선택한 장부"], ["year", "연도 전체 장부"]])}</select>${bookSel("psB")}<select id="psY" class="hidden">${opts(years, thisY)}</select>
         <label class="chk"><input type="checkbox" id="psF"> 가정별</label><button class="btn-sm" id="psGo">만들기</button>`, "rPS")}
      ${card("주일통계서 · 지출내역 · 헌금자명단", "주차별 흐름 / 관별 지출 상세(영수인 서명란) / 그 주일의 헌금자 명단",
        `${bookSel("wkB")}<input type="date" id="wkD" value="${lastSunday()}"><button class="btn-sm" id="ssGo">주일통계서</button>
         <button class="btn-sm btn-line" id="edGo">지출내역</button><button class="btn-sm btn-line" id="sdGo">헌금자명단</button>`, "rWK")}
      ${card("금전출납부", "전체 거래와 누계 잔액", `${bookSel("lgB")}<button class="btn-sm" id="lgGo">만들기</button>`, "rLG")}
      <div class="rep-card wide" id="rRC"><h4>기부금 영수증</h4>
        <p>소득세법 시행규칙 별지 제45호의2서식 · 교인별 한 장 · 일련번호는 발급대장에 고정 기록됩니다.<br>
        <span class="muted">교인번호가 있는 헌금만 들어가고, [설정 → 교회정보 → 영수증 제외 관](기본: 자본수입)은 빠집니다.</span></p>
        <div class="rep-form"><select id="rcY">${opts(years, thisY - 1)}</select>
          <select id="rcD">${opts([["월별", "월별 합계"], ["건별", "건별 내역"]])}</select>
          <label class="chk"><input type="checkbox" id="rcF"> 가정 합산 (대표 1장)</label>
          ${memberPick("rcM")}<input id="rcR" placeholder="주민번호 (한 명 발급 시)" style="width:150px">
          <button class="btn-sm" id="rcGo">발급</button><button class="btn-sm btn-line" id="rcBatch">주민번호 붙여넣기…</button></div>
        <div class="muted sm mt4">교인을 비우면 해당 연도 헌금자 전체를 한 파일(교인별 시트)로 만듭니다. 주민번호는 프로그램에 저장되지 않고 이번 파일에만 인쇄됩니다.</div></div>`,
    "명부·출석": () => `
      ${card("교인 명부", "재적구분별 명부 (전출자·사망자 명부 포함)",
        `<select id="mbG">${opts(["활동교인", "등록교인", "새신자", "전도대상", "불출석", "비등록", "타교회", "전출자", "사망자", "과거교인", "전체"])}</select>
         <select id="mbA">${opts(state.areas.map(a => [a.구역번호, `${a.교구}/${a.구역}`]), "", `전체 ${L("구역")}`)}</select><button class="btn-sm" id="mbGo">만들기</button>`, "rMB")}
      ${card(`가족명부 · ${L("구역")}편성표`, "가정별 명부와 구역 편성표",
        `<button class="btn-sm" onclick="genReport('families',{},'가족명부')">가족명부</button><button class="btn-sm" onclick="genReport('areas',{},'구역편성표')">${L("구역")}편성표</button>`, "rFM")}
      ${card("생일 · 결혼기념일 명부", "그 달의 축하 명단 (음력 생일은 올해 양력으로 환산)",
        `<select id="bdY">${opts(years, thisY)}</select><select id="bdM">${opts(Array.from({ length: 12 }, (_, i) => [i + 1, `${i + 1}월`]), new Date().getMonth() + 1)}</select>
         <button class="btn-sm" id="bdGo2">생일</button><button class="btn-sm btn-line" id="wdGo">결혼기념일</button>`, "rBDY")}
      ${card("새신자(등록자) 명부", "기간 안에 등록한 교인",
        `<input type="date" id="ncF" value="${thisY}-01-01"><input type="date" id="ncT" value="${t}"><button class="btn-sm" id="ncGo">만들기</button>`, "rNC")}
      ${card("출석현황 · 결석자명부", "모임별 연간 출석표 / 최근 N주 연속 결석한 등록교인",
        `<select id="atY">${opts(years.slice(1), thisY)}</select><select id="atM">${opts(state.meetings)}</select>
         <button class="btn-sm" id="atGo">출석현황</button><select id="abN">${opts([[2, "2주"], [3, "3주"], [4, "4주"], [8, "8주"]], 4)}</select><button class="btn-sm btn-line" id="abGo">결석자명부</button>`, "rAT")}
      ${card("주소 라벨", "우편 발송용 라벨 (A4 2열)",
        `<select id="lbT">${opts([["가족", "가정별(대표)"], ["교인", "활동 교인 전체"]])}</select><button class="btn-sm" id="lbGo">만들기</button>`, "rLB")}
      ${card("인도자명부 · 기초코드", "순위별 인도자 / 기초코드 목록",
        `<button class="btn-sm" onclick="genReport('leaders',{},'인도자명부')">인도자명부</button><button class="btn-sm btn-line" onclick="genReport('codes',{},'기초코드')">기초코드</button>`, "rLD")}`,
    "카드·일지": () => `
      ${card("교인 카드", "교적카드(전체 항목) · 개인경력카드 · 심방카드 · 출결카드",
        `${memberPick("cdM")}<button class="btn-sm" id="cdA">교적카드</button><button class="btn-sm btn-line" id="cdB">경력카드</button>
         ${canPastoral() ? `<button class="btn-sm btn-line" id="cdC">심방카드</button>` : ""}<button class="btn-sm btn-line" id="cdD">출결카드</button>`, "rCD")}
      ${card("가족카드", "가정 단위 카드",
        `<select id="fcF" class="grow">${state.families.filter(f => state.members.some(m => m.가족번호 === f.가족번호 && isActive(m))).map(fm => `<option value="${fm.가족번호}">${esc(fm.대표성도)} 가정 (${fm.가족번호})</option>`).join("")}</select>
         <button class="btn-sm" id="fcGo">만들기</button>`, "rFC")}
      ${canPastoral() ? card("심방일지", "기간 안의 심방 기록",
        `<input type="date" id="vsF" value="${thisY}-01-01"><input type="date" id="vsT" value="${t}"><button class="btn-sm" id="vsGo">만들기</button>`, "rVS") : ""}
      ${card("경력변경일지", "직분·신급·소속·구역 변경 이력",
        `<input type="date" id="hlF" value="${thisY}-01-01"><input type="date" id="hlT" value="${t}">
         <select id="hlG">${opts(["구역변경", "학력변경", "신급변경", "직분임명", "기관임명", "봉사부서임명", "교육훈련기관임명"], "", "전체")}</select><button class="btn-sm" id="hlGo">만들기</button>`, "rHL")}
      ${card("월간 일정표", "달력 모양 — 행사·생일·결혼기념일·기념일",
        `<select id="scY">${opts(years, thisY)}</select><select id="scM">${opts(Array.from({ length: 12 }, (_, i) => [i + 1, `${i + 1}월`]), new Date().getMonth() + 1)}</select><button class="btn-sm" id="scGo">만들기</button>`, "rSC")}`,
    "기타": () => `${card("비품대장", "교회 비품 목록과 합계", `<button class="btn-sm" onclick="genReport('equipment',{},'비품대장')">만들기</button>`, "rEQ")}`,
  };

  $("#content").innerHTML = `
    <div class="tabs">${tabs.map(x => `<button class="${x === tab ? "on" : ""}" data-t="${x}">${x}</button>`).join("")}</div>
    <div class="muted mb10">[만들기]를 누르면 <b>A4 인쇄 미리보기</b>가 바로 열립니다. 거기서 [인쇄하기]를 누르면 됩니다. 같은 내용의 <b>엑셀 파일</b>도 보고서 폴더에 함께 저장되니, 고쳐서 쓰려면 [엑셀로 열기]를 누르세요.</div>
    <div class="grid g3 rep-grid">${sections[tab]()}</div>
    <div class="card mt16"><h3>최근 만든 보고서 <span><button class="btn-line btn-sm" id="rFolder">${icon("folder")} 보고서 폴더 열기</button> <button class="btn-line btn-sm" id="rRefresh">새로고침</button></span></h3><div id="rList"></div></div>`;
  $$(".tabs button").forEach(b => b.onclick = () => { sessionStorage.setItem("repTab", b.dataset.t); route(); });
  const v = id => $("#" + id)?.value;
  const on = (id, fn) => { const el = $("#" + id); if (el) el.onclick = fn; };

  // 기간 입력 (일일/주간/월간/연간/기간별)
  const periodInputs = (kId, dId) => {
    const k = $("#" + kId), box = $("#" + dId);
    if (!k) return;
    const draw = () => {
      const kind = k.value;
      box.innerHTML = kind === "월간" ? `<input type="month" id="${dId}m" value="${t.slice(0, 7)}">`
        : kind === "연간" ? `<select id="${dId}y">${opts(years, thisY)}</select>`
        : kind === "기간별" ? `<input type="date" id="${dId}f" value="${thisY}-01-01"><input type="date" id="${dId}t" value="${t}">`
        : `<input type="date" id="${dId}d" value="${kind === "주간" ? lastSunday() : t}">`;
    };
    k.onchange = draw; draw();
  };
  const periodOf = (kId, dId) => {
    const kind = v(kId);
    if (kind === "월간") { const m = v(dId + "m"); return { from: m + "-01", to: monthEnd(m), label: `${m.slice(0, 4)}년 ${+m.slice(5)}월`, kind }; }
    if (kind === "연간") { const y = v(dId + "y"); return { from: `${y}-01-01`, to: `${y}-12-31`, label: `${y}년`, kind }; }
    if (kind === "기간별") return { from: v(dId + "f"), to: v(dId + "t"), label: `${v(dId + "f")} ~ ${v(dId + "t")}`, kind };
    const d = v(dId + "d");
    if (kind === "주간") { const [a, z] = weekRange(d); return { from: a, to: z, label: `${a.slice(0, 4)}년 ${weekLabel(d)} (${a} ~ ${z})`, kind }; }
    return { from: d, to: d, label: d, kind };
  };
  periodInputs("cbK", "cbD"); periodInputs("smK", "smD");
  on("cbGo", () => { const p = periodOf("cbK", "cbD"); genReport("cashbook", { book: v("cbB"), ...p }, `${p.kind} 출납보고서`); });
  on("smGo", () => { const p = periodOf("smK", "smD"); const nm = { 일일: "일계표", 주간: "주계표", 월간: "월계표", 연간: "연계표", 기간별: "기간별 집계현황" }[p.kind];
    genReport("summary", { book: v("smB"), from: p.from, to: p.to, label: p.label, title: nm, level: v("smL") }, nm); });
  on("blGo", () => genReport("balance", { book: v("blB"), from: v("blF"), to: v("blT") }, "수지보고서"));
  on("blsGo", () => genReport("budget_list", { book: v("blsB"), level: v("blsL") }, "예산서"));
  on("bdGo", () => genReport("budget", { book: v("bdB"), gubun: v("bdG"), level: v("bdL") }, "예산대비 보고서"));
  if ($("#yyB")) {
    const guess = () => { const b = bookOf(v("yyB")); const c = state.books.filter(x => +x.연도 === +b.연도 - 1); const same = c.find(x => x.구분 === b.구분 && x.장부명.replace(/^\d{4}/, "") === b.장부명.replace(/^\d{4}/, "")) || c.find(x => x.구분 === b.구분) || c[0];
      if (same) $("#yyP").value = same.장부번호; $("#yyF").value = `${b.연도}-01-01`; $("#yyT").value = t.slice(0, 4) === b.연도 ? t : `${b.연도}-12-31`; };
    $("#yyB").onchange = guess; guess();
  }
  on("yyGo", () => genReport("yoy", { book: v("yyB"), prev: v("yyP"), from: v("yyF"), to: v("yyT"), gubun: v("yyG") }, "전년대비 보고서"));
  if ($("#psS")) $("#psS").onchange = e => { $("#psB").classList.toggle("hidden", e.target.value !== "book"); $("#psY").classList.toggle("hidden", e.target.value === "book"); };
  on("psGo", () => genReport("personal", v("psS") === "book" ? { book: v("psB"), family: $("#psF").checked } : { year: v("psY"), family: $("#psF").checked }, "헌금현황"));
  on("ssGo", () => genReport("sunday_stats", { book: v("wkB") }, "주일통계서"));
  on("edGo", () => { const b = bookOf(v("wkB")); genReport("expense_detail", { book: v("wkB"), from: b.시작일, to: v("wkD") }, "재정부 지출내역"); });
  on("sdGo", () => genReport("sunday_donors", { book: v("wkB"), date: v("wkD") }, "주일헌금자명단"));
  on("lgGo", () => genReport("ledger", { book: v("lgB") }, "금전출납부"));
  // 기부금 영수증
  const rcM = $("#rcM");
  let rrns = {};
  if (rcM) {
    attachAC(rcM, m => { rcM.value = m.성명; rcM.dataset.code = m.교인번호; }, { all: true });
    rcM.addEventListener("input", () => delete rcM.dataset.code);
    on("rcGo", () => {
      if (rcM.value.trim() && !rcM.dataset.code) return toast("교인을 목록에서 고르세요", true);
      genReport("receipt", { year: v("rcY"), detail: v("rcD"), family: $("#rcF").checked, codes: rcM.dataset.code ? [rcM.dataset.code] : [], rrn: v("rcR").trim(), rrns }, "기부금 영수증");
    });
    on("rcBatch", () => modal("주민번호 붙여넣기", `<p class="muted">엑셀에서 「이름(또는 교인번호) · 주민번호」 두 칸을 복사해 붙여 넣으세요. 이번 발급에만 쓰이고 저장되지 않습니다.</p>
      <textarea id="rrnText" rows="10" class="w100" placeholder="홍길동  750621-1234567&#10;000102  620203-2234567"></textarea><div id="rrnPrev" class="muted mt8"></div>
      <div class="modal-foot"><button class="btn-line" onclick="closeModal()">취소</button><button id="rrnOk" data-primary>적용</button></div>`, box => {
      const parse = () => {
        const out = {}, bad = [];
        $("#rrnText").value.split("\n").forEach(ln => {
          const p = ln.trim().split(/[\t ,]+/); if (p.length < 2) return;
          const key = p[0], rrn = p.slice(1).join("");
          const m = /^\d{6}$/.test(key) ? memberOf(key) : state.members.filter(x => x.성명 === key);
          const one = Array.isArray(m) ? (m.length === 1 ? m[0] : null) : m;
          if (one) out[one.교인번호] = rrn; else bad.push(key);
        });
        $("#rrnPrev").innerHTML = `${Object.keys(out).length}명 연결${bad.length ? ` · <span class="warn-hint">찾지 못함/동명이인: ${bad.map(esc).join(", ")}</span>` : ""}`;
        return out;
      };
      $("#rrnText", box).oninput = parse;
      $("#rrnOk", box).onclick = () => { rrns = parse(); closeModal(); toast(`주민번호 ${Object.keys(rrns).length}명 적용 — [발급]을 누르세요`); };
    }));
  }
  // 명부·출석
  on("mbGo", () => genReport("members", { gubun: v("mbG"), area: v("mbA") }, `${v("mbG")} 명부`));
  on("bdGo2", () => genReport("birthdays", { year: v("bdY"), month: +v("bdM"), kind: "생일" }, "생일 명부"));
  on("wdGo", () => genReport("birthdays", { year: v("bdY"), month: +v("bdM"), kind: "결혼기념일" }, "결혼기념일 명부"));
  on("ncGo", () => genReport("newcomers", { from: v("ncF"), to: v("ncT") }, "새신자 명부"));
  on("atGo", () => genReport("attendance", { year: +v("atY"), meeting: v("atM") }, "출석현황"));
  on("abGo", () => genReport("absentees", { year: +v("atY"), meeting: v("atM"), n: +v("abN") }, "결석자명부"));
  on("lbGo", () => genReport("labels", { target: v("lbT") }, "주소 라벨"));
  // 카드·일지
  const cdM = $("#cdM");
  if (cdM) {
    attachAC(cdM, m => { cdM.value = m.성명; cdM.dataset.code = m.교인번호; }, { all: true });
    const need = () => cdM.dataset.code || (toast("교인을 목록에서 고르세요", true), null);
    on("cdA", () => { const c = need(); c && genReport("member_card", { code: c }, "교적카드"); });
    on("cdB", () => { const c = need(); c && genReport("personal_card", { code: c }, "개인경력카드"); });
    on("cdC", () => { const c = need(); c && genReport("visit_card", { code: c }, "심방카드"); });
    on("cdD", () => { const c = need(); c && genReport("attendance_card", { code: c }, "출결카드"); });
  }
  on("fcGo", () => genReport("family_card", { fcode: v("fcF") }, "가족카드"));
  on("vsGo", () => genReport("visits", { from: v("vsF"), to: v("vsT") }, "심방일지"));
  on("hlGo", () => genReport("history_log", { from: v("hlF"), to: v("hlT"), gubun: v("hlG") }, "경력변경일지"));
  on("scGo", () => genReport("schedule", { year: +v("scY"), month: +v("scM") }, "월간 일정표"));

  const loadList = async () => {
    const r = await GET("/api/reports/list");
    const box = $("#rList");
    if (!box) return;
    box.innerHTML = r.rows.length ? `<table class="tbl compact rep-list"><tbody>${r.rows.slice(0, 20).map(f => `
      <tr><td>${esc(f.파일)}</td><td class="cen muted nowrap">${f.시각}</td>
      <td class="acts"><button class="btn-sm" data-print="${esc(f.파일)}">${icon("print")} 인쇄</button><button class="btn-sm btn-line" data-open="${esc(f.파일)}">${icon("excel")} 엑셀</button><a class="btn btn-line btn-sm" href="/download/${encodeURIComponent(f.파일)}">내려받기</a></td></tr>`).join("")}</tbody></table>`
      : `<div class="empty">아직 만든 보고서가 없습니다</div>`;
    $$("[data-print]", box).forEach(b => b.onclick = () => printReport(b.dataset.print));
    $$("[data-open]", box).forEach(b => b.onclick = () => openReport(b.dataset.open));
  };
  window.onReportMade = loadList;
  on("rRefresh", loadList);
  on("rFolder", async () => { try { await api("POST", "/api/reports/folder"); } catch (e) { oops(e); } });
  loadList();
};
