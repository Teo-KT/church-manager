# -*- coding: utf-8 -*-
"""엑셀 보고서 생성 모듈: 모든 출력물은 보고서/ 폴더에 서식 있는 xlsx로 저장"""
import os
from datetime import date, datetime, timedelta
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from store import STORE, REPORT_DIR

NAVY = "1F3A5F"
INACTIVE = {"전출자", "사망자", "전출", "사망", "타교회"}


def _is_active(m):
    return str(m.get("재적구분", "")).strip() not in INACTIVE


LIGHT = "EEF2F8"
GRAY = "F5F5F5"

F_TITLE = Font(name="맑은 고딕", size=16, bold=True, color=NAVY)
F_SUB = Font(name="맑은 고딕", size=10, color="666666")
F_HEAD = Font(name="맑은 고딕", size=10, bold=True, color="FFFFFF")
F_BODY = Font(name="맑은 고딕", size=10)
F_BOLD = Font(name="맑은 고딕", size=10, bold=True)
F_SUM = Font(name="맑은 고딕", size=10, bold=True, color=NAVY)

FILL_HEAD = PatternFill("solid", fgColor=NAVY)
FILL_SUM = PatternFill("solid", fgColor=LIGHT)
FILL_GWAN = PatternFill("solid", fgColor="DCE6F2")

thin = Side(style="thin", color="B0B0B0")
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)

CENTER = Alignment(horizontal="center", vertical="center")
LEFT = Alignment(horizontal="left", vertical="center")
RIGHT = Alignment(horizontal="right", vertical="center")


def _parse(v):
    if isinstance(v, date):
        return v
    try:
        return datetime.strptime(str(v)[:10], "%Y-%m-%d").date()
    except Exception:
        return None


def money(ws, cell):
    cell.number_format = "#,##0"
    cell.alignment = RIGHT
    return cell


class Sheet:
    """보고서 시트 작성 헬퍼"""

    def __init__(self, ws, ncols):
        self.ws = ws
        self.ncols = ncols
        self.r = 1

    def title(self, text, sub=""):
        ws = self.ws
        ws.merge_cells(start_row=self.r, start_column=1, end_row=self.r, end_column=self.ncols)
        c = ws.cell(row=self.r, column=1, value=text)
        c.font = F_TITLE
        c.alignment = CENTER
        ws.row_dimensions[self.r].height = 30
        self.r += 1
        if sub:
            ws.merge_cells(start_row=self.r, start_column=1, end_row=self.r, end_column=self.ncols)
            c = ws.cell(row=self.r, column=1, value=sub)
            c.font = F_SUB
            c.alignment = CENTER
            self.r += 1
        self.r += 1

    def sign_box(self, labels=("담당", "회계", "감사", "담임목사")):
        """우측 상단 결재란"""
        ws = self.ws
        n = len(labels)
        c0 = self.ncols - n + 1
        if c0 < 2:
            return
        top = self.r
        for i, lab in enumerate(labels):
            c = ws.cell(row=top, column=c0 + i, value=lab)
            c.font = Font(name="맑은 고딕", size=8)
            c.alignment = CENTER
            c.border = BORDER
            c.fill = PatternFill("solid", fgColor=GRAY)
            c2 = ws.cell(row=top + 1, column=c0 + i, value="")
            c2.border = BORDER
        ws.cell(row=top, column=c0 - 1, value="결재").font = Font(name="맑은 고딕", size=8, bold=True)
        ws.cell(row=top, column=c0 - 1).alignment = CENTER
        ws.cell(row=top, column=c0 - 1).border = BORDER
        ws.merge_cells(start_row=top, start_column=c0 - 1, end_row=top + 1, end_column=c0 - 1)
        ws.row_dimensions[top + 1].height = 34
        self.r = top + 3

    def head(self, headers):
        ws = self.ws
        for i, h in enumerate(headers, 1):
            c = ws.cell(row=self.r, column=i, value=h)
            c.font = F_HEAD
            c.fill = FILL_HEAD
            c.alignment = CENTER
            c.border = BORDER
        ws.row_dimensions[self.r].height = 22
        self.r += 1

    def row(self, values, formats=None, fill=None, bold=False):
        ws = self.ws
        for i, v in enumerate(values, 1):
            c = ws.cell(row=self.r, column=i, value=v)
            c.font = F_BOLD if bold else F_BODY
            c.border = BORDER
            fmt = formats[i - 1] if formats and i <= len(formats) else None
            if fmt == "n":
                money(ws, c)
            elif fmt == "c":
                c.alignment = CENTER
            else:
                c.alignment = LEFT
            if fill:
                c.fill = PatternFill("solid", fgColor=fill)
        self.r += 1

    def widths(self, ws_list):
        for i, w in enumerate(ws_list, 1):
            self.ws.column_dimensions[get_column_letter(i)].width = w

    def footer(self):
        church = STORE.setting("교회명")
        ws = self.ws
        self.r += 1
        ws.merge_cells(start_row=self.r, start_column=1, end_row=self.r, end_column=self.ncols)
        c = ws.cell(row=self.r, column=1,
                    value=f"{church} · 출력일 {datetime.now().strftime('%Y-%m-%d %H:%M')}")
        c.font = F_SUB
        c.alignment = CENTER


def _save(wb, name):
    ts = datetime.now().strftime("%m%d_%H%M%S")
    fname = f"{name}_{ts}.xlsx"
    wb.save(os.path.join(REPORT_DIR, fname))
    return fname


def _book_trans(yno, dfrom=None, dto=None):
    trans = sorted(STORE.transactions(yno), key=lambda t: (str(t["날짜"]), t["번호"]))
    carry = 0
    inner = []
    for t in trans:
        d = str(t["날짜"])
        if dfrom and d < dfrom:
            carry += t["금액"] if t["구분"] == "수입" else -t["금액"]
            continue
        if dto and d > dto:
            continue
        inner.append(t)
    return carry, inner


def week_label(d):
    """해당 날짜의 'N월 M주' 라벨 (그 달의 몇 번째 일요일 주인지)"""
    dt = _parse(d)
    if not dt:
        return ""
    sunday = dt - timedelta(days=(dt.weekday() + 1) % 7)
    nth = (sunday.day - 1) // 7 + 1
    return f"{sunday.month}월 {nth}주"


# ================= 1. 출납 보고서 (일/주/월/기간) =================
def rpt_cashbook(p):
    yno = str(p["book"])
    book = STORE.book(yno)
    dfrom, dto = p.get("from"), p.get("to")
    carry, trans = _book_trans(yno, dfrom, dto)
    label = p.get("label") or f"{dfrom} ~ {dto}"
    church = STORE.setting("교회명")

    wb = Workbook()
    ws = wb.active
    ws.title = "출납보고서"
    sh = Sheet(ws, 7)
    sh.widths([11, 9, 26, 14, 14, 30, 12])
    sh.title(f"{church} 출납 보고서", f"[{book['장부명']}]  {label}")
    sh.sign_box()
    sh.head(["날짜", "주차", "내역", "수입금액", "지출금액", "계정과목", "교인번호"])
    sh.row(["", "", "이월잔액", carry, "", "", ""], ["c", "c", None, "n", "n", None, "c"],
           fill=LIGHT, bold=True)
    tin = tout = 0
    for t in trans:
        acc = f"{t['관']}/{t['항']}/{t['목']}"
        vin = t["금액"] if t["구분"] == "수입" else ""
        vout = t["금액"] if t["구분"] == "지출" else ""
        tin += vin or 0
        tout += vout or 0
        sh.row([str(t["날짜"]), week_label(t["날짜"]), t["내역"], vin, vout, acc, t["교인번호"]],
               ["c", "c", None, "n", "n", None, "c"])
    sh.row(["", "", "합계", tin, tout, "", ""], ["c", "c", None, "n", "n", None, None],
           fill=LIGHT, bold=True)
    sh.row(["", "", "잔고 (이월+수입-지출)", carry + tin - tout, "", "", ""],
           ["c", "c", None, "n", None, None, None], fill="DCE6F2", bold=True)
    sh.footer()
    return _save(wb, f"출납보고서_{book['장부명']}_{label.replace(' ', '')}".replace("/", "-"))


# ================= 2. 계표 (계정별 집계) =================
def rpt_summary(p):
    yno = str(p["book"])
    book = STORE.book(yno)
    dfrom, dto = p.get("from"), p.get("to")
    carry, trans = _book_trans(yno, dfrom, dto)
    label = p.get("label") or f"{dfrom} ~ {dto}"
    church = STORE.setting("교회명")
    accounts = STORE.accounts_of(yno)

    def agg(gubun):
        sums = {}
        for t in trans:
            if t["구분"] == gubun:
                key = str(t["계정코드"])
                sums[key] = sums.get(key, 0) + t["금액"]
        rows = []
        accs = [a for a in accounts if a["구분"] == gubun]
        listed = set()
        for a in sorted(accs, key=lambda x: str(x["계정코드"])):
            code = str(a["계정코드"])
            amt = sums.get(code, 0)
            listed.add(code)
            budget = int(a["예산액"]) if str(a["예산액"]).strip().lstrip("-").isdigit() else 0
            rows.append((a["관"], a["항"], a["목"], budget, amt))
        for code, amt in sums.items():
            if code not in listed:
                t0 = next(t for t in trans if str(t["계정코드"]) == code and t["구분"] == gubun)
                rows.append((t0["관"], t0["항"], t0["목"], 0, amt))
        return rows

    wb = Workbook()
    ws = wb.active
    ws.title = "계표"
    sh = Sheet(ws, 6)
    sh.widths([20, 10, 22, 15, 15, 12])
    sh.title(f"{church} {p.get('title', '수입·지출 계표')}", f"[{book['장부명']}]  {label}")
    sh.sign_box()

    grand = {}
    for gubun in ["수입", "지출"]:
        sh.head([f"{gubun}부 · 관", "항", "목", "예산액", f"{gubun}금액", "구성비"])
        rows = agg(gubun)
        total = sum(r[4] for r in rows)
        grand[gubun] = total
        cur_gwan = None
        gwan_sum = 0
        gwan_bud = 0

        def flush_gwan():
            nonlocal gwan_sum, gwan_bud
            if cur_gwan is not None:
                sh.row([f"{cur_gwan} 계", "", "", gwan_bud, gwan_sum,
                        f"{(gwan_sum / total * 100):.1f}%" if total else "-"],
                       [None, None, None, "n", "n", "c"], fill=LIGHT, bold=True)
            gwan_sum = 0
            gwan_bud = 0

        for gwan, hang, mok, bud, amt in rows:
            if not amt and not bud:
                continue
            if cur_gwan is not None and gwan != cur_gwan:
                flush_gwan()
            cur_gwan = gwan
            gwan_sum += amt
            gwan_bud += bud
            sh.row([gwan, hang, mok, bud or "", amt,
                    f"{(amt / total * 100):.1f}%" if total else "-"],
                   [None, "c", None, "n", "n", "c"])
        flush_gwan()
        sh.row([f"{gubun} 총계", "", "", "", total, "100%"],
               [None, None, None, None, "n", "c"], fill="D8E4F0", bold=True)
        sh.r += 1

    sh.head(["구분", "", "", "", "금액", ""])
    sh.row(["이월잔액", "", "", "", carry, ""], [None, None, None, None, "n", None], bold=True)
    sh.row(["수입 총계", "", "", "", grand["수입"], ""], [None, None, None, None, "n", None], bold=True)
    sh.row(["지출 총계", "", "", "", grand["지출"], ""], [None, None, None, None, "n", None], bold=True)
    sh.row(["잔고", "", "", "", carry + grand["수입"] - grand["지출"], ""],
           [None, None, None, None, "n", None], fill="D8E4F0", bold=True)
    sh.footer()
    return _save(wb, f"계표_{book['장부명']}_{label.replace(' ', '')}".replace("/", "-"))


# ================= 3. 예산대비표 =================
def rpt_budget(p):
    yno = str(p["book"])
    book = STORE.book(yno)
    gubun = p.get("gubun", "전체")
    dto = p.get("to") or str(book["종료일"])
    _, trans = _book_trans(yno, None, dto)
    church = STORE.setting("교회명")
    accounts = STORE.accounts_of(yno)

    wb = Workbook()
    ws = wb.active
    ws.title = "예산대비"
    sh = Sheet(ws, 8)
    sh.widths([7, 20, 10, 22, 15, 15, 15, 10])
    sh.title(f"{church} 예산대비 {gubun if gubun != '전체' else '수입·지출'} 보고서",
             f"[{book['장부명']}]  기준일 {dto}")
    sh.sign_box()
    for g in (["수입", "지출"] if gubun == "전체" else [gubun]):
        sh.head(["구분", "관", "항", "목", "예산액", "실적", "잔액", "집행률"])
        rows = [a for a in accounts if a["구분"] == g]
        tb = ta = 0
        for a in sorted(rows, key=lambda x: str(x["계정코드"])):
            actual = sum(t["금액"] for t in trans
                         if t["구분"] == g and str(t["계정코드"]) == str(a["계정코드"]))
            budget = int(a["예산액"]) if str(a["예산액"]).strip().lstrip("-").isdigit() else 0
            if not budget and not actual:
                continue
            tb += budget
            ta += actual
            rate = f"{actual / budget * 100:.1f}%" if budget else "-"
            sh.row([g, a["관"], a["항"], a["목"], budget, actual, budget - actual, rate],
                   ["c", None, "c", None, "n", "n", "n", "c"])
        sh.row([g + " 계", "", "", "", tb, ta, tb - ta,
                f"{ta / tb * 100:.1f}%" if tb else "-"],
               ["c", None, None, None, "n", "n", "n", "c"], fill=LIGHT, bold=True)
        sh.r += 1
    sh.footer()
    return _save(wb, f"예산대비_{book['장부명']}")


# ================= 4. 전년대비표 =================
def rpt_yoy(p):
    yno, pyno = str(p["book"]), str(p["prev"])
    b1, b0 = STORE.book(yno), STORE.book(pyno)
    church = STORE.setting("교회명")
    t1 = STORE.transactions(yno)
    t0 = STORE.transactions(pyno)

    def agg(trans, gubun):
        c = {}
        for t in trans:
            if t["구분"] == gubun:
                key = (t["관"], t["항"], t["목"])
                c[key] = c.get(key, 0) + t["금액"]
        return c

    wb = Workbook()
    ws = wb.active
    ws.title = "전년대비"
    sh = Sheet(ws, 7)
    sh.widths([20, 10, 22, 15, 15, 15, 10])
    sh.title(f"{church} 전년대비 보고서", f"금년 [{b1['장부명']}]  /  전년 [{b0['장부명']}]")
    sh.sign_box()
    for g in ["수입", "지출"]:
        sh.head([f"{g} · 관", "항", "목", f"전년({b0['연도']})", f"금년({b1['연도']})", "증감", "증감률"])
        a1, a0 = agg(t1, g), agg(t0, g)
        keys = sorted(set(a1) | set(a0))
        s1 = s0 = 0
        for k in keys:
            v1, v0 = a1.get(k, 0), a0.get(k, 0)
            s1 += v1
            s0 += v0
            rate = f"{(v1 - v0) / v0 * 100:+.1f}%" if v0 else ("신규" if v1 else "-")
            sh.row([k[0], k[1], k[2], v0, v1, v1 - v0, rate],
                   [None, "c", None, "n", "n", "n", "c"])
        sh.row([f"{g} 계", "", "", s0, s1, s1 - s0,
                f"{(s1 - s0) / s0 * 100:+.1f}%" if s0 else "-"],
               [None, None, None, "n", "n", "n", "c"], fill=LIGHT, bold=True)
        sh.r += 1
    sh.footer()
    return _save(wb, f"전년대비_{b1['연도']}vs{b0['연도']}")


# ================= 5. 개인별 헌금현황 =================
def rpt_personal(p):
    yno = str(p["book"])
    book = STORE.book(yno)
    dfrom, dto = p.get("from"), p.get("to")
    _, trans = _book_trans(yno, dfrom, dto)
    church = STORE.setting("교회명")
    label = p.get("label") or f"{dfrom or book['시작일']} ~ {dto or book['종료일']}"

    donors = {}
    gwans = []
    for t in trans:
        if t["구분"] != "수입":
            continue
        name = STORE.member_name(t["교인번호"]) if t["교인번호"] else ""
        if not name:
            name = t["내역"] or "(무명)"
        key = (t["교인번호"], name)
        if t["관"] not in gwans:
            gwans.append(t["관"])
        donors.setdefault(key, {})
        donors[key][t["관"]] = donors[key].get(t["관"], 0) + t["금액"]

    wb = Workbook()
    ws = wb.active
    ws.title = "개인별헌금"
    ncols = 3 + len(gwans) + 1
    sh = Sheet(ws, ncols)
    sh.widths([10, 12] + [14] * (len(gwans) + 1) + [8])
    sh.title(f"{church} 개인별 헌금현황", f"[{book['장부명']}]  {label}")
    sh.sign_box()
    sh.head(["교인번호", "성명", "구분"] + gwans + ["합계"])
    order = sorted(donors.items(), key=lambda kv: -sum(kv[1].values()))
    col_sum = {g: 0 for g in gwans}
    for (code, name), sums in order:
        total = sum(sums.values())
        for g in gwans:
            col_sum[g] += sums.get(g, 0)
        sh.row([code, name, "등록" if code else "무명/기타"] +
               [sums.get(g, "") for g in gwans] + [total],
               ["c", None, "c"] + ["n"] * (len(gwans) + 1))
    sh.row(["합계", "", ""] + [col_sum[g] for g in gwans] + [sum(col_sum.values())],
           [None, None, None] + ["n"] * (len(gwans) + 1), fill=LIGHT, bold=True)
    sh.footer()
    return _save(wb, f"개인별헌금_{book['장부명']}")


# ================= 6. 기부금 영수증 (별지 제45호의2 서식 기준) =================
def rpt_receipt(p):
    year = str(p["year"])
    codes = p.get("codes") or []
    rrn = p.get("rrn", "")          # 주민등록번호 (단일 발급 시)
    detail = p.get("detail", "건별")  # 건별 | 월별
    church = STORE.setting("교회명")
    addr = STORE.setting("주소")
    pastor = STORE.setting("담임목사")
    biznum = STORE.setting("고유번호")
    dcode = STORE.setting("기부금코드", "41")
    dtype = STORE.setting("기부금단체유형", "종교단체")

    all_trans = []
    for b in STORE.books_sorted():
        for t in STORE.transactions(str(b["장부번호"])):
            if t["구분"] == "수입" and t["교인번호"] and str(t["날짜"])[:4] == year:
                all_trans.append(t)
    if not codes:
        codes = sorted({t["교인번호"] for t in all_trans})

    wb = Workbook()
    wb.remove(wb.active)
    thin2 = Side(style="thin", color="444444")
    BD = Border(left=thin2, right=thin2, top=thin2, bottom=thin2)
    GRAYF = PatternFill("solid", fgColor="F2F2F2")

    def box(ws, r, c, v="", bold=False, fill=None, align=CENTER, size=10, span=1, rspan=1):
        if span > 1 or rspan > 1:
            ws.merge_cells(start_row=r, start_column=c, end_row=r + rspan - 1, end_column=c + span - 1)
        cell = ws.cell(row=r, column=c, value=v)
        cell.font = Font(name="맑은 고딕", size=size, bold=bold)
        cell.alignment = align if align else Alignment(horizontal="left", vertical="center", wrap_text=True)
        for rr in range(r, r + rspan):
            for cc in range(c, c + span):
                ws.cell(row=rr, column=cc).border = BD
                if fill:
                    ws.cell(row=rr, column=cc).fill = fill
        return cell

    seq = 0
    for code in codes:
        rows = [t for t in all_trans if t["교인번호"] == code]
        if not rows:
            continue
        seq += 1
        m = next((x for x in STORE.data["교인"] if x["교인번호"] == code), {})
        name = m.get("성명", code)
        ws = wb.create_sheet(str(name)[:28])
        for i, w in enumerate([11, 13, 11, 13, 13, 13, 13], 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        NC = 7
        r = 1
        # 제목/일련번호
        box(ws, r, 1, f"일련번호  {year}-{seq:04d}", size=9, span=2, align=LEFT)
        ws.cell(row=r, column=1).border = Border()
        ws.cell(row=r, column=2).border = Border()
        r += 1
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=NC)
        t0 = ws.cell(row=r, column=1, value="기  부  금  영  수  증")
        t0.font = Font(name="맑은 고딕", size=18, bold=True)
        t0.alignment = CENTER
        ws.row_dimensions[r].height = 32
        r += 1
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=NC)
        s0 = ws.cell(row=r, column=1, value="(소득세법 시행규칙 별지 제45호의2호서식 준용)")
        s0.font = Font(name="맑은 고딕", size=8, color="777777")
        s0.alignment = CENTER
        r += 2
        # ① 기부자
        box(ws, r, 1, "① 기부자", bold=True, fill=GRAYF, span=NC, align=LEFT)
        r += 1
        box(ws, r, 1, "성  명", bold=True, fill=GRAYF)
        box(ws, r, 2, name, span=2)
        box(ws, r, 4, "주민등록번호", bold=True, fill=GRAYF)
        box(ws, r, 5, rrn if len(codes) == 1 else "", span=3)
        r += 1
        box(ws, r, 1, "주  소", bold=True, fill=GRAYF)
        box(ws, r, 2, m.get("주소", ""), span=6, align=LEFT)
        r += 1
        # ② 기부금 단체
        box(ws, r, 1, "② 기부금 단체", bold=True, fill=GRAYF, span=NC, align=LEFT)
        r += 1
        box(ws, r, 1, "단 체 명", bold=True, fill=GRAYF)
        box(ws, r, 2, church, span=2)
        box(ws, r, 4, "고유번호", bold=True, fill=GRAYF)
        box(ws, r, 5, biznum, span=3)
        r += 1
        box(ws, r, 1, "소 재 지", bold=True, fill=GRAYF)
        box(ws, r, 2, addr, span=2, align=LEFT)
        box(ws, r, 4, "기부금공제대상\n기부금단체 근거법령", bold=True, fill=GRAYF, size=8)
        box(ws, r, 5, "소득세법 제34조 제1항", span=3)
        ws.row_dimensions[r].height = 28
        r += 1
        # ③ 모집처
        box(ws, r, 1, "③ 기부금 모집처(언론기관 등)", bold=True, fill=GRAYF, span=NC, align=LEFT)
        r += 1
        box(ws, r, 1, "단 체 명", bold=True, fill=GRAYF)
        box(ws, r, 2, "해당없음", span=2)
        box(ws, r, 4, "사업자등록번호", bold=True, fill=GRAYF)
        box(ws, r, 5, "", span=3)
        r += 1
        # ④ 기부내용
        box(ws, r, 1, "④ 기부내용", bold=True, fill=GRAYF, span=NC, align=LEFT)
        r += 1
        for i, h in enumerate(["유형", "코드", "구분", "연월일", "내용", "", "금액"], 1):
            if h:
                box(ws, r, i, h, bold=True, fill=GRAYF, span=2 if h == "내용" else 1)
        r += 1
        total = 0
        if detail == "월별":
            monthly = {}
            for t in rows:
                ym = str(t["날짜"])[:7]
                monthly.setdefault(ym, {})
                monthly[ym][t["관"]] = monthly[ym].get(t["관"], 0) + t["금액"]
            for ym in sorted(monthly):
                for gwan, amt in monthly[ym].items():
                    total += amt
                    box(ws, r, 1, dtype)
                    box(ws, r, 2, dcode)
                    box(ws, r, 3, "금전")
                    box(ws, r, 4, ym)
                    box(ws, r, 5, gwan, span=2, align=LEFT)
                    money(ws, box(ws, r, 7, amt))
                    r += 1
        else:
            for t in sorted(rows, key=lambda x: str(x["날짜"])):
                total += t["금액"]
                box(ws, r, 1, dtype)
                box(ws, r, 2, dcode)
                box(ws, r, 3, "금전")
                box(ws, r, 4, str(t["날짜"]))
                box(ws, r, 5, t["관"], span=2, align=LEFT)
                money(ws, box(ws, r, 7, t["금액"]))
                r += 1
        box(ws, r, 1, "합  계", bold=True, fill=GRAYF, span=4)
        box(ws, r, 5, f"일금 {_kor_amount(total)}원整", span=2, align=LEFT)
        money(ws, box(ws, r, 7, total)).font = Font(name="맑은 고딕", size=10, bold=True)
        r += 2
        # 문구/서명
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=NC)
        c1 = ws.cell(row=r, column=1, value="「소득세법」 제34조 및 관계 법령에 따른 기부금을 위와 같이 기부하였음을 증명하여 주시기 바랍니다.")
        c1.font = F_BODY
        c1.alignment = CENTER
        r += 2
        today_ = date.today()
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=NC)
        ws.cell(row=r, column=1, value=f"{today_.year}년  {today_.month}월  {today_.day}일").alignment = CENTER
        r += 1
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=NC)
        ws.cell(row=r, column=1, value=f"신청인:  {name}  (서명 또는 인)").alignment = Alignment(horizontal="right")
        r += 2
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=NC)
        c2 = ws.cell(row=r, column=1, value="위와 같이 기부금을 기부받았음을 증명합니다.")
        c2.font = F_BODY
        c2.alignment = CENTER
        r += 2
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=NC)
        ws.cell(row=r, column=1, value=f"{today_.year}년  {today_.month}월  {today_.day}일").alignment = CENTER
        r += 1
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=NC)
        c3 = ws.cell(row=r, column=1, value=f"기부금 수령인:  {church}  대표  {pastor}  (인)")
        c3.font = Font(name="맑은 고딕", size=12, bold=True)
        c3.alignment = CENTER
        ws.row_dimensions[r].height = 26
        # A4 인쇄 설정
        ws.page_setup.orientation = "portrait"
        ws.page_setup.paperSize = 9  # A4
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.page_margins.left = ws.page_margins.right = 0.5
        ws.page_margins.top = ws.page_margins.bottom = 0.6
        ws.print_area = f"A1:{get_column_letter(NC)}{r}"
    if seq == 0:
        raise ValueError(f"{year}년에 해당 교인의 헌금 기록이 없습니다.")
    return _save(wb, f"기부금영수증_{year}년")


def _kor_amount(n):
    """숫자 → 한글 금액 (예: 1234000 → 일백이십삼만사천)"""
    if n == 0:
        return "영"
    digits = "영일이삼사오육칠팔구"
    small = ["", "십", "백", "천"]
    big = ["", "만", "억", "조"]
    s = str(int(n))
    out = ""
    groups = []
    while s:
        groups.insert(0, s[-4:])
        s = s[:-4]
    for gi, g in enumerate(groups):
        part = ""
        for i, ch in enumerate(g):
            d = int(ch)
            if d:
                part += (digits[d] if not (d == 1 and len(g) - 1 - i > 0) or d != 1 else "") + \
                        (digits[d] if False else "")
        part = ""
        for i, ch in enumerate(g):
            d = int(ch)
            pos = len(g) - 1 - i
            if d:
                part += (digits[d] if not (d == 1 and pos > 0) else "") + small[pos]
        if part:
            out += part + big[len(groups) - 1 - gi]
    return out


# ================= 7~. 교적 관련 명부 =================
def rpt_members(p):
    church = STORE.setting("교회명")
    gubun = p.get("gubun", "등록교인")
    if gubun == "활동교인":
        rows = [m for m in STORE.data["교인"] if _is_active(m)]
    else:
        rows = [m for m in STORE.data["교인"] if gubun in ("전체", "") or m["재적구분"] == gubun]
    wb = Workbook()
    ws = wb.active
    ws.title = "교인명부"
    sh = Sheet(ws, 10)
    sh.widths([9, 10, 8, 9, 12, 12, 14, 15, 28, 12])
    sh.title(f"{church} 교인명부", f"{gubun} · {len(rows)}명 기준일 {date.today().isoformat()}")
    sh.head(["교인번호", "성명", "성별", "가족관계", "생일", "직분", "신급", "휴대폰", "주소", "등록일"])
    for m in sorted(rows, key=lambda x: x["교인번호"]):
        sh.row([m["교인번호"], m["성명"], m["성별"], m["가족관계"], str(m["생일"]), m["직분"],
                m["신급"], m["휴대폰"], m["주소"], str(m["등록일"])],
               ["c", None, "c", "c", "c", "c", "c", None, None, "c"])
    sh.footer()
    return _save(wb, f"교인명부_{gubun}")


def rpt_families(p):
    church = STORE.setting("교회명")
    wb = Workbook()
    ws = wb.active
    ws.title = "가족명부"
    sh = Sheet(ws, 6)
    sh.widths([9, 12, 8, 40, 15, 28])
    sh.title(f"{church} 가족명부", f"{len(STORE.data['가족'])}가정")
    sh.head(["가족번호", "대표성도", "가족수", "가족구성원", "대표전화", "주소"])
    for f in sorted(STORE.data["가족"], key=lambda x: str(x["가족번호"])):
        fam_members = [m for m in STORE.data["교인"] if m["가족번호"] == str(f["가족번호"])]
        names = ", ".join(f"{m['성명']}({m['가족관계']})" for m in fam_members)
        head = next((m for m in fam_members if m["가족관계"] == "본인"), fam_members[0] if fam_members else {})
        sh.row([f["가족번호"], f["대표성도"], f["가족수"] or len(fam_members), names,
                head.get("휴대폰", ""), head.get("주소", "")],
               ["c", None, "c", None, None, None])
    sh.footer()
    return _save(wb, "가족명부")


def rpt_areas(p):
    church = STORE.setting("교회명")
    wb = Workbook()
    ws = wb.active
    ws.title = "구역편성표"
    sh = Sheet(ws, 7)
    sh.widths([9, 14, 14, 9, 10, 10, 15])
    sh.title(f"{church} 구역편성표", date.today().isoformat())
    for a in sorted(STORE.data["구역"], key=lambda x: str(x["구역번호"])):
        members = [m for m in STORE.data["교인"]
                   if m["구역번호"] == str(a["구역번호"]) and _is_active(m)]
        sh.head([f"{a['교구']} · {a['구역']}", f"구역번호 {a['구역번호']}", f"{len(members)}명",
                 "", "", "", ""])
        sh.row(["교인번호", "성명", "가족관계", "성별", "직분", "신급", "휴대폰"],
               ["c"] * 7, fill=GRAY, bold=True)
        for m in sorted(members, key=lambda x: x["교인번호"]):
            sh.row([m["교인번호"], m["성명"], m["가족관계"], m["성별"], m["직분"], m["신급"], m["휴대폰"]],
                   ["c", None, "c", "c", "c", "c", None])
        sh.r += 1
    sh.footer()
    return _save(wb, "구역편성표")


def rpt_birthdays(p):
    month = int(p.get("month") or date.today().month)
    kind = p.get("kind", "생일")
    key = "생일" if kind == "생일" else "결혼기념일"
    church = STORE.setting("교회명")
    rows = []
    for m in STORE.data["교인"]:
        if not _is_active(m):
            continue
        v = str(m[key])
        if len(v) == 10 and int(v[5:7]) == month:
            rows.append((v[5:], m))
    rows.sort(key=lambda x: x[0])
    wb = Workbook()
    ws = wb.active
    ws.title = f"{month}월"
    sh = Sheet(ws, 7)
    sh.widths([8, 10, 12, 8, 10, 15, 12])
    sh.title(f"{church} {month}월 {kind}자 명부", f"{len(rows)}명")
    sh.head(["월일", "성명", key, "성별", "직분", "휴대폰", "교인번호"])
    for md, m in rows:
        sh.row([md, m["성명"], str(m[key]), m["성별"], m["직분"], m["휴대폰"], m["교인번호"]],
               ["c", None, "c", "c", "c", None, "c"])
    sh.footer()
    return _save(wb, f"{kind}자명부_{month}월")


def rpt_newcomers(p):
    dfrom, dto = p.get("from"), p.get("to")
    church = STORE.setting("교회명")
    rows = [m for m in STORE.data["교인"]
            if dfrom <= str(m["등록일"]) <= dto]
    wb = Workbook()
    ws = wb.active
    ws.title = "새신자"
    sh = Sheet(ws, 8)
    sh.widths([11, 10, 9, 8, 12, 10, 15, 28])
    sh.title(f"{church} 새신자 명부", f"{dfrom} ~ {dto} · {len(rows)}명")
    sh.head(["등록일", "성명", "교인번호", "성별", "생일", "인도자", "휴대폰", "주소"])
    for m in sorted(rows, key=lambda x: str(x["등록일"])):
        sh.row([str(m["등록일"]), m["성명"], m["교인번호"], m["성별"], str(m["생일"]),
                m["인도자"], m["휴대폰"], m["주소"]],
               ["c", None, "c", "c", "c", None, None, None])
    sh.footer()
    return _save(wb, "새신자명부")


def rpt_attendance(p):
    year = int(p.get("year") or date.today().year)
    church = STORE.setting("교회명")
    rows = [r for r in STORE.data["출결"] if int(r["연도"] or 0) == year]
    rows.sort(key=lambda r: r["교인번호"])
    wb = Workbook()
    ws = wb.active
    ws.title = f"{year}"
    ncols = 3 + 53 + 1
    sh = Sheet(ws, ncols)
    sh.widths([9, 10, 6] + [3.2] * 53 + [6])
    sh.title(f"{church} {year}년 출석 현황", f"{len(rows)}명")
    sh.head(["교인번호", "성명", "연도"] + [str(i) for i in range(1, 54)] + ["계"])
    for r in rows:
        marks = ["○" if str(r.get(f"주{i}", "")).strip() else "" for i in range(1, 54)]
        sh.row([r["교인번호"], r["성명"] or STORE.member_name(r["교인번호"]), year] + marks +
               [int(r["출석계"] or 0)],
               ["c", None, "c"] + ["c"] * 53 + ["n"])
    weekly = [sum(1 for r in rows if str(r.get(f"주{i}", "")).strip()) for i in range(1, 54)]
    sh.row(["주별 합계", "", ""] + weekly + [sum(weekly)],
           [None, None, None] + ["n"] * 54, fill=LIGHT, bold=True)
    sh.footer()
    return _save(wb, f"출석현황_{year}년")


def rpt_visits(p):
    dfrom, dto = p.get("from"), p.get("to")
    church = STORE.setting("교회명")
    rows = [r for r in STORE.data["심방"] if dfrom <= str(r["심방일"]) <= dto]
    wb = Workbook()
    ws = wb.active
    ws.title = "심방일지"
    sh = Sheet(ws, 5)
    sh.widths([11, 12, 30, 50, 40])
    sh.title(f"{church} 심방일지", f"{dfrom} ~ {dto} · {len(rows)}건")
    sh.head(["심방일", "대상", "제목", "예배내용", "비고"])
    for r in sorted(rows, key=lambda x: str(x["심방일"])):
        name = STORE.member_name(r["교인번호"]) or r["교인번호"]
        sh.row([str(r["심방일"]), name, r["제목"], r["예배내용"], r["비고"]],
               ["c", None, None, None, None])
    sh.footer()
    return _save(wb, "심방일지")


def rpt_equipment(p):
    church = STORE.setting("교회명")
    rows = STORE.data["비품"]
    wb = Workbook()
    ws = wb.active
    ws.title = "비품대장"
    sh = Sheet(ws, 7)
    sh.widths([10, 30, 11, 13, 14, 40, 30])
    sh.title(f"{church} 비품대장", f"{len(rows)}건 · {date.today().isoformat()}")
    sh.head(["비품코드", "품목", "구입일", "금액", "기증자", "구입처", "비고"])
    total = 0
    for r in sorted(rows, key=lambda x: str(x["비품코드"])):
        amt = int(r["금액"]) if str(r["금액"]).strip().lstrip("-").isdigit() else 0
        total += amt
        sh.row([r["비품코드"], r["품목"], str(r["구입일"]), amt or "", r["기증자"], r["구입처"], r["비고"]],
               ["c", None, "c", "n", None, None, None])
    sh.row(["합계", "", "", total, "", "", ""], [None, None, None, "n", None, None, None],
           fill=LIGHT, bold=True)
    sh.footer()
    return _save(wb, "비품대장")


def rpt_ledger(p):
    """금전출납부: 누계 잔액 포함 전체 거래"""
    yno = str(p["book"])
    book = STORE.book(yno)
    dfrom, dto = p.get("from"), p.get("to")
    carry, trans = _book_trans(yno, dfrom, dto)
    church = STORE.setting("교회명")
    wb = Workbook()
    ws = wb.active
    ws.title = "금전출납부"
    sh = Sheet(ws, 9)
    sh.widths([7, 11, 26, 30, 14, 14, 15, 9, 12])
    label = f"{dfrom or book['시작일']} ~ {dto or book['종료일']}"
    sh.title(f"{church} 금전출납부", f"[{book['장부명']}]  {label}")
    sh.sign_box()
    sh.head(["번호", "날짜", "계정과목", "내역", "수입", "지출", "잔액", "유형", "교인번호"])
    bal = carry
    sh.row(["", "", "이월잔액", "", "", "", bal, "", ""],
           ["c", "c", None, None, "n", "n", "n", "c", "c"], fill=LIGHT, bold=True)
    tin = tout = 0
    for t in trans:
        bal += t["금액"] if t["구분"] == "수입" else -t["금액"]
        tin += t["금액"] if t["구분"] == "수입" else 0
        tout += t["금액"] if t["구분"] == "지출" else 0
        sh.row([t["번호"], str(t["날짜"]), f"{t['관']}/{t['항']}/{t['목']}", t["내역"],
                t["금액"] if t["구분"] == "수입" else "", t["금액"] if t["구분"] == "지출" else "",
                bal, t["유형"], t["교인번호"]],
               ["c", "c", None, None, "n", "n", "n", "c", "c"])
    sh.row(["", "", "합계", "", tin, tout, bal, "", ""],
           ["c", "c", None, None, "n", "n", "n", None, None], fill=LIGHT, bold=True)
    sh.footer()
    return _save(wb, f"금전출납부_{book['장부명']}")


# ================= SC2000 추가 보고서 =================
def rpt_sunday_stats(p):
    """주일통계서: 주차별 수입/지출/잔액"""
    yno = str(p["book"])
    book = STORE.book(yno)
    dfrom = p.get("from") or str(book["시작일"])
    dto = p.get("to") or str(book["종료일"])
    carry, trans = _book_trans(yno, dfrom, dto)
    church = STORE.setting("교회명")
    weeks = {}
    for t in trans:
        dt = _parse(t["날짜"])
        if not dt:
            continue
        sunday = dt - timedelta(days=(dt.weekday() + 1) % 7)
        k = sunday.isoformat()
        weeks.setdefault(k, {"수입": 0, "지출": 0})
        weeks[k][t["구분"]] += t["금액"]
    wb = Workbook()
    ws = wb.active
    ws.title = "주일통계서"
    sh = Sheet(ws, 6)
    sh.widths([12, 12, 15, 15, 15, 16])
    sh.title(f"{church} 주일통계서", f"[{book['장부명']}]  {dfrom} ~ {dto}")
    sh.sign_box()
    sh.head(["주일", "주차", "수입", "지출", "수지차", "누계잔액"])
    bal = carry
    sh.row(["이월", "", "", "", "", bal], [None, "c", "n", "n", "n", "n"], fill=LIGHT, bold=True)
    tin = tout = 0
    for k in sorted(weeks):
        v = weeks[k]
        bal += v["수입"] - v["지출"]
        tin += v["수입"]
        tout += v["지출"]
        sh.row([k, week_label(k), v["수입"], v["지출"], v["수입"] - v["지출"], bal],
               ["c", "c", "n", "n", "n", "n"])
    sh.row(["합계", "", tin, tout, tin - tout, bal],
           [None, None, "n", "n", "n", "n"], fill=LIGHT, bold=True)
    sh.footer()
    return _save(wb, f"주일통계서_{book['장부명']}")


def rpt_expense_detail(p):
    """재정부 지출내역 보고서: 관별 그룹 지출 상세"""
    yno = str(p["book"])
    book = STORE.book(yno)
    dfrom = p.get("from") or str(book["시작일"])
    dto = p.get("to") or str(book["종료일"])
    _, trans = _book_trans(yno, dfrom, dto)
    church = STORE.setting("교회명")
    outs = [t for t in trans if t["구분"] == "지출"]
    wb = Workbook()
    ws = wb.active
    ws.title = "지출내역"
    sh = Sheet(ws, 6)
    sh.widths([12, 22, 34, 15, 10, 14])
    sh.title(f"{church} 재정부 지출내역 보고서", f"[{book['장부명']}]  {dfrom} ~ {dto}")
    sh.sign_box()
    by_gwan = {}
    for t in outs:
        by_gwan.setdefault(t["관"] or "(없음)", []).append(t)
    total = 0
    for gwan in sorted(by_gwan):
        rows = by_gwan[gwan]
        sub = sum(t["금액"] for t in rows)
        total += sub
        sh.head([f"{gwan}", "항목(목)", "내역", "금액", "날짜", "주차"])
        for t in sorted(rows, key=lambda x: str(x["날짜"])):
            sh.row(["", t["목"], t["내역"], t["금액"], str(t["날짜"])[5:], week_label(t["날짜"])],
                   [None, None, None, "n", "c", "c"])
        sh.row([f"{gwan} 소계", "", "", sub, "", ""], [None, None, None, "n", None, None],
               fill=LIGHT, bold=True)
        sh.r += 1
    sh.row(["지출 총계", "", "", total, "", ""], [None, None, None, "n", None, None],
           fill="D8E4F0", bold=True)
    sh.footer()
    return _save(wb, f"지출내역_{book['장부명']}")


def rpt_sunday_donors(p):
    """주일헌금자명단: 해당 주(일~토) 수입 명단"""
    yno = str(p["book"])
    book = STORE.book(yno)
    base = _parse(p.get("date")) or date.today()
    sunday = base - timedelta(days=(base.weekday() + 1) % 7)
    dfrom, dto = sunday.isoformat(), (sunday + timedelta(days=6)).isoformat()
    _, trans = _book_trans(yno, dfrom, dto)
    church = STORE.setting("교회명")
    ins = [t for t in trans if t["구분"] == "수입"]
    wb = Workbook()
    ws = wb.active
    ws.title = "헌금자명단"
    sh = Sheet(ws, 5)
    sh.widths([22, 14, 12, 15, 20])
    sh.title(f"{church} 주일 헌금자 명단",
             f"[{book['장부명']}]  {sunday.year}년 {week_label(sunday)} ({dfrom} ~ {dto})")
    sh.sign_box()
    by_acc = {}
    for t in ins:
        by_acc.setdefault((t["관"], t["목"]), []).append(t)
    total = 0
    for (gwan, mok) in sorted(by_acc):
        rows = by_acc[(gwan, mok)]
        sub = sum(t["금액"] for t in rows)
        total += sub
        sh.head([f"{gwan} · {mok}", "성명/내역", "교인번호", "금액", "비고"])
        for t in rows:
            name = STORE.member_name(t["교인번호"]) or t["내역"]
            sh.row(["", name, t["교인번호"], t["금액"], t["비고"] or ""],
                   [None, None, "c", "n", None])
        sh.row([f"소계 ({len(rows)}건)", "", "", sub, ""], [None, None, None, "n", None],
               fill=LIGHT, bold=True)
        sh.r += 1
    sh.row(["수입 총계", "", "", total, ""], [None, None, None, "n", None], fill="D8E4F0", bold=True)
    sh.footer()
    return _save(wb, f"주일헌금자명단_{dfrom}")


def rpt_history_log(p):
    """경력변경일지"""
    dfrom, dto = p.get("from") or "1900-01-01", p.get("to") or "2999-12-31"
    gubun = p.get("gubun", "")
    church = STORE.setting("교회명")
    rows = [r for r in STORE.data["이력"]
            if dfrom <= str(r["일자"]) <= dto and (not gubun or r["구분"] == gubun)]
    wb = Workbook()
    ws = wb.active
    ws.title = "경력변경일지"
    sh = Sheet(ws, 5)
    sh.widths([12, 12, 16, 34, 30])
    sh.title(f"{church} 경력변경일지", f"{dfrom} ~ {dto}  {gubun or '전체'} · {len(rows)}건")
    sh.head(["일자", "성명", "구분", "내용", "비고"])
    for r in sorted(rows, key=lambda x: str(x["일자"])):
        sh.row([str(r["일자"]), STORE.member_name(r["교인번호"]) or r["교인번호"],
                r["구분"], r["내용"], r["비고"]], ["c", None, "c", None, None])
    sh.footer()
    return _save(wb, "경력변경일지")


def rpt_personal_card(p):
    """개인경력카드: 기본정보 + 경력이력 + 심방 + 연도별 출석"""
    code = p["code"]
    m = next((x for x in STORE.data["교인"] if x["교인번호"] == code), None)
    if not m:
        raise ValueError("교인을 찾을 수 없습니다")
    church = STORE.setting("교회명")
    wb = Workbook()
    ws = wb.active
    ws.title = "개인경력카드"
    sh = Sheet(ws, 4)
    sh.widths([14, 26, 14, 26])
    sh.title(f"개인 경력 카드", f"{church} · {m['성명']} ({code})")
    pairs = [("성명", m["성명"], "교인번호", code),
             ("직분", m["직분"], "신급", m["신급"]),
             ("등록일", str(m["등록일"]), "인도자", m["인도자"]),
             ("생일", str(m["생일"]), "연락처", m["휴대폰"])]
    for a, b, c, dd in pairs:
        sh.row([a, b, c, dd], ["c", None, "c", None], fill=GRAY if a == "성명" else None)
    sh.r += 1
    hist = sorted([r for r in STORE.data["이력"] if r["교인번호"] == code], key=lambda x: str(x["일자"]))
    sh.head(["일자", "구분", "내용", "비고"])
    for r in hist:
        sh.row([str(r["일자"]), r["구분"], r["내용"], r["비고"]], ["c", "c", None, None])
    if not hist:
        sh.row(["(경력 기록 없음)", "", "", ""])
    sh.r += 1
    visits = sorted([r for r in STORE.data["심방"] if r["교인번호"] == code], key=lambda x: str(x["심방일"]))
    sh.head(["심방일", "제목", "예배내용", "비고"])
    for r in visits[-20:]:
        sh.row([str(r["심방일"]), r["제목"], str(r["예배내용"])[:60], str(r["비고"])[:40]],
               ["c", None, None, None])
    if not visits:
        sh.row(["(심방 기록 없음)", "", "", ""])
    sh.r += 1
    att = sorted([r for r in STORE.data["출결"] if r["교인번호"] == code], key=lambda x: int(x["연도"] or 0))
    sh.head(["연도", "출석계", "연도", "출석계"])
    for i in range(0, len(att), 2):
        a = att[i]
        b = att[i + 1] if i + 1 < len(att) else None
        sh.row([a["연도"], int(a["출석계"] or 0), b["연도"] if b else "", int(b["출석계"] or 0) if b else ""],
               ["c", "n", "c", "n"])
    sh.footer()
    return _save(wb, f"개인경력카드_{m['성명']}")


def rpt_member_card(p):
    """교적카드 (개인 전체 정보)"""
    code = p["code"]
    m = next((x for x in STORE.data["교인"] if x["교인번호"] == code), None)
    if not m:
        raise ValueError("교인을 찾을 수 없습니다")
    church = STORE.setting("교회명")
    wb = Workbook()
    ws = wb.active
    ws.title = "교적카드"
    sh = Sheet(ws, 4)
    sh.widths([15, 30, 15, 30])
    sh.title("교 적 카 드", f"{church} · {m['성명']} ({code})")
    sections = [
        ("기본", [("성명", "성명"), ("가족관계", "가족관계"), ("재적구분", "재적구분"), ("구역번호", "구역번호"),
                ("등록일", "등록일"), ("인도자", "인도자"), ("성별", "성별"), ("생일", "생일"),
                ("결혼기념일", "결혼기념일"), ("본적", "본적")]),
        ("연락처", [("휴대폰", "휴대폰"), ("이메일", "이메일"), ("주소", "주소"), ("자택전화", "자택전화"),
                 ("직장명", "직장명"), ("직장전화", "직장전화")]),
        ("신앙", [("직분", "직분"), ("임직일", "임직일"), ("신급", "신급"), ("신급일", "신급일"),
                ("학력", "학력"), ("출신학교", "출신학교"), ("직업", "직업"), ("전공", "전공")]),
        ("소속·봉사", [("소속기관", "소속기관"), ("기관직책", "기관직책"), ("봉사부서1", "봉사부서1"),
                   ("부서직책1", "부서직책1"), ("봉사부서2", "봉사부서2"), ("봉사부서3", "봉사부서3")]),
        ("교육", [("교육과정1", "교육과정1"), ("교육과정2", "교육과정2"), ("교육과정3", "교육과정3")]),
    ]
    for sec, fields in sections:
        ws.merge_cells(start_row=sh.r, start_column=1, end_row=sh.r, end_column=4)
        c = ws.cell(row=sh.r, column=1, value=f"◈ {sec}")
        c.font = F_BOLD
        c.fill = FILL_SUM
        c.border = BORDER
        sh.r += 1
        for i in range(0, len(fields), 2):
            f1 = fields[i]
            f2 = fields[i + 1] if i + 1 < len(fields) else None
            sh.row([f1[0], str(m.get(f1[1], "")),
                    f2[0] if f2 else "", str(m.get(f2[1], "")) if f2 else ""],
                   ["c", None, "c", None])
    sh.footer()
    return _save(wb, f"교적카드_{m['성명']}")


def rpt_family_card(p):
    """가족카드"""
    fcode = str(p["fcode"])
    fam = next((f for f in STORE.data["가족"] if str(f["가족번호"]) == fcode), None)
    if not fam:
        raise ValueError("가족을 찾을 수 없습니다")
    church = STORE.setting("교회명")
    members = [m for m in STORE.data["교인"] if m["가족번호"] == fcode]
    head = next((m for m in members if m["가족관계"] == "본인"), members[0] if members else {})
    wb = Workbook()
    ws = wb.active
    ws.title = "가족카드"
    sh = Sheet(ws, 7)
    sh.widths([10, 10, 8, 12, 12, 12, 16])
    sh.title("가 족 카 드", f"{church} · {fam['대표성도']} 가정 ({fcode})")
    sh.row(["주소", head.get("주소", ""), "", "", "", "전화", head.get("휴대폰", "")],
           ["c", None, None, None, None, "c", None], fill=GRAY)
    sh.r += 1
    sh.head(["교인번호", "성명", "관계", "생일", "직분", "신급", "휴대폰"])
    for m in sorted(members, key=lambda x: x["교인번호"]):
        sh.row([m["교인번호"], m["성명"], m["가족관계"], str(m["생일"]), m["직분"], m["신급"], m["휴대폰"]],
               ["c", None, "c", "c", "c", "c", None])
    sh.footer()
    return _save(wb, f"가족카드_{fam['대표성도']}")


def rpt_absentees(p):
    """결석자명부: 최근 N주 연속 결석"""
    year = int(p.get("year") or date.today().year)
    upto = int(p.get("upto") or 0)
    n = int(p.get("n") or 4)
    church = STORE.setting("교회명")
    att = {r["교인번호"]: r for r in STORE.data["출결"] if int(r["연도"] or 0) == year}
    if not upto:
        upto = 0
        for r in att.values():
            for w in range(53, 0, -1):
                if str(r.get(f"주{w}", "")).strip():
                    upto = max(upto, w)
                    break
        upto = upto or 1
    weeks = list(range(max(1, upto - n + 1), upto + 1))
    rows = []
    for m in STORE.data["교인"]:
        if not _is_active(m):
            continue
        r = att.get(m["교인번호"])
        absent = all(not str(r.get(f"주{w}", "")).strip() for w in weeks) if r else True
        if absent:
            last = ""
            if r:
                for w in range(upto, 0, -1):
                    if str(r.get(f"주{w}", "")).strip():
                        last = f"{w}주"
                        break
            rows.append((m, last))
    wb = Workbook()
    ws = wb.active
    ws.title = "결석자명부"
    sh = Sheet(ws, 7)
    sh.widths([9, 10, 10, 12, 15, 12, 26])
    sh.title(f"{church} 결석자 명부",
             f"{year}년 {weeks[0]}주 ~ {weeks[-1]}주 ({n}주 연속 결석) · {len(rows)}명")
    sh.head(["교인번호", "성명", "직분", "구역", "휴대폰", "최근출석", "주소"])
    for m, last in sorted(rows, key=lambda x: x[0]["교인번호"]):
        area = next((f"{a['교구']}/{a['구역']}" for a in STORE.data["구역"]
                     if str(a["구역번호"]) == str(m["구역번호"])), "")
        sh.row([m["교인번호"], m["성명"], m["직분"], area, m["휴대폰"], last or "-", m["주소"]],
               ["c", None, "c", None, None, "c", None])
    sh.footer()
    return _save(wb, f"결석자명부_{year}년")


def rpt_leaders(p):
    """순위별 인도자명부"""
    church = STORE.setting("교회명")
    by_leader = {}
    for m in STORE.data["교인"]:
        ld = str(m["인도자"]).strip()
        if ld and ld not in ("자진", "-"):
            by_leader.setdefault(ld, []).append(m)
    wb = Workbook()
    ws = wb.active
    ws.title = "인도자명부"
    sh = Sheet(ws, 4)
    sh.widths([8, 14, 10, 60])
    sh.title(f"{church} 순위별 인도자 명부", f"{len(by_leader)}명")
    sh.head(["순위", "인도자", "인도인원", "인도한 교인"])
    for i, (ld, lst) in enumerate(sorted(by_leader.items(), key=lambda kv: -len(kv[1])), 1):
        names = ", ".join(f"{x['성명']}({str(x['등록일'])[:4]})" for x in
                          sorted(lst, key=lambda x: str(x["등록일"])))
        sh.row([i, ld, len(lst), names], ["c", None, "n", None])
    sh.footer()
    return _save(wb, "인도자명부")


def rpt_codes(p):
    """기초자료(기초코드) 출력"""
    church = STORE.setting("교회명")
    wb = Workbook()
    ws = wb.active
    ws.title = "기초코드"
    sh = Sheet(ws, 4)
    sh.widths([14, 8, 26, 24])
    sh.title(f"{church} 기초코드 목록", date.today().isoformat())
    cur = None
    for r in sorted(STORE.data["기초코드"], key=lambda x: (int(x["분류번호"] or 0), int(x["코드"] or 0))):
        if r["분류명"] != cur:
            cur = r["분류명"]
            sh.head([f"{r['분류번호']}. {cur}", "코드", "내용", "비고"])
        sh.row(["", r["코드"], r["내용"], r["비고"]], [None, "c", None, None])
    sh.footer()
    return _save(wb, "기초코드목록")


def rpt_schedule(p):
    """월간일정표: 행사연혁 + 생일 + 결혼기념일"""
    year = int(p.get("year") or date.today().year)
    month = int(p.get("month") or date.today().month)
    church = STORE.setting("교회명")
    pre = f"{year}-{month:02d}"
    items = []
    for r in STORE.data["행사연혁"]:
        if str(r["일자"])[:7] == pre:
            items.append((str(r["일자"]), "행사", r["내용"], r["요약"]))
    for m in STORE.data["교인"]:
        if not _is_active(m):
            continue
        b = str(m["생일"])
        if len(b) == 10 and int(b[5:7]) == month:
            items.append((f"{pre}-{b[8:10]}", "생일", f"{m['성명']} ({m['직분'] or '성도'})", ""))
        w = str(m["결혼기념일"])
        if len(w) == 10 and int(w[5:7]) == month:
            items.append((f"{pre}-{w[8:10]}", "결혼기념일", m["성명"], ""))
    wb = Workbook()
    ws = wb.active
    ws.title = f"{month}월"
    sh = Sheet(ws, 4)
    sh.widths([12, 12, 40, 30])
    sh.title(f"{church} {year}년 {month}월 일정표", f"{len(items)}건")
    sh.head(["날짜", "구분", "내용", "비고"])
    for d0, kind, cont, memo in sorted(items):
        sh.row([d0, kind, cont, memo], ["c", "c", None, None])
    if not items:
        sh.row(["(일정 없음)", "", "", ""])
    sh.footer()
    return _save(wb, f"일정표_{year}년{month}월")


REPORTS = {
    "cashbook": rpt_cashbook,
    "ledger": rpt_ledger,
    "summary": rpt_summary,
    "budget": rpt_budget,
    "yoy": rpt_yoy,
    "personal": rpt_personal,
    "receipt": rpt_receipt,
    "members": rpt_members,
    "families": rpt_families,
    "areas": rpt_areas,
    "birthdays": rpt_birthdays,
    "newcomers": rpt_newcomers,
    "attendance": rpt_attendance,
    "visits": rpt_visits,
    "equipment": rpt_equipment,
    "sunday_stats": rpt_sunday_stats,
    "expense_detail": rpt_expense_detail,
    "sunday_donors": rpt_sunday_donors,
    "history_log": rpt_history_log,
    "personal_card": rpt_personal_card,
    "member_card": rpt_member_card,
    "family_card": rpt_family_card,
    "absentees": rpt_absentees,
    "leaders": rpt_leaders,
    "codes": rpt_codes,
    "schedule": rpt_schedule,
}


def generate(rtype, params):
    if rtype not in REPORTS:
        raise ValueError(f"알 수 없는 보고서 유형: {rtype}")
    return REPORTS[rtype](params)
