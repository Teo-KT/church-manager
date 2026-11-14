# -*- coding: utf-8 -*-
"""실제 SC2000 백업으로 전체 점검 (실제 데이터 폴더는 건드리지 않음)

사용:  python\\python.exe tools\\verify_backup.py B261108.rar
  1) 임시 폴더를 프로그램 폴더로 삼아 백업을 가져온다
  2) 원본 DBF 와 장부별 건수·수입·지출을 대조한다
  3) 모든 화면용 API 와 보고서를 실제 데이터로 호출한다
결과는 화면에 출력하고, 문제가 있으면 종료 코드 1.
"""
import os, sys, time, tempfile, shutil, json, traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = tempfile.mkdtemp(prefix="church_verify_")
os.environ["CHURCH_BASE"] = BASE
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
sys.path.insert(0, os.path.join(ROOT, "program"))

import store  # noqa
import server  # noqa
import importer  # noqa
import reports  # noqa
from store import STORE  # noqa

problems = []


def check(label, fn):
    t = time.time()
    try:
        res = fn()
        print(f"  OK  {label} ({time.time() - t:.1f}s){'  ' + str(res) if res not in (None, True) else ''}")
        return res
    except Exception as e:
        problems.append(f"{label}: {e}")
        print(f"  ✗   {label}: {e}")
        traceback.print_exc(limit=2)
        return None


def dbf_totals(archive):
    """원본 백업의 장부별 (건수, 수입, 지출)"""
    from dbfread import DBF
    tmp = tempfile.mkdtemp(prefix="verify_raw_")
    try:
        importer.extract_archive(archive, tmp)
        src = importer.locate_data_dir(tmp)
        out = {}
        for f in importer._glob_ci(src, "MN*.DBF"):
            yno = os.path.basename(f)[2:8]
            n = tin = tout = 0
            for r in DBF(f, encoding="cp949", char_decode_errors="replace", ignore_missing_memofile=True):
                n += 1
                if (r["GUBUN"] or 0) == 1:
                    tin += r["AMT1"] or 0
                else:
                    tout += r["AMT2"] or 0
            out[yno] = (n, tin, tout)
        saints = len(DBF(os.path.join(src, importer._find_file(src, "SAINT.DBF")), encoding="cp949",
                         ignore_missing_memofile=True))
        return out, saints
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(archive):
    archive = os.path.abspath(archive)
    print(f"백업 파일: {archive}")
    print(f"점검 폴더: {BASE}\n")
    server.ensure_data_files()

    print("[1] 가져오기")
    res = check("SC2000 백업 가져오기", lambda: importer.import_backup(archive))
    if not res:
        return
    server.ensure_users()
    print(f"      장부 {res['장부수']}개 · 거래 {res['거래건수']:,}건 · 수입 {res['수입합계']:,} · 지출 {res['지출합계']:,}"
          f" · 교인 {res['교인수']}명")
    for w in res["경고"]:
        print("      ⚠", w)

    print("\n[2] 원본 대조")
    raw, saints = dbf_totals(archive)

    def compare():
        bad = []
        for yno, (n, tin, tout) in raw.items():
            STORE.trans_cache.pop(yno, None)
            tr = STORE.transactions(yno)
            got = (len(tr), sum(t["금액"] for t in tr if t["구분"] == "수입"),
                   sum(t["금액"] for t in tr if t["구분"] == "지출"))
            if got != (n, tin, tout):
                bad.append(f"{yno} 원본{(n, tin, tout)} 변환{got}")
        if bad:
            raise AssertionError("; ".join(bad[:5]))
        return f"장부 {len(raw)}개 건수·수입·지출 모두 일치"
    check("장부별 합계", compare)
    check("교인 수", lambda: (
        f"원본 {saints}명 → {sum(1 for m in STORE.data['교인'] if m['재적구분'] != '과거교인')}명"
        if saints == sum(1 for m in STORE.data["교인"] if m["재적구분"] != "과거교인")
        else (_ for _ in ()).throw(AssertionError("교인 수 불일치"))))
    check("출결 중복 없음", lambda: (lambda keys: "중복 0" if len(keys) == len(set(keys)) else
                                  (_ for _ in ()).throw(AssertionError("출결 중복")))(
        [(r["교인번호"], r["연도"], r["모임"]) for r in STORE.data["출결"]]))

    print("\n[3] 화면 API (마스터 계정)")
    c = server.app.test_client()
    r = c.post("/api/login", json={"아이디": "pastor", "비밀번호": "pastor"})
    if r.status_code != 200:
        problems.append("로그인 실패")
        return
    with c.session_transaction() as s:
        s["변경필요"] = False
    books = STORE.books_sorted()
    cur = next((b for b in reversed(books) if b["구분"] == "일반예산"), books[-1])
    yno = str(cur["장부번호"])
    prev = next((str(b["장부번호"]) for b in reversed(books)
                 if b["구분"] == "일반예산" and int(b["연도"]) == int(cur["연도"]) - 1), None)
    code = next(m["교인번호"] for m in STORE.data["교인"] if m["재적구분"] == "등록교인")
    fcode = next(m["가족번호"] for m in STORE.data["교인"] if m["재적구분"] == "등록교인")
    year = int(cur["연도"])
    gets = ["/api/bootstrap", "/api/stats/dashboard", "/api/members", f"/api/members/{code}",
            f"/api/members/{code}/offerings?year={year}", "/api/rows/심방", "/api/rows/이력", "/api/rows/기도",
            "/api/rows/구역", "/api/rows/비품", "/api/rows/행사연혁", "/api/rows/기념일", "/api/rows/기초코드",
            f"/api/attendance?year={year}", "/api/meetings", f"/api/stats/attendance?year={year}",
            "/api/stats/members", f"/api/stats/finance?book={yno}", "/api/books", f"/api/accounts?book={yno}",
            f"/api/transactions?book={yno}", f"/api/fin/summary?book={yno}&level=목",
            f"/api/fin/summary?book={yno}&level=관", f"/api/calendar?year={year}&month=5",
            "/api/birthdays", "/api/users", "/api/backups", "/api/reports/list", "/api/import/local"]
    if prev:
        gets.append(f"/api/fin/yoy?book={yno}&prev={prev}")
    for g in gets:
        def call(g=g):
            rr = c.get(g)
            d = rr.get_json()
            if rr.status_code != 200 or not d.get("ok"):
                raise AssertionError(f"{rr.status_code} {d.get('error') if d else ''}")
        check(f"GET {g}", call)

    print("\n[4] 보고서 (실제 데이터)")
    STORE.set_setting("고유번호", STORE.setting("고유번호") or "000-00-00000(점검용)")
    STORE.set_setting("주소", STORE.setting("주소") or "점검용 주소")
    d0 = f"{year}-01-01"
    d1 = max(str(t["날짜"]) for t in STORE.transactions(yno))
    jobs = {
        "cashbook": {"book": yno, "from": d0, "to": d1}, "ledger": {"book": yno}, "summary": {"book": yno},
        "balance": {"book": yno}, "budget": {"book": yno}, "budget_list": {"book": yno},
        "personal": {"book": yno}, "personal_year": {"year": year}, "receipt": {"year": year - 1},
        "receipt_family": {"year": year - 1, "family": True},
        "members": {}, "members_out": {"gubun": "전출자"}, "families": {}, "areas": {},
        "birthdays": {"month": 5}, "weddings": {"month": 5, "kind": "결혼기념일"}, "newcomers": {"from": "2000-01-01", "to": d1},
        "attendance": {"year": year}, "attendance_card": {"code": code}, "absentees": {"year": year, "n": 4},
        "visits": {"from": "2000-01-01", "to": d1}, "visit_card": {"code": code}, "equipment": {},
        "sunday_stats": {"book": yno}, "expense_detail": {"book": yno}, "sunday_donors": {"book": yno, "date": d1},
        "history_log": {}, "personal_card": {"code": code}, "member_card": {"code": code},
        "family_card": {"fcode": fcode}, "leaders": {}, "codes": {}, "schedule": {"year": year, "month": 5},
        "labels": {"target": "가족"},
    }
    if prev:
        jobs["yoy"] = {"book": yno, "prev": prev}
    alias = {"personal_year": "personal", "receipt_family": "receipt", "members_out": "members", "weddings": "birthdays"}
    for name, params in jobs.items():
        rtype = alias.get(name, name)

        def gen(rtype=rtype, params=params):
            rr = c.post(f"/api/reports/{rtype}", json=params)
            d = rr.get_json()
            if rr.status_code != 200 or not d.get("ok"):
                raise AssertionError(d.get("error"))
            return d["file"]
        check(f"보고서 {name}", gen)

    print("\n[5] 쓰기 동작 (임시 사본에서)")

    def write_cycle():
        acc = next(a for a in STORE.accounts_of(yno) if a["구분"] == "수입")
        rr = c.post("/api/transactions", json={"장부번호": yno, "날짜": d1, "구분": "수입",
                                               "계정코드": acc["계정코드"], "내역": "점검", "금액": 1000})
        no = rr.get_json()["번호"]
        assert c.delete(f"/api/transactions/{yno}/{no}").get_json()["ok"]
        return "등록·삭제"
    check("헌금 등록/삭제", write_cycle)
    check("백업 만들기", lambda: c.post("/api/backup").get_json()["file"])


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    t0 = time.time()
    try:
        main(sys.argv[1])
    finally:
        shutil.rmtree(BASE, ignore_errors=True)
    print(f"\n총 {time.time() - t0:.0f}초 · 문제 {len(problems)}건")
    for p in problems:
        print("  -", p)
    sys.exit(1 if problems else 0)
