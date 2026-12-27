/* 교회관리 프로그램 — 보고서 인쇄 화면
   서버(printview.py)가 시트마다 <template class="src">에 표를 넣어 보낸다.
   여기서는 행 높이를 실제로 재서 A4 쪽으로 나누고, 반복 머리글·쪽 번호·옵션(색상·방향·시트)을 처리한다. */
"use strict";
(() => {
  const MM = 96 / 25.4;
  const MARGIN = { t: 12, r: 11, b: 14, l: 11 };   // mm — print.css 의 .page padding 과 같아야 함
  const SAFE = 6;                                    // px — 화면과 인쇄의 미세한 차이를 흡수
  const $ = s => document.querySelector(s);
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const body = document.body;
  const D = body.dataset;
  const embed = body.classList.contains("embed");
  const mem = {
    get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : v; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* 저장 불가 환경 */ } },
  };
  const sheets = [...document.querySelectorAll("template.src")].map(t => ({
    t, name: t.dataset.name, foot: t.dataset.foot || "", plain: t.dataset.plain === "1",
    w: +t.dataset.w || 700, land: t.dataset.land === "1", own: t.dataset.own === "1", on: t.dataset.off !== "1",
  }));
  const opt = { theme: mem.get("print.theme", "color"), orient: "auto", fit: "auto", foot: mem.get("print.foot", "1") === "1", zoom: "fit" };
  const AUTO_SHRINK = 0.85;   // 조금만 넘치면(15% 이내로 줄여 들어가면) 한 쪽에 맞춘다
  const multi = sheets.length > 1;

  const is = (g, role) => g.rows.length === 1 && g.rows[0].classList.contains("r-" + role);

  // ---------- 시트 하나 → A4 쪽들 ----------
  function paginate(s) {
    const land = opt.orient === "auto" ? s.land : opt.orient === "land";
    const cw = ((land ? 297 : 210) - MARGIN.l - MARGIN.r) * MM;
    const ch = ((land ? 210 : 297) - MARGIN.t - MARGIN.b) * MM;
    let z = Math.min(1, cw / s.w);

    const meas = $("#measure");
    meas.innerHTML = "";
    meas.style.width = s.w + "px";
    meas.append(s.t.content.cloneNode(true));
    const top = meas.querySelector("table.top");
    const main = meas.querySelector("table.main");
    const h = el => el ? el.getBoundingClientRect().height : 0;
    const topH = h(top);
    const thead = main.tHead ? [...main.tHead.rows] : [];
    const theadH = h(main.tHead);
    const rows = main.tBodies[0] ? [...main.tBodies[0].rows] : [];

    // 세로 병합(rowspan)으로 묶인 행은 한 덩어리
    const groups = [];
    for (let i = 0; i < rows.length;) {
      let end = i + 1;
      for (let j = i; j < end && j < rows.length; j++) end = Math.max(end, j + (+rows[j].dataset.keep || 1));
      end = Math.min(end, rows.length);
      const g = rows.slice(i, end);
      groups.push({ rows: g, h: g[g.length - 1].getBoundingClientRect().bottom - g[0].getBoundingClientRect().top });
      i = end;
    }

    // 쪽 맞춤: 너비는 늘 맞추고(엑셀과 같음), 한 쪽에 들어갈 만하면 조금 더 줄인다
    const total = topH + theadH + groups.reduce((a, g) => a + g.h, 0);
    const zOne = ch / (total + SAFE * 2);
    if (total > ch / z - SAFE) {
      if (opt.fit === "page" || (opt.fit === "auto" && zOne >= z * AUTO_SHRINK)) z = Math.min(z, zOne);
    }
    const avail = ch / z - SAFE;

    const pages = [];
    let head = thead, headH = theadH;          // 다음 쪽에 반복할 머리글 (본문에 새 머리글이 나오면 바뀜)
    let cur = { head: thead, groups: [] }, used = topH + theadH;
    const startPage = carry => {
      pages.push(cur);
      const first = carry[0];
      const own = first && is(first, "head");        // 쪽이 새 머리글로 시작하면 이전 머리글은 반복하지 않음
      cur = { head: own ? [] : head, groups: carry };
      used = (own ? 0 : headH) + carry.reduce((a, g) => a + g.h, 0);
    };
    for (const g of groups) {
      if (cur.groups.length && used + g.h > avail) {
        // 머리글·구분 행·빈 줄이 쪽 끝에 홀로 남지 않게 다음 쪽으로 넘긴다
        const carry = [];
        while (cur.groups.length > 1) {
          const last = cur.groups[cur.groups.length - 1];
          if (is(last, "head") || is(last, "section") || is(last, "gap")) carry.unshift(cur.groups.pop());
          else break;
        }
        startPage(carry.filter(x => !is(x, "gap")));
      }
      if (!cur.groups.length && pages.length && is(g, "gap")) continue;   // 쪽 첫머리 빈 줄 생략
      cur.groups.push(g);
      used += g.h;
      if (is(g, "head")) { head = g.rows; headH = g.h; }
    }
    pages.push(cur);

    return pages.map((pg, pi) => {
      const page = document.createElement("div");
      page.className = "page" + (land ? " land" : "");
      const fit = document.createElement("div");
      fit.className = "fit";
      fit.style.width = s.w + "px";
      fit.style.zoom = z;
      if (pi === 0 && top) fit.append(top.cloneNode(true));
      const t = main.cloneNode(false);
      t.append(main.querySelector("colgroup").cloneNode(true));
      if (pg.head.length) {
        const th = document.createElement("thead");
        pg.head.forEach(r => th.append(r.cloneNode(true)));
        t.append(th);
      }
      const tb = document.createElement("tbody");
      pg.groups.forEach(g => g.rows.forEach(r => tb.append(r.cloneNode(true))));
      t.append(tb);
      fit.append(t);
      page.append(fit);
      return page;
    });
  }

  // ---------- 전체 배치 ----------
  function layout() {
    body.classList.toggle("theme-color", opt.theme === "color");
    body.classList.toggle("theme-mono", opt.theme === "mono");
    body.classList.toggle("no-foot", !opt.foot);
    const box = $("#pages");
    box.innerHTML = "";
    const all = [];
    sheets.filter(s => s.on).forEach(s => paginate(s).forEach((p, i, list) => all.push({ p, s, no: i + 1, of: list.length })));
    $("#measure").innerHTML = "";
    const n = all.length;
    all.forEach(({ p, s, no, of }, k) => {
      box.append(p);
      if (s.plain || (s.own && of === 1)) return;            // 주소 라벨, 한 쪽짜리 영수증: 쪽 번호 없음
      const f = document.createElement("div");
      f.className = "pfoot";
      const left = (s.foot ? [s.foot] : [D.church, D.title]).concat(multi ? [s.name] : []).filter(Boolean).map(esc).join(" · ");
      f.innerHTML = `<span>${left}</span><span>${s.own ? `${no} / ${of}` : `${k + 1} / ${n}`}</span>`;
      p.append(f);
    });
    if (!n) box.innerHTML = `<div class="blank">인쇄할 시트를 하나 이상 고르세요.</div>`;
    const onCnt = sheets.filter(s => s.on).length;
    $("#docInfo").textContent = `A4 · 모두 ${n}쪽` + (multi ? ` · 시트 ${onCnt}/${sheets.length}개` : "") + (D.made ? ` · 만든 시각 ${D.made}` : "");
    $("#actPrint").disabled = !n;
    applyZoom();
  }

  function applyZoom() {
    const box = $("#pages");
    let z = 1;
    if (opt.zoom === "fit") {
      const widest = Math.max(210, ...[...box.children].map(p => p.classList.contains("land") ? 297 : 210)) * MM;
      z = Math.min(1, (window.innerWidth - 36) / widest);
    } else z = +opt.zoom || 1;
    box.style.zoom = z;
  }

  // ---------- 도구 막대 ----------
  const seg = (id, key, after) => {
    const g = $(id);
    const sync = () => g.querySelectorAll("button").forEach(b => b.classList.toggle("on", b.dataset.v === opt[key]));
    g.querySelectorAll("button").forEach(b => b.onclick = () => { opt[key] = b.dataset.v; sync(); if (after) after(); layout(); });
    sync();
  };
  seg("#optTheme", "theme", () => mem.set("print.theme", opt.theme));
  seg("#optOrient", "orient");
  $("#optFit").onchange = e => { opt.fit = e.target.value; layout(); };
  $("#optFoot").checked = opt.foot;
  $("#optFoot").onchange = e => { opt.foot = e.target.checked; mem.set("print.foot", opt.foot ? "1" : "0"); layout(); };
  $("#optZoom").onchange = e => { opt.zoom = e.target.value; applyZoom(); };
  window.addEventListener("resize", () => { if (opt.zoom === "fit") applyZoom(); });

  if (multi) {
    const list = $("#sheetList");
    list.innerHTML = sheets.map((s, i) => `<label><input type="checkbox" data-i="${i}" ${s.on ? "checked" : ""}> ${esc(s.name)}</label>`).join("");
    const cnt = () => { $("#sheetCnt").textContent = `${sheets.filter(s => s.on).length}/${sheets.length}`; };
    list.onchange = e => { const i = +e.target.dataset.i; if (!isNaN(i)) { sheets[i].on = e.target.checked; cnt(); layout(); } };
    const setAll = v => { sheets.forEach(s => s.on = v); list.querySelectorAll("input").forEach(x => x.checked = v); cnt(); layout(); };
    $("#sheetAll").onclick = () => setAll(true);
    $("#sheetNone").onclick = () => setAll(false);
    $("#sheetBtn").onclick = e => { e.stopPropagation(); $("#sheetBox").classList.toggle("open"); };
    $("#sheetMenu").onclick = e => e.stopPropagation();
    document.addEventListener("click", () => $("#sheetBox").classList.remove("open"));
    cnt();
  } else $("#sheetBox").remove();

  const close = () => {
    if (embed && window.parent !== window && window.parent.closePrint) window.parent.closePrint();
    else if (history.length > 1) history.back();
    else window.close();
  };
  $("#actClose").onclick = close;
  $("#actPrint").onclick = () => window.print();
  $("#actExcel").onclick = async () => {
    try {
      const r = await fetch("/api/reports/open", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ file: D.file }) });
      const j = await r.json();
      if (!r.ok || j.ok === false) throw new Error(j.error);
    } catch (e) { location.href = "/download/" + encodeURIComponent(D.file); }
  };
  document.addEventListener("keydown", e => {
    if (e.key === "Escape") { e.preventDefault(); close(); }
  });

  const start = () => { layout(); try { window.focus(); } catch (e) { /* 무시 */ } };
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(start); else start();
})();
