# -*- coding: utf-8 -*-
"""기부금 영수증: 대상 고르기 · 가족 합산 묶기 · 발급 전 검토(성명·주소·주민등록번호)

화면(발급 창)과 실제 발급(reports.rpt_receipt)이 이 모듈의 같은 규칙을 쓴다.
주민등록번호는 요청에 실려 온 값과 교역자란(기도 시트)에 이미 적혀 있는 값을 쓰기만 하고, 다른 곳에 새로 남기지 않는다.
"""
import re
from datetime import date

import store
import util
from store import STORE, to_int

ERR, WARN = "err", "warn"
TITLES = "담임목사|부목사|목사|전도사|강도사|장로|안수집사|시무집사|집사|권사|사모|청년|선교사"
MERGED_IN = re.compile(r"합산: ([\d, ]+)")


# ================= 헌금 모으기 =================
def excluded(t):
    """영수증에서 빠지는 수입: 설정의 제외 관, 교인번호 없는 이월금"""
    ex = [x.strip() for x in str(STORE.setting("영수증제외관", "자본수입")).split(",") if x.strip()]
    if t["관"] in ex:
        return True
    return "이월" in f"{t['목']}{t['내역']}" and not t["교인번호"]


def _income(year):
    return [t for _, t in STORE.all_transactions()
            if t["구분"] == "수입" and str(t["날짜"])[:4] == str(year) and not excluded(t)]


def donations(year):
    """{교인번호: [거래...]} — 교인번호가 연결된 그해 헌금"""
    out = {}
    for t in _income(year):
        if t["교인번호"]:
            out.setdefault(t["교인번호"], []).append(t)
    return out


def unlinked(year):
    """이름은 적혔지만 교인번호가 없어 영수증에서 빠지는 헌금 (무명 제외)"""
    return [t for t in _income(year) if not t["교인번호"] and str(t["내역"] or "").strip() and t["유형"] != "무명"]


def family(code):
    """같은 가족번호의 교인들. 가족번호가 비어 있으면 본인만 (빈 번호끼리 한 가족으로 묶지 않는다)"""
    m = STORE.member(code)
    if not m:
        return []
    fno = str(m["가족번호"] or "").strip()
    if not fno:
        return [m]
    return [x for x in STORE.data["교인"] if str(x["가족번호"] or "").strip() == fno]


def default_holder(code):
    """가족 합산의 기본 명의: 관계가 '본인'인 사람, 없으면 번호가 가장 빠른 사람"""
    fam = family(code)
    if not fam:
        return code
    head = next((x for x in fam if x["가족관계"] == "본인"), None) or min(fam, key=lambda x: x["교인번호"])
    return head["교인번호"]


def missing_church():
    """영수증에 꼭 들어가는 교회 정보 가운데 비어 있는 항목"""
    return [k for k in ("교회명", "주소", "고유번호", "담임목사") if not str(STORE.setting(k) or "").strip()]


# ================= 발급대장 =================
def ledger(year):
    return {r["교인번호"]: r for r in STORE.data.get("영수증발급", []) if str(r["연도"]) == str(year)}


def merged_codes(rec):
    """발급대장 비고에 적힌 '합산: 번호, 번호' → [번호...]"""
    m = MERGED_IN.search(str((rec or {}).get("비고") or ""))
    return [x.strip() for x in m.group(1).split(",") if x.strip()] if m else []


def record(year, holder, name, total, members):
    """발급대장에 적고 일련번호를 돌려준다. 같은 해 같은 명의는 다시 발급해도 번호가 같다.
    합산된 가족이 전에 따로 발급받았으면 그 기록의 금액을 0으로 돌려 대장 합계가 겹치지 않게 한다."""
    log = STORE.data.setdefault("영수증발급", [])
    year = str(year)
    rec = ledger(year).get(holder)
    if rec is None:
        seqs = [to_int(str(r["일련번호"]).split("-")[-1], 0) for r in log if str(r["연도"]) == year]
        rec = {"일련번호": f"{year}-{(max(seqs, default=0) + 1):04d}", "연도": year, "교인번호": holder,
               "_id": store.new_id()}
        log.append(rec)
    others = [c for c in members if c != holder]
    rec.update({"성명": name, "금액": total, "발급일": date.today().isoformat(),
                "비고": "합산: " + ", ".join(others) if others else ""})
    for c in others:
        old = ledger(year).get(c)
        if old is not None:
            old.update({"금액": 0, "비고": f"{rec['일련번호']} 영수증에 합산"})
    return rec["일련번호"]


# ================= 묶음(영수증 한 장 = 명의 1명 + 합산할 사람들) =================
class GroupError(ValueError):
    pass


def clean_groups(raw):
    """화면에서 온 묶음을 검사해 정리. 같은 사람이 두 장에 들어가거나 가족이 아닌 사람이 섞이면 막는다."""
    out, seen = [], {}
    for g in raw or []:
        holder = store.norm_code(g.get("holder"), 6)
        if not holder:
            raise GroupError("영수증을 받을 교인이 빠졌습니다")
        members = [holder] + [c for c in (store.norm_code(x, 6) for x in g.get("members") or []) if c and c != holder]
        members = list(dict.fromkeys(members))
        fam = {x["교인번호"] for x in family(holder)} | {holder}
        for c in members:
            if c not in fam:
                raise GroupError(f"{STORE.member_name(c) or c} 님은 {STORE.member_name(holder) or holder} 님과 가족번호가 달라 합산할 수 없습니다")
            if c in seen:
                raise GroupError(f"{STORE.member_name(c) or c} 님의 헌금이 영수증 두 장에 들어 있습니다")
            seen[c] = holder
        m = STORE.member(holder) or {}
        pick = lambda key, field: str(g[key] if g.get(key) is not None else m.get(field) or "").strip()
        out.append({"holder": holder, "members": members, "name": re.sub(r"\s+", " ", pick("name", "성명")),
                    "addr": re.sub(r"\s+", " ", pick("addr", "주소")), "rrn": format_rrn(g.get("rrn"))})
    return out


def rows_of(group, dona):
    return [t for c in group["members"] for t in dona.get(c, [])]


# ================= 주민등록번호 =================
def format_rrn(v):
    """'7506211234567' → '750621-1234567', 10자리는 사업자(고유)번호 '000-00-00000'"""
    s = re.sub(r"[\s\-–—.]", "", str(v or ""))
    if re.fullmatch(r"\d{6}[\d*]{7}", s):
        return f"{s[:6]}-{s[6:]}"
    if re.fullmatch(r"\d{10}", s):
        return f"{s[:3]}-{s[3:5]}-{s[5:]}"
    return str(v or "").strip()


def rrn_birth(rrn):
    """주민(외국인)등록번호 → (생년월일, 성별). 날짜나 7번째 자리가 틀리면 None"""
    s = rrn.replace("-", "")
    if len(s) < 7 or not s[:7].isdigit():
        return None
    g = int(s[6])
    century = {9: 1800, 0: 1800, 1: 1900, 2: 1900, 5: 1900, 6: 1900, 3: 2000, 4: 2000, 7: 2000, 8: 2000}[g]
    try:
        return date(century + int(s[:2]), int(s[2:4]), int(s[4:6])), "남" if g % 2 else "여"
    except ValueError:
        return None


def rrn_checksum_ok(rrn):
    s = rrn.replace("-", "")
    total = sum(int(a) * b for a, b in zip(s[:12], (2, 3, 4, 5, 6, 7, 8, 9, 2, 3, 4, 5)))
    last = (11 - total % 11) % 10
    return int(s[12]) in (last, (last + 2) % 10 if s[6] in "5678" else last)


def biz_checksum_ok(no):
    s = no.replace("-", "")
    total = sum(int(a) * b for a, b in zip(s[:9], (1, 3, 7, 1, 3, 7, 1, 3, 5))) + int(s[8]) * 5 // 10
    return (10 - total % 10) % 10 == int(s[9])


def _same_birth(m, b):
    """교적 생일과 같은 날인지. 음력이면 음력 그대로 신고했거나 양력으로 바꿔 신고한 경우를 모두 인정"""
    known = [d for d in (util.parse_date(m.get("생일")), util.parse_date(m.get("실제생일"))) if d]
    if not known:
        return True
    if m.get("양음") == "음":
        known += [x for x in (util.lunar_to_solar(d.year, d.month, d.day) for d in list(known)) if x]
    return b in known


def check_rrn(rrn, m):
    if not rrn:
        org = m.get("재적구분") == "단체"
        return [(ERR, "사업자(고유)번호가 없습니다" if org else "주민등록번호가 없습니다")]
    if re.fullmatch(r"\d{3}-\d{2}-\d{5}", rrn):
        out = [] if biz_checksum_ok(rrn) else [(ERR, "사업자(고유)번호가 올바르지 않습니다")]
        if m.get("재적구분") != "단체":
            out.append((WARN, "개인인데 사업자(고유)번호가 들어 있습니다"))
        return out
    if not re.fullmatch(r"\d{6}-[\d*]{7}", rrn):
        return [(ERR, "주민등록번호 자릿수가 맞지 않습니다")]
    if "*" in rrn:
        return [(WARN, "주민등록번호 뒷자리가 가려져 있습니다")]
    got = rrn_birth(rrn)
    if got is None or got[0].year < 1900 or got[0] > date.today():
        return [(ERR, "주민등록번호의 생년월일이 잘못되었습니다")]
    out = []
    birth, sex = got
    if m.get("성별") in ("남", "여") and m["성별"] != sex:
        out.append((WARN, f"주민등록번호는 {sex}자인데 교적은 {m['성별']}자입니다"))
    if not _same_birth(m, birth):
        out.append((WARN, "주민등록번호의 생년월일이 교적 생일과 다릅니다"))
    # 2020년 10월 이후 받은 번호는 검증 규칙이 없어 틀렸다고 단정할 수 없다
    if not rrn_checksum_ok(rrn):
        out.append((WARN, "주민등록번호 검증 숫자가 맞지 않습니다. 오타인지 확인하세요 (2020년 10월 이후 받은 번호는 정상일 수 있음)"))
    return out


def parse_rrn_text(text, codes=None):
    """엑셀에서 붙여 넣은 줄들 → {"ok": {교인번호: 번호}, "bad": [(줄, 이유)]}
    한 줄에 이름 또는 교인번호와 주민번호가 있으면 칸 순서는 상관없다.
    동명이인은 영수증 대상(codes) 안에서 찾고, 그래도 여럿이면 교적 생일·성별이 맞는 한 명을 고른다."""
    ok, bad = {}, []
    codes = set(codes or [])
    for line in str(text or "").splitlines():
        ln = line.strip()
        if not ln:
            continue
        hit = re.search(r"(?<!\d)\d{6}\s*[-–—]?\s*[\d*]{7}(?![\d*])|(?<!\d)\d{12}(?!\d)|(?<!\d)\d{3}-\d{2}-\d{5}(?!\d)", ln)
        rest = (ln[:hit.start()] + "\t" + ln[hit.end():]) if hit else ln
        cells = [re.sub(r"\s", "", x) for x in (rest.split("\t") if "\t" in ln else re.split(r"[\s,]+", rest))]
        name = next((x for x in cells if re.fullmatch(r"[가-힣A-Za-z]+\d?", x)), "")
        num = next((x for x in cells if re.fullmatch(r"\d{1,6}", x)), "")
        who = name or num or ln[:20]
        if not hit:
            if name in ("이름", "성명", "교인", "교인번호") or "주민" in ln:   # 제목 줄
                continue
            bad.append((who, "주민등록번호를 찾지 못했습니다"))
            continue
        raw = hit.group(0)
        rrn = format_rrn("0" + raw if re.fullmatch(r"\d{12}", raw) else raw)   # 엑셀이 앞자리 0을 지운 번호
        m = STORE.member(store.norm_code(num, 6)) if num else None
        if m and name and m["성명"] != name:
            if len(num) == 6:
                bad.append((who, f"교인번호 {num}는 {m['성명']} 님입니다"))
                continue
            m = None      # 교인번호가 아니라 줄 번호(순번)
        if not m:
            same = [x for x in STORE.data["교인"] if x["성명"] == name] if name else []
            if codes and len(same) > 1:
                same = [x for x in same if x["교인번호"] in codes] or same
            if len(same) > 1:
                got = rrn_birth(rrn)
                same = [x for x in same if got and x.get("생일") and _same_birth(x, got[0])
                        and x.get("성별") in ("", None, got[1])]
                if len(same) != 1:
                    bad.append((who, "동명이인입니다. 교인번호와 함께 넣으세요"))
                    continue
            if not same:
                bad.append((who, "교적에 없는 이름입니다"))
                continue
            m = same[0]
        if ok.get(m["교인번호"], rrn) != rrn:
            bad.append((who, "서로 다른 번호가 두 번 들어 있습니다"))
            ok.pop(m["교인번호"])
            continue
        ok[m["교인번호"]] = rrn
    return {"ok": ok, "bad": bad}


# ================= 발급 전 검토 =================
def rrn_from_notes(codes):
    """교역자란(기도) 글에 적혀 있는 주민등록번호 → ({교인번호: 번호}, [{"제목", "일자", "인원"}])
    번호가 셋 이상이면 '이름 번호' 명단으로 보고 이름으로 찾는다. 한두 개뿐인 글은 가족의 번호일 수도 있어서
    글에 나온 이름이나 글 주인의 생일·성별이 번호와 맞을 때만 쓴다."""
    codes, found, titles = set(codes), {}, {}

    def fits(m, rrn):
        birth, sex = rrn_birth(rrn)
        return bool(m.get("생일")) and _same_birth(m, birth) and m.get("성별") in ("", None, sex)
    for i, note in enumerate(sorted(STORE.data["기도"], key=lambda r: str(r["일자"]), reverse=True)):
        text = f"{note['내용']}\n{note['비고']}"
        nums = [format_rrn(x) for x in re.findall(r"(?<!\d)\d{6}\s*[-–—]?\s*\d{7}(?!\d)", text)]
        nums = [x for x in nums if rrn_birth(x)]
        if not nums:
            continue
        hits = {c: x for c, x in parse_rrn_text(text, codes)["ok"].items()
                if x in nums and (len(nums) >= 3 or fits(STORE.member(c), x))}
        owner = STORE.member(note["교인번호"])
        for x in nums if owner else []:
            if x not in hits.values() and fits(owner, x):
                hits.setdefault(owner["교인번호"], x)
        for c, x in hits.items():
            if c not in codes:
                continue
            rank = (fits(STORE.member(c), x), -i)       # 생일이 맞는 번호, 그다음 최근 글
            if c not in found or rank > found[c][0]:
                found[c] = (rank, x, i)
                titles[i] = (note["제목"], note["일자"])
    used = [i for _, _, i in found.values()]
    return ({c: x for c, (_, x, _) in found.items()},
            [{"제목": titles[i][0], "일자": titles[i][1], "인원": used.count(i)} for i in sorted(set(used), key=lambda i: -used.count(i))])


def check_name(name, m, names):
    if not name:
        return [(ERR, "성명이 없습니다")]
    out = []
    if not m:
        out.append((WARN, "교적에 없는 교인번호입니다"))
    elif m["재적구분"] == "과거교인":
        out.append((WARN, "교적이 없어 헌금 기록으로 되살린 이름입니다"))
    if m.get("재적구분") == "단체":
        return out + [(WARN, "사람이 아니라 단체입니다")]
    if re.search(r"[\d()\[\]?*]", name) or re.search(r"[가-힣] ?[A-Za-z]$", name):
        out.append((WARN, "성명에 숫자·기호가 있습니다. 실명인지 확인하세요"))
    elif re.fullmatch(rf"[가-힣]{{1,4}} ?({TITLES})|[가-힣]{{3,4}} ?성도", name):   # '김성도'는 실명일 수 있음
        out.append((WARN, "성명에 직분이 붙은 것 같습니다. 실명인지 확인하세요"))
    elif len(name) == 1:
        out.append((WARN, "성명이 한 글자입니다"))
    if names.get(name, 0) > 1:
        out.append((WARN, f"같은 이름이 교적에 {names[name]}명 있습니다. 교인번호와 주소를 확인하세요"))
    return out


def check_addr(addr, fam_addrs):
    if not addr:
        return [(ERR, "주소가 없습니다")]
    out = []
    if not re.search(r"\d", addr):
        out.append((WARN, "주소에 번지(건물번호)가 없습니다"))
    elif not re.search(r"[가-힣]+\d*(시|도|군|구|읍|면|동|리|로|길|가)(\s|\d|$|,|\()", addr) or len(addr) < 8:
        out.append((WARN, "주소가 덜 적힌 것 같습니다"))
    squash = lambda s: re.sub(r"[\s,.()\-]", "", str(s))
    if any(squash(a) != squash(addr) for a in fam_addrs if a):
        out.append((WARN, "가족의 교적 주소와 다릅니다"))
    return out


def check(year, groups, with_rrn=True):
    """{명의 교인번호: [{"수준", "칸", "말"}]} — 화면과 발급이 함께 쓰는 검토 규칙"""
    dona = donations(year)
    led = ledger(year)
    alive = [m for m in STORE.data["교인"] if m["재적구분"] not in ("단체", "과거교인")]
    names, by_name = {}, {}
    for m in alive:
        names[m["성명"]] = names.get(m["성명"], 0) + 1
        by_name.setdefault(m["성명"], set()).add(m["교인번호"])
    here = {c: g["holder"] for g in groups for c in g["members"]}
    used = {}
    for g in groups:
        if g["rrn"]:
            used.setdefault(g["rrn"], []).append(g["holder"])
    out = {}
    for g in groups:
        code = g["holder"]
        m = STORE.member(code) or {}
        no = check_rrn(g["rrn"], m) if with_rrn else []
        # 주민번호가 교적의 생일·성별과 맞으면 누구인지 확인된 것이라 동명이인 안내를 하지 않는다
        sure = with_rrn and not no and bool(m.get("생일"))
        iss = [("성명", x) for x in check_name(g["name"], m, {} if sure else names)]
        fam_addrs = [x["주소"] for x in family(code) if x["교인번호"] != code and store.is_active(x)]
        iss += [("주소", x) for x in check_addr(g["addr"], fam_addrs)]
        if with_rrn:
            iss += [("주민번호", x) for x in no]
            if g["rrn"] and "*" not in g["rrn"] and len(used[g["rrn"]]) > 1:
                who = ", ".join(STORE.member_name(c) or c for c in used[g["rrn"]] if c != code)
                iss.append(("주민번호", (ERR, f"{who} 님과 번호가 같습니다")))
        rows = rows_of(g, dona)
        total = sum(t["금액"] for t in rows)
        if total <= 0:
            iss.append(("금액", (ERR, "헌금 합계가 0원 이하라 발급할 수 없습니다")))
        # 다른 교인 이름이 적힌 헌금이 이 사람 번호에 붙어 있는지
        for c in g["members"]:
            wrong = [t for t in dona.get(c, []) if str(t["내역"] or "").strip() in by_name
                     and c not in by_name[str(t["내역"]).strip()]]
            if wrong:
                iss.append(("금액", (WARN, f"{STORE.member_name(c) or c} 님 헌금 중 {len(wrong)}건에 "
                                          f"다른 교인 이름({str(wrong[0]['내역']).strip()})이 적혀 있습니다")))
        # 전에 발급한 영수증과 겹치는지
        rec = led.get(code)
        if rec is not None and to_int(rec["금액"], 0) and to_int(rec["금액"], 0) != total:
            iss.append(("발급", (WARN, f"전에 {to_int(rec['금액'], 0):,}원으로 발급했습니다({rec['일련번호']}). 옛 영수증을 돌려받으세요")))
        for c in g["members"]:
            own = led.get(c)
            if c != code and own is not None and to_int(own["금액"], 0):
                iss.append(("발급", (WARN, f"{own['성명']} 님은 따로 발급한 적이 있습니다({own['일련번호']}). 옛 영수증을 돌려받으세요")))
            for h, r in led.items():
                if h not in here and c in merged_codes(r):
                    iss.append(("발급", (WARN, f"{r['성명']} 님 영수증({r['일련번호']})에 이미 합산되어 있습니다. "
                                              f"{r['성명']} 님도 함께 다시 발급하세요")))
        if iss:
            iss.sort(key=lambda x: x[1][0] != ERR)
            out[code] = [{"수준": lv, "칸": col, "말": msg} for col, (lv, msg) in iss]
    return out


def plan(year):
    """발급 창에 보여 줄 대상: 그해 헌금한 교인과 그 가족(명의자로 고를 수 있게 헌금이 없어도 포함)"""
    year = str(year)
    dona = donations(year)
    led = ledger(year)
    people, seen = [], set()

    def add(m, code):
        if code in seen:
            return
        seen.add(code)
        rows = dona.get(code, [])
        rec = led.get(code)
        people.append({"교인번호": code, "성명": m.get("성명") or (str(rows[0]["내역"] or "") if rows else ""),
                       "가족번호": str(m.get("가족번호") or "").strip(), "가족관계": m.get("가족관계", ""),
                       "재적구분": m.get("재적구분", ""), "주소": m.get("주소", ""),
                       "금액": sum(t["금액"] for t in rows), "건수": len(rows),
                       "발급": {"일련번호": rec["일련번호"], "금액": to_int(rec["금액"], 0), "발급일": rec["발급일"],
                                "합산": merged_codes(rec)} if rec else None})
    for code in sorted(dona):
        add(STORE.member(code) or {}, code)
        for x in family(code):
            if x["교인번호"] in dona or x["재적구분"] not in ("사망자", "과거교인", "단체"):
                add(x, x["교인번호"])
    people.sort(key=lambda p: (p["가족번호"] or p["교인번호"], p["가족관계"] != "본인", p["교인번호"]))
    miss = unlinked(year)
    return {"연도": year, "빠진설정": missing_church(), "교인": people, "대표": {p["교인번호"]: default_holder(p["교인번호"]) for p in people},
            "미연결": {"건수": len(miss), "금액": sum(t["금액"] for t in miss),
                     "이름": list(dict.fromkeys(str(t["내역"]).strip() for t in miss))[:8]}}
