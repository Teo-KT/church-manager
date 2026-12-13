# -*- coding: utf-8 -*-
"""엑셀 파일로 한꺼번에 올리기 — 읽어서 '미리보기'만 만들고, 사용자가 확인한 줄만 등록한다.

- 재정: 날짜·구분·계정·이름·금액 (은행 거래내역처럼 입금/출금 열이 따로 있어도 됨)
- 교인: 새 교인 추가 + 기존 교인 고치기 (교인번호가 있으면 고치기)
"""
import csv, io, os, re, tempfile
from datetime import date, datetime

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

import store
from store import STORE, SCHEMA, to_int, norm_date, is_active
import util


class BulkError(ValueError):
    pass


HEAD_FILL = PatternFill("solid", fgColor="1F3A5F")
HEAD_FONT = Font(name="맑은 고딕", size=10, bold=True, color="FFFFFF")
GUIDE = Font(name="맑은 고딕", size=9.5, color="888888", italic=True)


def _clean(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, (datetime, date)):
        return v
    return str(v).strip()


def read_table(path):
    """xlsx / xlsm / csv → 행 목록(list[list]). 첫 시트(또는 '입력' 시트)."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        raw = open(path, "rb").read()
        for enc in ("utf-8-sig", "cp949"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise BulkError("CSV 글자 인코딩을 알 수 없습니다. 엑셀에서 xlsx로 저장해 올려 주세요.")
        return [[_clean(c) for c in r] for r in csv.reader(io.StringIO(text))]
    if ext not in (".xlsx", ".xlsm", ".xls", ".htm", ".html"):
        raise BulkError("엑셀(xlsx·xls) 또는 CSV 파일만 올릴 수 있습니다.")
    head = open(path, "rb").read(2048)
    if head.lstrip()[:1] == b"<":   # 은행에서 받은 'xls' 중에는 사실 웹페이지(HTML 표)인 파일이 많음
        return _read_html_table(path)
    if ext == ".xls" or head[:4] == b"\xd0\xcf\x11\xe0":
        try:
            from python_calamine import CalamineWorkbook
            wb = CalamineWorkbook.from_path(path)
            name = "입력" if "입력" in wb.sheet_names else wb.sheet_names[0]
            return [[_clean(c) for c in r] for r in wb.get_sheet_by_name(name).to_python(skip_empty_area=False)]
        except Exception as e:
            raise BulkError(f"xls 파일을 읽지 못했습니다. 엑셀에서 열어 '다른 이름으로 저장 → xlsx'로 바꿔 올려 주세요. ({e})")
    wb = load_workbook(path, data_only=True, read_only=True)
    try:
        ws = wb["입력"] if "입력" in wb.sheetnames else wb.worksheets[0]
        return [[_clean(c) for c in r] for r in ws.iter_rows(values_only=True)]
    finally:
        wb.close()


def _read_html_table(path):
    from html.parser import HTMLParser
    raw = open(path, "rb").read()
    m = re.search(rb'charset=["\']?([\w-]+)', raw[:4000], re.I)
    encs = ([m.group(1).decode()] if m else []) + ["utf-8", "cp949"]
    text = None
    for enc in encs:
        try:
            text = raw.decode(enc)
            break
        except (UnicodeDecodeError, LookupError):
            continue
    if text is None:
        raise BulkError("파일 글자 인코딩을 알 수 없습니다.")

    class P(HTMLParser):
        def __init__(self):
            super().__init__()
            self.rows, self.row, self.cell, self.in_cell = [], None, [], False

        def handle_starttag(self, tag, attrs):
            if tag == "tr":
                self.row = []
            elif tag in ("td", "th") and self.row is not None:
                self.in_cell, self.cell = True, []
            elif tag == "br" and self.in_cell:
                self.cell.append(" ")

        def handle_endtag(self, tag):
            if tag in ("td", "th") and self.row is not None and self.in_cell:
                self.row.append(re.sub(r"\s+", " ", "".join(self.cell)).strip())
                self.in_cell = False
            elif tag == "tr" and self.row is not None:
                self.rows.append(self.row)
                self.row = None

        def handle_data(self, data):
            if self.in_cell:
                self.cell.append(data)
    p = P()
    p.feed(text)
    if not p.rows:
        raise BulkError("파일에서 표를 찾지 못했습니다.")
    return p.rows


def find_header(rows, aliases, need=2):
    """처음 40줄에서 제목 줄 찾기. → (제목줄 번호, {키: 열번호}). 별칭은 앞에 있을수록 우선."""
    best = (None, {})
    for i, r in enumerate(rows[:40]):
        cells = [re.sub(r"\s+", "", str(c)) for c in r]
        found = {}
        for key, names in aliases.items():
            for n in names:
                hit = next((j for j, c in enumerate(cells) if c and j not in found.values()
                            and (c == n or (len(n) > 1 and c.startswith(n)))), None)
                if hit is not None:
                    found[key] = hit
                    break
        if len(found) > len(best[1]):
            best = (i, found)
    if best[0] is None or len(best[1]) < need:
        raise BulkError("제목 줄(날짜·이름·금액 같은 열 이름)을 찾지 못했습니다. 첫 줄에 열 이름을 적어 주세요.")
    return best


def _date(v, year_hint=None):
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    s = str(v or "").strip()
    if not s:
        return ""
    s2 = re.sub(r"\s.*$", "", s) if re.match(r"^\d{4}[-./]\d", s) else s
    d = norm_date(s2)
    if util.is_iso(d):
        return d
    m = re.match(r"^(\d{1,2})[-./월\s]+(\d{1,2})일?$", s)
    if m and year_hint:
        try:
            return date(int(year_hint), int(m.group(1)), int(m.group(2))).isoformat()
        except ValueError:
            return ""
    if re.fullmatch(r"\d{5}", s):  # 엑셀 날짜 일련번호
        try:
            from datetime import timedelta
            return (date(1899, 12, 30) + timedelta(days=int(s))).isoformat()
        except Exception:
            return ""
    return ""


# ================= 재정 =================
FIN_ALIASES = {
    "날짜": ["날짜", "일자", "거래일", "거래일자", "거래일시", "입금일", "년월일", "거래날짜"],
    "구분": ["구분", "수입/지출", "수입지출", "입출구분", "거래구분"],
    "계정코드": ["계정코드", "코드"],
    "관": ["관"],
    "계정": ["계정", "계정과목", "항목", "헌금종류", "헌금항목", "과목", "목", "헌금"],
    "교인번호": ["교인번호"],
    "이름": ["이름", "성명", "헌금자", "교인", "입금자", "입금자명", "보낸분", "보낸사람", "보내는분", "받는분", "받는사람",
           "의뢰인", "수취인", "기재내용", "내용", "거래내용", "내역", "통장메모", "거래기록사항"],
    "적요": ["적요", "거래종류", "거래방법", "처리점"],
    "금액": ["금액", "액수", "헌금액"],
    "입금": ["입금", "입금액", "입금금액", "맡기신금액", "수입금액", "수입"],
    "출금": ["출금", "출금액", "출금금액", "찾으신금액", "지출금액", "지출"],
    "비고": ["비고", "메모", "참고"],
}


def _norm_name(s):
    return re.sub(r"[\s()·/\-_]", "", str(s or ""))


def match_account(accs, gubun, code="", gwan="", name=""):
    """계정 찾기 → (계정, 메시지). 코드 → 관+목 → 목 → 포함 순."""
    cand = [a for a in accs if a["구분"] == gubun]
    if code:
        c = store.norm_code(code, 6)
        hit = [a for a in cand if a["계정코드"] == c]
        if hit:
            return hit[0], ""
    name = str(name or "").strip()
    if not name and not gwan:
        return None, "계정이 비어 있습니다"
    if "/" in name and not gwan:
        parts = [p.strip() for p in name.split("/") if p.strip()]
        gwan, name = parts[0], parts[-1]
    n, g = _norm_name(name), _norm_name(gwan)
    pools = [
        [a for a in cand if _norm_name(a["목"]) == n and (not g or _norm_name(a["관"]) == g)],
        [a for a in cand if _norm_name(a["목"]) == n],
        [a for a in cand if n and (_norm_name(a["관"]) + _norm_name(a["목"])) == n],
        [a for a in cand if n and (n in _norm_name(a["목"]) or _norm_name(a["목"]) in n) and len(_norm_name(a["목"])) >= 2],
    ]
    for pool in pools:
        if len(pool) == 1:
            return pool[0], ""
        if len(pool) > 1:
            return None, f"'{name}'에 맞는 계정이 {len(pool)}개입니다 — 골라 주세요"
    return None, f"'{gwan + ' ' if gwan else ''}{name}' 계정을 찾지 못했습니다 — 골라 주세요"


def match_member(name, code=""):
    """→ (교인번호, 후보 목록, 메시지)"""
    if code:
        c = store.norm_code(code, 6)
        m = STORE.member(c)
        if m:
            return c, [], ""
        return "", [], f"교인번호 {c}를 찾지 못했습니다"
    name = re.sub(r"\s+", "", str(name or ""))
    if not name:
        return "", [], ""
    same = [m for m in STORE.data["교인"] if re.sub(r"\s+", "", m["성명"]) == name and m["재적구분"] != "사망자"]
    act = [m for m in same if is_active(m) or m["재적구분"] == "단체"]
    pick = act if len(act) == 1 else (same if len(same) == 1 else None)
    if pick:
        return pick[0]["교인번호"], [], ""
    if len(same) > 1:
        cands = [{"교인번호": m["교인번호"], "성명": m["성명"],
                  "설명": " ".join(x for x in (m["직분"], m["재적구분"], m["가족관계"], str(m["생일"])[:4]) if x)}
                 for m in sorted(same, key=lambda m: (not is_active(m), m["교인번호"]))]
        return "", cands, f"같은 이름이 {len(same)}명입니다 — 골라 주세요"
    return "", [], ""


# ---------- 자동 분류 (이름·헌금종류 나누기, 지난번 분류 기억) ----------
def rule_key(text):
    return re.sub(r"[\s\d\-_()·.,/:]+", "", str(text or "")).lower()


def rules_map():
    return {r["원문"]: r for r in STORE.data.get("자동분류", []) if r.get("원문")}


def learn_rules(yno, items):
    """확인하고 등록한 줄을 기억 → 다음에 같은 원문이 오면 같은 계정·교인으로 분류"""
    rules = rules_map()
    accs = {(a["구분"], a["계정코드"]): a for a in STORE.accounts_of(yno)}
    n = 0
    for it in items:
        key = rule_key(it.get("원문"))
        a = accs.get((it.get("구분"), str(it.get("계정코드"))))
        if not key or not a:
            continue
        rec = rules.get(key)
        if rec is None:
            rec = {"원문": key, "_id": store.new_id(), "횟수": 0}
            STORE.data.setdefault("자동분류", []).append(rec)
            rules[key] = rec
        rec.update({"구분": it["구분"], "관": a["관"], "목": a["목"],
                    "교인번호": store.norm_code(it.get("교인번호"), 6) if it.get("구분") == "수입" else "",
                    "횟수": to_int(rec.get("횟수"), 0) + 1, "최근": date.today().isoformat()})
        n += 1
    return n


# 은행 메모에 흔히 쓰는 줄임말 → 찾아볼 계정 이름(앞에 있는 것부터)
ACCOUNT_SYNONYMS = {
    ("주정", "주일", "주일헌금", "주헌", "주일예배", "대예배", "주일정성", "정성"): ("주일헌금", "주일대예배", "주일예배", "대예배"),
    ("감사",): ("감사헌금", "일반감사헌금", "일반감사"),
    ("십일", "십일조헌금"): ("십일조",),
    ("비전", "비전예배"): ("주일비전예배", "비전예배"),
    ("생일", "생일감사"): ("생일감사헌금",),
    ("심방", "심방감사"): ("심방감사헌금",),
    ("첫열매",): ("첫열매감사헌금",),
    ("성탄", "성탄절"): ("성탄감사헌금", "성탄절헌금"),
    ("추수", "추수감사"): ("추수감사헌금",),
    ("맥추", "맥추감사"): ("맥추감사헌금",),
    ("부활", "부활절"): ("부활절헌금", "부활감사헌금"),
    ("신년", "신년감사"): ("신년감사헌금",),
}


def guess_account(word, accs, gubun="수입"):
    w = _norm_name(word)
    if len(w) < 2:
        return None
    cand = [a for a in accs if a["구분"] == gubun]
    by_name = {}
    for a in cand:
        by_name.setdefault(_norm_name(a["목"]), []).append(a)
    bases = [w]
    if w.endswith("헌금") and len(w) > 3:
        bases.append(w[:-2])
    for b in bases:
        if len(by_name.get(b, [])) == 1:
            return by_name[b][0]
        near = [a for a in cand if b in _norm_name(a["목"])]
        if len(near) == 1:
            return near[0]
        for pref in (b + "헌금", "일반" + b + "헌금", b + "금"):
            if len(by_name.get(pref, [])) == 1:
                return by_name[pref][0]
    if gubun == "수입":
        for keys, targets in ACCOUNT_SYNONYMS.items():
            if any(b in keys for b in bases):
                for t in targets:
                    if len(by_name.get(_norm_name(t), [])) == 1:
                        return by_name[_norm_name(t)][0]
    return None


_NAMES_CACHE = {"n": None, "list": []}


def _member_names():
    n = len(STORE.data["교인"])
    if _NAMES_CACHE["n"] != n:
        _NAMES_CACHE["list"] = sorted({re.sub(r"\s+", "", m["성명"]) for m in STORE.data["교인"]
                                       if len(m["성명"].strip()) >= 2 and m["재적구분"] != "사망자"}, key=len, reverse=True)
        _NAMES_CACHE["n"] = n
    return _NAMES_CACHE["list"]


def split_name(raw, accs):
    """'김철수십일조', '감사 김철수' → ('김철수', 십일조 계정)"""
    s = re.sub(r"\s+", "", str(raw or ""))
    if not s:
        return "", None
    for n in _member_names():
        if s == n:
            return n, None
        if s.startswith(n):
            rest = s[len(n):]
        elif s.endswith(n):
            rest = s[:-len(n)]
        else:
            continue
        rest = re.sub(r"^[\d\-_.()]+|[\d\-_.()]+$", "", rest)
        return n, (guess_account(rest, accs) if rest else None)
    return str(raw).strip(), None


def fin_preview(path, yno, default_gubun="수입", default_account=""):
    book = STORE.book(yno)
    if not book:
        raise BulkError("장부를 선택하세요")
    rows = read_table(path)
    hrow, col = find_header(rows, FIN_ALIASES, need=2)
    if "금액" not in col and "입금" not in col and "출금" not in col:
        raise BulkError("금액 열(금액 또는 입금/출금)을 찾지 못했습니다.")
    accs = STORE.accounts_of(yno)
    year = str(book["연도"])
    rules = rules_map()
    existing = {}
    for t in STORE.transactions(yno):
        existing.setdefault((t["날짜"], t["구분"], t["계정코드"], t["금액"]), []).append(t)
    out, seen_in_file = [], {}
    get = lambda r, k: r[col[k]] if k in col and col[k] < len(r) else ""
    for i, r in enumerate(rows[hrow + 1:], start=hrow + 2):
        if not any(str(c).strip() for c in r):
            continue
        if str(get(r, "비고")).strip() == "예시":
            continue
        msgs, info = [], []
        d0 = _date(get(r, "날짜"), year)
        g_raw = str(get(r, "구분")).strip()
        amt_in = to_int(get(r, "입금"), 0) if "입금" in col else 0
        amt_out = to_int(get(r, "출금"), 0) if "출금" in col else 0
        amt = to_int(get(r, "금액"), 0) if "금액" in col else 0
        if re.search(r"지출|출금|^출$", g_raw):
            gubun = "지출"
        elif re.search(r"수입|입금|^입$", g_raw):
            gubun = "수입"
        elif amt_in or amt_out:
            gubun = "수입" if amt_in else "지출"
        else:
            gubun = default_gubun
        if not amt:
            amt = amt_in if gubun == "수입" else amt_out
        raw = str(get(r, "이름")).strip() if "이름" in col else str(get(r, "적요")).strip()
        memo = str(get(r, "적요")).strip() if "이름" in col else ""
        if not amt:
            if not (raw or str(get(r, "계정")).strip()) or not d0:
                continue  # 합계·잔액·빈 줄
            msgs.append("금액이 없습니다")
        if not d0:
            if not raw or re.search(r"합\s*계|소\s*계|누\s*계|이월", str(get(r, "날짜")) + raw):
                continue  # 합계·소계 줄
            msgs.append("날짜를 읽지 못했습니다")
        # 1) 계정 열이 있으면 그대로
        acc, am = (None, "")
        if any(str(get(r, k)).strip() for k in ("계정코드", "관", "계정")):
            acc, am = match_account(accs, gubun, get(r, "계정코드"), get(r, "관"), get(r, "계정"))
        name, code, cands, mm = raw, "", [], ""
        # 2) 지난번 분류 기억
        rule = rules.get(rule_key(raw)) if raw else None
        if rule and rule.get("구분") == gubun:
            if not acc:
                acc, _ = match_account(accs, gubun, "", rule.get("관", ""), rule.get("목", ""))
            if gubun == "수입" and rule.get("교인번호") and STORE.member(rule["교인번호"]):
                code = rule["교인번호"]
                name = STORE.member(code)["성명"]
            if acc:
                info.append(f"지난번 분류대로 ({to_int(rule.get('횟수'), 1)}번 사용)")
        # 3) 이름 + 헌금종류 나누기
        if gubun == "수입" and not code:
            n2, guessed = split_name(raw, accs)
            if n2 != raw:
                info.append(f"'{raw}' → 이름 '{n2}'")
            name = n2
            if guessed and not acc:
                acc = guessed
                msgs.append(f"헌금 종류를 '{guessed['목']}'(으)로 추정했습니다")
        # 4) 기본 계정
        if not acc and default_account:
            acc = next((a for a in accs if a["구분"] == gubun and a["계정코드"] == default_account), None)
        if not acc:
            msgs.append(am or "계정을 골라 주세요")
        # 5) 교인 연결
        if gubun == "수입" and not code:
            code, cands, mm = match_member(name, get(r, "교인번호"))
            if mm:
                msgs.append(mm)
        if gubun == "지출":
            code, cands = "", []
        kind = "" if gubun == "지출" else ("성도" if code else ("무명" if not name else "방문"))
        dup = False
        if d0 and acc and amt:
            for t in existing.get((d0, gubun, acc["계정코드"], amt), []):
                if (code and t["교인번호"] == code) or (not code and (t["내역"] or "") == name):
                    dup = True
            fk = (d0, gubun, acc["계정코드"], amt, code or name)
            if fk in seen_in_file:
                msgs.append(f"파일 안 {seen_in_file[fk]}행과 같은 내용입니다")
            seen_in_file.setdefault(fk, i)
        if dup:
            msgs.append("이미 등록된 거래와 같습니다 (중복 의심)")
        if d0 and not (str(book["시작일"]) <= d0 <= str(book["종료일"])):
            msgs.append("장부 기간 밖의 날짜입니다")
        hard = (not d0) or (not amt) or (acc is None) or bool(cands)
        out.append({"행": i, "날짜": d0, "구분": gubun, "계정코드": acc["계정코드"] if acc else "",
                    "계정명": f"{acc['관']} › {acc['목']}" if acc else "", "내역": name, "교인번호": code,
                    "후보": cands, "금액": amt, "비고": str(get(r, "비고")).strip() or memo, "유형": kind,
                    "원문": raw, "적요": memo, "안내": info,
                    "상태": "확인필요" if hard else ("중복의심" if dup else ("주의" if msgs else "정상")),
                    "메시지": msgs, "선택": not hard and not dup})
    if not out:
        raise BulkError("올릴 내용이 없습니다 (제목 줄 아래에 거래가 없음)")
    return {"rows": out, "열": {k: str(rows[hrow][v]) for k, v in col.items()},
            "요약": {s: sum(1 for x in out if x["상태"] == s) for s in ("정상", "주의", "중복의심", "확인필요")}}

def fin_template(yno):
    book = STORE.book(yno)
    if not book:
        raise BulkError("장부를 선택하세요")
    accs = STORE.accounts_of(yno)
    wb = Workbook()
    ws = wb.active
    ws.title = "입력"
    heads = ["날짜", "구분", "계정", "이름", "금액", "비고"]
    ws.append(heads)
    for c in range(1, len(heads) + 1):
        cell = ws.cell(row=1, column=c)
        cell.fill, cell.font = HEAD_FILL, HEAD_FONT
        cell.alignment = Alignment(horizontal="center")
    for i, w in enumerate([12, 8, 22, 14, 13, 24], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ins = [a for a in accs if a["구분"] == "수입"]
    outs = [a for a in accs if a["구분"] == "지출"]
    ex_in = next((a for a in ins if "십일조" in a["목"]), ins[0] if ins else None)
    ex_out = outs[0] if outs else None
    samples = []
    if ex_in:
        samples.append([date.today(), "수입", ex_in["목"], "홍길동", 50000, "예시"])
    if ex_out:
        samples.append([date.today(), "지출", ex_out["목"], "전기요금", 120000, "예시"])
    for s in samples:
        ws.append(s)
    for r in range(2, 2 + len(samples)):
        for c in range(1, 7):
            ws.cell(row=r, column=c).font = GUIDE
        ws.cell(row=r, column=1).number_format = "yyyy-mm-dd"
        ws.cell(row=r, column=5).number_format = "#,##0"
    ws.freeze_panes = "A2"
    lst = wb.create_sheet("계정목록")
    lst.append(["구분", "관", "목 (계정 칸에 이 이름을 적으세요)", "계정코드"])
    for a in ins + outs:
        lst.append([a["구분"], a["관"], a["목"], a["계정코드"]])
    for i, w in enumerate([8, 20, 30, 10], 1):
        lst.column_dimensions[get_column_letter(i)].width = w
    n = len(ins) + len(outs) + 1
    dv = DataValidation(type="list", formula1=f"=계정목록!$C$2:$C${n}", allow_blank=True)
    ws.add_data_validation(dv)
    dv.add("C2:C3000")
    dv2 = DataValidation(type="list", formula1='"수입,지출"', allow_blank=True)
    ws.add_data_validation(dv2)
    dv2.add("B2:B3000")
    guide = wb.create_sheet("작성안내")
    for line in ["■ 재정 올리기 서식", "",
                 "· [입력] 시트에 한 줄에 한 건씩 적습니다. 회색 '예시' 줄은 지우거나 그대로 두어도 됩니다(비고가 '예시'면 건너뜀).",
                 "· 날짜: 2026-11-08 처럼 (11/08 처럼 적으면 장부 연도로 봅니다)",
                 "· 구분: 수입 또는 지출 (비우면 올릴 때 고른 기본값)",
                 "· 계정: [계정목록] 시트의 '목' 이름 (예: 십일조, 주일대예배). 칸을 누르면 목록에서 고를 수 있습니다.",
                 "· 이름: 헌금자 이름 — 교인과 자동으로 연결됩니다. 비우면 무명. 지출은 지출 내용.",
                 "· 은행 거래내역 엑셀(입금/출금 열)도 그대로 올릴 수 있습니다. 계정은 올린 뒤 화면에서 고르면 됩니다.",
                 "· 올리면 바로 등록되지 않고, 화면에서 한 줄씩 확인한 뒤 [등록]을 눌러야 들어갑니다."]:
        guide.append([line])
    guide.column_dimensions["A"].width = 110
    path = os.path.join(tempfile.gettempdir(), f"재정올리기서식_{yno}_{datetime.now():%H%M%S}.xlsx")
    wb.save(path)
    return path


# ================= 교인 =================
MEM_ALIASES = {h: [h] for h in SCHEMA["교인"]}
MEM_ALIASES.update({
    "성명": ["성명", "이름"], "휴대폰": ["휴대폰", "핸드폰", "휴대전화", "연락처", "전화번호", "핸드폰번호"],
    "생일": ["생일", "생년월일", "출생일"], "자택전화": ["자택전화", "집전화"], "구역번호": ["구역번호", "구역", "목장", "셀"],
    "가족관계": ["가족관계", "관계"], "재적구분": ["재적구분", "구분", "상태"], "등록일": ["등록일", "등록일자"],
    "소속기관": ["소속기관", "기관", "부서"], "이메일": ["이메일", "메일", "e-mail", "email"],
})
MEM_DATE = store.DATE_COLS["교인"]
GUBUN_OK = set(store.GUBUNS)


def _area_code(v):
    s = str(v or "").strip()
    if not s:
        return "", ""
    if re.fullmatch(r"\d{1,6}", s) and any(str(a["구역번호"]) == s.zfill(6) for a in STORE.data["구역"]):
        return s.zfill(6), ""
    key = _norm_name(s)
    hit = [a for a in STORE.data["구역"] if key in (_norm_name(a["구역"]), _norm_name(f"{a['교구']}{a['구역']}"), _norm_name(a.get("구역명", "")))]
    if len(hit) == 1:
        return hit[0]["구역번호"], ""
    return "", (f"구역 '{s}'이 여러 개입니다 (교구/구역으로 적으세요)" if hit else f"구역 '{s}'을 찾지 못했습니다")


def _phone(v):
    d = re.sub(r"\D", "", str(v or ""))
    if len(d) == 10 and d.startswith("10"):
        d = "0" + d
    if len(d) == 11 and d.startswith("01"):
        return f"{d[:3]}-{d[3:7]}-{d[7:]}"
    return str(v or "").strip()


def mem_preview(path):
    rows = read_table(path)
    hrow, col = find_header(rows, MEM_ALIASES, need=2)
    if "성명" not in col and "교인번호" not in col:
        raise BulkError("성명(이름) 열을 찾지 못했습니다.")
    fields = [k for k in col if k not in ("교인번호",)]
    out = []
    get = lambda r, k: r[col[k]] if k in col and col[k] < len(r) else ""
    file_fam = {}
    for i, r in enumerate(rows[hrow + 1:], start=hrow + 2):
        if not any(str(c).strip() for c in r):
            continue
        data, msgs = {}, []
        for k in fields:
            v = get(r, k)
            if k in MEM_DATE:
                d0 = _date(v)
                if str(v).strip() and not d0:
                    msgs.append(f"{k} '{v}'을 날짜로 읽지 못했습니다")
                v = d0
            elif k in ("휴대폰", "자택전화", "직장전화"):
                v = _phone(v)
            elif k == "구역번호":
                v, am = _area_code(v)
                if am:
                    msgs.append(am)
            elif k == "재적구분":
                v = str(v).strip()
                if v and v not in GUBUN_OK:
                    msgs.append(f"재적구분 '{v}'은 쓸 수 없어 비워 둡니다")
                    v = ""
            elif k == "성별":
                v = {"남자": "남", "여자": "여", "M": "남", "F": "여"}.get(str(v).strip(), str(v).strip())
            elif k == "양음":
                v = {"양력": "양", "음력": "음"}.get(str(v).strip(), str(v).strip())
            else:
                v = str(v).strip() if not isinstance(v, (date, datetime)) else norm_date(v)
            data[k] = v
        name = data.get("성명", "")
        code = store.norm_code(get(r, "교인번호"), 6) if "교인번호" in col else ""
        cur, mode, cands = None, "new", []
        if code:
            cur = STORE.member(code)
            if cur:
                mode = "update"
            else:
                msgs.append(f"교인번호 {code}가 없어 새 교인으로 넣습니다")
        if not cur and name:
            same = [m for m in STORE.data["교인"] if m["성명"] == name and m["재적구분"] != "과거교인"]
            exact = [m for m in same if data.get("생일") and m["생일"] == data["생일"]]
            if len(exact) == 1:
                cur, mode = exact[0], "update"
                msgs.append("이름·생일이 같은 기존 교인을 고칩니다")
            elif same:
                cands = [{"교인번호": m["교인번호"], "설명": " ".join(x for x in (m["직분"], m["재적구분"], m["생일"]) if x)} for m in same]
                msgs.append(f"같은 이름의 교인이 {len(same)}명 있습니다 — 새로 넣을지, 누구를 고칠지 고르세요")
        if not name and not cur:
            msgs.append("성명이 없습니다")
        changes = {}
        if cur:
            for k, v in data.items():
                if k in cur and str(v).strip() and str(cur.get(k, "")) != str(v):
                    changes[k] = {"전": cur.get(k, ""), "후": v}
        fam_key = str(data.get("가족번호", "")).strip()
        if mode == "new" and fam_key and not re.fullmatch(r"\d{1,4}", fam_key):
            file_fam.setdefault(fam_key, i)
        hard = (not name and not cur) or bool(cands)
        out.append({"행": i, "모드": mode, "교인번호": cur["교인번호"] if cur else "", "성명": name or (cur or {}).get("성명", ""),
                    "자료": {k: (v.isoformat() if isinstance(v, (date, datetime)) else v) for k, v in data.items()},
                    "변경": changes, "후보": cands, "메시지": msgs,
                    "상태": "확인필요" if hard else ("변경없음" if mode == "update" and not changes else ("주의" if msgs else "정상")),
                    "선택": not hard and not (mode == "update" and not changes)})
    if not out:
        raise BulkError("올릴 교인이 없습니다")
    return {"rows": out, "열": [str(rows[hrow][v]) for v in col.values()],
            "요약": {s: sum(1 for x in out if x["상태"] == s) for s in ("정상", "주의", "변경없음", "확인필요")}}


def mem_template():
    cols = ["교인번호", "가족번호", "성명", "가족관계", "재적구분", "성별", "생일", "양음", "휴대폰", "자택전화",
            "주소", "구역", "직분", "신급", "소속기관", "등록일", "인도자", "이메일"]
    wb = Workbook()
    ws = wb.active
    ws.title = "입력"
    ws.append(cols)
    for c in range(1, len(cols) + 1):
        cell = ws.cell(row=1, column=c)
        cell.fill, cell.font = HEAD_FILL, HEAD_FONT
        ws.column_dimensions[get_column_letter(c)].width = 30 if cols[c - 1] == "주소" else 11
    ws.freeze_panes = "A2"
    for col_letter, values in (("E", store.GUBUNS[:8]), ("F", ["남", "여"]), ("H", ["양", "음"])):
        dv = DataValidation(type="list", formula1='"' + ",".join(values) + '"', allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(f"{col_letter}2:{col_letter}3000")
    guide = wb.create_sheet("작성안내")
    for line in ["■ 교인 올리기 서식", "",
                 "· 새 교인: 교인번호를 비우고 적습니다. 같은 가정은 가족번호 칸에 같은 값(예: 김가정, 또는 기존 가족번호 0012)을 적으면 한 가정으로 묶입니다.",
                 "· 기존 교인 고치기: [교인관리 → 엑셀로 내보내기]로 받은 파일을 고쳐서 그대로 올리면 됩니다(교인번호로 찾음). 비운 칸은 바꾸지 않습니다.",
                 "· 구역: 구역 이름(예: 믿음구역) 또는 '교구/구역'. 날짜: 1975-06-21.",
                 "· 필요 없는 열은 지워도 됩니다. 열 순서도 상관없습니다(첫 줄 열 이름으로 찾음).",
                 "· 올리면 바로 바뀌지 않고, 화면에서 바뀌는 내용을 확인한 뒤 [등록]을 눌러야 반영됩니다."]:
        guide.append([line])
    guide.column_dimensions["A"].width = 120
    path = os.path.join(tempfile.gettempdir(), f"교인올리기서식_{datetime.now():%H%M%S}.xlsx")
    wb.save(path)
    return path
