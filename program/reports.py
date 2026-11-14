# -*- coding: utf-8 -*-
"""엑셀 보고서: 모든 출력물은 보고서/ 폴더에 A4 인쇄 설정이 된 xlsx로 저장된다."""
import os, json, threading
from datetime import date, datetime, timedelta
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties

import store
from store import STORE, REPORT_DIR, is_active, to_int
import util
import finance


class ReportError(ValueError):
    pass


NAVY = "1F3A5F"
LIGHT = "EEF2F8"
GRAY = "F5F5F5"
SUBTOTAL = "D8E4F0"
FONT = "맑은 고딕"

F_TITLE = Font(name=FONT, size=16, bold=True, color=NAVY)
F_SUB = Font(name=FONT, size=10, color="555555")
F_HEAD = Font(name=FONT, size=10, bold=True, color="FFFFFF")
F_BODY = Font(name=FONT, size=10)
F_BOLD = Font(name=FONT, size=10, bold=True)
FILL_HEAD = PatternFill("solid", fgColor=NAVY)
FILL_SUM = PatternFill("solid", fgColor=LIGHT)
thin = Side(style="thin", color="A6A6A6")
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center")
LEFT_WRAP = Alignment(horizontal="left", vertical="center", wrap_text=True)
RIGHT = Alignment(horizontal="right", vertical="center")

# 보고서 종류 → 권한 계열 (fin 재정 / mem 교적 / pastoral 심방·기도 / settings 비품)
CATEGORY = {
    "cashbook": "fin", "ledger": "fin", "summary": "fin", "budget": "fin", "budget_list": "fin",
    "yoy": "fin", "personal": "fin", "receipt": "fin", "sunday_stats": "fin", "expense_detail": "fin",
    "sunday_donors": "fin", "balance": "fin",
    "members": "mem", "families": "mem", "areas": "mem", "birthdays": "mem", "newcomers": "mem",
    "attendance": "mem", "attendance_card": "mem", "absentees": "mem", "leaders": "mem", "codes": "mem",
    "schedule": "mem", "member_card": "mem", "family_card": "mem", "history_log": "mem", "labels": "mem",
    "export_members": "mem",
    "visits": "pastoral", "visit_card": "pastoral", "personal_card": "pastoral",
    "equipment": "settings",
}
_INDEX_LOCK = threading.Lock()


def _index_path():
    return os.path.join(REPORT_DIR, ".보고서목록.json")


def _load_index():
    try:
        with open(_index_path(), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def type_of_file(fname):
    return _load_index().get(fname)


def _register(fname, rtype):
    with _INDEX_LOCK:
        idx = _load_index()
        idx[fname] = rtype
        existing = set(os.listdir(REPORT_DIR))
        idx = {k: v for k, v in idx.items() if k in existing}
        with open(_index_path(), "w", encoding="utf-8") as f:
            json.dump(idx, f, ensure_ascii=False)


_CUR = threading.local()


def _save(wb, name):
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = f"{util.safe_name(name)}_{ts}"
    fname = base + ".xlsx"
    i = 2
    while os.path.exists(os.path.join(REPORT_DIR, fname)):
        fname = f"{base}_{i}.xlsx"
        i += 1
    os.makedirs(REPORT_DIR, exist_ok=True)
    wb.save(os.path.join(REPORT_DIR, fname))
    _register(fname, getattr(_CUR, "rtype", None))
    return fname


def church():
    return STORE.setting("교회명", "")


def sign_labels():
    raw = STORE.setting("결재란", "담당,회계,감사,담임목사")
    labs = [x.strip() for x in str(raw).replace("/", ",").split(",") if x.strip()]
    return labs[:6] or ["담당", "회계", "감사", "담임목사"]


def money(cell):
    cell.number_format = "#,##0;[Red]-#,##0"
    cell.alignment = RIGHT
    return cell


class Sheet:
    """보고서 시트 작성 도우미 (A4 인쇄 설정 포함)"""

    def __init__(self, ws, ncols):
        self.ws = ws
        self.ncols = ncols
        self.r = 1
        self.colw = {}
        self.head_row = None

    def widths(self, lst):
        for i, w in enumerate(lst, 1):
            self.ws.column_dimensions[get_column_letter(i)].width = w
            self.colw[i] = w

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

    def sign_box(self):
        """오른쪽 위 결재란 (설정 → 교회정보 → 결재란에서 직함 변경)"""
        labels = sign_labels()
        ws = self.ws
        n = len(labels)
        c0 = self.ncols - n + 1
        if c0 < 2:
            return
        top = self.r
        cap = ws.cell(row=top, column=c0 - 1, value="결\n재")
        cap.font = Font(name=FONT, size=9, bold=True)
        cap.alignment = CENTER
        ws.merge_cells(start_row=top, start_column=c0 - 1, end_row=top + 1, end_column=c0 - 1)
        for rr in (top, top + 1):
            ws.cell(row=rr, column=c0 - 1).border = BORDER
        for i, lab in enumerate(labels):
            c = ws.cell(row=top, column=c0 + i, value=lab)
            c.font = Font(name=FONT, size=9)
            c.alignment = CENTER
            c.border = BORDER
            c.fill = PatternFill("solid", fgColor=GRAY)
            ws.cell(row=top + 1, column=c0 + i).border = BORDER
        ws.row_dimensions[top + 1].height = 38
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
        if self.head_row is None:
            self.head_row = self.r
        self.r += 1

    def row(self, values, formats=None, fill=None, bold=False):
        ws = self.ws
        tall = 1
        for i, v in enumerate(values, 1):
            if v == "":
                v = None
            c = ws.cell(row=self.r, column=i, value=v)
            c.font = F_BOLD if bold else F_BODY
            c.border = BORDER
            fmt = formats[i - 1] if formats and i <= len(formats) else None
            if fmt == "n":
                money(c)
            elif fmt == "c":
                c.alignment = CENTER
            else:
                w = self.colw.get(i, 10)
                if isinstance(v, str) and (len(v) * 1.9 > w or "\n" in v):
                    c.alignment = LEFT_WRAP
                    tall = max(tall, min(8, int(len(v) * 1.9 / max(w, 1)) + 1 + v.count("\n")))
                else:
                    c.alignment = LEFT
            if fill:
                c.fill = PatternFill("solid", fgColor=fill)
        if tall > 1:
            ws.row_dimensions[self.r].height = 15 * tall
        self.r += 1

    def section(self, text):
        ws = self.ws
        ws.merge_cells(start_row=self.r, start_column=1, end_row=self.r, end_column=self.ncols)
        c = ws.cell(row=self.r, column=1, value=text)
        c.font = F_BOLD
        c.fill = FILL_SUM
        c.border = BORDER
        self.r += 1

    def footer(self, landscape=None):
        ws = self.ws
        self.r += 1
        ws.merge_cells(start_row=self.r, start_column=1, end_row=self.r, end_column=self.ncols)
        c = ws.cell(row=self.r, column=1, value=f"{church()} · 출력일 {datetime.now().strftime('%Y-%m-%d %H:%M')}")
        c.font = F_SUB
        c.alignment = CENTER
        page_setup(ws, self.ncols, sum(self.colw.values()) if self.colw else 80, landscape,
                   f"{self.head_row}:{self.head_row}" if self.head_row else None)


def page_setup(ws, ncols, width_sum, landscape=None, title_rows=None):
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    if landscape is None:
        landscape = width_sum > 105
    ws.page_setup.orientation = "landscape" if landscape else "portrait"
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.page_margins.left = ws.page_margins.right = 0.45
    ws.page_margins.top = 0.55
    ws.page_margins.bottom = 0.6
    ws.print_options.horizontalCentered = True
    if title_rows:
        ws.print_title_rows = title_rows
    ws.oddFooter.center.text = "&P / &N 쪽"
    ws.oddFooter.center.size = 8


# ================= 공통 =================
def _book(p, key="book"):
    yno = str(p.get(key) or "")
    b = STORE.book(yno)
    if not b:
        raise ReportError("장부를 선택하세요")
    return yno, b


def _dates(p, book=None, need=False):
    dfrom = p.get("from") or None
    dto = p.get("to") or None
    if book is not None:
        dfrom = dfrom or str(book["시작일"])
        dto = dto or str(book["종료일"])
    for v, lab in ((dfrom, "시작일"), (dto, "종료일")):
        if (need or v) and not util.is_iso(v):
            raise ReportError(f"{lab}을 올바르게 입력하세요")
    if dfrom and dto and dfrom > dto:
        raise ReportError("시작일이 종료일보다 늦습니다")
    return dfrom, dto


def week_label(d):
    return util.month_week_label(d)


def _acc(t):
    return "/".join(x for x in (t["관"], t["항"], t["목"]) if x)


def _name(code, fallback=""):
    if not code:
        return fallback
    n = STORE.member_name(code)
    return n or (fallback or f"(삭제된 교인 {code})")


def _area(ano):
    a = next((x for x in STORE.data["구역"] if str(x["구역번호"]) == str(ano)), None)
    return f"{a['교구']}/{a['구역']}" if a else ""


def _persons():
    return [m for m in STORE.data["교인"] if m["재적구분"] not in ("단체", "과거교인")]


# ================= 재정 =================
def rpt_cashbook(p):
    """출납보고서 (일·주·월·연·기간)"""
    yno, book = _book(p)
    dfrom, dto = _dates(p, book)
    carry, trans = finance.split_period(yno, dfrom, dto)
    label = p.get("label") or f"{dfrom} ~ {dto}"
    kind = p.get("kind") or "기간별"
    wb = Workbook()
    ws = wb.active
    ws.title = "출납보고서"
    sh = Sheet(ws, 7)
    sh.widths([11, 9, 28, 14, 14, 26, 10])
    sh.title(f"{church()} {kind} 출납 보고서", f"[{book['장부명']}]  {label}")
    sh.sign_box()
    sh.head(["날짜", "주차", "내역", "수입금액", "지출금액", "계정과목", "유형"])
    F = ["c", "c", None, "n", "n", None, "c"]
    sh.row(["", "", "이월잔액", carry, "", "", ""], F, fill=LIGHT, bold=True)
    tin = tout = 0
    for t in trans:
        vin = t["금액"] if t["구분"] == "수입" else ""
        vout = t["금액"] if t["구분"] == "지출" else ""
        tin += vin or 0
        tout += vout or 0
        name = t["내역"] or (_name(t["교인번호"]) if t["교인번호"] else "")
        sh.row([t["날짜"], week_label(t["날짜"]), name, vin, vout, _acc(t), t["유형"]], F)
    sh.row(["", "", "합계", tin, tout, "", ""], F, fill=LIGHT, bold=True)
    sh.row(["", "", "잔고 (이월+수입-지출)", carry + tin - tout, "", "", ""], F, fill=SUBTOTAL, bold=True)
    sh.footer()
    return _save(wb, f"{kind}출납보고서_{book['장부명']}_{label}")


def rpt_summary(p):
    """계표 (일·주·월·연·기간) — 계정별 집계, 수입부·지출부·잔고"""
    yno, book = _book(p)
    dfrom, dto = _dates(p, book)
    level = p.get("level") or "목"
    agg = finance.aggregate(yno, dfrom, dto, level)
    label = p.get("label") or f"{dfrom} ~ {dto}"
    wb = Workbook()
    ws = wb.active
    ws.title = "계표"
    sh = Sheet(ws, 6)
    sh.widths([20, 10, 24, 15, 15, 10])
    sh.title(f"{church()} {p.get('title') or '수입·지출 계표'}", f"[{book['장부명']}]  {label}")
    sh.sign_box()
    for g in ("수입", "지출"):
        rows = [r for r in agg[g] if r["금액"] or r["예산"]]
        total = sum(r["금액"] for r in rows)
        sh.head([f"{g}부 · 관", "항", "목", "예산액", f"{g}금액", "구성비"])
        F = [None, "c", None, "n", "n", "c"]
        groups = {}
        for r in rows:
            groups.setdefault(r["관"], []).append(r)
        for gwan, lst in groups.items():
            for r in lst:
                sh.row([gwan, r["항"], r["목"], r["예산"] or "", r["금액"],
                        f"{r['금액'] / total * 100:.1f}%" if total else "-"], F)
            if level == "목" and len(lst) > 1:
                gs, gb = sum(x["금액"] for x in lst), sum(x["예산"] for x in lst)
                sh.row([f"{gwan} 소계", "", "", gb or "", gs, f"{gs / total * 100:.1f}%" if total else "-"],
                       F, fill=LIGHT, bold=True)
        sh.row([f"{g} 총계", "", "", sum(r["예산"] for r in rows) or "", total, "100%" if total else "-"],
               F, fill=SUBTOTAL, bold=True)
        sh.r += 1
    sh.head(["구분", "", "", "", "금액", ""])
    F = [None, None, None, None, "n", None]
    sh.row(["전기 이월잔액", "", "", "", agg["이월"], ""], F, bold=True)
    sh.row(["수입 총계", "", "", "", agg["수입계"], ""], F, bold=True)
    sh.row(["지출 총계", "", "", "", agg["지출계"], ""], F, bold=True)
    sh.row(["잔고", "", "", "", agg["잔액"], ""], F, fill=SUBTOTAL, bold=True)
    sh.footer()
    return _save(wb, f"계표_{book['장부명']}_{label}")


def rpt_balance(p):
    """수지보고서 — 관별 수입·지출을 나란히, 전기잔고와 차기잔고"""
    yno, book = _book(p)
    dfrom, dto = _dates(p, book)
    agg = finance.aggregate(yno, dfrom, dto, "관")
    ins = [r for r in agg["수입"] if r["금액"]]
    outs = [r for r in agg["지출"] if r["금액"]]
    wb = Workbook()
    ws = wb.active
    ws.title = "수지보고서"
    sh = Sheet(ws, 4)
    sh.widths([24, 16, 24, 16])
    sh.title(f"{church()} 수지 보고서", f"[{book['장부명']}]  {dfrom} ~ {dto}")
    sh.sign_box()
    sh.head(["수입 (관)", "금액", "지출 (관)", "금액"])
    F = [None, "n", None, "n"]
    sh.row(["전기 이월잔액", agg["이월"], "", ""], F, fill=LIGHT, bold=True)
    for i in range(max(len(ins), len(outs))):
        a = ins[i] if i < len(ins) else None
        b = outs[i] if i < len(outs) else None
        sh.row([a["관"] if a else "", a["금액"] if a else "", b["관"] if b else "", b["금액"] if b else ""], F)
    sh.row(["수입 합계", agg["수입계"], "지출 합계", agg["지출계"]], F, fill=LIGHT, bold=True)
    sh.row(["수입 총계 (이월 포함)", agg["이월"] + agg["수입계"], "차기 이월잔액", agg["잔액"]], F,
           fill=SUBTOTAL, bold=True)
    sh.footer()
    return _save(wb, f"수지보고서_{book['장부명']}")


def rpt_budget(p):
    """예산대비 보고서 (수입 / 지출 / 전체)"""
    yno, book = _book(p)
    gubun = p.get("gubun") or "전체"
    dto = p.get("to") or str(book["종료일"])
    level = p.get("level") or "목"
    agg = finance.aggregate(yno, None, dto, level)
    wb = Workbook()
    ws = wb.active
    ws.title = "예산대비"
    sh = Sheet(ws, 8)
    sh.widths([7, 18, 10, 22, 15, 15, 15, 9])
    sh.title(f"{church()} 예산대비 {gubun if gubun != '전체' else '수입·지출'} 보고서",
             f"[{book['장부명']}]  {book['시작일']} ~ {dto}")
    sh.sign_box()
    for g in (["수입", "지출"] if gubun == "전체" else [gubun]):
        sh.head(["구분", "관", "항", "목", "예산액", "수입액" if g == "수입" else "지출액",
                 "미실적액" if g == "수입" else "미집행액", "실적률" if g == "수입" else "집행률"])
        F = ["c", None, "c", None, "n", "n", "n", "c"]
        tb = ta = 0
        for r in agg[g]:
            if not r["예산"] and not r["금액"]:
                continue
            tb += r["예산"]
            ta += r["금액"]
            sh.row([g, r["관"], r["항"], r["목"], r["예산"], r["금액"], r["예산"] - r["금액"],
                    f"{r['금액'] / r['예산'] * 100:.1f}%" if r["예산"] else "-"], F)
        sh.row([g + " 계", "", "", "", tb, ta, tb - ta, f"{ta / tb * 100:.1f}%" if tb else "-"],
               F, fill=LIGHT, bold=True)
        sh.r += 1
    sh.footer()
    return _save(wb, f"예산대비_{book['장부명']}")


def rpt_budget_list(p):
    """예산내역 — 수입지부 / 지출지부 예산표"""
    yno, book = _book(p)
    level = p.get("level") or "목"
    agg = finance.aggregate(yno, None, None, level)
    wb = Workbook()
    ws = wb.active
    ws.title = "예산내역"
    sh = Sheet(ws, 5)
    sh.widths([10, 20, 10, 24, 16])
    sh.title(f"{church()} {book['장부명']} 예산서", f"{book['시작일']} ~ {book['종료일']}")
    sh.sign_box()
    for g in ("수입", "지출"):
        sh.head([f"{g}지부", "관", "항", "목", "예산액"])
        F = ["c", None, "c", None, "n"]
        groups = {}
        for r in agg[g]:
            groups.setdefault(r["관"], []).append(r)
        total = 0
        for gwan, lst in groups.items():
            for r in lst:
                sh.row([r["계정코드"], gwan, r["항"], r["목"], r["예산"] or ""], F)
            s = sum(r["예산"] for r in lst)
            total += s
            if level == "목" and len(lst) > 1:
                sh.row(["", f"{gwan} 계", "", "", s], F, fill=LIGHT, bold=True)
        sh.row(["", f"{g} 총계", "", "", total], F, fill=SUBTOTAL, bold=True)
        sh.r += 1
    sh.footer()
    return _save(wb, f"예산내역_{book['장부명']}")


def rpt_yoy(p):
    """전년대비 보고서 (같은 기간 비교)"""
    yno, book = _book(p)
    dfrom, dto = _dates(p)
    res = finance.yoy(yno, p.get("prev"), dfrom, dto, p.get("level") or "목")
    b1, b0 = res["장부"], res["전년장부"]
    gubun = p.get("gubun") or "전체"
    wb = Workbook()
    ws = wb.active
    ws.title = "전년대비"
    sh = Sheet(ws, 7)
    sh.widths([18, 9, 22, 15, 15, 15, 10])
    period = f"{dfrom or b1['시작일']} ~ {dto or b1['종료일']}"
    sh.title(f"{church()} 전년대비 {gubun if gubun != '전체' else '수입·지출'} 보고서",
             f"금년 [{b1['장부명']}] / 전년 [{b0['장부명']}] · 기간 {period}")
    sh.sign_box()
    for g in (["수입", "지출"] if gubun == "전체" else [gubun]):
        sh.head([f"{g} · 관", "항", "목", f"전년({b0['연도']})", f"금년({b1['연도']})", "증감", "달성률"])
        F = [None, "c", None, "n", "n", "n", "c"]
        s0 = s1 = 0
        for r in res[g]:
            v0, v1 = r["전년"], r["금액"]
            if not v0 and not v1:
                continue
            s0 += v0
            s1 += v1
            sh.row([r["관"], r["항"], r["목"], v0, v1, v1 - v0, f"{v1 / v0 * 100:.1f}%" if v0 else ("신규" if v1 else "-")], F)
        sh.row([f"{g} 계", "", "", s0, s1, s1 - s0, f"{s1 / s0 * 100:.1f}%" if s0 else "-"], F, fill=LIGHT, bold=True)
        sh.r += 1
    sh.footer()
    return _save(wb, f"전년대비_{b1['연도']}vs{b0['연도']}")


def rpt_personal(p):
    """개인별 헌금현황 — 장부 하나 또는 연도 전체(모든 장부)"""
    year = str(p.get("year") or "")
    if year:
        dfrom, dto = f"{year}-01-01", f"{year}-12-31"
        trans = [t for _, t in STORE.all_transactions()
                 if t["구분"] == "수입" and dfrom <= str(t["날짜"]) <= dto]
        title_book = f"{year}년 전체 장부"
    else:
        yno, book = _book(p)
        dfrom, dto = _dates(p, book)
        _, trans = finance.split_period(yno, dfrom, dto)
        title_book = book["장부명"]
    family = bool(p.get("family"))
    donors, gwans = {}, []
    for t in trans:
        if t["구분"] != "수입":
            continue
        code = t["교인번호"]
        if code:
            m = STORE.member(code)
            if family and m:
                key = ("F" + m["가족번호"], f"{_family_head_name(m['가족번호'])} 가정")
            else:
                key = (code, _name(code, t["내역"]))
        else:
            key = ("", "(무명·비교인 합계)")
        if t["관"] not in gwans:
            gwans.append(t["관"])
        d = donors.setdefault(key, {})
        d[t["관"]] = d.get(t["관"], 0) + t["금액"]
    wb = Workbook()
    ws = wb.active
    ws.title = "개인별헌금"
    ncols = 2 + len(gwans) + 1
    sh = Sheet(ws, ncols)
    sh.widths([10, 14] + [13] * len(gwans) + [15])
    sh.title(f"{church()} {'가정별' if family else '개인별'} 헌금현황", f"[{title_book}]  {dfrom} ~ {dto}")
    sh.sign_box()
    sh.head(["번호", "성명"] + gwans + ["합계"])
    F = ["c", None] + ["n"] * (len(gwans) + 1)
    col = {g: 0 for g in gwans}
    for (code, name), sums in sorted(donors.items(), key=lambda kv: (kv[0][0] == "", kv[0][0])):
        for g in gwans:
            col[g] += sums.get(g, 0)
        sh.row([code.lstrip("F"), name] + [sums.get(g, "") for g in gwans] + [sum(sums.values())], F)
    sh.row(["합계", ""] + [col[g] for g in gwans] + [sum(col.values())], F, fill=LIGHT, bold=True)
    sh.footer()
    return _save(wb, f"{'가정별' if family else '개인별'}헌금_{title_book}")


def _family_head_name(fcode):
    f = next((x for x in STORE.data["가족"] if str(x["가족번호"]) == fcode), None)
    if f and f.get("대표성도"):
        return f["대표성도"]
    m = next((x for x in STORE.data["교인"] if x["가족번호"] == fcode and x["가족관계"] == "본인"), None)
    return m["성명"] if m else fcode


def rpt_sunday_stats(p):
    """주일통계서 — 주차별 수입·지출·잔액"""
    yno, book = _book(p)
    dfrom, dto = _dates(p, book)
    carry, trans = finance.split_period(yno, dfrom, dto)
    weeks = {}
    for t in trans:
        s0 = util.sunday_of(t["날짜"])
        if not s0 or t["구분"] not in ("수입", "지출"):
            continue
        w = weeks.setdefault(s0.isoformat(), {"수입": 0, "지출": 0})
        w[t["구분"]] += t["금액"]
    wb = Workbook()
    ws = wb.active
    ws.title = "주일통계서"
    sh = Sheet(ws, 6)
    sh.widths([12, 12, 15, 15, 15, 16])
    sh.title(f"{church()} 주일통계서", f"[{book['장부명']}]  {dfrom} ~ {dto}")
    sh.sign_box()
    sh.head(["주일", "주차", "수입", "지출", "수지차", "누계잔액"])
    F = ["c", "c", "n", "n", "n", "n"]
    bal = carry
    sh.row(["전기 이월", "", "", "", "", bal], F, fill=LIGHT, bold=True)
    tin = tout = 0
    for k in sorted(weeks):
        v = weeks[k]
        bal += v["수입"] - v["지출"]
        tin += v["수입"]
        tout += v["지출"]
        sh.row([k, week_label(k), v["수입"], v["지출"], v["수입"] - v["지출"], bal], F)
    sh.row(["합계", "", tin, tout, tin - tout, bal], F, fill=LIGHT, bold=True)
    sh.footer()
    return _save(wb, f"주일통계서_{book['장부명']}")


def rpt_expense_detail(p):
    """재정부 지출내역 보고서 — 관별 지출 상세와 영수인 서명란"""
    yno, book = _book(p)
    dfrom, dto = _dates(p, book)
    _, trans = finance.split_period(yno, dfrom, dto)
    outs = [t for t in trans if t["구분"] == "지출"]
    wb = Workbook()
    ws = wb.active
    ws.title = "지출내역"
    sh = Sheet(ws, 6)
    sh.widths([12, 20, 34, 15, 11, 12])
    sh.title(f"{church()} 재정부 지출내역 보고서", f"[{book['장부명']}]  {dfrom} ~ {dto}")
    sh.sign_box()
    by = {}
    for t in outs:
        by.setdefault(t["관"] or "(없음)", []).append(t)
    total = 0
    for gwan in by:
        rows = by[gwan]
        sub = sum(t["금액"] for t in rows)
        total += sub
        sh.head([gwan, "항목(목)", "내역", "금액", "날짜", "영수인"])
        F = [None, None, None, "n", "c", None]
        for t in sorted(rows, key=lambda x: str(x["날짜"])):
            sh.row(["", t["목"], t["내역"], t["금액"], str(t["날짜"])[5:], ""], F)
        sh.row([f"{gwan} 소계", "", f"{len(rows)}건", sub, "", ""], F, fill=LIGHT, bold=True)
        sh.r += 1
    sh.row(["지출 총계", "", "", total, "", ""], [None, None, None, "n", None, None], fill=SUBTOTAL, bold=True)
    sh.footer()
    return _save(wb, f"지출내역_{book['장부명']}")


def rpt_sunday_donors(p):
    """주일헌금자명단 — 해당 주(일~토) 헌금 종류별 명단"""
    yno, book = _book(p)
    base = util.parse_date(p.get("date")) or date.today()
    s0, e0 = util.week_range(base)
    dfrom, dto = s0.isoformat(), e0.isoformat()
    _, trans = finance.split_period(yno, dfrom, dto)
    ins = [t for t in trans if t["구분"] == "수입"]
    wb = Workbook()
    ws = wb.active
    ws.title = "헌금자명단"
    sh = Sheet(ws, 5)
    sh.widths([22, 16, 10, 15, 18])
    sh.title(f"{church()} 주일 헌금자 명단", f"[{book['장부명']}]  {s0.year}년 {week_label(s0)} ({dfrom} ~ {dto})")
    sh.sign_box()
    by = {}
    for t in ins:
        by.setdefault((t["관"], t["목"]), []).append(t)
    total = 0
    for (gwan, mok) in sorted(by):
        rows = by[(gwan, mok)]
        sub = sum(t["금액"] for t in rows)
        total += sub
        sh.head([f"{gwan} · {mok}", "성명/내역", "구분", "금액", "비고"])
        F = [None, None, "c", "n", None]
        for t in rows:
            sh.row(["", t["내역"] or _name(t["교인번호"], "무명"), t["유형"], t["금액"], t["비고"] or ""], F)
        sh.row([f"소계 ({len(rows)}건)", "", "", sub, ""], F, fill=LIGHT, bold=True)
        sh.r += 1
    sh.row(["수입 총계", "", "", total, ""], [None, None, None, "n", None], fill=SUBTOTAL, bold=True)
    sh.footer()
    return _save(wb, f"주일헌금자명단_{dfrom}")


def rpt_ledger(p):
    """금전출납부 — 누계 잔액 포함"""
    yno, book = _book(p)
    dfrom, dto = _dates(p, book)
    carry, trans = finance.split_period(yno, dfrom, dto)
    wb = Workbook()
    ws = wb.active
    ws.title = "금전출납부"
    sh = Sheet(ws, 8)
    sh.widths([7, 11, 26, 28, 14, 14, 15, 7])
    sh.title(f"{church()} 금전출납부", f"[{book['장부명']}]  {dfrom} ~ {dto}")
    sh.sign_box()
    sh.head(["번호", "날짜", "계정과목", "내역", "수입", "지출", "잔액", "유형"])
    F = ["c", "c", None, None, "n", "n", "n", "c"]
    bal = carry
    sh.row(["", "", "이월잔액", "", "", "", bal, ""], F, fill=LIGHT, bold=True)
    tin = tout = 0
    for t in trans:
        v = t["금액"]
        if t["구분"] == "수입":
            bal += v
            tin += v
        else:
            bal -= v
            tout += v
        sh.row([t["번호"], t["날짜"], _acc(t), t["내역"] or _name(t["교인번호"]),
                v if t["구분"] == "수입" else "", v if t["구분"] == "지출" else "", bal, t["유형"]], F)
    sh.row(["", "", "합계", "", tin, tout, bal, ""], F, fill=LIGHT, bold=True)
    sh.footer()
    return _save(wb, f"금전출납부_{book['장부명']}")


# ================= 기부금 영수증 =================
def _receipt_excluded(t):
    ex = [x.strip() for x in str(STORE.setting("영수증제외관", "자본수입")).split(",") if x.strip()]
    if t["관"] in ex:
        return True
    return "이월" in f"{t['목']}{t['내역']}" and not t["교인번호"]


def receipt_targets(year, family=False):
    """{기부자키: {"code", "name", "rows"}} — 영수증 대상 헌금 (제외 관·이월 제외, 교인번호 있는 수입)"""
    out = {}
    for yno, t in STORE.all_transactions():
        if t["구분"] != "수입" or not t["교인번호"] or str(t["날짜"])[:4] != year or _receipt_excluded(t):
            continue
        m = STORE.member(t["교인번호"])
        if family and m:
            fam = [x for x in STORE.data["교인"] if x["가족번호"] == m["가족번호"]]
            head = next((x for x in fam if x["가족관계"] == "본인"), None) or sorted(fam, key=lambda x: x["교인번호"])[0]
            key = head["교인번호"]
        else:
            key = t["교인번호"]
        out.setdefault(key, []).append(t)
    return out


def _serial(year, code, name, total):
    """같은 해 같은 기부자는 다시 발급해도 같은 일련번호"""
    log = STORE.data.setdefault("영수증발급", [])
    rec = next((r for r in log if str(r["연도"]) == year and r["교인번호"] == code), None)
    if rec is None:
        seqs = [to_int(str(r["일련번호"]).split("-")[-1], 0) for r in log if str(r["연도"]) == year]
        rec = {"일련번호": f"{year}-{(max(seqs, default=0) + 1):04d}", "연도": year, "교인번호": code,
               "_id": store.new_id()}
        log.append(rec)
    rec.update({"성명": name, "금액": total, "발급일": date.today().isoformat()})
    return rec["일련번호"]


def rpt_receipt(p):
    year = str(p.get("year") or "")
    if not (year.isdigit() and len(year) == 4):
        raise ReportError("발급 연도를 선택하세요")
    need = {"교회명": church(), "주소": STORE.setting("주소"), "고유번호": STORE.setting("고유번호"),
            "담임목사": STORE.setting("담임목사")}
    missing = [k for k, v in need.items() if not str(v or "").strip()]
    if missing:
        raise ReportError("기부금영수증에 필요한 교회 정보가 비어 있습니다: " + ", ".join(missing)
                          + " — [설정 → 교회정보]에서 입력하세요.")
    family = bool(p.get("family"))
    detail = p.get("detail") or "월별"
    codes = [store.norm_code(c, 6) for c in (p.get("codes") or []) if c]
    rrns = {store.norm_code(k, 6): str(v).strip() for k, v in (p.get("rrns") or {}).items()}
    if p.get("rrn") and len(codes) == 1:
        rrns[codes[0]] = str(p["rrn"]).strip()
    targets = receipt_targets(year, family)
    if codes:
        if family:
            heads = set()
            for c in codes:
                m = STORE.member(c)
                fam = [x for x in STORE.data["교인"] if m and x["가족번호"] == m["가족번호"]]
                head = next((x for x in fam if x["가족관계"] == "본인"), None) or (sorted(fam, key=lambda x: x["교인번호"])[0] if fam else None)
                heads.add(head["교인번호"] if head else c)
            codes = sorted(heads)
        keys = [c for c in codes if c in targets]
    else:
        keys = sorted(targets)
    church_name, addr, biz = church(), STORE.setting("주소"), STORE.setting("고유번호")
    pastor = STORE.setting("담임목사")
    dcode = STORE.setting("기부금코드", "41")
    law = STORE.setting("기부금근거법령", "소득세법 제34조제3항제1호")
    thin2 = Side(style="thin", color="333333")
    BD = Border(left=thin2, right=thin2, top=thin2, bottom=thin2)
    GF = PatternFill("solid", fgColor="EDEDED")
    wb = Workbook()
    wb.remove(wb.active)
    used_titles = set()
    issued = 0
    skipped = []
    for code in keys:
        rows = targets[code]
        total = sum(t["금액"] for t in rows)
        m = STORE.member(code) or {}
        name = m.get("성명") or _name(code)
        if total <= 0:
            skipped.append(name)
            continue
        issued += 1
        serial = _serial(year, code, name, total)
        title = util.safe_name(name, 25)
        while title in used_titles:
            title = title[:22] + f"_{len(used_titles)}"
        used_titles.add(title)
        ws = wb.create_sheet(title)
        NC = 8
        for i, w in enumerate([8, 8, 12, 22, 13, 13, 11, 11], 1):
            ws.column_dimensions[get_column_letter(i)].width = w

        def box(r, c, v="", bold=False, fill=None, align=CENTER, size=9.5, span=1, rspan=1):
            if span > 1 or rspan > 1:
                ws.merge_cells(start_row=r, start_column=c, end_row=r + rspan - 1, end_column=c + span - 1)
            cell = ws.cell(row=r, column=c, value=v if v != "" else None)
            cell.font = Font(name=FONT, size=size, bold=bold)
            cell.alignment = align
            for rr in range(r, r + rspan):
                for cc in range(c, c + span):
                    ws.cell(row=rr, column=cc).border = BD
                    if fill:
                        ws.cell(row=rr, column=cc).fill = fill
            return cell

        r = 1
        ws.cell(row=r, column=1, value="■ 소득세법 시행규칙 [별지 제45호의2서식]").font = Font(name=FONT, size=8)
        ws.cell(row=r, column=6, value=f"일련번호  {serial}").font = Font(name=FONT, size=9, bold=True)
        r += 1
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=NC)
        c = ws.cell(row=r, column=1, value="기 부 금  영 수 증")
        c.font = Font(name=FONT, size=18, bold=True)
        c.alignment = CENTER
        ws.row_dimensions[r].height = 34
        r += 2
        box(r, 1, "① 기부자", bold=True, fill=GF, span=NC, align=LEFT)
        r += 1
        box(r, 1, "성명(법인명)", bold=True, fill=GF, span=2)
        box(r, 3, name, span=2)
        box(r, 5, "주민등록번호\n(사업자등록번호)", bold=True, fill=GF, size=8.5)
        box(r, 6, rrns.get(code, ""), span=3)
        ws.row_dimensions[r].height = 28
        r += 1
        box(r, 1, "주소(소재지)", bold=True, fill=GF, span=2)
        box(r, 3, m.get("주소", ""), span=6, align=LEFT_WRAP)
        ws.row_dimensions[r].height = 24
        r += 1
        box(r, 1, "② 기부금 단체", bold=True, fill=GF, span=NC, align=LEFT)
        r += 1
        box(r, 1, "단체명", bold=True, fill=GF, span=2)
        box(r, 3, church_name, span=2)
        box(r, 5, "사업자등록번호\n(고유번호)", bold=True, fill=GF, size=8.5)
        box(r, 6, biz, span=3)
        ws.row_dimensions[r].height = 28
        r += 1
        box(r, 1, "소재지", bold=True, fill=GF, span=2)
        box(r, 3, addr, span=2, align=LEFT_WRAP)
        box(r, 5, "기부금공제대상\n기부금단체\n근거법령", bold=True, fill=GF, size=8)
        box(r, 6, law, span=3, align=LEFT_WRAP)
        ws.row_dimensions[r].height = 40
        r += 1
        box(r, 1, "③ 기부금 모집처(언론기관 등)", bold=True, fill=GF, span=NC, align=LEFT)
        r += 1
        box(r, 1, "단체명", bold=True, fill=GF, span=2)
        box(r, 3, "", span=2)
        box(r, 5, "사업자등록번호", bold=True, fill=GF, size=8.5)
        box(r, 6, "", span=3)
        r += 1
        box(r, 1, "소재지", bold=True, fill=GF, span=2)
        box(r, 3, "", span=6)
        r += 1
        box(r, 1, "④ 기부내용", bold=True, fill=GF, span=NC, align=LEFT)
        r += 1
        hdr = ["코드", "구분", "연월일" if detail == "건별" else "연월", "내용(품명)", "합계", "공제대상\n기부금액",
               "공제제외(기부\n장려금신청)", "공제제외\n(기타)"]
        for i, h in enumerate(hdr, 1):
            box(r, i, h, bold=True, fill=GF, size=8.5)
        ws.row_dimensions[r].height = 30
        r += 1
        hrow = r - 1
        if detail == "건별":
            lines = [(t["날짜"], f"{t['관']} {t['목']}".strip(), t["금액"]) for t in sorted(rows, key=lambda x: str(x["날짜"]))]
        else:
            mon = {}
            for t in rows:
                k = str(t["날짜"])[:7]
                v = mon.setdefault(k, [0, 0])
                v[0] += t["금액"]
                v[1] += 1
            lines = [(k, f"헌금 {v[1]}건", v[0]) for k, v in sorted(mon.items())]
        for d0, cont, amt in lines:
            box(r, 1, dcode)
            box(r, 2, "금전")
            box(r, 3, d0)
            box(r, 4, cont, align=LEFT)
            money(box(r, 5, amt))
            money(box(r, 6, amt))
            money(box(r, 7, 0))
            money(box(r, 8, 0))
            r += 1
        box(r, 1, "합  계", bold=True, fill=GF, span=4)
        for cc, v in ((5, total), (6, total), (7, 0), (8, 0)):
            money(box(r, cc, v, bold=True))
        r += 1
        box(r, 1, f"금 {kor_amount(total)}원정 (₩{total:,})", span=NC, align=LEFT, bold=True)
        r += 2
        txt = ("「소득세법」 제34조, 「조세특례제한법」 제58조·제76조·제88조의4 및 「법인세법」 제24조에 따른 "
               "기부금을 위와 같이 기부하였음을 증명하여 주시기 바랍니다.")
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=NC)
        c = ws.cell(row=r, column=1, value=txt)
        c.font = Font(name=FONT, size=9.5)
        c.alignment = LEFT_WRAP
        ws.row_dimensions[r].height = 30
        r += 1
        td = date.today()
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=NC)
        ws.cell(row=r, column=1, value=f"{td.year}년  {td.month}월  {td.day}일").alignment = Alignment(horizontal="right")
        r += 1
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=NC)
        ws.cell(row=r, column=1, value=f"신청인  {name}  (서명 또는 인)").alignment = Alignment(horizontal="right")
        r += 2
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=NC)
        c = ws.cell(row=r, column=1, value="위와 같이 기부금을 기부받았음을 증명합니다.")
        c.font = Font(name=FONT, size=10)
        c.alignment = CENTER
        r += 1
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=NC)
        ws.cell(row=r, column=1, value=f"{td.year}년  {td.month}월  {td.day}일").alignment = Alignment(horizontal="right")
        r += 1
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=NC)
        c = ws.cell(row=r, column=1, value=f"기부금 수령인  {church_name}  대표 {pastor}  (서명 또는 인)")
        c.font = Font(name=FONT, size=11, bold=True)
        c.alignment = Alignment(horizontal="right", vertical="center")
        ws.row_dimensions[r].height = 26
        page_setup(ws, NC, 98, False, f"{hrow}:{hrow}")
        ws.print_area = f"A1:{get_column_letter(NC)}{r}"
    if not issued:
        raise ReportError(f"{year}년에 영수증을 발급할 헌금 기록이 없습니다."
                          + (f" (합계가 0 이하: {', '.join(skipped[:5])})" if skipped else ""))
    # 발급대장 시트
    ws = wb.create_sheet("발급대장", 0)
    sh = Sheet(ws, 5)
    sh.widths([14, 10, 14, 16, 12])
    sh.title(f"{church_name} {year}년 기부금영수증 발급대장", f"발급일 {date.today().isoformat()}")
    sh.head(["일련번호", "교인번호", "성명", "기부금액", "발급일"])
    total_all = 0
    for r0 in sorted([x for x in STORE.data["영수증발급"] if str(x["연도"]) == year], key=lambda x: x["일련번호"]):
        total_all += to_int(r0["금액"], 0)
        sh.row([r0["일련번호"], r0["교인번호"], r0["성명"], to_int(r0["금액"], 0), r0["발급일"]],
               ["c", "c", None, "n", "c"])
    sh.row(["합계", "", "", total_all, ""], [None, None, None, "n", None], fill=LIGHT, bold=True)
    sh.footer()
    STORE.save_file("설정DB")
    label = STORE.member_name(keys[0]) if len(keys) == 1 else f"{issued}명"
    return _save(wb, f"기부금영수증_{year}년_{label}")


def kor_amount(n):
    """1234000 → 일백이십삼만사천"""
    n = int(n)
    if n == 0:
        return "영"
    if n < 0:
        return "마이너스 " + kor_amount(-n)
    digits = "영일이삼사오육칠팔구"
    small = ["", "십", "백", "천"]
    big = ["", "만", "억", "조", "경"]
    s = str(n)
    groups = []
    while s:
        groups.insert(0, s[-4:])
        s = s[:-4]
    out = ""
    for gi, g in enumerate(groups):
        part = ""
        for i, ch in enumerate(g):
            d = int(ch)
            if d:
                part += digits[d] + small[len(g) - 1 - i]
        if part:
            out += part + big[len(groups) - 1 - gi]
    return out


_kor_amount = kor_amount


# ================= 교적 명부 =================
def _gubun_rows(gubun):
    if gubun in ("활동교인", ""):
        return [m for m in STORE.data["교인"] if is_active(m)]
    if gubun == "전체":
        return _persons()
    return [m for m in STORE.data["교인"] if m["재적구분"] == gubun]


def rpt_members(p):
    gubun = p.get("gubun") or "활동교인"
    rows = _gubun_rows(gubun)
    area = p.get("area")
    if area:
        rows = [m for m in rows if str(m["구역번호"]) == str(area)]
    date_col = {"전출자": "전출일", "사망자": "사망일"}.get(gubun, "등록일")
    wb = Workbook()
    ws = wb.active
    ws.title = "교인명부"
    sh = Sheet(ws, 11)
    sh.widths([9, 10, 6, 8, 11, 9, 9, 15, 34, 14, 11])
    sh.title(f"{church()} {gubun} 명부", f"{len(rows)}명 · 기준일 {date.today().isoformat()}")
    sh.head(["교인번호", "성명", "성별", "관계", "생일", "직분", "신급", "휴대폰", "주소", "구역", date_col])
    for m in sorted(rows, key=lambda x: str(x["교인번호"])):
        sh.row([m["교인번호"], m["성명"], m["성별"], m["가족관계"],
                (m["생일"] + (" (음)" if m.get("양음") == "음" else "")) if m["생일"] else "",
                m["직분"], m["신급"], m["휴대폰"], m["주소"], _area(m["구역번호"]), m[date_col]],
               ["c", None, "c", "c", "c", "c", "c", None, None, None, "c"])
    sh.footer(landscape=True)
    return _save(wb, f"{gubun}명부")


def rpt_families(p):
    fams = sorted(STORE.data["가족"], key=lambda x: str(x["가족번호"]))
    wb = Workbook()
    ws = wb.active
    ws.title = "가족명부"
    sh = Sheet(ws, 6)
    sh.widths([8, 11, 6, 44, 15, 34])
    rows = []
    for f in fams:
        mem = [m for m in STORE.data["교인"] if m["가족번호"] == str(f["가족번호"]) and is_active(m)]
        if mem:
            rows.append((f, mem))
    sh.title(f"{church()} 가족명부", f"{len(rows)}가정 (활동 교인 기준)")
    sh.head(["가족번호", "대표성도", "인원", "가족구성원", "연락처", "주소"])
    for f, mem in rows:
        head = next((m for m in mem if m["가족관계"] == "본인"), mem[0])
        sh.row([f["가족번호"], f["대표성도"] or head["성명"], len(mem),
                ", ".join(f"{m['성명']}({m['가족관계'] or '-'})" for m in sorted(mem, key=lambda x: x["교인번호"])),
                head.get("휴대폰") or head.get("자택전화", ""), head.get("주소", "")],
               ["c", None, "c", None, None, None])
    sh.footer(landscape=True)
    return _save(wb, "가족명부")


def rpt_areas(p):
    wb = Workbook()
    ws = wb.active
    ws.title = "구역편성표"
    sh = Sheet(ws, 7)
    sh.widths([9, 11, 8, 6, 10, 10, 15])
    sh.title(f"{church()} 구역편성표", date.today().isoformat())
    area_ids = {str(a["구역번호"]) for a in STORE.data["구역"]}
    groups = [(f"{a['교구']} · {a['구역']} ({a['구역번호']})",
               [m for m in STORE.data["교인"] if str(m["구역번호"]) == str(a["구역번호"]) and is_active(m)])
              for a in sorted(STORE.data["구역"], key=lambda x: str(x["구역번호"]))]
    none = [m for m in STORE.data["교인"] if is_active(m) and str(m["구역번호"]) not in area_ids]
    if none:
        groups.append(("구역 미지정", none))
    sh.head(["교인번호", "성명", "관계", "성별", "직분", "신급", "휴대폰"])
    for title, members in groups:
        sh.section(f"{title} — {len(members)}명")
        for m in sorted(members, key=lambda x: str(x["교인번호"])):
            sh.row([m["교인번호"], m["성명"], m["가족관계"], m["성별"], m["직분"], m["신급"], m["휴대폰"]],
                   ["c", None, "c", "c", "c", "c", None])
    sh.footer()
    return _save(wb, "구역편성표")


def rpt_birthdays(p):
    month = to_int(p.get("month"), date.today().month)
    year = to_int(p.get("year"), date.today().year)
    kind = p.get("kind") or "생일"
    rows = []
    for m in STORE.data["교인"]:
        if not is_active(m):
            continue
        if kind == "생일":
            dt = util.birthday_in_year(m["생일"], m.get("양음") == "음", year)
        else:
            w = util.parse_date(m["결혼기념일"])
            dt = None
            if w:
                try:
                    dt = w.replace(year=year)
                except ValueError:
                    dt = w.replace(year=year, day=28)
        if dt and dt.month == month:
            rows.append((dt, m))
    rows.sort(key=lambda x: x[0])
    wb = Workbook()
    ws = wb.active
    ws.title = f"{month}월"
    sh = Sheet(ws, 7)
    sh.widths([11, 10, 14, 8, 10, 15, 14])
    sh.title(f"{church()} {year}년 {month}월 {kind} 명부", f"{len(rows)}명")
    col = "생일(원래)" if kind == "생일" else "결혼일"
    sh.head(["올해 날짜", "성명", col, "나이" if kind == "생일" else "햇수", "직분", "휴대폰", "구역"])
    for dt, m in rows:
        src = m["생일"] if kind == "생일" else m["결혼기념일"]
        yrs = util.age(src, dt) if kind == "생일" else (dt.year - util.parse_date(src).year)
        sh.row([dt.isoformat(), m["성명"], src + (" (음)" if kind == "생일" and m.get("양음") == "음" else ""),
                yrs, m["직분"], m["휴대폰"], _area(m["구역번호"])], ["c", None, "c", "c", "c", None, None])
    sh.footer()
    return _save(wb, f"{kind}명부_{year}년{month}월")


def rpt_newcomers(p):
    dfrom, dto = _dates({"from": p.get("from") or f"{date.today().year}-01-01",
                         "to": p.get("to") or date.today().isoformat()}, need=True)
    rows = [m for m in _persons() if m["등록일"] and dfrom <= str(m["등록일"]) <= dto]
    wb = Workbook()
    ws = wb.active
    ws.title = "새신자"
    sh = Sheet(ws, 9)
    sh.widths([11, 10, 9, 9, 6, 11, 10, 15, 30])
    sh.title(f"{church()} 새신자(등록자) 명부", f"{dfrom} ~ {dto} · {len(rows)}명")
    sh.head(["등록일", "성명", "교인번호", "재적구분", "성별", "생일", "인도자", "휴대폰", "주소"])
    for m in sorted(rows, key=lambda x: str(x["등록일"])):
        sh.row([m["등록일"], m["성명"], m["교인번호"], m["재적구분"], m["성별"], m["생일"], m["인도자"],
                m["휴대폰"], m["주소"]], ["c", None, "c", "c", "c", "c", None, None, None])
    sh.footer(landscape=True)
    return _save(wb, "새신자명부")


def rpt_attendance(p):
    year = to_int(p.get("year"), date.today().year)
    meet = p.get("meeting") or STORE.default_meeting()
    rows = [r for r in STORE.data["출결"] if r["연도"] == year and r["모임"] == meet]
    rows.sort(key=lambda r: str(r["교인번호"]))
    last = max([w for r in rows for w in range(1, 54) if r.get(f"주{w}")], default=52)
    nweeks = max(last, 52) if last > 52 else 52
    wb = Workbook()
    ws = wb.active
    ws.title = str(year)
    ncols = 2 + nweeks + 1
    sh = Sheet(ws, ncols)
    sh.widths([8, 9] + [2.6] * nweeks + [5])
    sh.title(f"{church()} {year}년 {meet} 출석 현황", f"{len(rows)}명 · ○ = 출석")
    sh.head(["번호", "성명"] + [str(i) for i in range(1, nweeks + 1)] + ["계"])
    for r in rows:
        marks = ["○" if r.get(f"주{i}") else "" for i in range(1, nweeks + 1)]
        sh.row([r["교인번호"], _name(r["교인번호"], r["성명"])] + marks + [r["출석계"]],
               ["c", None] + ["c"] * nweeks + ["c"])
    weekly = [sum(1 for r in rows if r.get(f"주{i}")) for i in range(1, nweeks + 1)]
    sh.row(["주별", "합계"] + weekly + [sum(weekly)], [None, None] + ["c"] * (nweeks + 1), fill=LIGHT, bold=True)
    for c in range(3, 3 + nweeks):
        for rr in range(sh.head_row, sh.r):
            ws.cell(row=rr, column=c).font = Font(name=FONT, size=7, bold=rr == sh.head_row,
                                                  color="FFFFFF" if rr == sh.head_row else None)
    sh.footer(landscape=True)
    return _save(wb, f"출석현황_{year}년_{meet}")


def rpt_attendance_card(p):
    """출결카드 — 교인 한 명의 연도·모임별 53주"""
    code = store.norm_code(p.get("code"), 6)
    m = STORE.member(code)
    if not m:
        raise ReportError("교인을 선택하세요")
    rows = sorted([r for r in STORE.data["출결"] if r["교인번호"] == code], key=lambda r: (-r["연도"], r["모임"]))
    wb = Workbook()
    ws = wb.active
    ws.title = "출결카드"
    sh = Sheet(ws, 2 + 53 + 1)
    sh.widths([6, 12] + [2.4] * 53 + [5])
    sh.title("출 결 카 드", f"{church()} · {m['성명']} ({code})")
    sh.head(["연도", "모임"] + [str(i) for i in range(1, 54)] + ["계"])
    for r in rows:
        sh.row([r["연도"], r["모임"]] + ["○" if r.get(f"주{i}") else "" for i in range(1, 54)] + [r["출석계"]],
               ["c", None] + ["c"] * 53 + ["c"])
    if not rows:
        sh.row(["", "(출결 기록 없음)"])
    sh.footer(landscape=True)
    return _save(wb, f"출결카드_{m['성명']}")


def rpt_absentees(p):
    """결석자명부 — 기준 주차까지 N주 연속 결석 (연초면 전년도 말 주차까지 이어서 봄)"""
    year = to_int(p.get("year"), date.today().year)
    meet = p.get("meeting") or STORE.default_meeting()
    n = max(1, to_int(p.get("n"), 4))
    att = {}
    for r in STORE.data["출결"]:
        if r["모임"] == meet and r["연도"] in (year, year - 1):
            att[(r["교인번호"], r["연도"])] = r
    upto = to_int(p.get("upto"), 0)
    if not upto:
        upto = max([w for (c, y), r in att.items() if y == year for w in range(1, 54) if r.get(f"주{w}")], default=0)
        if not upto:
            raise ReportError(f"{year}년 {meet} 출석 기록이 없어 결석자를 판단할 수 없습니다")
    weeks = []
    y, w = year, upto
    while len(weeks) < n:
        weeks.append((y, w))
        w -= 1
        if w < 1:
            y, w = y - 1, 52
    weeks.reverse()
    rows = []
    for m in STORE.data["교인"]:
        if m["재적구분"] not in ("등록교인", "새신자"):
            continue
        absent = all(not (att.get((m["교인번호"], yy)) or {}).get(f"주{ww}") for yy, ww in weeks)
        if absent:
            last = ""
            for yy in (year, year - 1):
                r = att.get((m["교인번호"], yy))
                if r:
                    hit = [ww for ww in range(1, 54) if r.get(f"주{ww}") and (yy, ww) < (year, upto + 1)]
                    if hit:
                        last = f"{yy}년 {max(hit)}주"
                        break
            rows.append((m, last))
    wb = Workbook()
    ws = wb.active
    ws.title = "결석자명부"
    sh = Sheet(ws, 7)
    sh.widths([9, 10, 9, 14, 15, 13, 30])
    w0, w1 = weeks[0], weeks[-1]
    sh.title(f"{church()} 결석자 명부 ({meet})",
             f"{w0[0]}년 {w0[1]}주 ~ {w1[0]}년 {w1[1]}주 ({n}주 연속 결석) · 등록교인·새신자 {len(rows)}명")
    sh.head(["교인번호", "성명", "직분", "구역", "휴대폰", "최근 출석", "주소"])
    for m, last in sorted(rows, key=lambda x: str(x[0]["교인번호"])):
        sh.row([m["교인번호"], m["성명"], m["직분"], _area(m["구역번호"]), m["휴대폰"], last or "기록 없음", m["주소"]],
               ["c", None, "c", None, None, "c", None])
    sh.footer()
    return _save(wb, f"결석자명부_{year}년")


def rpt_visits(p):
    dfrom, dto = _dates({"from": p.get("from") or f"{date.today().year}-01-01",
                         "to": p.get("to") or date.today().isoformat()}, need=True)
    rows = [r for r in STORE.data["심방"] if dfrom <= str(r["심방일"]) <= dto]
    wb = Workbook()
    ws = wb.active
    ws.title = "심방일지"
    sh = Sheet(ws, 6)
    sh.widths([11, 10, 13, 22, 46, 34])
    sh.title(f"{church()} 심방일지", f"{dfrom} ~ {dto} · {len(rows)}건")
    sh.head(["심방일", "대상", "구역", "심방사유", "예배내용", "특기사항"])
    for r in sorted(rows, key=lambda x: str(x["심방일"])):
        m = STORE.member(r["교인번호"]) or {}
        sh.row([r["심방일"], _name(r["교인번호"]), _area(m.get("구역번호")), r["제목"], r["예배내용"], r["비고"]],
               ["c", None, None, None, None, None])
    sh.footer(landscape=True)
    return _save(wb, "심방일지")


def rpt_visit_card(p):
    code = store.norm_code(p.get("code"), 6)
    m = STORE.member(code)
    if not m:
        raise ReportError("교인을 선택하세요")
    rows = sorted([r for r in STORE.data["심방"] if r["교인번호"] == code], key=lambda r: str(r["심방일"]))
    wb = Workbook()
    ws = wb.active
    ws.title = "심방카드"
    sh = Sheet(ws, 4)
    sh.widths([11, 20, 44, 32])
    sh.title("심 방 카 드", f"{church()} · {m['성명']} ({code}) · {_area(m['구역번호'])}")
    sh.row(["주소", m["주소"], "연락처", m["휴대폰"] or m["자택전화"]], ["c", None, "c", None], fill=GRAY)
    sh.r += 1
    sh.head(["심방일", "심방사유", "예배내용", "특기사항"])
    for r in rows:
        sh.row([r["심방일"], r["제목"], r["예배내용"], r["비고"]], ["c", None, None, None])
    if not rows:
        sh.row(["", "(심방 기록 없음)", "", ""])
    sh.footer()
    return _save(wb, f"심방카드_{m['성명']}")


def rpt_equipment(p):
    rows = STORE.data["비품"]
    wb = Workbook()
    ws = wb.active
    ws.title = "비품대장"
    sh = Sheet(ws, 7)
    sh.widths([10, 26, 11, 13, 12, 26, 22])
    sh.title(f"{church()} 비품대장", f"{len(rows)}건 · {date.today().isoformat()}")
    sh.head(["비품코드", "품목", "구입일", "금액", "기증자", "구입처", "비고"])
    total = 0
    for r in sorted(rows, key=lambda x: str(x["비품코드"])):
        amt = to_int(r["금액"], 0)
        total += amt
        sh.row([r["비품코드"], r["품목"], r["구입일"], amt or "", r["기증자"], r["구입처"], r["비고"]],
               ["c", None, "c", "n", None, None, None])
    sh.row(["합계", "", "", total, "", "", ""], [None, None, None, "n", None, None, None], fill=LIGHT, bold=True)
    sh.footer(landscape=True)
    return _save(wb, "비품대장")


def rpt_history_log(p):
    dfrom = p.get("from") or "1900-01-01"
    dto = p.get("to") or "2999-12-31"
    gubun = p.get("gubun", "")
    rows = [r for r in STORE.data["이력"] if dfrom <= str(r["일자"]) <= dto and (not gubun or r["구분"] == gubun)]
    wb = Workbook()
    ws = wb.active
    ws.title = "경력변경일지"
    sh = Sheet(ws, 5)
    sh.widths([11, 12, 15, 34, 28])
    sh.title(f"{church()} 경력변경일지", f"{p.get('from') or '처음'} ~ {p.get('to') or '현재'} · {gubun or '전체'} · {len(rows)}건")
    sh.head(["일자", "성명", "구분", "내용", "비고"])
    for r in sorted(rows, key=lambda x: str(x["일자"])):
        sh.row([r["일자"], _name(r["교인번호"]), r["구분"], r["내용"], r["비고"]], ["c", None, "c", None, None])
    sh.footer()
    return _save(wb, "경력변경일지")


def rpt_personal_card(p):
    code = store.norm_code(p.get("code"), 6)
    m = STORE.member(code)
    if not m:
        raise ReportError("교인을 선택하세요")
    wb = Workbook()
    ws = wb.active
    ws.title = "개인경력카드"
    sh = Sheet(ws, 4)
    sh.widths([12, 24, 12, 24])
    sh.title("개인 경력 카드", f"{church()} · {m['성명']} ({code})")
    for a, b, c, d in [("성명", m["성명"], "교인번호", code), ("직분", m["직분"], "신급", m["신급"]),
                       ("등록일", m["등록일"], "인도자", m["인도자"]), ("생일", m["생일"], "연락처", m["휴대폰"]),
                       ("구역", _area(m["구역번호"]), "소속기관", m["소속기관"])]:
        sh.row([a, b, c, d], ["c", None, "c", None])
    sh.r += 1
    hist = sorted([r for r in STORE.data["이력"] if r["교인번호"] == code], key=lambda x: str(x["일자"]))
    sh.head(["일자", "구분", "내용", "비고"])
    for r in hist:
        sh.row([r["일자"], r["구분"], r["내용"], r["비고"]], ["c", "c", None, None])
    if not hist:
        sh.row(["", "(경력 기록 없음)", "", ""])
    sh.r += 1
    sh.section("심방 기록")
    visits = sorted([r for r in STORE.data["심방"] if r["교인번호"] == code], key=lambda x: str(x["심방일"]))
    for r in visits:
        sh.row([r["심방일"], r["제목"], r["예배내용"], r["비고"]], ["c", None, None, None])
    if not visits:
        sh.row(["", "(심방 기록 없음)", "", ""])
    sh.r += 1
    sh.section("연도별 출석")
    att = {}
    for r in STORE.data["출결"]:
        if r["교인번호"] == code:
            att.setdefault(r["연도"], []).append(f"{r['모임']} {r['출석계']}회")
    for y in sorted(att, reverse=True):
        sh.row([y, ", ".join(att[y]), "", ""], ["c", None, None, None])
    sh.footer()
    return _save(wb, f"개인경력카드_{m['성명']}")


def rpt_member_card(p):
    """교적카드 — 모든 항목"""
    code = store.norm_code(p.get("code"), 6)
    m = STORE.member(code)
    if not m:
        raise ReportError("교인을 선택하세요")
    u = [STORE.setting(f"사용자{i}명칭") or f"사용자{i}" for i in (1, 2, 3)]
    wb = Workbook()
    ws = wb.active
    ws.title = "교적카드"
    sh = Sheet(ws, 4)
    sh.widths([14, 28, 14, 28])
    sh.title("교 적 카 드", f"{church()} · {m['성명']} ({code})")
    f = lambda k: str(m.get(k, "") or "")
    sections = [
        ("기본", [("성명", f("성명")), ("교인번호", code), ("가족번호", f("가족번호")), ("가족관계", f("가족관계")),
                ("재적구분", f("재적구분")), ("구역", _area(m["구역번호"])), ("등록일", f("등록일")),
                ("인도자", f("인도자")), ("성별", f("성별")),
                ("생일", f("생일") + (" (음력)" if m.get("양음") == "음" else "")),
                ("결혼기념일", f("결혼기념일")), ("본적", f("본적"))]),
        ("연락처", [("휴대폰", f("휴대폰")), ("자택전화", f("자택전화")), ("이메일", f("이메일")),
                 ("우편번호", f("우편번호")), ("주소", f("주소")), ("", ""),
                 ("직장명", f("직장명")), ("직장전화", f("직장전화")), ("직장주소", f("직장주소")),
                 ("직책", f("직책"))]),
        ("신앙", [("직분", f("직분")), ("임직일", f("임직일")), ("임직자", f("임직자")), ("신급", f("신급")),
                ("신급일", f("신급일")), ("신급자", f("신급자")), ("학력", f("학력")), ("출신학교", f("출신학교")),
                ("직업", f("직업")), ("전공", f("전공"))]),
        ("소속·봉사", [("소속기관", f("소속기관")), ("소속일", f("소속일")), ("기관직책", f("기관직책")),
                   ("직책임명일", f("기관직책임명일"))] +
         sum([[(f"봉사부서{i}", f(f"봉사부서{i}")), (f"부서직책{i}", f(f"부서직책{i}")),
               (f"부서임명일{i}", f(f"부서임명일{i}")), (f"직책임명일{i}", f(f"부서직책임명일{i}"))] for i in (1, 2, 3)], [])),
        ("교육훈련", sum([[(f"교육과정{i}", f(f"교육과정{i}")), (f"기수{i}", f(f"년차{i}")),
                       (f"입학일{i}", f(f"입학일{i}")), (f"졸업일{i}", f(f"졸업일{i}"))] for i in (1, 2, 3)], [])),
        ("기타", [("차량", " ".join(x for x in (f("차량종류"), f("차량번호"), f("차량색상")) if x)),
                ("전출일", f("전출일")), ("사망일", f("사망일")), ("", ""),
                (u[0], f("사용자1")), (u[1], f("사용자2")), (u[2], f("사용자3")), ("", ""), ("메모", f("메모"))]),
    ]
    for sec, fields in sections:
        if not any(v for _, v in fields):
            continue
        sh.section(f"◈ {sec}")
        for i in range(0, len(fields), 2):
            a = fields[i]
            b = fields[i + 1] if i + 1 < len(fields) else ("", "")
            sh.row([a[0], a[1], b[0], b[1]], ["c", None, "c", None])
    sh.footer()
    return _save(wb, f"교적카드_{m['성명']}")


def rpt_family_card(p):
    fcode = str(p.get("fcode") or "")
    fam = next((f for f in STORE.data["가족"] if str(f["가족번호"]) == fcode), None)
    if not fam:
        raise ReportError("가족을 선택하세요")
    members = [m for m in STORE.data["교인"] if m["가족번호"] == fcode and m["재적구분"] != "과거교인"]
    head = next((m for m in members if m["가족관계"] == "본인"), members[0] if members else {})
    wb = Workbook()
    ws = wb.active
    ws.title = "가족카드"
    sh = Sheet(ws, 7)
    sh.widths([9, 10, 7, 11, 9, 9, 15])
    sh.title("가 족 카 드", f"{church()} · {fam['대표성도']} 가정 ({fcode})")
    ws.merge_cells(start_row=sh.r, start_column=2, end_row=sh.r, end_column=5)
    sh.row(["주소", head.get("주소", ""), "", "", "", "전화", head.get("자택전화") or head.get("휴대폰", "")],
           ["c", None, None, None, None, "c", None], fill=GRAY)
    sh.row(["구역", _area(head.get("구역번호")), "", "", "", "인원", len(members)], ["c", None, None, None, None, "c", "c"])
    sh.r += 1
    sh.head(["교인번호", "성명", "관계", "생일", "직분", "신급", "휴대폰"])
    for m in sorted(members, key=lambda x: str(x["교인번호"])):
        sh.row([m["교인번호"], m["성명"], m["가족관계"], m["생일"], m["직분"], m["신급"], m["휴대폰"]],
               ["c", None, "c", "c", "c", "c", None])
    if fam.get("가족사항"):
        sh.r += 1
        sh.section("가족 사항")
        sh.row([fam["가족사항"]])
    sh.footer()
    return _save(wb, f"가족카드_{fam['대표성도']}")


def rpt_leaders(p):
    by = {}
    for m in _persons():
        ld = str(m["인도자"]).strip()
        if ld and ld not in ("자진", "-", "없음"):
            by.setdefault(ld, []).append(m)
    wb = Workbook()
    ws = wb.active
    ws.title = "인도자명부"
    sh = Sheet(ws, 4)
    sh.widths([7, 13, 9, 66])
    sh.title(f"{church()} 순위별 인도자 명부", f"{len(by)}명")
    sh.head(["순위", "인도자", "인도인원", "인도한 교인 (등록연도)"])
    for i, (ld, lst) in enumerate(sorted(by.items(), key=lambda kv: (-len(kv[1]), kv[0])), 1):
        names = ", ".join(f"{x['성명']}({str(x['등록일'])[:4] or '-'})" for x in sorted(lst, key=lambda x: str(x["등록일"])))
        sh.row([i, ld, len(lst), names], ["c", None, "c", None])
    sh.footer()
    return _save(wb, "인도자명부")


def rpt_codes(p):
    wb = Workbook()
    ws = wb.active
    ws.title = "기초코드"
    sh = Sheet(ws, 4)
    sh.widths([16, 8, 26, 24])
    sh.title(f"{church()} 기초코드 목록", date.today().isoformat())
    cur = None
    sh.head(["분류", "코드", "내용", "비고"])
    for r in sorted(STORE.data["기초코드"], key=lambda x: (to_int(x["분류번호"]), to_int(x["코드"]))):
        if r["분류명"] != cur:
            cur = r["분류명"]
            sh.section(f"{r['분류번호']}. {cur}")
        sh.row(["", r["코드"], r["내용"], r["구분내용"] or r["비고"]], [None, "c", None, None])
    sh.footer()
    return _save(wb, "기초코드목록")


def rpt_schedule(p):
    """월간 일정표 — 달력 모양 (행사·생일·결혼기념일·기념일)"""
    year = to_int(p.get("year"), date.today().year)
    month = to_int(p.get("month"), date.today().month)
    items = {}

    def add(d0, text):
        items.setdefault(d0, []).append(text)
    for m in STORE.data["교인"]:
        if not is_active(m):
            continue
        bd = util.birthday_in_year(m["생일"], m.get("양음") == "음", year)
        if bd and bd.month == month:
            add(bd, f"🎂{m['성명']}")
        wd = util.parse_date(m["결혼기념일"])
        if wd and wd.month == month:
            try:
                add(wd.replace(year=year), f"💍{m['성명']}")
            except ValueError:
                pass
    for g in STORE.data.get("기념일", []):
        mo, dd = to_int(g.get("월")), to_int(g.get("일"))
        if not (mo and dd):
            continue
        dt = util.lunar_to_solar(year, mo, dd) if g.get("양음") == "음" else None
        if dt is None and g.get("양음") != "음":
            try:
                dt = date(year, mo, dd)
            except ValueError:
                dt = None
        if dt and dt.month == month:
            add(dt, f"★{g['이름']}")
    for r in STORE.data["행사연혁"]:
        dt = util.parse_date(r["일자"])
        if dt and dt.year == year and dt.month == month:
            add(dt, r["내용"])
    wb = Workbook()
    ws = wb.active
    ws.title = f"{month}월"
    sh = Sheet(ws, 7)
    sh.widths([16] * 7)
    sh.title(f"{church()} {year}년 {month}월 일정표", "🎂 생일  💍 결혼기념일  ★ 기념일")
    sh.head(["일", "월", "화", "수", "목", "금", "토"])
    first = date(year, month, 1)
    start = first - timedelta(days=(first.weekday() + 1) % 7)
    last = (date(year + (month == 12), month % 12 + 1, 1)) - timedelta(days=1)
    d0 = start
    while d0 <= last:
        for c in range(1, 8):
            cell = ws.cell(row=sh.r, column=c)
            if d0.month == month:
                lines = [str(d0.day)] + items.get(d0, [])
                cell.value = "\n".join(lines)
            cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
            cell.border = BORDER
            cell.font = Font(name=FONT, size=9, color="C00000" if c == 1 else None)
            d0 += timedelta(days=1)
        ws.row_dimensions[sh.r].height = 78
        sh.r += 1
    sh.footer(landscape=True)
    return _save(wb, f"일정표_{year}년{month}월")


def rpt_labels(p):
    """우편 라벨 (주소 라벨) — A4 한 장에 2열"""
    target = p.get("target") or "가족"
    if target == "가족":
        people = []
        for f in STORE.data["가족"]:
            mem = [m for m in STORE.data["교인"] if m["가족번호"] == str(f["가족번호"]) and is_active(m)]
            if mem:
                head = next((m for m in mem if m["가족관계"] == "본인"), mem[0])
                people.append(head)
    else:
        people = _gubun_rows(p.get("gubun") or "활동교인")
    people = [m for m in people if m.get("주소")]
    wb = Workbook()
    ws = wb.active
    ws.title = "라벨"
    for c, w in ((1, 46), (2, 3), (3, 46)):
        ws.column_dimensions[get_column_letter(c)].width = w
    r = 1
    for i, m in enumerate(sorted(people, key=lambda x: str(x["교인번호"]))):
        col = 1 if i % 2 == 0 else 3
        cell = ws.cell(row=r, column=col)
        cell.value = f"(우 {m.get('우편번호') or '     '})\n{m['주소']}\n\n{m['성명']} {m['직분'] or ''}님 귀하".replace("  ", " ")
        cell.alignment = Alignment(wrap_text=True, vertical="center", horizontal="left", indent=1)
        cell.font = Font(name=FONT, size=10.5)
        cell.border = Border(left=Side(style="hair", color="BBBBBB"), right=Side(style="hair", color="BBBBBB"),
                             top=Side(style="hair", color="BBBBBB"), bottom=Side(style="hair", color="BBBBBB"))
        if col == 3:
            ws.row_dimensions[r].height = 92
            r += 1
    if len(people) % 2:
        ws.row_dimensions[r].height = 92
    page_setup(ws, 3, 95, False)
    if not people:
        raise ReportError("주소가 있는 대상이 없습니다")
    return _save(wb, f"주소라벨_{target}")


def export_table(name, fields, rows, rtype="export_members"):
    """선택한 열로 엑셀 내보내기"""
    _CUR.rtype = rtype
    wb = Workbook()
    ws = wb.active
    ws.title = name[:30]
    sh = Sheet(ws, len(fields))
    sh.widths([max(8, min(30, len(f) * 2 + 4)) for f in fields])
    sh.head(fields)
    for m in rows:
        sh.row([m.get(f, "") for f in fields])
    ws.freeze_panes = "A2"
    page_setup(ws, len(fields), sum(sh.colw.values()), None, "1:1")
    return _save(wb, name)


REPORTS = {
    "cashbook": rpt_cashbook, "ledger": rpt_ledger, "summary": rpt_summary, "balance": rpt_balance,
    "budget": rpt_budget, "budget_list": rpt_budget_list, "yoy": rpt_yoy, "personal": rpt_personal,
    "receipt": rpt_receipt, "members": rpt_members, "families": rpt_families, "areas": rpt_areas,
    "birthdays": rpt_birthdays, "newcomers": rpt_newcomers, "attendance": rpt_attendance,
    "attendance_card": rpt_attendance_card, "visits": rpt_visits, "visit_card": rpt_visit_card,
    "equipment": rpt_equipment, "sunday_stats": rpt_sunday_stats, "expense_detail": rpt_expense_detail,
    "sunday_donors": rpt_sunday_donors, "history_log": rpt_history_log, "personal_card": rpt_personal_card,
    "member_card": rpt_member_card, "family_card": rpt_family_card, "absentees": rpt_absentees,
    "leaders": rpt_leaders, "codes": rpt_codes, "schedule": rpt_schedule, "labels": rpt_labels,
}


def generate(rtype, params):
    if rtype not in REPORTS:
        raise ReportError(f"알 수 없는 보고서입니다: {rtype}")
    _CUR.rtype = rtype
    return REPORTS[rtype](params or {})
