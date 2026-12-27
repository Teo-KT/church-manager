# -*- coding: utf-8 -*-
"""테스트용 가짜 SC2000 백업 만들기 (실제 교회 자료 없이 가져오기를 검증)"""
import os, struct, zipfile
from datetime import date

ENC = "cp949"


def write_dbf(path, fields, rows, tags=()):
    """dBase III 파일 쓰기. fields: [(이름, 형식 C/N/D/L/M, 길이)]. 긴 글(M)은 FPT, 색인(tags)은 CDX 파일로 쓴다."""
    rec_len = 1 + sum(f[2] for f in fields)
    hdr_len = 32 + 32 * len(fields) + 1
    today = date.today()
    out = bytearray()
    out += struct.pack("<BBBBIHH16xB3x", 0x03, today.year - 1900, today.month, today.day, len(rows), hdr_len, rec_len, bool(tags))
    memo = bytearray(struct.pack(">IHH", 8, 0, 64).ljust(512, b"\0"))
    for name, typ, ln in fields:
        out += struct.pack("<11sc4xBB14x", name.encode("ascii"), typ.encode("ascii"), ln, 0)
    out += b"\x0d"
    for r in rows:
        out += b" "
        for name, typ, ln in fields:
            v = r.get(name)
            if typ == "D":
                b = (v.strftime("%Y%m%d") if isinstance(v, date) else " " * 8).encode("ascii")
            elif typ == "N":
                b = ("" if v is None else str(v)).rjust(ln).encode("ascii")
            elif typ == "M":
                raw = str(v or "").replace("\n", "\r\n").encode(ENC)
                b = struct.pack("<I", len(memo) // 64 if raw else 0)
                if raw:
                    memo += (struct.pack(">II", 1, len(raw)) + raw).ljust(-(-(len(raw) + 8) // 64) * 64, b"\0")
            elif typ == "L":
                b = (b"T" if v else b"F")
            else:
                b = str(v or "").encode(ENC)[:ln].ljust(ln, b" ")
            out += b[:ln].ljust(ln, b" ")
    out += b"\x1a"
    with open(path, "wb") as f:
        f.write(out)
    if any(t == "M" for _, t, _ in fields):
        struct.pack_into(">I", memo, 0, len(memo) // 64)
        with open(path[:-4] + ".FPT", "wb") as f:
            f.write(memo)
    if tags:
        write_cdx(path, tags)


def write_cdx(path, tags):
    """색인 파일. tags: [(이름, 식, 키 길이, 한글 정렬 여부)]"""
    import foxfile
    top = bytearray(1024)
    struct.pack_into("<IiIHBB", top, 0, 0, -1, 0, 10, 0xE0, 1)
    heads, at, where = b"", 1536, []
    for name, expr, klen, korean in sorted(tags):
        h = bytearray(1024)
        struct.pack_into("<IiIHBB", h, 0, at + 1024, -1, 0, klen, 0x60, 2 if korean else 1)
        h[494:500] = b"KOREAN" if korean else b"\0" * 6
        struct.pack_into("<HHHHH", h, 502, 0, len(expr) + 2, 1, 0, len(expr) + 1)
        h[512:512 + len(expr)] = expr.encode()
        where.append((name.encode().ljust(10), at))
        heads += h
        at += 1024
    root, listing = foxfile._tree(where, 10, b" ", 1024)
    struct.pack_into("<I", top, 0, root)
    with open(path[:-4] + ".CDX", "wb") as f:
        f.write(foxfile.build_cdx(bytes(top) + listing + heads, foxfile.Table(path)))


def spec(row_keys, dates=(), nums=(), longs=(), memos=()):
    f = []
    for k in row_keys:
        if k in dates:
            f.append((k, "D", 8))
        elif k in nums:
            f.append((k, "N", 12))
        elif k in memos:
            f.append((k, "M", 4))
        else:
            f.append((k, "C", 80 if k in longs else 30))
    return f


SAINT_KEYS = ["CODE", "NAME", "RELATION", "GUBUN", "ANO", "R_DATE", "LEADER", "SEX", "YANGUM", "BIRTHDAY",
              "REAL_BIR", "MARRY", "BONJUK", "HAND", "EMAIL", "ADDRESS", "POSTNO", "TELEPHONE", "COM", "TEL2",
              "ADDRESS2", "POSTNO2", "POSITION", "JOB", "SKILL", "SCHOOL", "SCHNAME", "JIKBUN", "JIKDATE", "JIKMAN",
              "SINGUB", "SINDATE", "SINMAN", "GIKWAN", "GK_DATE", "GK_JIK", "GK_JDATE",
              "BUSU1", "BU_JIK1", "BU_DATE1", "BU_JDATE1", "BUSU2", "BU_JIK2", "BU_DATE2", "BU_JDATE2",
              "BUSU3", "BU_JIK3", "BU_DATE3", "BU_JDATE3", "ED1", "EDYEAR1", "EDSDATE1", "EDFDATE1",
              "ED2", "EDYEAR2", "EDSDATE2", "EDFDATE2", "ED3", "EDYEAR3", "EDSDATE3", "EDFDATE3",
              "CAR", "CARNO", "CARCOLOR", "OUTDATE", "DEADDATE", "SAJIN", "BIGO", "USER1", "USER2", "USER3",
              "JIYOK", "GYOKU", "GUYOK", "REAL_BI2", "MYSTERY"]
SAINT_DATES = {"R_DATE", "BIRTHDAY", "REAL_BIR", "MARRY", "JIKDATE", "SINDATE", "GK_DATE", "GK_JDATE",
               "BU_DATE1", "BU_JDATE1", "BU_DATE2", "BU_JDATE2", "BU_DATE3", "BU_JDATE3", "EDSDATE1", "EDFDATE1",
               "EDSDATE2", "EDFDATE2", "EDSDATE3", "EDFDATE3", "OUTDATE", "DEADDATE", "REAL_BI2"}


def person(code, name, rel, gubun=1, ano="010101", sex=1, birth=None, **kw):
    r = {k: None for k in SAINT_KEYS}
    r.update({"CODE": code, "NAME": name, "RELATION": rel, "GUBUN": gubun, "ANO": ano, "SEX": sex,
              "YANGUM": 1, "BIRTHDAY": birth, "R_DATE": date(2015, 3, 8), "HAND": "010-1111-2222" if birth else "",
              "ADDRESS": "서울시 테스트구 시험로 1", "MYSTERY": "모르는 칸"})
    r.update(kw)
    return r


def build(folder):
    """folder 안에 DBF들을 만들고 zip 경로를 돌려준다"""
    src = os.path.join(folder, "SC2000DATA")
    os.makedirs(src, exist_ok=True)
    W = lambda name, fields, rows, tags=(): write_dbf(os.path.join(src, name), fields, rows, tags)

    saints = [
        person("000101", "김목사", "본인", 1, "010101", 1, date(1960, 1, 20), JIKBUN="목사", POSITION="담임목사"),
        person("000102", "이사모", "처", 1, "010101", 2, date(1962, 11, 3), JIKBUN="사모", YANGUM=2),
        person("000201", "박집사", "본인", 1, "010201", 1, date(1975, 6, 21), JIKBUN="집사", GIKWAN="장년부(남)"),
        person("000202", "최권사", "처", 1, "010201", 2, date(1977, 2, 14), JIKBUN="권사"),
        person("000203", "박청년", "아들", 2, "", 1, date(2004, 9, 30), SINGUB="세례"),
        person("000301", "정새가족", "본인", 7, "010101", 2, date(1990, 4, 1), OUTDATE=date(2025, 5, 1)),
        person("000401", "유초등부", "본인", 6, "", 1, None),
    ]
    W("SAINT.DBF", spec(SAINT_KEYS, SAINT_DATES, {"GUBUN", "SEX", "YANGUM"}, {"ADDRESS", "ADDRESS2"}, {"BIGO"}), saints,
      [("CODE", "code", 30, False), ("NAME", "name", 60, True), ("BIRTHDAY", "birthday", 8, True), ("GUBUN", "STR(gubun)+name", 80, True)])
    W("FAMILY.DBF", spec(["FCODE", "FNAME", "MEMBER", "SAJIN", "GAJOK"], nums={"MEMBER"}, memos={"GAJOK"}),
      [{"FCODE": "0001", "FNAME": "김목사", "MEMBER": 2}, {"FCODE": "0002", "FNAME": "박집사", "MEMBER": 3},
       {"FCODE": "0003", "FNAME": "정새가족", "MEMBER": 1}, {"FCODE": "0004", "FNAME": "유초등부", "MEMBER": 1}])
    W("AREA.DBF", spec(["ANO", "AREA1", "AREA2", "AREA3", "TOT"], nums={"TOT"}),
      [{"ANO": "010101", "AREA1": "1교구", "AREA2": "믿음구역", "AREA3": "", "TOT": 3},
       {"ANO": "010201", "AREA1": "1교구", "AREA2": "소망구역", "AREA3": "", "TOT": 2}])
    codes = [(1, 1, "장년부(남)", 2, "", ""), (1, 2, "장년부(여)", 2, "", ""), (2, 1, "찬양대", 2, "", ""),
             (3, 1, "새신자반", 2, "", ""), (4, 1, "주일대예배", 1, "주일", "W1"), (4, 2, "수요기도회", 4, "수", "W2"),
             (5, 1, "목사", 0, "", ""), (5, 2, "집사", 0, "", ""), (6, 1, "세례", 0, "", ""),
             (7, 1, "대졸", 0, "", ""), (8, 1, "회사원", 0, "", ""), (9, 1, "본인", 0, "", ""), (10, 1, "서울", 0, "", "")]
    W("CODE.DBF", spec(["PAGE", "CODE", "CONT", "GUBUN", "GUBUNCONT", "BIGO", "WNO"], nums={"PAGE", "CODE", "GUBUN"}, memos={"BIGO"}),
      [{"PAGE": a, "CODE": b, "CONT": c, "GUBUN": d, "GUBUNCONT": e, "WNO": f} for a, b, c, d, e, f in codes])
    W("SET.DBF", spec(["USER", "DATA1", "DATA2", "DATA3", "JIPRAE", "JIKWHI", "DDD", "TEL", "ADDRESS"], longs={"ADDRESS"}),
      [{"USER": "시험교회", "DATA1": "교구", "DATA2": "구역", "DATA3": "세례", "JIPRAE": "김목사", "JIKWHI": "목사",
        "DDD": "02", "TEL": "123-4567", "ADDRESS": "서울시 테스트구 교회로 9"}])
    W("MON_YEAR.DBF", spec(["YNO", "YEAR", "GUBUN", "TITLE", "S_DATE", "F_DATE", "IN", "OUT", "L_AMT", "L_AMT2"],
                           {"S_DATE", "F_DATE"}, {"GUBUN", "IN", "OUT", "L_AMT", "L_AMT2"}),
      [{"YNO": "202501", "YEAR": "2025", "GUBUN": 1, "TITLE": "2025년도 예산", "S_DATE": date(2025, 1, 1),
        "F_DATE": date(2025, 12, 31), "IN": 3, "OUT": 3, "L_AMT": 0},
       {"YNO": "202601", "YEAR": "2026", "GUBUN": 1, "TITLE": "2026년도 예산", "S_DATE": date(2026, 1, 1),
        "F_DATE": date(2026, 12, 31), "IN": 3, "OUT": 3, "L_AMT": 1000000},
       {"YNO": "202602", "YEAR": "2026", "GUBUN": 2, "TITLE": "2026년도 건축적립금", "S_DATE": date(2025, 1, 1),
        "F_DATE": date(2025, 12, 31), "IN": 3, "OUT": 3, "L_AMT": 0}])
    mc_f = spec(["MNO", "GUBUN", "MONEY1", "MONEY2", "MONEY3", "MONEY4", "AMT", "AMT2"], nums={"GUBUN", "AMT", "AMT2"})
    accs = [("010101", 1, "주일헌금", "1-1", "주일대예배", 5000000), ("020101", 1, "십일조헌금", "2-1", "십일조", 20000000),
            ("070101", 1, "자본수입", "7-1", "전년이월", 0),
            ("010101", 2, "(경)시설비", "1-01", "공과금", 3000000), ("020101", 2, "(사)교육비", "2-01", "유초등부", 1000000)]
    mn_f = spec(["YNO", "MNO", "P_DATE", "GUBUN", "GUBUN2", "CONT", "CODE", "AMT1", "AMT2", "BIGO"],
                {"P_DATE"}, {"GUBUN", "GUBUN2", "AMT1", "AMT2"}, {"CONT", "BIGO"})
    mn_t = [("P_DATE", "DTOC(p_date)+ALLTRIM(STR(gubun))+mno", 48, False), ("AMT1", "amt1", 8, False), ("CONT", "cont", 160, True)]

    def mn(yno, mno, d, g, g2, cont, code, amt):
        a = next(x for x in accs if x[0] == mno and x[1] == g)
        return {"YNO": yno, "MNO": mno, "P_DATE": d, "GUBUN": g, "GUBUN2": g2, "CONT": cont, "CODE": code,
                "AMT1": amt if g == 1 else 0, "AMT2": amt if g == 2 else 0, "BIGO": f"{a[2]}/{a[3]}/{a[4]}"}
    for yno, y in (("202501", 2025), ("202601", 2026), ("202502", 2025), ("202602", 2026)):
        W(f"MC{yno}.DBF", mc_f, [{"MNO": a, "GUBUN": b, "MONEY1": c, "MONEY2": d, "MONEY3": e, "AMT": f, "AMT2": 0}
                                 for a, b, c, d, e, f in accs])
        rows = [mn(yno, "020101", date(y, 1, 4), 1, 1, "김목사", "000101", 300000),
                mn(yno, "020101", date(y, 1, 4), 1, 1, "박집사", "000201", 200000),
                mn(yno, "010101", date(y, 1, 4), 1, 2, "", "", 15000),
                mn(yno, "010101", date(y, 1, 11), 1, 3, "방문자", "", 10000),
                mn(yno, "010101", date(y, 1, 11), 1, 1, "옛교인", "000901", 50000),
                mn(yno, "010101", date(y, 2, 1), 2, 1, "전기요금", "", 120000),
                mn(yno, "020101", date(y, 3, 1), 2, 1, "교재", "", 45000),
                mn(yno, "020101", date(y, 3, 8), 1, 1, "박집사", "000201", -20000)]
        if yno == "202601":
            rows.append(mn(yno, "070101", date(2026, 1, 1), 1, 3, "전년이월", "", 1000000))
        W(f"MN{yno}.DBF", mn_f, rows, mn_t)
    W("MCODE_.DBF", mc_f, [])            # 새 장부에 쓰는 빈 양식
    W("MONEY_.DBF", mn_f, [], mn_t)
    chul_keys = ["CODE", "YEAR", "WNO"] + [f"A{i}" for i in range(1, 54)]
    chul_f = [("CODE", "C", 6), ("YEAR", "N", 4), ("WNO", "C", 16)] + [(f"A{i}", "C", 2) for i in range(1, 54)] + [("ATOT", "N", 2)]

    def ch(code, year, wno, weeks):
        r = {"CODE": code, "YEAR": year, "WNO": wno, "ATOT": len(weeks)}
        for w in weeks:
            r[f"A{w}"] = "출"
        return r
    W("CHUL.DBF", chul_f, [ch("000101", 2026, "W1", [1, 2, 3, 4]), ch("000101", 2026, "W2", [1, 3]),
                           ch("000201", 2026, "W1", [1, 2]), ch("000201", 2026, "W1", [5]),
                           ch("000202", 2026, "W1", []), ch("000101", 2025, "W1", [50, 51, 52]),
                           ch("000901", 2024, "W1", [1])])
    W("SIMBANG.DBF", spec(["P_DATE", "CODE", "TITLE", "WORSHIP", "BIGO"], {"P_DATE"}, memos={"WORSHIP", "BIGO"}),
      [{"P_DATE": date(2026, 3, 1), "CODE": "000201", "TITLE": "대심방", "WORSHIP": "시편 23편\n찬송 1장", "BIGO": "건강"},
       {"P_DATE": date(2024, 3, 1), "CODE": "000999", "TITLE": "옛심방", "WORSHIP": "", "BIGO": ""}])
    W("HISTORY.DBF", spec(["GUBUN", "P_DATE", "CODE", "CONT", "BIGO"], {"P_DATE"}, {"GUBUN"}),
      [{"GUBUN": 4, "P_DATE": date(2020, 1, 5), "CODE": "000201", "CONT": "집사", "BIGO": ""}])
    W("PRAY.DBF", spec(["P_DATE", "CODE", "TITLE", "WORSHIP", "BIGO"], {"P_DATE"}, memos={"WORSHIP", "BIGO"}),
      [{"P_DATE": date(2026, 2, 1), "CODE": "000201", "TITLE": "가정", "WORSHIP": "평안", "BIGO": ""}])
    W("BUNGA.DBF", spec(["P_DATE", "CODE", "NAME", "FNAME", "NCODE", "BIGO"], {"P_DATE"}), [])
    W("WORK_SC.DBF", spec(["P_DATE", "CONT", "BIGO0", "BIGO", "ORD"], {"P_DATE"}, {"ORD"}, memos={"BIGO"}),
      [{"P_DATE": date(2026, 4, 5), "CONT": "부활절 연합예배", "BIGO0": "", "BIGO": "", "ORD": 1}])
    W("WEEK.DBF", spec(["P_DATE", "BIGO"], {"P_DATE"}, memos={"BIGO"}), [{"P_DATE": date(2026, 1, 4), "BIGO": "신년 주간"}])
    W("BIPUM.DBF", spec(["CODE", "PUMMOK", "GUIP", "AMT", "GIJUNG", "SHOP", "BIGO"], {"GUIP"}, {"AMT"}),
      [{"CODE": "001-01", "PUMMOK": "강대상", "GUIP": date(2020, 5, 10), "AMT": 350000, "GIJUNG": "", "SHOP": "가구점"}])
    W("GINUM.DBF", spec(["NAME", "YANGUM", "MONTH", "DAY", "HOLIDAY"], nums={"YANGUM", "MONTH", "DAY"}),
      [{"NAME": "창립기념일", "YANGUM": 1, "MONTH": 5, "DAY": 10}])
    for name in ("VERSION.INI", "__rar_1.234"):      # SC2000 폴더에 남은 압축 임시 파일도 백업에 함께 들어온다
        with open(os.path.join(src, name), "wb") as f:
            f.write(b"x" * 100)
    zpath = os.path.join(folder, "B260101.zip")
    with zipfile.ZipFile(zpath, "w") as z:
        for f in os.listdir(src):
            z.write(os.path.join(src, f), f"DATA/{f}")
    return zpath, src


EXPECT = {"books": 4, "trans": 33, "people": 7, "restored": 1}
