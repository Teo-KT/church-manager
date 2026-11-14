# -*- coding: utf-8 -*-
"""재정 집계: 화면(재정 현황)과 보고서가 같은 계산을 쓴다."""
from store import STORE, to_int
import util


class FinError(ValueError):
    pass


def get_book(yno):
    b = STORE.book(yno) if yno else None
    if not b:
        raise FinError("장부를 선택하세요")
    return b


def split_period(yno, dfrom=None, dto=None):
    """(이월액, 기간 내 거래 목록) — 날짜순"""
    trans = sorted(STORE.transactions(yno), key=lambda t: (str(t["날짜"]), t["번호"]))
    carry, inner = 0, []
    for t in trans:
        d = str(t["날짜"])
        if dfrom and d < dfrom:
            carry += t["금액"] if t["구분"] == "수입" else -t["금액"]
            continue
        if dto and d > dto:
            continue
        inner.append(t)
    return carry, inner


def aggregate(yno, dfrom=None, dto=None, level="목"):
    """장부의 계정별 예산·실적. level: 관 | 항 | 목"""
    book = get_book(yno)
    carry, trans = split_period(yno, dfrom, dto)
    sums = {}
    for t in trans:
        k = (t["구분"], str(t["계정코드"]))
        sums[k] = sums.get(k, 0) + t["금액"]
    out = {"수입": [], "지출": []}
    seen = set()
    for a in sorted(STORE.accounts_of(yno), key=lambda a: str(a["계정코드"])):
        if a["구분"] not in out:
            continue
        k = (a["구분"], str(a["계정코드"]))
        seen.add(k)
        out[a["구분"]].append({"계정코드": str(a["계정코드"]), "관": a["관"], "항": a["항"], "목": a["목"],
                              "예산": to_int(a["예산액"], 0), "금액": sums.get(k, 0)})
    for k, v in sums.items():
        if k not in seen and k[0] in out:
            t0 = next(t for t in trans if (t["구분"], str(t["계정코드"])) == k)
            out[k[0]].append({"계정코드": k[1], "관": t0["관"], "항": t0["항"],
                              "목": f"{t0['목']} (계정 없음)", "예산": 0, "금액": v})
    if level in ("관", "항"):
        for g in out:
            grouped, order = {}, []
            for r in out[g]:
                key = (r["관"],) if level == "관" else (r["관"], r["항"])
                if key not in grouped:
                    grouped[key] = {"계정코드": r["계정코드"][:2] if level == "관" else r["계정코드"][:4],
                                    "관": r["관"], "항": r["항"] if level == "항" else "", "목": "",
                                    "예산": 0, "금액": 0}
                    order.append(key)
                grouped[key]["예산"] += r["예산"]
                grouped[key]["금액"] += r["금액"]
            out[g] = [grouped[k] for k in order]
    tin = sum(r["금액"] for r in out["수입"])
    tout = sum(r["금액"] for r in out["지출"])
    return {"장부": book, "수입": out["수입"], "지출": out["지출"], "이월": carry,
            "수입계": tin, "지출계": tout, "잔액": carry + tin - tout,
            "예산수입계": sum(r["예산"] for r in out["수입"]),
            "예산지출계": sum(r["예산"] for r in out["지출"]), "기간": [dfrom, dto]}


def shift_year(d0, years):
    if not d0:
        return None
    dt = util.parse_date(d0)
    if not dt:
        return None
    try:
        return dt.replace(year=dt.year - years).isoformat()
    except ValueError:
        return dt.replace(year=dt.year - years, day=28).isoformat()


def yoy(yno, pyno, dfrom=None, dto=None, level="목"):
    """금년 장부와 전년 장부를 같은 기간(월·일)으로 비교. 계정은 이름(관·항·목) → 계정코드 순으로 맞춘다."""
    b1 = get_book(yno)
    if not pyno or not STORE.book(pyno):
        raise FinError("비교할 전년 장부를 선택하세요")
    b0 = STORE.book(pyno)
    years = int(str(b1["연도"])) - int(str(b0["연도"]))
    pfrom, pto = shift_year(dfrom, years), shift_year(dto, years)
    cur = aggregate(yno, dfrom, dto, level)
    prev = aggregate(pyno, pfrom, pto, level)
    rows = {}
    for g in ("수입", "지출"):
        by_name, by_code = {}, {}
        for r in prev[g]:
            by_name.setdefault((r["관"], r["항"] if level != "관" else "", r["목"]), r)
            by_name.setdefault((r["관"], "", r["목"]), r)
            by_code.setdefault(r["계정코드"], r)
        used, lst = set(), []
        for r in cur[g]:
            pr = by_name.get((r["관"], r["항"] if level != "관" else "", r["목"])) or by_name.get((r["관"], "", r["목"]))
            if pr is None and level == "목":
                cand = by_code.get(r["계정코드"])
                if cand is not None and cand["관"] == r["관"]:
                    pr = cand
            if pr is not None and id(pr) in used:
                pr = None
            if pr is not None:
                used.add(id(pr))
            lst.append({**r, "전년": pr["금액"] if pr else 0})
        for r in prev[g]:
            if id(r) not in used and r["금액"]:
                lst.append({**r, "금액": 0, "예산": 0, "전년": r["금액"]})
        rows[g] = lst
    return {"장부": b1, "전년장부": b0, "수입": rows["수입"], "지출": rows["지출"],
            "기간": [dfrom, dto], "전년기간": [pfrom, pto]}
