# -*- coding: utf-8 -*-
"""SC2000용 백업(rar) 만들기

원래의 SC2000 백업을 바탕으로 두고, 이 프로그램에서 달라진 줄과 칸만 고쳐 넣는다.
바뀌지 않은 표와 이 프로그램이 모르는 칸은 원본 바이트 그대로 남는다.
다 만든 뒤에는 rar를 다시 풀어 읽어서 프로그램 자료와 같은지 확인하고, 다르면 파일을 내놓지 않는다.
"""
import os, re, shutil, stat, tempfile, zipfile
from collections import Counter, defaultdict, deque
from datetime import date, datetime, timedelta

import importer
import store
import util
from foxfile import Table, fit, write_rar
from store import STORE, BASE, BACKUP_DIR, to_int

BASE_ZIP = os.path.join(BASE, "DB", "SC2000_바탕자료.zip")
OUT_DIR = os.path.join(BACKUP_DIR, "SC2000")
CHUL_MARK = "출"

# 시트: (DBF 이름, [(프로그램 열, DBF 칸, 종류)], [짝을 찾을 열 묶음])
#   종류: s 글자 · m 긴 글 · n 숫자(빈칸=0) · a 금액(빈칸과 0을 구분) · d 날짜 · {숫자: 글자} 구분값
_PERSON = [
    ("교인번호", "CODE", "s"), ("성명", "NAME", "s"), ("생일", "BIRTHDAY", "d"), ("가족관계", "RELATION", "s"),
    ("재적구분", "GUBUN", importer.GUBUN_TXT), ("구역번호", "ANO", "s"), ("등록일", "R_DATE", "d"), ("인도자", "LEADER", "s"),
    ("성별", "SEX", {1: "남", 2: "여"}), ("양음", "YANGUM", {1: "양", 2: "음"}), ("실제생일", "REAL_BIR", "d"),
    ("결혼기념일", "MARRY", "d"), ("본적", "BONJUK", "s"), ("휴대폰", "HAND", "s"), ("이메일", "EMAIL", "s"),
    ("주소", "ADDRESS", "s"), ("우편번호", "POSTNO", "s"), ("자택전화", "TELEPHONE", "s"), ("직장명", "COM", "s"),
    ("직장전화", "TEL2", "s"), ("직장주소", "ADDRESS2", "s"), ("직장우편번호", "POSTNO2", "s"), ("직책", "POSITION", "s"),
    ("직업", "JOB", "s"), ("전공", "SKILL", "s"), ("학력", "SCHOOL", "s"), ("출신학교", "SCHNAME", "s"),
    ("직분", "JIKBUN", "s"), ("임직일", "JIKDATE", "d"), ("임직자", "JIKMAN", "s"), ("신급", "SINGUB", "s"),
    ("신급일", "SINDATE", "d"), ("신급자", "SINMAN", "s"), ("소속기관", "GIKWAN", "s"), ("소속일", "GK_DATE", "d"),
    ("기관직책", "GK_JIK", "s"), ("기관직책임명일", "GK_JDATE", "d"), ("차량종류", "CAR", "s"), ("차량번호", "CARNO", "s"),
    ("차량색상", "CARCOLOR", "s"), ("전출일", "OUTDATE", "d"), ("사망일", "DEADDATE", "d"), ("메모", "BIGO", "m"),
    ("사용자1", "USER1", "s"), ("사용자2", "USER2", "s"), ("사용자3", "USER3", "s"),
]
for _i in "123":
    _PERSON += [(f"봉사부서{_i}", f"BUSU{_i}", "s"), (f"부서직책{_i}", f"BU_JIK{_i}", "s"), (f"부서임명일{_i}", f"BU_DATE{_i}", "d"),
                (f"부서직책임명일{_i}", f"BU_JDATE{_i}", "d"), (f"교육과정{_i}", f"ED{_i}", "s"), (f"년차{_i}", f"EDYEAR{_i}", "s"),
                (f"입학일{_i}", f"EDSDATE{_i}", "d"), (f"졸업일{_i}", f"EDFDATE{_i}", "d")]
SPEC = {
    "기초코드": ("CODE", [("분류번호", "PAGE", "n"), ("코드", "CODE", "n"), ("내용", "CONT", "s"), ("구분", "GUBUN", "n"),
                       ("구분내용", "GUBUNCONT", "s"), ("비고", "BIGO", "m")], [("분류번호", "코드")]),
    "구역": ("AREA", [("구역번호", "ANO", "s"), ("교구", "AREA1", "s"), ("구역", "AREA2", "s"), ("구역명", "AREA3", "s"),
                    ("인원", "TOT", "n")], [("구역번호",)]),
    "교인": ("SAINT", _PERSON, [("교인번호",), ("성명", "생일")]),
    "가족": ("FAMILY", [("가족번호", "FCODE", "s"), ("대표성도", "FNAME", "s"), ("가족수", "MEMBER", "n"),
                      ("가족사항", "GAJOK", "m")], [("가족번호",)]),
    "분가": ("BUNGA", [("분가일", "P_DATE", "d"), ("기존교인번호", "CODE", "s"), ("성명", "NAME", "s"),
                     ("기존대표성도", "FNAME", "s"), ("새교인번호", "NCODE", "s"), ("비고", "BIGO", "s")],
           [("분가일", "기존교인번호")]),
    "심방": ("SIMBANG", [("심방일", "P_DATE", "d"), ("교인번호", "CODE", "s"), ("제목", "TITLE", "s"),
                       ("예배내용", "WORSHIP", "m"), ("비고", "BIGO", "m")], [("심방일", "교인번호"), ("심방일", "제목")]),
    "기도": ("PRAY", [("일자", "P_DATE", "d"), ("교인번호", "CODE", "s"), ("제목", "TITLE", "s"),
                    ("내용", "WORSHIP", "m"), ("비고", "BIGO", "m")], [("일자", "교인번호"), ("교인번호", "제목"), ("일자", "제목")]),
    "이력": ("HISTORY", [("일자", "P_DATE", "d"), ("교인번호", "CODE", "s"), ("구분", "GUBUN", importer.HIST_GUBUN),
                       ("내용", "CONT", "s"), ("비고", "BIGO", "s")], [("일자", "교인번호", "구분"), ("일자", "구분", "내용", "비고")]),
    "행사연혁": ("WORK_SC", [("일자", "P_DATE", "d"), ("내용", "CONT", "s"), ("요약", "BIGO0", "s"), ("상세", "BIGO", "m"),
                         ("순서", "ORD", "n")], [("일자", "내용")]),
    "주간메모": ("WEEK", [("일자", "P_DATE", "d"), ("상세", "BIGO", "m")], [("일자",)]),
    "비품": ("BIPUM", [("비품코드", "CODE", "s"), ("품목", "PUMMOK", "s"), ("구입일", "GUIP", "d"), ("금액", "AMT", "n"),
                     ("기증자", "GIJUNG", "s"), ("구입처", "SHOP", "s"), ("비고", "BIGO", "s")],
           [("비품코드", "품목"), ("비품코드",)]),
    "계정과목": ("MC", [("구분", "GUBUN", {1: "수입", 2: "지출"}), ("계정코드", "MNO", "s"), ("관", "MONEY1", "s"),
                     ("항", "MONEY2", "s"), ("목", "MONEY3", "mok"), ("예산액", "AMT", "a"), ("참고액", "AMT2", "n")],
             [("구분", "계정코드")]),
}


# ================= 바탕 자료 =================
def _files(src):
    """백업에 담을 파일. SC2000 폴더에 남은 압축 임시 파일(__rar_…)은 자료가 아니라서 뺀다."""
    return [f for f in sorted(os.listdir(src), key=str.upper)
            if os.path.isfile(os.path.join(src, f)) and not f.lower().startswith("__rar_") and f.isascii()]


def save_base(src, name, path=None):
    """가져온 SC2000 자료를 보관해 둔다 (나중에 SC2000용 백업을 만들 때 바탕이 된다)"""
    path = path or BASE_ZIP
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.comment = os.path.basename(name).encode("utf-8")
        for f in _files(src):
            z.write(os.path.join(src, f), f)
    os.replace(tmp, path)


def base_info():
    if not os.path.exists(BASE_ZIP):
        return None
    with zipfile.ZipFile(BASE_ZIP) as z:
        return {"이름": z.comment.decode("utf-8", "replace"),
                "시각": datetime.fromtimestamp(os.path.getmtime(BASE_ZIP)).strftime("%Y-%m-%d %H:%M")}


# ================= 자료 견주기 =================
def _clean(kind, v, size=0):
    """프로그램 값과 DBF 값을 같은 모양으로 맞춘다."""
    if isinstance(kind, dict):
        return next((k for k, text in kind.items() if text == v), "")
    if kind == "n":
        return to_int(v, 0)
    if kind == "a":
        return "" if v in ("", None) else to_int(v, "")
    if kind == "d":
        v = store.norm_date(v)
        return v if util.is_iso(v) else ""
    text = util.one_newline("" if v is None else str(v)).strip()
    return fit(text, size) if kind == "s" else fit(text, None) if kind == "m" else text


def _pair(have, want, stages):
    """값 묶음끼리 짝짓기: 완전히 같은 것 먼저, 그다음 stages의 칸이 같은 것. → ([(i, j)], 남은 i, 남은 j)"""
    pairs, left, right = [], range(len(have)), range(len(want))
    for cols in [None] + stages:
        pool, rest = defaultdict(deque), []
        pick = (lambda v: v) if cols is None else (lambda v: tuple(v[c] for c in cols))
        for j in right:
            pool[pick(want[j])].append(j)
        for i in left:
            k = pick(have[i])
            if pool.get(k) and (cols is None or any(k)):
                pairs.append((i, pool[k].popleft()))
            else:
                rest.append(i)
        left, right = rest, sorted(j for q in pool.values() for j in q)
    return pairs, left, right


class Export:
    """snapshot(프로그램 자료)을 SC2000 폴더 src에 되돌려 넣는다. check=True면 다른 점을 세기만 한다."""

    def __init__(self, src, snapshot, check=False):
        self.src, self.check = src, check
        self.data, self.trans = snapshot
        self.tables, self.count, self.cut, self.notes = {}, {}, Counter(), []

    def table(self, name):
        if name not in self.tables:
            path = importer._find_file(self.src, name + ".DBF")
            self.tables[name] = Table(path) if path else None
        return self.tables[name]

    def tally(self, sheet, add=0, edit=0, drop=0):
        c = self.count.setdefault(sheet, [0, 0, 0])
        for i, v in enumerate((add, edit, drop)):
            c[i] += v

    def put(self, t, row, sheet, col, field, kind, v):
        if kind in ("s", "m", "mok"):
            raw = util.one_newline(str(v or "")).strip()
            if fit(raw, None if kind == "m" else t.fields[field][2]) != raw:
                self.cut[(sheet, col)] += 1
            v = raw
            if kind == "mok":
                t.put(row, "MONEY4", "")
        t.put(row, field, v)

    def sync(self, sheet, rows, name=None, recs=None, on_new=None, on_edit=None):
        """시트의 줄들을 DBF 표에 맞춘다. recs: 견줄 레코드(기본은 표 전체)"""
        dbf, cols, keys = SPEC[sheet]
        t = self.table(name or dbf)
        if t is None:
            if rows:
                self.notes.append(f"바탕 백업에 {name or dbf} 파일이 없어 {sheet} 자료 {len(rows)}건이 빠졌습니다.")
            return
        lack = [f for _, f, _ in cols if f not in t.fields]
        if lack:
            raise RuntimeError(f"SC2000 백업의 형식이 다릅니다. {name or dbf} 파일에 {', '.join(lack)} 칸이 없습니다.")
        recs = t.rows if recs is None else recs
        size = [t.fields[f][2] for _, f, _ in cols]
        width = dict(store.CODE_COLS.get(sheet, ()))

        def read(r, c, f, kind):
            v = t.get(r, f)
            if c in width:           # 앞의 0이 빠진 번호를 이 프로그램은 채워서 쓴다
                return store.norm_code(v, width[c])
            if kind == "mok":
                return f"{v} {t.get(r, 'MONEY4')}".strip()
            return kind.get(v, "") if isinstance(kind, dict) else v
        have = [tuple(_clean(k, read(r, c, f, k), z) for (c, f, k), z in zip(cols, size)) for r in recs]
        want = [tuple(_clean(k, m.get(c), z) for (c, _, k), z in zip(cols, size)) for m in rows]
        names = [c for c, _, _ in cols]
        pairs, gone, fresh = _pair(have, want, [[names.index(c) for c in k] for k in keys])
        edits = 0
        for i, j in pairs:
            if have[i] == want[j]:
                continue
            diff = [x for x, (c, _, k) in enumerate(cols) if have[i][x] != want[j][x] and not self.keep(sheet, c, k, rows[j], have[i][x], want[j][x])]
            if not diff:
                continue
            edits += 1
            if not self.check:
                for x in diff:
                    c, f, k = cols[x]
                    self.put(t, recs[i], sheet, c, f, k, rows[j].get(c) if k in ("s", "m", "mok") else want[j][x])
                if on_edit:
                    on_edit(t, recs[i], rows[j], {names[x] for x in diff})
        if not self.check:
            dead = {id(recs[i]) for i in gone}
            if dead:
                t.rows = [r for r in t.rows if id(r) not in dead]
                t.changed = True
            for j in fresh:
                r = t.new()
                for (c, f, k), v in zip(cols, want[j]):
                    if v != "":
                        self.put(t, r, sheet, c, f, k, rows[j].get(c) if k in ("s", "m", "mok") else v)
                if on_new:
                    on_new(t, r, rows[j])
        self.tally(sheet, len(fresh), edits, len(gone))

    def keep(self, sheet, col, kind, row, old, new):
        """값이 달라 보여도 SC2000 쪽을 그대로 두는 경우"""
        if col == "재적구분":           # 단체·과거교인은 SC2000에 없는 구분
            return new == ""
        if col == "실제생일":           # SC2000이 해마다 다시 계산하는 '올해 생일'
            return self.check or not new
        if kind == "mok":
            return fit(new, 30) == old
        return False

    # ---------- 표마다 다른 처리 ----------
    def run(self):
        d = self.data
        codes = self.table("CODE")
        self.meet = {codes.get(r, "WNO"): codes.get(r, "CONT") for r in codes.rows
                     if codes.get(r, "PAGE") == 4 and codes.get(r, "WNO")} if codes else {}
        self.stamp = datetime.now()
        self.sync("기초코드", d["기초코드"], on_new=self.new_code)
        areas = self.table("AREA")
        before = {areas.get(r, "ANO"): self.area_text(areas, r) for r in areas.rows} if areas else {}
        self.sync("구역", d["구역"])
        self.members(before)
        for sheet in ("분가", "심방", "이력", "기도", "비품"):
            self.sync(sheet, d[sheet])
        week = [r for r in d["행사연혁"] if r["내용"] == "주간 메모" and not r["요약"]]
        t = self.table("WEEK")
        self.sync("주간메모", week, recs=[r for r in t.rows if t.get(r, "BIGO")] if t else None)
        self.sync("행사연혁", [r for r in d["행사연혁"] if not (r["내용"] == "주간 메모" and not r["요약"])])
        self.attendance()
        self.books()
        if self.check:
            return
        memo = sum(1 for rows in self.trans.values() for r in rows if str(r.get("비고") or "").strip())
        if memo:
            self.notes.append(f"거래의 비고 {memo}건은 SC2000에 넣을 칸이 없어 빠졌습니다.")
        photo = sum(1 for m in d["교인"] if re.match(r"사진/\d{6}\.", str(m["사진경로"])))
        if photo:
            self.notes.append(f"이 프로그램에서 등록한 사진 {photo}장은 들어가지 않습니다. SC2000의 사진은 그대로입니다.")
        for (sheet, col), n in self.cut.items():
            self.notes.append(f"{sheet}의 {col} {n}건은 SC2000의 칸보다 길거나 쓸 수 없는 글자가 있어 일부가 잘렸습니다.")
        for t in self.tables.values():
            if t is not None and t.changed:
                t.save()

    def new_code(self, t, r, row):
        self.stamp += timedelta(seconds=1)       # SC2000은 만든 때를 예배의 고유번호로 쓴다
        t.put(r, "WNO", self.stamp.strftime("%y/%m/%d%H:%M:%S"))

    @staticmethod
    def area_text(t, r):
        return tuple(t.get(r, f) for f in ("AREA1", "AREA2", "AREA3"))

    def members(self, before):
        t, areas = self.table("SAINT"), self.table("AREA")
        own = {t.get(r, "CODE") for r in t.rows}
        rows = [m for m in self.data["교인"] if m["재적구분"] != "과거교인" or m["교인번호"] in own]
        now = {areas.get(r, "ANO"): self.area_text(areas, r) for r in areas.rows} if areas else {}

        def area(t, r, ano):
            for f, v in zip(("JIYOK", "GYOKU", "GUYOK"), now.get(ano, ("", "", ""))):
                if f in t.fields:
                    t.put(r, f, v)

        def birthday(t, r, m):
            b = util.birthday_in_year(m["생일"], m["양음"] == "음", date.today().year)
            for f in ("REAL_BIR", "REAL_BI2"):
                if f in t.fields:
                    t.put(r, f, b.isoformat() if b else "")

        def edit(t, r, m, cols):
            if "구역번호" in cols:
                area(t, r, m["구역번호"])
            if cols & {"생일", "양음"}:
                birthday(t, r, m)

        def new(t, r, m):
            area(t, r, m["구역번호"])
            birthday(t, r, m)
            for f, v in (("GUBUN", 6), ("YANGUM", 1)):      # SC2000에서 비워 두지 않는 칸
                if t.get(r, f) == "":
                    t.put(r, f, v)
        self.sync("교인", rows, on_new=new, on_edit=edit)
        moved = {a for a, v in now.items() if before.get(a, v) != v}
        for r in t.rows if moved else []:
            if t.get(r, "ANO") in moved:
                area(t, r, t.get(r, "ANO"))
        fams = {t.get(r, "FCODE") for t in [self.table("FAMILY")] if t for r in t.rows} | {m["교인번호"][:4] for m in rows}
        self.sync("가족", [f for f in self.data["가족"] if f["가족번호"] in fams])

    def attendance(self):
        """출결: 한 사람의 같은 해·같은 모임을 한 줄로 본다."""
        t = self.table("CHUL")
        if t is None:
            return
        weeks = [f"A{i}" for i in range(1, 54)]
        have = defaultdict(list)
        for r in t.rows:
            have[(t.get(r, "CODE"), to_int(t.get(r, "YEAR"), 0), self.meet.get(t.get(r, "WNO"), "기타모임"))].append(r)
        want = {(m["교인번호"], m["연도"], m["모임"]): {i for i in range(1, 54) if m[f"주{i}"]} for m in self.data["출결"]}
        codes = self.table("CODE")
        wno = {}
        for r in codes.rows if codes else []:
            if codes.get(r, "PAGE") == 4:
                wno.setdefault(codes.get(r, "CONT"), codes.get(r, "WNO"))
        add = edit = 0
        lost, dead = Counter(), set()
        for key, marks in want.items():
            recs = have.get(key, [])
            if recs:
                if {i for i, f in enumerate(weeks, 1) if any(t.get(r, f) for r in recs)} == marks:
                    continue
                edit += 1
                dead |= {id(r) for r in recs[1:]}
            elif not marks:
                continue
            elif not wno.get(key[2]):
                lost[key[2]] += 1
                continue
            else:
                add += 1
            if self.check:
                continue
            r = recs[0] if recs else t.new()
            if not recs:
                for f, v in (("CODE", key[0]), ("YEAR", key[1]), ("WNO", wno[key[2]])):
                    t.put(r, f, v)
            for i, f in enumerate(weeks, 1):
                t.put(r, f, CHUL_MARK if i in marks else "")
            t.put(r, "ATOT", len(marks))
        gone = [k for k in have if k not in want]
        if not self.check:
            dead |= {id(r) for k in gone for r in have[k]}
            if dead:
                t.rows = [r for r in t.rows if id(r) not in dead]
                t.changed = True
            for meet, n in lost.items():
                self.notes.append(f"'{meet}' 출결 {n}건은 예배 기초코드에 없는 모임이라 빠졌습니다.")
        self.tally("출결", add, edit, len(gone))

    # ---------- 재정 ----------
    def books(self):
        t = self.table("MON_YEAR")
        info = {t.get(r, "YNO"): r for r in t.rows} if t else {}
        there = {m[1] for f in os.listdir(self.src) for m in [re.fullmatch(r"M[NC](\d{6})\.DBF", f, re.I)] if m}
        ours = {str(b["장부번호"]): b for b in self.data["장부"]}
        gubun = {v: k for k, v in importer.BOOK_GUBUN.items()}
        add = edit = 0
        for yno, b in sorted(ours.items()):
            if yno not in there:
                add += 1
                if self.check:
                    continue
                for kind, blank in (("MN", "MONEY_"), ("MC", "MCODE_")):
                    self.new_file(kind + yno, blank)
            new = {"TITLE": b["장부명"], "GUBUN": gubun.get(b["구분"], 1), "S_DATE": b["시작일"], "F_DATE": b["종료일"],
                   "IN": to_int(b["수입표시레벨"], 3), "OUT": to_int(b["지출표시레벨"], 3), "L_AMT": to_int(b["전년이월"], 0)}
            if yno not in there and t is not None:
                r = t.new()
                for f, v in {"YNO": yno, "YEAR": yno[:4], "L_AMT2": 0, **new}.items():
                    self.put(t, r, "장부", "장부명", f, "s" if f == "TITLE" else "", v)
            elif yno in info:
                r = info[yno]
                mn = self.table("MN" + yno)
                old, _ = importer.book_row(yno, {f: self.raw_date(t.get(r, f)) if f in ("S_DATE", "F_DATE") else t.get(r, f) for f in new},
                                           [(mn.get(x, "P_DATE"), mn.get(x, "BIGO")) for x in mn.rows] if mn else [])
                was = {"TITLE": old["장부명"], "GUBUN": gubun[old["구분"]], "S_DATE": old["시작일"], "F_DATE": old["종료일"],
                       "IN": old["수입표시레벨"], "OUT": old["지출표시레벨"], "L_AMT": to_int(old["전년이월"], 0)}
                size = t.fields["TITLE"][2]
                diff = [f for f in new if (fit(was[f], size) != fit(new[f], size) if f == "TITLE" else was[f] != new[f])]
                edit += bool(diff)
                for f in diff if not self.check else []:
                    self.put(t, r, "장부", "장부명", f, "s" if f == "TITLE" else "", new[f])
        gone = sorted(there - set(ours))
        for yno in gone if not self.check else []:
            for f in os.listdir(self.src):
                if re.fullmatch(rf"M[NC]{yno}\.(DBF|CDX|FPT)", f, re.I):
                    os.remove(os.path.join(self.src, f))
            if yno in info:
                t.rows = [r for r in t.rows if r is not info[yno]]
                t.changed = True
        self.tally("장부", add, edit, len(gone))
        accounts = defaultdict(list)
        for a in self.data["계정과목"]:
            accounts[str(a["장부번호"])].append(a)
        for yno in sorted(ours):
            if self.check and yno not in there:
                continue
            old = self.names(yno)
            self.sync("계정과목", accounts[yno], name="MC" + yno)
            self.transactions(yno, old)

    @staticmethod
    def raw_date(v):
        return date.fromisoformat(v) if v else None

    def new_file(self, name, blank):
        """새 장부 파일: SC2000이 새 장부에 쓰는 빈 양식을 복사한다. 양식이 없으면 다른 장부에서 줄을 비워 쓴다."""
        path = importer._find_file(self.src, blank + ".DBF") or importer._glob_ci(self.src, name[:2] + "*.DBF")[-1]
        for ext in (".DBF", ".CDX"):
            from_ = os.path.splitext(path)[0] + ext
            if os.path.exists(from_):
                shutil.copyfile(from_, os.path.join(self.src, name + ext))
        t = self.table(name)
        t.rows, t.changed = [], True

    def names(self, yno):
        """계정코드 → (관, 항, 목). 비고에 계정 경로가 없는 거래를 가져올 때 이 이름으로 채워진다."""
        t = self.table("MC" + yno)
        return {(t.get(r, "GUBUN"), t.get(r, "MNO")): (t.get(r, "MONEY1"), t.get(r, "MONEY2"),
                f"{t.get(r, 'MONEY3')} {t.get(r, 'MONEY4')}".strip()) for r in t.rows} if t else {}

    def transactions(self, yno, names):
        t = self.table("MN" + yno)
        rows = self.trans.get(yno, [])
        if t is None:
            if rows:
                raise RuntimeError(f"바탕 백업에 {yno} 장부의 거래 파일(MN{yno}.DBF)이 없습니다")
            return
        long, cont = t.fields["BIGO"][2], t.fields["CONT"][2]

        def path(parts):
            return tuple(x.strip() for x in (fit("/".join(parts), long).split("/") + ["", "", ""])[:3])

        def view(r):
            g, mno = t.get(r, "GUBUN"), t.get(r, "MNO")
            code, text = store.norm_code(t.get(r, "CODE"), 6), t.get(r, "CONT")
            p = tuple(x.strip() for x in (t.get(r, "BIGO").split("/") + ["", "", ""])[:3])
            if not (p[0] or p[2]):
                p = names.get((g, mno), p)
            kind = importer.income_kind(t.get(r, "GUBUN2"), code, text) if g == 1 else ""
            return (t.get(r, "P_DATE"), 1 if g == 1 else 2, store.norm_code(mno, 6), fit(text, cont), code,
                    to_int(t.get(r, "AMT1" if g == 1 else "AMT2"), 0), kind, path(p))

        def ours(x):
            g, text = 1 if x["구분"] == "수입" else 2, _clean("s", x["내역"], cont)
            kind = (x["유형"] or importer.income_kind(0, x["교인번호"], text)) if g == 1 else ""
            return (_clean("d", x["날짜"]), g, str(x["계정코드"]), text, x["교인번호"], x["금액"], kind,
                    path([str(x[k] or "").strip() for k in ("관", "항", "목")]))
        have, want = [view(r) for r in t.rows], [ours(x) for x in rows]
        pairs, gone, fresh = _pair(have, want, [[0, 1, 2, 3, 4, 5], [0, 1, 3, 4, 5], [0, 1, 2, 3, 4]])
        edits = [(i, j) for i, j in pairs if have[i] != want[j]]
        spelled = {(g, store.norm_code(mno, 6)): mno for g, mno in names}      # SC2000에 적힌 그대로의 계정코드
        if not self.check:
            dead = {id(t.rows[i]) for i in gone}
            todo = [(t.rows[i], j) for i, j in edits] + [(None, j) for j in fresh]
            if dead:
                t.rows = [r for r in t.rows if id(r) not in dead]
                t.changed = True
            for r, j in todo:
                day, g, mno, _, code, amount, kind, _ = want[j]
                r = r if r is not None else t.new()
                full = "/".join(str(rows[j][k] or "").strip() for k in ("관", "항", "목"))
                self.put(t, r, "거래", "내역", "CONT", "s", rows[j]["내역"])
                self.put(t, r, "거래", "계정 이름", "BIGO", "s", full)
                for f, v in (("YNO", yno), ("P_DATE", day), ("GUBUN", g), ("MNO", spelled.get((g, mno), mno)), ("CODE", code),
                             ("GUBUN2", {"무명": 2, "방문": 3}.get(kind, 1)),
                             ("AMT1", amount if g == 1 else 0), ("AMT2", amount if g == 2 else 0)):
                    t.put(r, f, v)
        self.tally("거래", len(fresh), len(edits), len(gone))


# ================= 만들기 =================
def _snapshot():
    with store.LOCK:
        data = {sh: [dict(r) for r in STORE.data.get(sh, [])] for sh in store.SCHEMA if sh != "거래"}
        trans = {str(b["장부번호"]): [dict(t) for t in STORE.transactions(str(b["장부번호"]))] for b in STORE.books_sorted()}
    return data, trans


def _verify(rar, snapshot):
    """만든 rar를 풀어서 다시 읽는다. 장부별 건수·금액과 모든 자료가 프로그램과 같아야 한다."""
    tmp = tempfile.mkdtemp(prefix="sc2000_check_")
    try:
        importer.extract_archive(rar, tmp)
        src = importer.locate_data_dir(tmp)
        _, _, _, totals = importer.convert(src)
        for yno, rows in snapshot[1].items():
            mine = (len(rows), sum(t["금액"] for t in rows if t["구분"] == "수입"), sum(t["금액"] for t in rows if t["구분"] == "지출"))
            if totals.get(yno) != mine:
                raise RuntimeError(f"만든 백업을 다시 읽어 보니 {yno} 장부가 다릅니다 (프로그램 {mine}, 백업 {totals.get(yno)}). 파일을 만들지 않았습니다.")
        again = Export(src, snapshot, check=True)
        again.run()
        bad = [sheet for sheet, c in again.count.items() if any(c)]
        if bad:
            raise RuntimeError(f"만든 백업을 다시 읽어 보니 {', '.join(bad)} 자료가 프로그램과 다릅니다. 파일을 만들지 않았습니다.")
        return sum(len(r) for r in snapshot[1].values())
    finally:
        importer.drop_folder(tmp)


def export(archive=None, name=""):
    """SC2000용 rar 백업을 만든다. archive: 바탕으로 쓸 SC2000 백업(없으면 보관해 둔 것)"""
    if not archive and not os.path.exists(BASE_ZIP):
        raise RuntimeError("바탕이 될 SC2000 백업 파일을 골라 주세요")
    snapshot = _snapshot()
    tmp = tempfile.mkdtemp(prefix="sc2000_export_")
    try:
        folder = os.path.join(tmp, "자료")
        os.makedirs(folder)
        importer.extract_archive(archive or BASE_ZIP, folder)
        src = importer.locate_data_dir(folder)
        if not src or not importer._find_file(src, "SAINT.DBF"):
            raise RuntimeError("SC2000 백업이 아닙니다 (SAINT.DBF / MN*.DBF 를 찾을 수 없음)")
        for f in os.listdir(src):
            os.chmod(os.path.join(src, f), stat.S_IWRITE)
        fresh = os.path.join(tmp, "바탕.zip")
        if archive:                                  # 고치기 전에 바탕을 따로 챙겨 둔다
            save_base(src, name or os.path.basename(archive), fresh)
        job = Export(src, snapshot)
        job.run()
        made = os.path.join(tmp, "backup.rar")
        write_rar(made, [(f.upper() if f.upper().endswith((".DBF", ".CDX", ".FPT")) else f, os.path.join(src, f)) for f in _files(src)])
        checked = _verify(made, snapshot)
        os.makedirs(OUT_DIR, exist_ok=True)
        out = os.path.join(OUT_DIR, f"B{date.today():%y%m%d}.rar")
        if os.path.exists(out):                      # 같은 날 만든 것은 시각을 붙여 남긴다
            os.replace(out, out[:-4] + datetime.fromtimestamp(os.path.getmtime(out)).strftime("_%H%M%S.rar"))
        shutil.move(made, out)
        if archive:
            os.makedirs(os.path.dirname(BASE_ZIP), exist_ok=True)
            shutil.move(fresh, BASE_ZIP)
        rows = [{"자료": sheet, "추가": a, "변경": e, "삭제": x} for sheet, (a, e, x) in job.count.items() if a or e or x]
        return {"파일": os.path.basename(out), "폴더": OUT_DIR, "크기": os.path.getsize(out), "바탕": base_info(),
                "변경": rows, "안내": job.notes, "거래건수": checked}
    finally:
        importer.drop_folder(tmp)
