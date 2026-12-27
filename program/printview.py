# -*- coding: utf-8 -*-
"""보고서 인쇄 화면 — 보고서 엑셀(xlsx)을 A4 인쇄용 HTML로 바꾼다.

엑셀 파일이 원본이고, 이 모듈은 같은 파일을 읽어 화면에 그린다.
병합·열 너비·행 높이·글꼴·정렬·테두리·용지 방향·인쇄 제목행·인쇄 영역은 엑셀 설정을 그대로 따른다.
보고서에 쓰인 색(reports.py 의 NAVY·LIGHT 등)은 CSS 변수로 바꿔, 인쇄 화면에서 컬러/흑백을 고를 수 있게 한다.
쪽 나누기와 쪽 번호는 static/print.js 가 실제 행 높이를 재서 정한다.
"""
import html
import os
import re
from datetime import date, datetime, time

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter, range_boundaries

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")

# reports.py 가 쓰는 색 → 인쇄 테마 변수
FILL_VARS = {"1F3A5F": "var(--c-head)", "EEF2F8": "var(--c-sub)", "D8E4F0": "var(--c-total)",
             "F5F5F5": "var(--c-soft)", "EDEDED": "var(--c-form)"}
FONT_VARS = {"1F3A5F": "var(--c-title)", "FFFFFF": "var(--c-head-fg)", "555555": "var(--c-muted)",
             "C00000": "var(--c-red)", "FF0000": "var(--c-red)"}
LINE_VARS = {"A6A6A6": "var(--c-grid)", "333333": "var(--c-form-line)", "BBBBBB": "var(--c-hair)"}
BORDER_W = {"hair": ".5px solid", "thin": "1px solid", "medium": "2px solid", "thick": "3px solid",
            "double": "3px double", "dotted": "1px dotted", "dashed": "1px dashed", "mediumDashed": "2px dashed",
            "dashDot": "1px dashed", "mediumDashDot": "2px dashed", "dashDotDot": "1px dotted",
            "slantDashDot": "2px dashed"}
V_ALIGN = {"top": "top", "center": "middle", "bottom": "bottom", "justify": "middle", "distributed": "middle"}
DEFAULT_COL = 8.43     # 엑셀 기본 열 너비(글자 수)


def _rgb(color):
    """openpyxl Color → 'RRGGBB' (테마·인덱스 색은 None)"""
    if color is None or getattr(color, "type", None) != "rgb":
        return None
    v = str(color.rgb or "")
    return v[-6:].upper() if len(v) >= 6 else None


def _fill(cell):
    f = cell.fill
    if f is None or f.fill_type != "solid":
        return None
    return _rgb(f.fgColor)


def col_px(width):
    """엑셀 열 너비(글자 수) → 화면 픽셀 (엑셀 계산식과 같은 근사)"""
    return int(round(width * 7 + 5))


def _bounds(ws):
    """(첫 열, 첫 행, 끝 열, 끝 행) — 인쇄 영역이 있으면 그 안만"""
    area = ws.print_area
    if area:
        ref = str(area).split(",")[0]
        ref = ref.split("!")[-1].replace("$", "")
        try:
            c1, r1, c2, r2 = range_boundaries(ref)
            return c1, r1, c2, r2
        except ValueError:
            pass
    return 1, 1, max(1, ws.max_column), max(1, ws.max_row)


def _title_rows(ws):
    """인쇄 제목행 '$5:$5' → (5, 5)"""
    raw = ws.print_title_rows
    if not raw:
        return None
    m = re.match(r"\$?(\d+):\$?(\d+)", str(raw))
    return (int(m.group(1)), int(m.group(2))) if m else None


def fmt_value(v, number_format):
    """셀 값 → (표시 문자열, 숫자인지, 음수인지)"""
    if v is None:
        return "", False, False
    if isinstance(v, bool):
        return ("예" if v else "아니오"), False, False
    if isinstance(v, datetime):
        return (v.date().isoformat() if v.time() == time(0) else v.strftime("%Y-%m-%d %H:%M")), False, False
    if isinstance(v, date):
        return v.isoformat(), False, False
    if isinstance(v, (int, float)):
        nf = str(number_format or "")
        neg = v < 0
        if "#,##0" in nf:
            dec = 0
            m = re.search(r"#,##0\.(0+)", nf)
            if m:
                dec = len(m.group(1))
            return f"{v:,.{dec}f}", True, neg
        if isinstance(v, float):
            return (str(int(v)) if v.is_integer() else f"{v:g}"), True, neg
        return str(v), True, neg
    return str(v), False, False


def _border_css(cell_sides):
    out = []
    for side, b in cell_sides:
        if b is None or not b.style:
            continue
        w = BORDER_W.get(b.style, "1px solid")
        rgb = _rgb(b.color)
        color = LINE_VARS.get(rgb, f"#{rgb}") if rgb else "var(--c-grid)"
        out.append(f"border-{side}:{w} {color}")
    return out


class _SheetRenderer:
    def __init__(self, ws):
        self.ws = ws
        self.c1, self.r1, self.c2, self.r2 = _bounds(ws)
        self.ncols = self.c2 - self.c1 + 1
        self.merge_at = {}     # (행, 열) → (행 수, 열 수)
        self.covered = set()
        for rng in ws.merged_cells.ranges:
            mc1, mr1, mc2, mr2 = rng.min_col, rng.min_row, rng.max_col, rng.max_row
            if mc1 > self.c2 or mr1 > self.r2:
                continue
            mc2, mr2 = min(mc2, self.c2), min(mr2, self.r2)
            self.merge_at[(mr1, mc1)] = (mr2 - mr1 + 1, mc2 - mc1 + 1)
            for rr in range(mr1, mr2 + 1):
                for cc in range(mc1, mc2 + 1):
                    if (rr, cc) != (mr1, mc1):
                        self.covered.add((rr, cc))
        self.widths = []
        for c in range(self.c1, self.c2 + 1):
            dim = ws.column_dimensions.get(get_column_letter(c))
            w = dim.width if dim is not None and dim.customWidth and dim.width else DEFAULT_COL
            if dim is not None and dim.hidden:
                w = 0
            self.widths.append(col_px(w))
        self.total_w = sum(self.widths)
        self.skip_rows = set()
        self.title_text = ""
        self.sub_text = ""
        self.body_started = False

    # ---- 행 성격 (보고서 공통 서식에서 판단) ----
    def role(self, r, cells):
        fills = {_fill(c) for c, _, _ in cells}
        if any((c.font and c.font.sz and c.font.sz >= 14 and c.value) for c, _, _ in cells):
            return "title"
        if "1F3A5F" in fills:
            return "head"
        full = len(cells) == 1 and cells[0][2] == self.ncols
        if "D8E4F0" in fills:
            return "total"
        if "EEF2F8" in fills:
            return "section" if full else "sub"
        if full and cells[0][0].font is not None and _rgb(cells[0][0].font.color) == "555555":
            return "note"
        if not any(c.value not in (None, "") for c, _, _ in cells) and not any(c.border and (c.border.top.style or c.border.bottom.style) for c, _, _ in cells):
            return "gap"
        return ""

    def cell_html(self, cell, r, c, rs, cs, role):
        ws = self.ws
        text, is_num, neg = fmt_value(cell.value, cell.number_format)
        al = cell.alignment
        st, cls = [], []
        h = (al.horizontal if al is not None else None) or "general"
        if h in ("general", None):
            h = "right" if is_num else "left"
        if h in ("centerContinuous", "distributed", "fill", "justify"):
            h = "center" if h != "justify" else "justify"
        st.append(f"text-align:{h}")
        v = V_ALIGN.get((al.vertical if al is not None else None) or "center", "middle")
        if v != "middle":
            st.append(f"vertical-align:{v}")
        if al is not None and al.indent:
            st.append(f"padding-left:{6 + int(al.indent) * 9}px")
        f = cell.font
        if f is not None:
            if f.b and role != "head":
                st.append("font-weight:700")
            if f.i:
                st.append("font-style:italic")
            if f.sz and abs(float(f.sz) - 10) > 0.01:
                st.append(f"font-size:{float(f.sz):g}pt")
            rgb = _rgb(f.color)
            if rgb and rgb != "000000":
                st.append("color:" + FONT_VARS.get(rgb, f"#{rgb}"))
        fill = _fill(cell)
        if fill and fill != "FFFFFF":
            st.append("background:" + FILL_VARS.get(fill, f"#{fill}"))
        # 테두리: 병합 셀은 바깥쪽 셀의 테두리를 쓴다
        top = cell.border.top if cell.border else None
        left = cell.border.left if cell.border else None
        rc = ws.cell(row=r, column=c + cs - 1)
        bc = ws.cell(row=r + rs - 1, column=c)
        right = rc.border.right if rc.border else None
        bottom = bc.border.bottom if bc.border else None
        if cs > 1 and right is not None and not right.style and cell.border is not None:
            right = cell.border.right
        if rs > 1 and bottom is not None and not bottom.style and cell.border is not None:
            bottom = cell.border.bottom
        st += _border_css([("top", top), ("right", right), ("bottom", bottom), ("left", left)])
        if is_num:
            cls.append("num")
            if neg and "[Red]" in str(cell.number_format or ""):
                cls.append("neg")
        if cs == 1 and self.widths[c - self.c1] < 30:
            cls.append("nw")
        # '주민등록번호\n(사업자등록번호)'처럼 줄을 직접 나눈 짧은 머리말은 더 쪼개지 않는다
        if "\n" in text and max(len(x) for x in text.split("\n")) <= 10:
            cls.append("keep")
        # 내용
        body = html.escape(text).replace("\n", "<br>")
        if role == "title" and text:
            body = f'<span class="ttl">{body}</span>'
        elif text and v == "top" and "\n" in text and text.split("\n", 1)[0].isdigit():
            day, rest = text.split("\n", 1)
            body = f'<b class="day">{day}</b><br>' + html.escape(rest).replace("\n", "<br>")
        elif text and v == "top" and text.isdigit() and len(text) <= 2:
            body = f'<b class="day">{text}</b>'
        tag = "th" if role == "head" else "td"
        attrs = ""
        if cs > 1:
            attrs += f' colspan="{cs}"'
        if rs > 1:
            attrs += f' rowspan="{rs}"'
        if cls:
            attrs += f' class="{" ".join(cls)}"'
        if st:
            attrs += f' style="{";".join(st)}"'
        return f"<{tag}{attrs}>{body}</{tag}>", rs

    @staticmethod
    def _plain(cell):
        """테두리·채우기가 없는 셀인지 (엑셀처럼 글자가 옆 칸으로 넘쳐도 되는 자리)"""
        b = cell.border
        if b is not None and any(getattr(b, s).style for s in ("left", "right", "top", "bottom")):
            return False
        return _fill(cell) in (None, "FFFFFF")

    def _sign_box(self, r):
        """결재란(reports.Sheet.sign_box): '결/재' 칸 오른쪽의 직함들 → 오른쪽에 붙는 작은 결재표"""
        ws = self.ws
        for c in range(self.c1, self.c2 + 1):
            v = ws.cell(row=r, column=c).value
            if isinstance(v, str) and v.replace(" ", "") == "결\n재" and self.merge_at.get((r, c), (1, 1))[0] == 2:
                labels = [str(ws.cell(row=r, column=cc).value or "") for cc in range(c + 1, self.c2 + 1)]
                labels = [x for x in labels if x]
                ths = "".join(f"<th>{html.escape(x)}</th>" for x in labels)
                tds = "<td></td>" * len(labels)
                return (f'<tr class="r-sign"><td colspan="{self.ncols}" class="signwrap"><table class="sign">'
                        f'<tr><th class="cap" rowspan="2">결<br>재</th>{ths}</tr><tr>{tds}</tr></table></td></tr>')
        return None

    def row_html(self, r):
        ws = self.ws
        if r in self.skip_rows:
            return "", 1, "sign"
        sign = self._sign_box(r)
        if sign:
            self.skip_rows.add(r + 1)
            return sign, 1, "sign"
        cells = []
        c = self.c1
        while c <= self.c2:
            if (r, c) in self.covered:
                c += 1
                continue
            rs, cs = self.merge_at.get((r, c), (1, 1))
            cell = ws.cell(row=r, column=c)
            # 줄바꿈 없는 글자는 엑셀처럼 오른쪽 빈 칸으로 넘친다 (테두리 없는 자리만)
            al = cell.alignment
            if (rs == 1 and cs == 1 and isinstance(cell.value, str) and cell.value
                    and not (al is not None and al.wrap_text)
                    and (al is None or al.horizontal in (None, "general", "left")) and self._plain(cell)):
                while (c + cs <= self.c2 and (r, c + cs) not in self.covered and (r, c + cs) not in self.merge_at
                       and ws.cell(row=r, column=c + cs).value in (None, "") and self._plain(ws.cell(row=r, column=c + cs))):
                    cs += 1
            cells.append((cell, rs, cs))
            c += cs
        role = self.role(r, cells)
        parts, keep = [], 1
        for (cell, rs, cs) in cells:
            h, span = self.cell_html(cell, r, cell.column, rs, cs, role)
            parts.append(h)
            keep = max(keep, span)
        dim = ws.row_dimensions.get(r)
        attrs = []
        if role:
            attrs.append(f'class="r-{role}"')
        height = float(dim.height) if dim is not None and dim.height else 0
        # reports.Sheet.row 가 줄바꿈을 어림해 정한 높이(15pt 배수)는 버리고 내용에 맞춘다
        if height and not (role != "title" and height >= 30 and abs(height / 15 - round(height / 15)) < 1e-6):
            attrs.append(f'style="height:{height:g}pt"')
        if keep > 1:
            attrs.append(f'data-keep="{keep}"')
        if dim is not None and dim.hidden:
            return "", 1, role
        if role == "title" and not self.title_text:
            self.title_text = " ".join(str(cells[0][0].value or "").split())
        elif role == "note" and self.title_text and not self.sub_text and not self.body_started:
            self.sub_text = " ".join(str(cells[0][0].value or "").split())
        if role in ("head", "", "sub", "total", "section"):
            self.body_started = True
        return f"<tr {' '.join(attrs)}>{''.join(parts)}</tr>", keep, role

    def render(self):
        ws = self.ws
        rows = {}
        roles = {}
        for r in range(self.r1, self.r2 + 1):
            h, _, role = self.row_html(r)
            rows[r] = h
            roles[r] = role
        # 반복 제목행 = 엑셀 인쇄 제목행, 없으면 첫 머리글 행
        tr = _title_rows(ws)
        if not tr:
            first_head = next((r for r in range(self.r1, self.r2 + 1) if roles[r] == "head"), None)
            tr = (first_head, first_head) if first_head else None
        if tr and not (self.r1 <= tr[0] <= self.r2):
            tr = None
        # 인쇄 제목행이 병합 셀(rowspan) 한가운데를 자르지 않게
        if tr and any(rr < tr[0] <= rr + rs - 1 for (rr, _), (rs, _) in self.merge_at.items()):
            tr = None
        cols = "".join(f'<col style="width:{w}px">' for w in self.widths)
        if tr:
            top = "".join(rows[r] for r in range(self.r1, tr[0]))
            head = "".join(rows[r] for r in range(tr[0], tr[1] + 1))
            body = "".join(rows[r] for r in range(tr[1] + 1, self.r2 + 1))
        else:
            top, head, body = "", "", "".join(rows[r] for r in range(self.r1, self.r2 + 1))
        style = f'style="width:{self.total_w}px"'
        out = []
        if top:
            out.append(f'<table class="x top" {style}><colgroup>{cols}</colgroup><tbody>{top}</tbody></table>')
        out.append(f'<table class="x main" {style}><colgroup>{cols}</colgroup>'
                   + (f"<thead>{head}</thead>" if head else "") + f"<tbody>{body}</tbody></table>")
        return "".join(out)


def sheet_info(ws):
    rd = _SheetRenderer(ws)
    land = str(ws.page_setup.orientation or "") == "landscape"
    return rd, land


def report_title(fname):
    """'주간출납보고서_2026년_20261128_101500.xlsx' → '주간출납보고서 2026년'"""
    base = os.path.splitext(os.path.basename(fname))[0]
    base = re.sub(r"_\d{8}_\d{6}(_\d+)?$", "", base)
    return base.replace("_", " ").strip() or "보고서"


def _asset(name):
    with open(os.path.join(STATIC, name), encoding="utf-8") as f:
        return f.read()


def render(path, fname=None, church="", embed=False, inline_assets=False):
    """보고서 xlsx → 인쇄 화면 HTML 문자열"""
    fname = fname or os.path.basename(path)
    wb = load_workbook(path)
    title = report_title(fname)
    sheets = []
    for i, ws in enumerate(wb.worksheets):
        if ws.sheet_state != "visible":
            continue
        rd, land = sheet_info(ws)
        inner = rd.render()
        foot = " · ".join(x for x in (rd.title_text, rd.sub_text) if x)
        # 제목도 머리글도 없는 시트(주소 라벨)는 라벨 용지에 쪽 번호가 찍히지 않게 한다
        plain = ' data-plain="1"' if (not rd.title_text and "<thead>" not in inner) else ""
        if ws.title == "발급대장" and len(wb.worksheets) > 1:
            plain += ' data-off="1"'      # 교회 보관용이라 교인에게 줄 영수증과 함께 인쇄하지 않게
        if rd.title_text.replace(" ", "") == "기부금영수증":
            plain += ' data-own="1"'      # 쪽 번호를 교인마다 따로 (한 쪽이면 쪽 번호 없음)
        sheets.append(
            f'<template class="src" data-i="{i}" data-name="{html.escape(ws.title)}" data-w="{rd.total_w}"'
            f' data-land="{1 if land else 0}" data-foot="{html.escape(foot)}"{plain}>{inner}</template>')
    if inline_assets:
        css = f"<style>{_asset('print.css')}</style>"
        js = f"<script>{_asset('print.js')}</script>"
    else:
        css = '<link rel="stylesheet" href="/static/print.css">'
        js = '<script src="/static/print.js"></script>'
    esc = html.escape
    made = datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d %H:%M") if os.path.exists(path) else ""
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
{css}
</head>
<body class="theme-color{' embed' if embed else ''}" data-file="{esc(fname)}" data-title="{esc(title)}" data-church="{esc(church or '')}" data-made="{esc(made)}">
<div class="toolbar" id="toolbar">
  <div class="tb-title"><svg viewBox="0 0 24 24"><path d="M6 9V3h12v6M6 18H4v-7h16v7h-2M7 14h10v7H7z"/></svg>
    <div><b id="docTitle">{esc(title)}</b><small id="docInfo">인쇄 미리보기</small></div></div>
  <div class="tb-opts">
    <div class="seg" id="optTheme" title="인쇄 색상"><button data-v="color" class="on">컬러</button><button data-v="mono">흑백</button></div>
    <div class="seg" id="optOrient" title="용지 방향"><button data-v="auto" class="on">자동</button><button data-v="port">세로</button><button data-v="land">가로</button></div>
    <div class="dd" id="sheetBox"><button class="tb-btn" id="sheetBtn">시트 <span id="sheetCnt"></span> ▾</button>
      <div class="dd-menu" id="sheetMenu"><div class="dd-head"><button class="link" id="sheetAll">모두 선택</button><button class="link" id="sheetNone">모두 해제</button></div><div id="sheetList"></div></div></div>
    <select id="optFit" title="쪽 맞춤"><option value="auto">자동 맞춤</option><option value="page">한 쪽에 모두</option><option value="width">너비만 맞춤</option></select>
    <label class="chk" title="쪽 아래에 쪽 번호를 넣습니다"><input type="checkbox" id="optFoot" checked> 쪽 번호</label>
    <select id="optZoom" title="화면 배율 (인쇄에는 영향 없음)"><option value="fit">화면 맞춤</option><option value="0.75">75%</option><option value="1">100%</option><option value="1.25">125%</option></select>
  </div>
  <div class="tb-acts">
    <button class="tb-btn" id="actExcel" title="이 PC의 엑셀에서 엽니다"><svg viewBox="0 0 24 24"><path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9zM14 3v6h6M9 13l4 5M13 13l-4 5"/></svg>엑셀로 열기</button>
    <a class="tb-btn" id="actDown" href="/download/{esc(fname)}">내려받기</a>
    <button class="tb-btn primary" id="actPrint"><svg viewBox="0 0 24 24"><path d="M6 9V3h12v6M6 18H4v-7h16v7h-2M7 14h10v7H7z"/></svg>인쇄하기</button>
    <button class="tb-btn icon" id="actClose" title="닫기 (Esc)"><svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg></button>
  </div>
</div>
<div class="hint" id="hint">쪽 나눔은 실제 인쇄와 같습니다. 인쇄 창에서 <b>여백: 기본값</b>, <b>배율: 100</b>으로 두세요.</div>
<div id="pages"></div>
<div id="measure" aria-hidden="true"></div>
{''.join(sheets)}
{js}
</body>
</html>"""


def error_page(msg, status_title="보고서를 열 수 없습니다"):
    esc = html.escape
    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="UTF-8"><title>{esc(status_title)}</title>
<style>body{{font-family:'Malgun Gothic',sans-serif;background:#f1f4f9;color:#222838;display:flex;align-items:center;justify-content:center;height:100vh;margin:0}}
.box{{background:#fff;padding:28px 32px;border-radius:14px;box-shadow:0 8px 30px rgba(20,30,60,.12);max-width:460px;text-align:center}}
h1{{font-size:17px;margin:0 0 10px}}p{{color:#6d778b;font-size:14px;line-height:1.6;margin:0 0 16px}}
button{{font:inherit;background:#2f6fed;color:#fff;border:0;border-radius:9px;padding:8px 18px;cursor:pointer}}</style></head>
<body><div class="box"><h1>{esc(status_title)}</h1><p>{esc(msg)}</p>
<button onclick="(window.parent!==window&&window.parent.closePrint)?window.parent.closePrint():history.back()">닫기</button></div></body></html>"""
