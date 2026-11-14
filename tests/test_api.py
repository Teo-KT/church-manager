# -*- coding: utf-8 -*-
import os
import pytest
import store
from store import STORE
from conftest import login, fresh_import


def j(r):
    return r.get_json()


def test_login_hash_and_forced_change(app, imported):
    u = next(x for x in STORE.data["사용자"] if x["아이디"] == "pastor")
    assert u["비밀번호"].startswith("pbkdf2:")
    c = app.test_client()
    d = login(c)
    assert d["변경필요"] is True
    r = c.post("/api/rows/심방", json={"심방일": "2026-01-01"})
    assert r.status_code == 403  # 비밀번호를 바꾸기 전에는 쓰기 금지
    assert c.post("/api/login", json={"아이디": "pastor", "비밀번호": "x"}).status_code == 401


def test_password_change(app, imported):
    c = app.test_client()
    login(c, "income", "income")
    r = c.post("/api/password", json={"현재": "income", "새비밀번호": "income"})
    assert r.status_code == 400
    r = c.post("/api/password", json={"현재": "income", "새비밀번호": "fin2026!"})
    assert j(r)["ok"]
    c2 = app.test_client()
    login(c2, "income", "fin2026!")
    # 되돌려 두기 (다른 테스트용)
    u = next(x for x in STORE.data["사용자"] if x["아이디"] == "income")
    from server import hash_pw
    u["비밀번호"] = hash_pw("income")
    u["변경필요"] = "1"


def test_finance_user_permissions(finance_user):
    c = finance_user
    assert c.get("/api/members").status_code == 403
    assert c.get("/api/members/000201").status_code == 403
    assert c.get("/api/rows/심방").status_code == 403
    assert c.get("/api/users").status_code == 403
    assert c.post("/api/reports/members", json={}).status_code == 403
    assert c.post("/api/reports/visits", json={}).status_code == 403
    assert c.get("/api/transactions?book=202601").status_code == 200
    r = c.get("/api/bootstrap")
    m = j(r)["교인"][0]
    assert "주소" not in m and "휴대폰" not in m   # 재정 담당에게는 최소 정보만
    assert j(c.post("/api/reports/cashbook", json={"book": "202601"}))["ok"]


def test_report_center_member_user_cannot_get_finance(app, imported):
    c = app.test_client()
    login(c)
    with c.session_transaction() as s:
        s["변경필요"] = False
    r = c.post("/api/users", json={"아이디": "gyojeok", "비밀번호": "abcd", "권한": "일반", "메뉴권한": "members,reports"})
    assert j(r)["ok"]
    c2 = app.test_client()
    login(c2, "gyojeok", "abcd")
    with c2.session_transaction() as s:
        s["변경필요"] = False
    assert c2.post("/api/reports/receipt", json={"year": 2026}).status_code == 403
    assert c2.post("/api/reports/personal", json={"book": "202601"}).status_code == 403
    assert j(c2.post("/api/reports/members", json={}))["ok"]
    assert c2.get("/api/transactions?book=202601").status_code == 403


def test_last_master_protected(master):
    users = j(master.get("/api/users"))["rows"]
    me = next(u for u in users if u["아이디"] == "pastor")
    assert master.delete(f"/api/users/{me['_id']}").status_code == 400
    r = master.put(f"/api/users/{me['_id']}", json={"권한": "일반", "메뉴권한": "entry"})
    assert r.status_code == 400


def test_transactions_crud_and_saved(master):
    r = master.post("/api/transactions", json={"장부번호": "202601", "날짜": "2026-11-08", "구분": "수입",
                                                 "계정코드": "020101", "내역": "박집사", "교인번호": "201", "금액": "50,000"})
    d = j(r)
    assert d["ok"] and d["row"]["교인번호"] == "000201" and d["row"]["유형"] == "성도" and d["row"]["금액"] == 50000
    no = d["번호"]
    STORE.trans_cache.pop("202601")          # 파일에서 다시 읽어도 남아 있어야 함 (즉시 저장)
    assert any(t["번호"] == no for t in STORE.transactions("202601"))
    r = master.put(f"/api/transactions/202601/{no}", json={"금액": 60000, "내역": "", "교인번호": ""})
    assert j(r)["row"]["유형"] == "무명"
    assert j(master.delete(f"/api/transactions/202601/{no}"))["ok"]
    bad = master.post("/api/transactions", json={"장부번호": "202601", "날짜": "2026-13-01", "구분": "수입",
                                                   "계정코드": "020101", "금액": 1})
    assert bad.status_code == 400 and "날짜" in j(bad)["error"]


def test_transactions_batch_all_or_nothing(master):
    before = len(STORE.transactions("202601"))
    r = master.post("/api/transactions/batch", json={"장부번호": "202601", "날짜": "2026-11-08", "구분": "수입",
                                                       "계정코드": "010101", "items": [
                                                           {"내역": "가", "금액": 1000}, {"내역": "나", "금액": 0}]})
    assert r.status_code == 400 and "2번째" in j(r)["error"]
    assert len(STORE.transactions("202601")) == before
    r = master.post("/api/transactions/batch", json={"장부번호": "202601", "날짜": "2026-11-08", "구분": "수입",
                                                       "계정코드": "010101", "items": [
                                                           {"내역": "가", "금액": 1000}, {"내역": "", "금액": 2000}]})
    assert j(r)["건수"] == 2
    for t in j(r)["rows"]:
        master.delete(f"/api/transactions/202601/{t['번호']}")


def test_member_update_records_history_and_family(master):
    n0 = len(STORE.data["이력"])
    r = master.put("/api/members/000202", json={"직분": "장로", "주소": "새 주소 1", "_가족반영": True,
                                                 "_이력일자": "2026-06-01"})
    d = j(r)
    assert d["이력추가"] == 1 and d["가족반영"] == 2
    assert STORE.data["이력"][-1]["구분"] == "직분임명" and STORE.data["이력"][-1]["일자"] == "2026-06-01"
    assert STORE.member("000201")["주소"] == "새 주소 1"
    assert len(STORE.data["이력"]) == n0 + 1


def test_bunga_moves_all_records():
    fresh_import()
    import server
    c = server.app.test_client()
    login(c)
    with c.session_transaction() as s:
        s["변경필요"] = False
    r = c.post("/api/bunga", json={"교인번호": "000203", "분가일": "2026-05-01", "비고": "결혼"})
    new = j(r)["새교인번호"]
    assert new[:4] == "0010" and not STORE.member("000203")   # 과거교인 0009 다음 번호
    assert STORE.member(new)["가족관계"] == "본인"
    # 박집사 헌금을 번호변경 해서 거래까지 바뀌는지
    r = c.post("/api/members/000201/recode", json={"새번호": "000210"})
    assert j(r)["ok"]
    assert any(t["교인번호"] == "000210" for t in STORE.transactions("202601"))
    assert not any(t["교인번호"] == "000201" for t in STORE.transactions("202601"))
    assert any(r0["교인번호"] == "000210" for r0 in STORE.data["심방"])
    STORE.trans_cache.clear()
    assert any(t["교인번호"] == "000210" for t in STORE.transactions("202501"))
    fresh_import()


def test_attendance_by_meeting(master):
    r = master.post("/api/attendance/week", json={"연도": 2026, "주": 10, "모임": "수요기도회",
                                                   "출석": ["000201"], "대상": ["000201", "000202"]})
    assert j(r)["ok"]
    rows = j(master.get("/api/attendance?year=2026&meeting=수요기도회"))["rows"]
    assert any(x["교인번호"] == "000201" and x["주10"] == "1" for x in rows)
    main = j(master.get("/api/attendance?year=2026&meeting=주일대예배"))["rows"]
    assert not any(x.get("주10") for x in main)
    d = j(master.get("/api/attendance?year=2026"))
    assert d["주일"][0] == "2026-01-04"   # 2026년 1주 = 첫 주일


def test_generic_rows_use_ids(master):
    rows = j(master.get("/api/rows/심방"))["rows"]
    rid = rows[0]["_id"]
    r = master.post("/api/rows/심방", json={"심방일": "2026.7.1", "교인번호": "202", "제목": "추가"})
    new_id = j(r)["_id"]
    assert STORE.find_row("심방", new_id)["심방일"] == "2026-07-01"
    assert STORE.find_row("심방", new_id)["교인번호"] == "000202"
    assert j(master.delete(f"/api/rows/심방/{new_id}"))["ok"]
    assert master.delete(f"/api/rows/심방/{new_id}").status_code == 404
    assert STORE.find_row("심방", rid) is not None


def test_books_with_carry(master):
    r = master.post("/api/books", json={"연도": "2027", "장부명": "2027년도 예산", "계정복사장부": "202601",
                                         "예산유지": True, "이월금액": "2,351,554"})
    yno = j(r)["장부번호"]
    assert yno == "202701"
    t = STORE.transactions(yno)
    assert len(t) == 1 and t[0]["금액"] == 2351554 and t[0]["날짜"] == "2027-01-01"
    assert master.delete(f"/api/books/{yno}").status_code == 400   # 거래 있음
    STORE.trans_cache[yno].clear()
    STORE.save_transactions(yno)
    assert j(master.delete(f"/api/books/{yno}"))["ok"]


def test_fin_views(master):
    d = j(master.get("/api/fin/summary?book=202601&level=관"))
    assert d["수입계"] == 555000 + 1000000
    d = j(master.get("/api/fin/yoy?book=202601&prev=202501&from=2026-01-01&to=2026-01-31"))
    tithe = next(r for r in d["수입"] if r["목"] == "십일조")
    assert tithe["금액"] == 500000 and tithe["전년"] == 500000
    assert master.get("/api/fin/yoy?book=202601&prev=").status_code == 400


def test_calendar_and_birthdays(master):
    d = j(master.get("/api/calendar?year=2026&month=5"))
    assert any(x["종류"] == "기념일" and x["제목"] == "창립기념일" for x in d["rows"])
    assert j(master.get("/api/birthdays?base=2026-01-15&before=0&after=10"))["rows"][0]["성명"] == "김목사"


def test_friendly_errors(master):
    r = master.post("/api/reports/cashbook", json={})
    assert r.status_code == 400 and "장부" in j(r)["error"]
    r = master.post("/api/reports/newcomers", json={"from": "2026-05-01", "to": "2026-01-01"})
    assert r.status_code == 400


def test_backup_and_restore(master):
    f = j(master.post("/api/backup"))["file"]
    STORE.data["교인"][0]["성명"] = "임시변경"
    STORE.save_file("교적DB")
    assert j(master.post("/api/backups/restore", json={"file": f}))["ok"]
    assert STORE.member("000101")["성명"] == "김목사"
