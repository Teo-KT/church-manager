/* 교회관리 프로그램 — 기부금 영수증 발급 창
   대상 고르기 · 가족 합산(넣을 사람/뺄 사람) · 주민등록번호 · 발급 전 검토
   검토 규칙은 서버(receipt.py)에만 있고, 여기서는 고른 내용을 보내 결과를 보여 준다.
   주민등록번호는 교역자란의 글에 있으면 불러와 채우고, 새로 넣은 값은 이 화면에만 있다가 프로그램을 닫으면 사라진다. */
"use strict";

const RC = {};      // 연도별로 고친 내용 (창을 닫았다 열어도 프로그램을 끌 때까지 유지)

async function openReceipt(year, detail, only) {
  let plan;
  try { plan = await api("POST", "/api/receipt/plan", { year }); } catch (e) { return oops(e); }
  if (!plan.교인.some(p => p.건수)) return toast(`${esc(year)}년에 영수증을 발급할 헌금 기록이 없습니다`, true);
  const fresh = !RC[year];
  const st = RC[year] = RC[year] || { off: new Set(), fam: {}, edit: {}, rrn: {}, withRrn: true };
  let by = {}, fams = [], issues = {}, checkNo = 0, checkTimer = null, filter = "all";

  // ---------- 가족 묶음 ----------
  const load = () => {
    by = Object.fromEntries(plan.교인.map(p => [p.교인번호, p]));
    const map = new Map();
    plan.교인.forEach(p => { const k = p.가족번호 || "_" + p.교인번호; if (!map.has(k)) map.set(k, []); map.get(k).push(p); });
    fams = [...map].map(([key, people]) => ({ key, people }));
    fams.forEach(f => { st.fam[f.key] = st.fam[f.key] || { holder: "", out: new Set() }; });
  };
  load();
  // 교역자란 글에서 찾은 번호로 빈칸을 채운다. 이 창에서 고치거나 지운 칸은 그대로 둔다.
  Object.entries(plan.번호 || {}).forEach(([c, no]) => { if (!(c in st.rrn)) st.rrn[c] = no; });
  if (fresh) plan.교인.forEach(p => { if (p.재적구분 === "단체") st.off.add(p.교인번호); });
  if (only) plan.교인.forEach(p => { if (p.교인번호 === only) st.off.delete(only); else st.off.add(p.교인번호); });

  const F = f => st.fam[f.key];
  const merged = (f, p) => F(f).holder && p.교인번호 !== F(f).holder && p.건수 && !F(f).out.has(p.교인번호);
  const owns = (f, p) => p.교인번호 === F(f).holder || (p.건수 && !merged(f, p));     // 자기 이름으로 한 장을 받는 사람
  const groupOf = (f, p) => [p, ...(p.교인번호 === F(f).holder ? f.people.filter(x => merged(f, x)) : [])];
  const nameOf = p => st.edit[p.교인번호]?.name ?? p.성명;
  const addrOf = p => st.edit[p.교인번호]?.addr ?? p.주소;
  const receipts = () => fams.flatMap(f => f.people.filter(p => owns(f, p)).map(p => ({ f, p, list: groupOf(f, p) })))
    .map(r => ({ ...r, sum: r.list.reduce((a, x) => a + x.금액, 0), on: !st.off.has(r.p.교인번호) }));
  const payload = list => list.map(r => ({ holder: r.p.교인번호, members: r.list.map(x => x.교인번호), name: nameOf(r.p), addr: addrOf(r.p), rrn: st.rrn[r.p.교인번호] || "" }));

  // ---------- 화면 ----------
  $("#rcWrap")?.remove();
  const w = document.createElement("div");
  w.id = "rcWrap";
  w.innerHTML = `<div class="rc-box" role="dialog" aria-modal="true" aria-label="기부금 영수증 발급">
    <div class="rc-head"><b>${esc(year)}년 기부금 영수증</b><span class="muted">헌금 기록이 있는 교인 ${plan.교인.filter(p => p.건수).length}명</span>
      <button class="modal-x" data-x title="닫기 (Esc)">${icon("x")}</button></div>
    <div class="rc-bar">
      <input id="rcQ" placeholder="이름·교인번호 찾기" autocomplete="off">
      <div class="seg" id="rcFilter"><button data-v="all" class="on">전체</button><button data-v="bad">확인할 사람 <b id="rcBadN"></b></button><button data-v="on">고른 사람</button></div>
      <span class="rc-gap"></span>
      <span class="muted">모든 가족을</span><button class="btn-sm btn-line" id="rcSplit">각자 따로</button><button class="btn-sm btn-line" id="rcJoin">가족 합산</button>
      <select id="rcDet" title="기부 내용">${opts([["월별", "월별 합계"], ["건별", "건별 내역"]], detail)}</select>
      <label class="chk"><input type="checkbox" id="rcWith" ${st.withRrn ? "checked" : ""}> 주민등록번호 넣기</label>
      <button class="btn-sm btn-line" id="rcPaste">주민번호 붙여넣기…</button>
    </div>
    <div class="rc-note" id="rcNote"></div>
    <div class="rc-scroll"><table class="tbl compact rc-tbl"><thead><tr>
      <th class="cen"><input type="checkbox" id="rcAll" title="보이는 사람 모두 선택/해제"></th><th>성명</th><th>가족 합산</th><th class="num">기부금액</th><th class="rc-rrn">주민등록번호</th><th>주소</th><th>확인할 것</th></tr></thead><tbody id="rcRows"></tbody></table></div>
    <div class="rc-foot"><div id="rcSum"></div><button class="btn-line" data-x>닫기</button><button id="rcGoAll" data-hotkey="save">${icon("print")} 발급하고 인쇄 미리보기</button></div>
  </div>`;
  document.body.appendChild(w);
  const box = s => $(s, w);
  const close = () => { clearTimeout(checkTimer); document.removeEventListener("keydown", onKey); w.remove(); };
  const onKey = e => {
    if (e.key !== "Escape" || $("#printWrap") || !$("#modalWrap").classList.contains("hidden")) return;
    e.preventDefault(); close();
  };
  document.addEventListener("keydown", onKey);
  $$("[data-x]", w).forEach(b => b.onclick = close);

  const drawNote = () => {
    const out = [];
    if (plan.빠진설정.length) out.push(`<div class="err">[설정 → 교회정보]의 <b>${plan.빠진설정.map(esc).join(", ")}</b> 항목이 비어 있어 발급할 수 없습니다.</div>`);
    if (plan.미연결.건수) out.push(`<div>교인번호가 연결되지 않은 헌금 <b>${plan.미연결.건수}건 ${fmt(plan.미연결.금액)}원</b>은 영수증에 들어가지 않습니다 (${plan.미연결.이름.map(esc).join(", ")}${plan.미연결.이름.length >= 8 ? " 등" : ""}). 넣으려면 [금전출납부]에서 교인을 연결하세요.</div>`);
    const all = plan.교인.filter(p => p.건수 && p.재적구분 !== "단체"), got = all.filter(p => (plan.번호 || {})[p.교인번호]).length;
    if (got) out.push(`<div class="ok">교역자란의 ${plan.번호출처.slice(0, 3).map(n => `<b>${esc(n.제목 || "제목 없는 글")}</b> (${esc(n.일자)})`).join(", ")}에 적힌 주민등록번호를 불러와, 헌금한 교인 ${all.length}명 중 <b>${got}명</b>의 빈칸을 채웠습니다.${all.length > got ? ` 나머지 ${all.length - got}명은 직접 넣어 주세요.` : ""}</div>`);
    else if (!plan.번호 && plan.번호출처) out.push(`<div>교역자란의 글에 주민등록번호가 적혀 있습니다. 교역자란을 볼 수 있는 계정(마스터 등)으로 이 창을 열면 자동으로 채워집니다.</div>`);
    box("#rcNote").innerHTML = out.join("");
  };

  const draw = () => {
    box("#rcRows").innerHTML = fams.map(f => {
      const s = F(f), rows = f.people.filter(p => p.건수 || p.교인번호 === s.holder);
      const head = f.people.length > 1 ? `<tr class="grp-row" data-fam="${esc(f.key)}"><td></td><td colspan="6">${esc((f.people.find(p => p.가족관계 === "본인") || f.people[0]).성명)} 가정
        <label class="rc-holder">영수증 받는 사람 <select data-holder>${opts([["", "각자 따로"], ...f.people.map(p => [p.교인번호, `${p.성명} (${p.가족관계 || "-"}) 이름으로 합산`])], s.holder)}</select></label></td></tr>` : "";
      return head + rows.map(p => {
        const c = p.교인번호, own = owns(f, p), list = groupOf(f, p), sum = list.reduce((a, x) => a + x.금액, 0);
        const tag = p.재적구분 && !["등록교인", "새신자"].includes(p.재적구분) ? ` <span class="badge gray">${esc(p.재적구분)}</span>` : "";
        const join = !s.holder ? `<span class="muted">-</span>` : c === s.holder ? `<b>받는 사람</b>`
          : `<label class="chk"><input type="checkbox" data-join ${merged(f, p) ? "checked" : ""}> 합산</label>`;
        return `<tr data-c="${c}" data-fam="${esc(f.key)}" class="${own ? "" : "rc-in"} ${f.people.length > 1 ? "rc-fam" : "rc-solo"}">
          <td class="cen">${own ? `<input type="checkbox" data-on ${st.off.has(c) ? "" : "checked"}>` : ""}</td>
          <td class="nowrap">${own ? `<input class="rc-name" data-name value="${esc(nameOf(p))}" title="이 영수증에 적을 성명">` : esc(p.성명)}
            <div class="muted sm">${esc(p.가족관계 || "")} ${c}${tag}</div></td>
          <td class="nowrap">${join}</td>
          <td class="num">${fmt(own ? sum : p.금액)}${list.length > 1 ? `<div class="muted sm">${list.filter(x => x.건수).map(x => `${esc(x.성명)} ${fmt(x.금액)}`).join("<br>")}</div>` : ""}</td>
          ${own ? `<td><input class="rc-no" data-rrn value="${esc(st.rrn[c] || "")}" placeholder="${p.재적구분 === "단체" ? "000-00-00000" : "000000-0000000"}" autocomplete="off" ${st.withRrn ? "" : "disabled"}></td>
          <td><input class="rc-addr" data-addr value="${esc(addrOf(p))}" title="${esc(addrOf(p))}"></td><td class="rc-iss"></td>`
            : `<td colspan="3" class="muted">${esc(nameOf(by[s.holder]))} 님 영수증에 합산합니다. 빼려면 [합산]을 끄세요.</td>`}</tr>`;
      }).join("");
    }).join("");
    paint();
    recheck();
  };

  // 검토 결과·요약·거르기만 다시 그린다 (입력칸은 건드리지 않음)
  const paint = () => {
    const rs = receipts(), on = rs.filter(r => r.on), q = box("#rcQ").value.trim();
    rs.forEach(r => {
      const c = r.p.교인번호, tr = box(`tr[data-c="${c}"]`), list = r.on ? issues[c] || [] : [];
      if (!tr) return;
      tr.classList.toggle("rc-off", !r.on);
      const cell = $(".rc-iss", tr);
      const old = r.p.발급 && r.p.발급.금액 ? `<div class="muted sm">${esc(r.p.발급.일련번호)} · ${esc(r.p.발급.발급일)} 발급</div>` : "";
      cell.innerHTML = (r.on ? list.map(x => `<div class="${x.수준 === "err" ? "rc-err" : "rc-warn"}">${esc(x.말)}</div>`).join("") || (issues._ready ? `<span class="ok-hint">✓ 이상 없음</span>` : `<span class="muted">확인 중…</span>`) : `<span class="muted">발급 안 함</span>`) + old;
      [["성명", "[data-name]"], ["주민번호", "[data-rrn]"], ["주소", "[data-addr]"]].forEach(([k, sel]) => {
        const hit = list.filter(x => x.칸 === k), el = $(sel, tr);
        el.classList.toggle("bad", hit.some(x => x.수준 === "err")); el.classList.toggle("iffy", hit.length > 0 && !hit.some(x => x.수준 === "err"));
      });
    });
    const err = on.filter(r => (issues[r.p.교인번호] || []).some(x => x.수준 === "err")), warn = on.filter(r => !err.includes(r) && (issues[r.p.교인번호] || []).length);
    // 거르기: 합산된 사람은 받는 사람과 함께 보인다
    const show = new Set(rs.filter(r => (filter === "all" || (filter === "on" ? r.on : err.includes(r) || warn.includes(r)))
      && (!q || r.list.some(x => x.성명.includes(q) || nameOf(x).includes(q) || x.교인번호.includes(q)))).flatMap(r => r.list.map(x => x.교인번호)));
    $$("tr[data-c]", w).forEach(tr => tr.classList.toggle("hidden", !show.has(tr.dataset.c)));
    $$("tr.grp-row", w).forEach(tr => { let n = tr.nextElementSibling, any = false; while (n && n.dataset.c && n.dataset.fam === tr.dataset.fam) { if (!n.classList.contains("hidden")) any = true; n = n.nextElementSibling; } tr.classList.toggle("hidden", !any); });
    const vis = rs.filter(r => show.has(r.p.교인번호)), nOn = vis.filter(r => r.on).length, all = box("#rcAll");
    all.checked = vis.length > 0 && nOn === vis.length; all.indeterminate = nOn > 0 && nOn < vis.length;
    box("#rcBadN").textContent = err.length + warn.length || "";
    box("#rcSum").innerHTML = `<b>${on.length}장</b> · 합계 <b>${fmt(on.reduce((a, r) => a + r.sum, 0))}원</b>`
      + (err.length ? ` · <span class="rc-err">고쳐야 할 것 ${err.length}장</span>` : "") + (warn.length ? ` · <span class="rc-warn">확인할 것 ${warn.length}장</span>` : "")
      + (issues._ready && on.length && !err.length && !warn.length ? ` · <span class="ok-hint">✓ 성명·주소${st.withRrn ? "·주민등록번호" : ""} 이상 없음</span>` : "");
    box("#rcGoAll").disabled = !on.length || !issues._ready || plan.빠진설정.length > 0;
    return { on, err, warn };
  };

  const recheck = () => {
    issues._ready = false;
    box("#rcGoAll").disabled = true;
    clearTimeout(checkTimer);
    checkTimer = setTimeout(async () => {
      const no = ++checkNo, list = receipts().filter(r => r.on);
      try {
        const r = await api("POST", "/api/receipt/check", { year, groups: payload(list), with_rrn: st.withRrn });
        if (no !== checkNo || !w.isConnected) return;
        issues = { ...r.결과, _ready: true };
      } catch (e) { if (no === checkNo) oops(e); return; }
      paint();
    }, 250);
  };

  // ---------- 조작 ----------
  const rowsEl = box("#rcRows");
  const ctx = el => { const tr = el.closest("tr"); return { tr, c: tr.dataset.c, f: fams.find(x => x.key === tr.dataset.fam) }; };
  rowsEl.addEventListener("change", e => {
    const el = e.target, { c, f } = ctx(el), d = el.dataset;
    if ("on" in d) { if (el.checked) st.off.delete(c); else st.off.add(c); paint(); return recheck(); }
    if ("holder" in d) { F(f).holder = el.value; F(f).out.clear(); if (el.value) st.off.delete(el.value); return draw(); }
    if ("join" in d) { if (el.checked) F(f).out.delete(c); else F(f).out.add(c); return draw(); }
    if ("rrn" in d) {
      const s = el.value.replace(/[\s-]/g, "");
      if (/^\d{6}[\d*]{7}$/.test(s)) el.value = s.slice(0, 6) + "-" + s.slice(6);
      st.rrn[c] = el.value.trim();
    } else {
      const k = "name" in d ? "name" : "addr";
      (st.edit[c] = st.edit[c] || {})[k] = el.value.trim();
      if (k === "addr") el.title = el.value;
    }
    recheck();
  });
  // Enter: 아래 사람의 같은 칸으로
  rowsEl.addEventListener("keydown", e => {
    if (e.key !== "Enter" || e.isComposing || e.target.tagName !== "INPUT" || e.target.type === "checkbox") return;
    e.preventDefault();
    const cls = "." + e.target.classList[0], list = $$(cls, rowsEl).filter(x => !x.closest("tr").classList.contains("hidden") && !x.disabled);
    const next = list[list.indexOf(e.target) + 1];
    if (next) { next.focus(); next.select(); } else e.target.blur();
  });
  box("#rcAll").onchange = e => {
    $$("tr[data-c]:not(.hidden) [data-on]", w).forEach(x => { x.checked = e.target.checked; const c = x.closest("tr").dataset.c; if (x.checked) st.off.delete(c); else st.off.add(c); });
    paint(); recheck();
  };
  box("#rcQ").oninput = paint;
  $$("#rcFilter button", w).forEach(b => b.onclick = () => { filter = b.dataset.v; $$("#rcFilter button", w).forEach(x => x.classList.toggle("on", x === b)); paint(); });
  box("#rcSplit").onclick = () => { fams.forEach(f => { F(f).holder = ""; F(f).out.clear(); }); draw(); };
  box("#rcJoin").onclick = () => {
    fams.filter(f => f.people.length > 1).forEach(f => { const h = plan.대표[f.people[0].교인번호]; F(f).holder = by[h] ? h : f.people[0].교인번호; F(f).out.clear(); st.off.delete(F(f).holder); });
    draw();
  };
  box("#rcWith").onchange = e => { st.withRrn = e.target.checked; draw(); };

  box("#rcPaste").onclick = () => modal("주민등록번호 붙여넣기", `<p class="muted">엑셀에서 「이름(또는 교인번호)」과 「주민등록번호」 칸을 복사해 붙여 넣으세요. 교인번호까지 함께 복사하면 동명이인도 정확히 찾습니다.<br>
      프로그램에 저장하지 않으며, 프로그램을 닫으면 사라집니다.</p>
      <textarea id="rrnText" rows="10" class="w100" autocomplete="off" spellcheck="false" placeholder="홍길동&#9;000000-0000000&#10;000102&#9;000000-0000000"></textarea><div id="rrnPrev" class="mt8"></div>
      <div class="modal-foot"><button class="btn-line" onclick="closeModal()">닫기</button><button id="rrnOk" data-primary>넣기</button></div>`, m => {
    $("#rrnOk", m).onclick = async () => {
      try {
        const r = await api("POST", "/api/receipt/rrn", { year, text: $("#rrnText", m).value });
        const codes = Object.keys(r.연결), here = codes.filter(c => by[c]);
        codes.forEach(c => { st.rrn[c] = r.연결[c]; });
        draw();
        const msg = `${here.length}명의 주민등록번호를 넣었습니다` + (codes.length > here.length ? ` (${codes.length - here.length}명은 ${year}년 헌금 기록이 없음)` : "");
        if (!r.못찾음.length) { closeModal(); return toast(codes.length ? "✓ " + msg : "주민등록번호를 찾지 못했습니다", !codes.length); }
        $("#rrnPrev", m).innerHTML = `<div class="ok-hint">${msg}</div><div class="rc-warn mt4">넣지 못한 줄 ${r.못찾음.length}개</div><ul class="rc-list">${r.못찾음.slice(0, 30).map(([who, why]) => `<li><b>${esc(who)}</b> ${esc(why)}</li>`).join("")}</ul>`;
      } catch (e) { oops(e); }
    };
  });

  const issue = async (list, allow) => {
    if (!list.length) return toast("발급할 영수증이 없습니다", true);
    const file = await genReport("receipt", { year, detail: box("#rcDet").value, with_rrn: st.withRrn, groups: payload(list), allow_incomplete: allow }, `기부금 영수증 ${list.length}장`);
    if (!file || !w.isConnected) return;
    try { plan = await api("POST", "/api/receipt/plan", { year }); load(); draw(); } catch (e) { oops(e); }
  };
  const listing = rs => `<ul class="rc-list">${rs.slice(0, 12).map(r => `<li><b>${esc(nameOf(r.p) || r.p.교인번호)}</b> ${(issues[r.p.교인번호] || []).map(x => esc(x.말)).join(" · ")}</li>`).join("")}${rs.length > 12 ? `<li class="muted">그 밖에 ${rs.length - 12}장</li>` : ""}</ul>`;
  box("#rcGoAll").onclick = async () => {
    const { on, err, warn } = paint();
    if (err.length) {
      const rest = on.filter(r => !err.includes(r));
      return modal(`고쳐야 할 영수증이 ${err.length}장 있습니다`, `${listing(err)}
        <div class="modal-foot"><button data-primary id="rcFix">돌아가서 고치기</button><button class="btn-line" id="rcSkip" ${rest.length ? "" : "disabled"}>${err.length}장 빼고 ${rest.length}장 발급</button><button class="btn-line" id="rcForce">이대로 모두 발급</button></div>`, m => {
        $("#rcFix", m).onclick = () => { closeModal(); box('#rcFilter [data-v="bad"]').click(); };
        $("#rcSkip", m).onclick = () => { closeModal(); issue(rest, false); };
        $("#rcForce", m).onclick = () => { closeModal(); issue(on, true); };
      }, { noFocus: true });
    }
    if (warn.length && !(await ask(`확인할 영수증이 ${warn.length}장 있습니다`, listing(warn), { ok: "확인했습니다. 발급하기", cancel: "돌아가서 보기" }))) { box('#rcFilter [data-v="bad"]').click(); return; }
    issue(on, false);
  };

  drawNote();
  draw();
  box("#rcQ").focus();
}
window.openReceipt = openReceipt;
