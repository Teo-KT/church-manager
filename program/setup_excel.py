# -*- coding: utf-8 -*-
"""처음 시작하기: 엑셀 서식 만들기 → 작성본 업로드 → 기본 DB 구성"""
import os, re, zipfile, tempfile
from datetime import date, datetime

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

import store
from store import STORE, DATA_DIR, REPORT_DIR, BACKUP_DIR

NAVY = "1F3A5F"
HEAD_FILL = PatternFill("solid", fgColor=NAVY)
HEAD_FONT = Font(name="맑은 고딕", size=10, bold=True, color="FFFFFF")
BODY = Font(name="맑은 고딕", size=10)
TITLE = Font(name="맑은 고딕", size=15, bold=True, color=NAVY)
GUIDE = Font(name="맑은 고딕", size=9.5, color="777777")
SAMPLE = Font(name="맑은 고딕", size=10, color="9AA3B2", italic=True)
thin = Side(style="thin", color="C9D2E0")
BD = Border(left=thin, right=thin, top=thin, bottom=thin)

SHEET_INFO = "① 교회정보"
SHEET_AREA = "② 구역"
SHEET_MEMBER = "③ 교인"
SHEET_IN = "④ 수입계정"
SHEET_OUT = "⑤ 지출계정"
SHEET_EQUIP = "⑥ 비품"
SHEET_HELP = "★ 작성안내"

MEMBER_COLS = ["가족번호", "성명", "가족관계", "재적구분", "성별", "생일",
               "휴대폰", "주소", "직분", "신급", "소속기관", "구역", "등록일", "인도자", "예시"]
AREA_COLS = ["교구", "구역명", "비고"]
ACC_COLS = ["관 (큰 분류)", "항 (번호)", "목 (항목명)", "예산액"]
EQUIP_COLS = ["비품코드", "품목", "구입일", "금액", "기증자", "구입처", "비고"]

RELATIONS = ["본인", "처", "남편", "아들", "딸", "부", "모", "손자", "손녀", "며느리", "사위", "기타"]
GUBUNS = ["등록교인", "새신자", "전도대상", "타교회", "불출석", "비등록", "전출자", "사망자"]

# 표준 계정과목 (한국 교회 일반 양식 — 필요 없는 줄은 지우고 쓰면 됩니다)
STD_IN = [
    ("주일헌금", "1-1", "주일대예배", ""), ("주일헌금", "1-2", "주일오후예배", ""),
    ("주일헌금", "1-3", "수요예배", ""), ("주일헌금", "1-4", "새벽기도회", ""),
    ("십일조헌금", "2-1", "십일조", ""),
    ("감사헌금", "3-1", "일반감사헌금", ""), ("감사헌금", "3-2", "생일감사헌금", ""),
    ("감사헌금", "3-3", "첫열매감사헌금", ""), ("감사헌금", "3-4", "심방감사헌금", ""),
    ("절기헌금", "4-1", "신년감사헌금", ""), ("절기헌금", "4-2", "부활절헌금", ""),
    ("절기헌금", "4-3", "맥추감사헌금", ""), ("절기헌금", "4-4", "추수감사헌금", ""),
    ("절기헌금", "4-5", "성탄감사헌금", ""),
    ("지정헌금", "5-1", "건축헌금", ""), ("지정헌금", "5-2", "선교헌금", ""),
    ("지정헌금", "5-3", "장학헌금", ""), ("지정헌금", "5-4", "구제헌금", ""),
    ("지정헌금", "5-5", "교육헌금", ""),
    ("기타헌금", "6-1", "특별헌금", ""), ("기타헌금", "6-2", "부흥회헌금", ""),
    ("기타헌금", "6-3", "기타수입", ""),
    ("자본수입", "7-1", "전년이월", ""), ("자본수입", "7-2", "이자수입", ""),
]
STD_OUT = [
    ("시설비", "1-01", "임대관리비", ""), ("시설비", "1-02", "수리비", ""),
    ("시설비", "1-03", "공과금", ""), ("시설비", "1-04", "비품비", ""),
    ("시설비", "1-05", "소모품비", ""), ("시설비", "1-06", "화재보험료", ""),
    ("사무비", "2-01", "사무용품비", ""), ("사무비", "2-02", "회의비", ""),
    ("사무비", "2-03", "도서비", ""), ("사무비", "2-04", "교통비", ""),
    ("사무비", "2-05", "식사비", ""),
    ("교단행정", "3-01", "상회비", ""), ("교단행정", "3-02", "임직행사비", ""),
    ("인건비", "4-01", "담임목사사례비", ""), ("인건비", "4-02", "부목사사례비", ""),
    ("인건비", "4-03", "전도사사례비", ""), ("인건비", "4-04", "사무원급여", ""),
    ("인건비", "4-05", "4대보험료", ""), ("인건비", "4-06", "퇴직적립금", ""),
    ("예배비", "5-01", "성례비", ""), ("예배비", "5-02", "행사비", ""),
    ("예배비", "5-03", "강사사례비", ""), ("예배비", "5-04", "주보인쇄비", ""),
    ("예배비", "5-05", "찬양대유지비", ""),
    ("교육비", "6-01", "영아부", ""), ("교육비", "6-02", "유아유치부", ""),
    ("교육비", "6-03", "유초등부", ""), ("교육비", "6-04", "중고등부", ""),
    ("교육비", "6-05", "청년대학부", ""), ("교육비", "6-06", "장년부", ""),
    ("교육비", "6-07", "교육교재비", ""),
    ("전도비", "7-01", "심방교통비", ""), ("전도비", "7-02", "전도물품비", ""),
    ("봉사비", "8-01", "구제지원금", ""), ("봉사비", "8-02", "경조비", ""),
    ("봉사비", "8-03", "장학금", ""),
    ("선교비", "9-01", "선교사후원", ""), ("선교비", "9-02", "선교단체후원", ""),
    ("적립금", "10-01", "건축적립금", ""), ("적립금", "10-02", "예비비", ""),
]


# ================= 서식 만들기 =================
def _head(ws, cols, row=1):
    for i, c in enumerate(cols, 1):
        cell = ws.cell(row=row, column=i, value=c)
        cell.fill = HEAD_FILL
        cell.font = HEAD_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = BD
    ws.row_dimensions[row].height = 22
    ws.freeze_panes = ws.cell(row=row + 1, column=1)


def _widths(ws, ws_list):
    for i, w in enumerate(ws_list, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


def _note(ws, row, text, span=6):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=span)
    c = ws.cell(row=row, column=1, value=text)
    c.font = GUIDE
    c.alignment = Alignment(vertical="center")


def make_template(path=None):
    """작성용 엑셀 서식 생성. 경로 반환."""
    path = path or os.path.join(tempfile.gettempdir(), f"초기설정_서식_{datetime.now():%H%M%S}.xlsx")
    wb = Workbook()

    # ---------- 작성안내 ----------
    ws = wb.active
    ws.title = SHEET_HELP
    _widths(ws, [4, 100])
    ws["B1"] = "교회관리 프로그램 — 처음 시작하기 서식"
    ws["B1"].font = TITLE
    lines = [
        "",
        "이 파일에 교회 자료를 입력한 뒤, 프로그램에서 [업로드]하면 기본 자료가 한 번에 만들어집니다.",
        "",
        "■ 작성 순서",
        "   ① 교회정보 — 교회 이름, 담임목사, 주소, 시작 연도를 적습니다. (필수)",
        "   ② 구역 — 교구/구역 이름을 적습니다. 구역을 안 쓰면 비워두어도 됩니다.",
        "   ③ 교인 — 교인 명단을 적습니다. 나중에 프로그램에서 한 명씩 추가해도 됩니다.",
        "   ④ 수입계정 / ⑤ 지출계정 — 헌금·지출 항목입니다. 일반적인 항목을 미리 채워두었으니",
        "        쓰지 않는 줄은 지우고, 필요한 줄은 추가하세요. (예산액은 비워두어도 됩니다)",
        "   ⑥ 비품 — 선택 사항입니다.",
        "",
        "■ 꼭 지켜주세요",
        "   • 첫 줄(제목)은 지우거나 순서를 바꾸지 마세요.",
        "   • 시트 이름을 바꾸지 마세요.",
        "   • 회색 글씨로 적힌 예시 줄은 지우고 실제 자료를 넣으세요. (비고/예시 칸에 '예시'라고 적힌 줄은 올릴 때 건너뜁니다)",
        "   • 날짜는 2026-03-08 처럼 적거나, 엑셀 날짜 형식으로 넣으면 됩니다.",
        "",
        "■ 교인 시트 작성 요령",
        "   • 가족번호: 같은 가정끼리 같은 번호(0001, 0002 …)를 적습니다. 비워두면 각자 다른 가정으로 처리됩니다.",
        "   • 가족관계: 가정의 대표는 '본인'으로 적어주세요.",
        "   • 재적구분: 등록교인 / 새신자 / 전도대상 / 타교회 / 불출석 / 비등록 / 전출자 / 사망자",
        "   • 구역: ② 구역 시트에 적은 '구역명'과 똑같이 적으면 연결됩니다.",
        "   • 교인번호는 프로그램이 자동으로 만들어 줍니다.",
        "",
        "■ 업로드하는 곳",
        "   프로그램 → 설정 → 데이터관리 → [엑셀 서식으로 만들기] → 파일 선택 → [③ 올려서 만들기]",
        "",
        "※ 이미 자료가 들어있는 상태에서 업로드하면 덮어쓰기 확인을 한 번 더 묻습니다.",
        "※ 업로드 전 자료는 자동으로 백업 폴더에 보관됩니다.",
    ]
    for i, t in enumerate(lines, 2):
        ws.cell(row=i, column=2, value=t).font = BODY if not t.startswith("■") else Font(
            name="맑은 고딕", size=11, bold=True, color=NAVY)

    # ---------- 교회정보 ----------
    ws = wb.create_sheet(SHEET_INFO)
    _widths(ws, [22, 46, 40])
    _head(ws, ["항목", "값", "설명"])
    rows = [
        ("교회명", "○○교회", "필수 — 보고서·영수증에 인쇄됩니다"),
        ("담임목사", "홍길동", "기부금영수증에 인쇄됩니다"),
        ("주소", "서울특별시 ○○구 ○○로 00", "기부금영수증에 인쇄됩니다"),
        ("전화", "02-000-0000", ""),
        ("고유번호", "", "고유번호증의 번호 (기부금영수증에 필요)"),
        ("시작연도", date.today().year, "이 연도의 예산 장부를 만듭니다"),
        ("교구명칭", "교구", "교회에서 쓰는 명칭 (예: 교구, 지역)"),
        ("구역명칭", "구역", "교회에서 쓰는 명칭 (예: 구역, 목장, 셀)"),
    ]
    for i, (a, b, c) in enumerate(rows, 2):
        ws.cell(row=i, column=1, value=a).font = Font(name="맑은 고딕", size=10, bold=True)
        ws.cell(row=i, column=2, value=b).font = BODY
        ws.cell(row=i, column=3, value=c).font = GUIDE
        for j in (1, 2):
            ws.cell(row=i, column=j).border = BD

    # ---------- 구역 ----------
    ws = wb.create_sheet(SHEET_AREA)
    _widths(ws, [18, 20, 30])
    _head(ws, AREA_COLS)
    for i, (a, b) in enumerate([("1교구", "1구역"), ("1교구", "2구역"), ("2교구", "3구역")], 2):
        ws.cell(row=i, column=1, value=a).font = SAMPLE
        ws.cell(row=i, column=2, value=b).font = SAMPLE
        ws.cell(row=i, column=3, value="예시").font = GUIDE

    # ---------- 교인 ----------
    ws = wb.create_sheet(SHEET_MEMBER)
    _widths(ws, [10, 12, 10, 11, 7, 12, 15, 34, 10, 10, 14, 12, 12, 10, 8])
    _head(ws, MEMBER_COLS)
    samples = [
        ("0001", "홍길동", "본인", "등록교인", "남", "1975-06-21", "010-1234-5678",
         "서울시 ○○구 ○○로 12", "집사", "세례", "장년부(남)", "1구역", "2015-03-08", "", "예시"),
        ("0001", "김믿음", "처", "등록교인", "여", "1978-02-14", "010-2345-6789",
         "서울시 ○○구 ○○로 12", "권사", "세례", "장년부(여)", "1구역", "2015-03-08", "홍길동", "예시"),
        ("0001", "홍소망", "딸", "등록교인", "여", "2008-09-30", "", "", "", "유아세례",
         "중고등부", "1구역", "2015-03-08", "", "예시"),
        ("0002", "박온유", "본인", "새신자", "여", "1990-11-05", "010-3456-7890",
         "서울시 ○○구 ○○로 34", "", "원입", "청년대학부", "2구역", "2026-01-11", "김믿음", "예시"),
    ]
    for i, row in enumerate(samples, 2):
        for j, v in enumerate(row, 1):
            c = ws.cell(row=i, column=j, value=v)
            c.font = SAMPLE
            c.border = BD
    _note(ws, len(samples) + 3, "↑ 위 4줄은 작성 예시입니다(마지막 열이 '예시'인 줄은 올릴 때 건너뜁니다). "
                                "지우고 실제 교인 명단을 입력하세요. 가족번호가 같으면 한 가정으로 묶입니다.", span=15)
    dv1 = DataValidation(type="list", formula1='"' + ",".join(RELATIONS) + '"', allow_blank=True)
    dv2 = DataValidation(type="list", formula1='"' + ",".join(GUBUNS) + '"', allow_blank=True)
    dv3 = DataValidation(type="list", formula1='"남,여"', allow_blank=True)
    ws.add_data_validation(dv1); dv1.add(f"C2:C2000")
    ws.add_data_validation(dv2); dv2.add(f"D2:D2000")
    ws.add_data_validation(dv3); dv3.add(f"E2:E2000")

    # ---------- 수입/지출 계정 ----------
    for title, data in ((SHEET_IN, STD_IN), (SHEET_OUT, STD_OUT)):
        ws = wb.create_sheet(title)
        _widths(ws, [22, 12, 26, 16, 40])
        _head(ws, ACC_COLS)
        for i, (g, h, m, b) in enumerate(data, 2):
            ws.cell(row=i, column=1, value=g).font = BODY
            ws.cell(row=i, column=2, value=h).font = BODY
            ws.cell(row=i, column=3, value=m).font = BODY
            ws.cell(row=i, column=4, value=b).font = BODY
            ws.cell(row=i, column=4).number_format = "#,##0"
            for j in range(1, 5):
                ws.cell(row=i, column=j).border = BD
        ws.cell(row=1, column=5, value="일반적인 항목을 미리 채워두었습니다. 필요 없는 줄은 지우고, 필요한 줄은 추가하세요.").font = GUIDE

    # ---------- 비품 ----------
    ws = wb.create_sheet(SHEET_EQUIP)
    _widths(ws, [12, 30, 13, 14, 14, 30, 24])
    _head(ws, EQUIP_COLS)
    ws.cell(row=2, column=1, value="001-01").font = SAMPLE
    ws.cell(row=2, column=2, value="강대상").font = SAMPLE
    ws.cell(row=2, column=3, value="2020-05-10").font = SAMPLE
    ws.cell(row=2, column=4, value=350000).font = SAMPLE
    ws.cell(row=2, column=7, value="예시").font = GUIDE
    _note(ws, 4, "↑ 예시입니다. 비품 관리를 안 하시면 이 시트는 비워두세요.", span=7)

    os.makedirs(os.path.dirname(path), exist_ok=True)
    wb.save(path)
    return path


# ================= 업로드 읽기 =================
def _s(v):
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _d(v):
    return store.norm_date(v)


def _phone(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        s = str(int(v))
        return ("0" + s) if len(s) in (9, 10) and s[0] in "1" else s
    return _s(v)


def _num(v):
    t = _s(v).replace(",", "").replace("원", "")
    if not t:
        return ""
    try:
        return int(float(t))
    except ValueError:
        return None


def _rows(wb, sheet, cols, required=True):
    """(헤더 확인 후) 값 있는 행 [(엑셀 행번호, dict)]"""
    if sheet not in wb.sheetnames:
        return []
    ws = wb[sheet]
    it = ws.iter_rows(values_only=True)
    head = next(it, None) or ()
    head = [_s(h) for h in head]
    idx = {}
    for c in cols:
        if c in head:
            idx[c] = head.index(c)
    must = [c for c in cols if c != "예시"]
    if required and len([c for c in must if c in idx]) < len(must):
        lost = [c for c in must if c not in idx]
        raise ValueError(f"'{sheet}' 시트의 첫 줄(제목)이 서식과 다릅니다. 없는 제목: {', '.join(lost)} "
                         f"— 제목 줄은 지우거나 바꾸지 마세요.")
    out = []
    for n, row in enumerate(it, 2):
        if not row or all(c is None or str(c).strip() == "" for c in row):
            continue
        rec = {c: (row[i] if i < len(row) else None) for c, i in idx.items()}
        out.append((n, rec))
    return out


SAMPLE_NAMES = {"홍길동", "김믿음", "홍소망", "박온유"}


def _is_sample(v):
    return _s(v) in ("예시",) or _s(v).startswith("←")


def import_workbook(path, overwrite=False, keep_samples=False):
    """작성된 서식을 읽어 기본 DB를 만든다. 전부 검증한 뒤 한꺼번에 반영한다."""
    wb = load_workbook(path, data_only=True)
    need = [SHEET_INFO, SHEET_MEMBER, SHEET_IN, SHEET_OUT]
    missing = [s for s in need if s not in wb.sheetnames]
    if missing:
        raise ValueError("서식 파일이 아닙니다. 없는 시트: " + ", ".join(missing)
                         + " (프로그램에서 내려받은 [초기설정_서식.xlsx]을 사용하세요)")
    has_data = bool(STORE.data.get("교인")) or bool(STORE.data.get("계정과목"))
    if has_data and not overwrite:
        raise ValueError("이미 자료가 있습니다. 덮어쓰려면 '기존 자료를 지우고 새로 만들기'를 선택하세요.")
    warn = []

    # ---------- ① 교회정보 ----------
    info = {}
    for _, rec in _rows(wb, SHEET_INFO, ["항목", "값"]):
        k, v = _s(rec["항목"]), _s(rec["값"])
        if k:
            info[k] = v
    church = info.get("교회명", "")
    if not church or church == "○○교회":
        raise ValueError("① 교회정보 시트에 실제 '교회명'을 입력해 주세요.")
    settings = {}
    for k in ["교회명", "담임목사", "주소", "전화", "고유번호", "교구명칭", "구역명칭"]:
        if k in info:
            v = info[k]
            if v in ("홍길동", "서울특별시 ○○구 ○○로 00", "02-000-0000"):
                v = ""
            settings[k] = v
    year = re.sub(r"\D", "", _s(info.get("시작연도")) or str(date.today().year))
    if len(year) == 2:
        year = "20" + year
    if len(year) != 4:
        raise ValueError("① 교회정보의 '시작연도'를 4자리로 적어 주세요 (예: 2027)")

    # ---------- ② 구역 ----------
    areas, seen_gu = [], {}
    for n, rec in _rows(wb, SHEET_AREA, AREA_COLS, required=False):
        gu, name = _s(rec.get("교구")), _s(rec.get("구역명"))
        if not name or (not keep_samples and _is_sample(rec.get("비고"))):
            continue
        if gu not in seen_gu:
            seen_gu[gu] = len(seen_gu) + 1
        gi = seen_gu[gu]
        ci = sum(1 for a in areas if a["교구"] == gu) + 1
        if any(a["교구"] == gu and a["구역"] == name for a in areas):
            warn.append(f"② 구역 {n}행: '{gu} {name}'이 중복되어 한 번만 넣었습니다")
            continue
        areas.append({"구역번호": f"{gi:02d}{ci:02d}01", "교구": gu, "구역": name, "구역명": name, "인원": 0})
    by_name = {}
    for a in areas:
        by_name.setdefault(a["구역"], []).append(a)
        by_name.setdefault(f"{a['교구']}/{a['구역']}", []).append(a)
        by_name.setdefault(f"{a['교구']} {a['구역']}", []).append(a)

    # ---------- ③ 교인 ----------
    raw = []
    for n, rec in _rows(wb, SHEET_MEMBER, MEMBER_COLS):
        name = _s(rec.get("성명"))
        if not name:
            continue
        if not keep_samples and _is_sample(rec.get("예시")):
            continue
        if "예시" not in rec and name in SAMPLE_NAMES:
            warn.append(f"③ 교인 {n}행: '{name}'은 예시 이름과 같습니다. 실제 교인이 아니면 프로그램에서 지우세요")
        raw.append((n, rec, name))
    used_f = set()
    for _, rec, _ in raw:
        f0 = re.sub(r"\D", "", _s(rec.get("가족번호")))
        if f0 and len(f0) <= 4:
            used_f.add(int(f0))
    next_f = (max(used_f) + 1) if used_f else 1
    members, families, fam_seq = [], {}, {}
    for n, rec, name in raw:
        f0 = re.sub(r"\D", "", _s(rec.get("가족번호")))
        if f0 and len(f0) > 4:
            warn.append(f"③ 교인 {n}행 {name}: 가족번호 '{f0}'가 4자리를 넘어 새 번호를 붙였습니다")
            f0 = ""
        if f0:
            fcode = f0.zfill(4)
        else:
            while next_f in used_f:
                next_f += 1
            if next_f > 9999:
                raise ValueError("가족번호가 9999를 넘습니다")
            used_f.add(next_f)
            fcode = f"{next_f:04d}"
        fam_seq[fcode] = fam_seq.get(fcode, 0) + 1
        if fam_seq[fcode] > 99:
            raise ValueError(f"가족번호 {fcode}에 99명이 넘게 적혀 있습니다")
        code = f"{fcode}{fam_seq[fcode]:02d}"
        area_name = _s(rec.get("구역"))
        ano = ""
        if area_name:
            hit = by_name.get(area_name, [])
            if len(hit) == 1:
                ano = hit[0]["구역번호"]
            elif len(hit) > 1:
                warn.append(f"③ 교인 {n}행 {name}: 구역 '{area_name}'이 여러 교구에 있어 '교구/구역명'으로 적어야 합니다")
            else:
                warn.append(f"③ 교인 {n}행 {name}: 구역 '{area_name}'을 ② 구역 시트에서 찾지 못했습니다")
        gubun = _s(rec.get("재적구분")) or "등록교인"
        if gubun not in GUBUNS:
            warn.append(f"③ 교인 {n}행 {name}: 재적구분 '{gubun}'을 '등록교인'으로 처리했습니다")
            gubun = "등록교인"
        sex = _s(rec.get("성별"))
        if sex and sex not in ("남", "여"):
            warn.append(f"③ 교인 {n}행 {name}: 성별 '{sex}'을 비워 두었습니다 (남/여)")
            sex = ""
        m = store.blank("교인")
        m.update({"교인번호": code, "성명": name, "가족번호": fcode,
                  "가족관계": _s(rec.get("가족관계")) or ("본인" if fam_seq[fcode] == 1 else ""),
                  "재적구분": gubun, "구역번호": ano, "인도자": _s(rec.get("인도자")), "성별": sex,
                  "휴대폰": _phone(rec.get("휴대폰")), "주소": _s(rec.get("주소")), "직분": _s(rec.get("직분")),
                  "신급": _s(rec.get("신급")), "소속기관": _s(rec.get("소속기관"))})
        for col in ("생일", "등록일"):
            v = _d(rec.get(col))
            if v and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
                warn.append(f"③ 교인 {n}행 {name}: {col} '{v}'을 날짜로 읽지 못해 비워 두었습니다 (예: 1975-06-21)")
                v = ""
            m[col] = v
        members.append(m)
        fam = families.setdefault(fcode, {"가족번호": fcode, "대표성도": "", "가족수": 0,
                                          "사진경로": "", "가족사항": ""})
        fam["가족수"] += 1
        if m["가족관계"] == "본인" or not fam["대표성도"]:
            fam["대표성도"] = name
    dup = {}
    for m in members:
        dup.setdefault((m["성명"], m["생일"]), []).append(m["교인번호"])
    for (nm, bd), lst in dup.items():
        if len(lst) > 1 and bd:
            warn.append(f"같은 이름·생일의 교인이 {len(lst)}명 있습니다: {nm} ({', '.join(lst)})")
    for a in areas:
        a["인원"] = sum(1 for m in members if m["구역번호"] == a["구역번호"])

    # ---------- ④⑤ 계정과목 ----------
    yno = f"{year}01"
    accounts = []
    for sheet, gubun in ((SHEET_IN, "수입"), (SHEET_OUT, "지출")):
        gwan_idx, cur_gwan, item_idx = 0, None, 0
        for n, rec in _rows(wb, sheet, ACC_COLS):
            gwan, hang, mok = _s(rec.get(ACC_COLS[0])), _s(rec.get(ACC_COLS[1])), _s(rec.get(ACC_COLS[2]))
            if not gwan or not mok:
                if gwan or mok:
                    warn.append(f"{sheet} {n}행: 관과 목을 모두 적어야 해서 건너뛰었습니다")
                continue
            if gwan != cur_gwan:
                cur_gwan, gwan_idx, item_idx = gwan, gwan_idx + 1, 0
            item_idx += 1
            bud = _num(rec.get(ACC_COLS[3]))
            if bud is None:
                warn.append(f"{sheet} {n}행 {mok}: 예산액을 숫자로 읽지 못해 비워 두었습니다")
                bud = ""
            accounts.append({"장부번호": yno, "구분": gubun, "계정코드": f"{gwan_idx:02d}{item_idx:02d}01",
                             "관": gwan, "항": hang, "목": mok, "예산액": bud, "참고액": ""})
    if not any(a["구분"] == "수입" for a in accounts) or not any(a["구분"] == "지출" for a in accounts):
        raise ValueError("④ 수입계정 / ⑤ 지출계정 시트에 항목을 하나 이상 적어 주세요.")
    book = {"장부번호": yno, "연도": year, "장부명": f"{year}년도 예산", "구분": "일반예산",
            "시작일": f"{year}-01-01", "종료일": f"{year}-12-31", "전년이월": "",
            "수입표시레벨": 3, "지출표시레벨": 3, "비고": "엑셀 서식으로 생성"}

    # ---------- ⑥ 비품 ----------
    equips = []
    for n, rec in _rows(wb, SHEET_EQUIP, EQUIP_COLS, required=False):
        if not _s(rec.get("품목")) or (not keep_samples and _is_sample(rec.get("비고"))):
            continue
        amt = _num(rec.get("금액"))
        equips.append({"비품코드": _s(rec.get("비품코드")), "품목": _s(rec.get("품목")), "구입일": _d(rec.get("구입일")),
                       "금액": amt if amt is not None else "", "기증자": _s(rec.get("기증자")),
                       "구입처": _s(rec.get("구입처")), "비고": _s(rec.get("비고"))})

    # ---------- 반영 (백업 → 메모리 교체 → 한꺼번에 저장, 실패 시 되돌림) ----------
    prev = ""
    if os.path.exists(DATA_DIR) and any(f.endswith(".xlsx") for f in os.listdir(DATA_DIR)):
        prev = STORE.backup("초기설정전백업")
    snapshot = {k: list(v) for k, v in STORE.data.items()}
    snap_info = [dict(r) for r in STORE.data.get("교회정보", [])]
    old_books = [str(b["장부번호"]) for b in STORE.data.get("장부", [])]
    ids = lambda rows: [dict(r, _id=store.new_id()) for r in rows]
    try:
        for k, v in settings.items():
            STORE.set_setting(k, v)
        if not STORE.setting("기부금단체유형"):
            STORE.set_setting("기부금단체유형", "종교단체")
        if not STORE.setting("기부금코드"):
            STORE.set_setting("기부금코드", "41")
        STORE.data["구역"] = ids(areas)
        STORE.data["교인"] = ids(members)
        STORE.data["가족"] = ids(sorted(families.values(), key=lambda f: f["가족번호"]))
        for sh in ("분가", "심방", "이력", "기도", "출결"):
            STORE.data[sh] = []
        STORE.data["행사연혁"] = STORE.data.get("행사연혁", []) if not overwrite else []
        STORE.data["장부"] = ids([book])
        STORE.data["계정과목"] = ids(accounts)
        STORE.data["비품"] = ids(equips)
        STORE.data["영수증발급"] = []
        STORE.trans_cache.clear()
        STORE.trans_cache[yno] = []
        STORE.save_files(["설정DB", "교적DB", "재정DB", "비품DB", "출결DB"], sync=True)
        STORE.save_transactions(yno, sync=True)
    except Exception:
        STORE.data.clear()
        STORE.data.update(snapshot)
        STORE.data["교회정보"] = snap_info
        STORE.trans_cache.clear()
        raise
    for old in old_books:  # 예전 장부의 거래 파일 정리 (백업 zip에 보관됨)
        if old != yno:
            p = os.path.join(store.TRANS_DIR, f"거래_{old}.xlsx")
            try:
                os.remove(p)
            except OSError:
                pass
    return {"교회명": church, "장부": book["장부명"], "장부번호": yno,
            "구역": len(areas), "교인": len(members), "가족": len(families),
            "수입계정": sum(1 for a in accounts if a["구분"] == "수입"),
            "지출계정": sum(1 for a in accounts if a["구분"] == "지출"),
            "비품": len(equips), "경고": warn, "이전백업": prev}
# EOF-setup_excel