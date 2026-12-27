# -*- coding: utf-8 -*-
"""기부금 영수증 발급 창: 한꺼번에 발급, 가족 합산/제외, 주민번호, 발급 전 검토"""
import json
import os
import pytest
from openpyxl import load_workbook
import receipt
import reports
import store
from store import STORE, REPORT_DIR, DATA_DIR

Y = "2026"


def rrn(front, seven):
    """검증 숫자까지 맞는 가짜 번호"""
    s = front + str(seven) + "12345"
    return f"{front}-{seven}12345" + str((11 - sum(int(a) * b for a, b in zip(s, (2, 3, 4, 5, 6, 7, 8, 9, 2, 3, 4, 5))) % 11) % 10)


KIM, PARK, CHOI = rrn("600120", 1), rrn("750621", 1), rrn("770214", 2)


@pytest.fixture()
def db(imported):
    """최권사(박집사의 처)도 헌금한 상태. 끝나면 자료를 되돌린다."""
    keep = {k: STORE.setting(k, "") for k in ("고유번호", "담임목사")}
    people = [dict(m) for m in STORE.data["교인"]]
    log = STORE.data.get("영수증발급", [])
    STORE.data["영수증발급"] = []
    STORE.set_setting("고유번호", "123-82-00000")
    STORE.set_setting("담임목사", "김목사")
    trans = STORE.transactions("202601")
    n = len(trans)
    for d, amt in (("2026-02-01", 70000), ("2026-04-05", 30000)):
        trans.append({"번호": 900, "날짜": d, "구분": "수입", "유형": "성도", "계정코드": "020101", "관": "십일조헌금", "항": "2-1",
                      "목": "십일조", "내역": "최권사", "교인번호": "000202", "금액": amt, "비고": "", "_id": store.new_id()})
    yield
    del trans[n:]
    for m, old in zip(STORE.data["교인"], people):
        m.clear()
        m.update(old)
    STORE.data["영수증발급"] = log
    for k, v in keep.items():
        STORE.set_setting(k, v)


def g(holder, *members, **kw):
    return {"holder": holder, "members": [holder, *members], **kw}


def check(*groups, with_rrn=True):
    res = receipt.check(Y, receipt.clean_groups(groups), with_rrn)
    return {c: [(x["수준"], x["칸"]) for x in lst] for c, lst in res.items()}


def says(res, code, word):
    return any(word in x["말"] for x in receipt.check(Y, receipt.clean_groups(res), True).get(code, []))


def issue(groups, **kw):
    wb = load_workbook(os.path.join(REPORT_DIR, reports.generate("receipt", {"year": Y, "groups": groups, **kw})))
    out = {}
    for ws in wb.worksheets[1:]:
        cell = {str(r[0].value): r for r in ws.iter_rows(min_row=1, max_row=8)}
        amt = next(r[4].value for r in ws.iter_rows() if str(r[0].value or "").replace(" ", "") == "합계")
        out[ws.title] = (cell["성명(법인명)"][2].value, cell["성명(법인명)"][5].value, cell["주소(소재지)"][2].value, amt)
    return out, wb


# ---------- 한꺼번에 발급 ----------
def test_plan_lists_every_donor_and_family(db):
    p = receipt.plan(Y)
    by = {x["교인번호"]: x for x in p["교인"]}
    assert {c for c, x in by.items() if x["건수"]} == {"000101", "000201", "000202", "000901"}
    assert by["000203"]["건수"] == 0            # 헌금이 없어도 받는 사람으로 고를 수 있게 나온다
    assert by["000202"]["금액"] == 100000 and by["000201"]["금액"] == 360000
    assert p["미연결"]["이름"] == ["방문자"] and p["빠진설정"] == []


def test_batch_prints_right_name_number_and_address_on_each_sheet(db):
    STORE.member("000202")["주소"] = "부산시 해운대구 바닷가로 77, 101동 1203호"
    got, wb = issue([g("000101", rrn=KIM), g("000201", rrn=PARK.replace("-", "")), g("000202", rrn=CHOI)])
    assert got == {"김목사": ("김목사", KIM, "서울시 테스트구 시험로 1", 600000),
                   "박집사": ("박집사", PARK, "서울시 테스트구 시험로 1", 360000),
                   "최권사": ("최권사", CHOI, "부산시 해운대구 바닷가로 77, 101동 1203호", 100000)}
    # 고친 성명·주소는 이번 영수증에만 쓰이고 교적은 그대로
    got, _ = issue([g("000101", rrn=KIM, name="김실명", addr="서울시 종로구 새길 5")])
    assert got["김실명"][:3] == ("김실명", KIM, "서울시 종로구 새길 5") and STORE.member("000101")["성명"] == "김목사"


def test_rrn_never_reaches_data_files(db):
    issue([g("000101", rrn=KIM)])
    STORE.save_file("설정DB")
    STORE.flush()
    assert KIM not in json.dumps(STORE.data, ensure_ascii=False, default=str)
    for root, _, files in os.walk(DATA_DIR):
        for f in files:
            if f.endswith(".xlsx"):
                for ws in load_workbook(os.path.join(root, f), read_only=True).worksheets:
                    assert not any(KIM in str(c) for row in ws.iter_rows(values_only=True) for c in row if c)
            else:
                assert KIM.encode() not in open(os.path.join(root, f), "rb").read()


# ---------- 가족 합산 ----------
def test_family_merge_and_exclude(db):
    got, wb = issue([g("000201", "000202", rrn=PARK)])
    assert got == {"박집사": ("박집사", PARK, "서울시 테스트구 시험로 1", 460000)}
    assert STORE.data["영수증발급"][0]["비고"] == "합산: 000202"
    assert any("합산: 최권사" == c for row in wb.worksheets[0].iter_rows(values_only=True) for c in row)
    # 합산에서 빼면 각자 한 장, 대장 비고도 정리된다
    got, _ = issue([g("000201", rrn=PARK), g("000202", rrn=CHOI)])
    assert got["박집사"][3] == 360000 and got["최권사"][3] == 100000
    assert [r["비고"] for r in STORE.data["영수증발급"]] == ["", ""]
    # 헌금이 없는 가족도 받는 사람이 될 수 있다
    assert issue([g("000203", "000201", "000202", rrn=rrn("040930", 3))])[0]["박청년"][3] == 460000


def test_merge_does_not_double_count_ledger(db):
    issue([g("000201", rrn=PARK), g("000202", rrn=CHOI)])
    assert says([g("000201", "000202", rrn=PARK)], "000201", "최권사 님은 따로 발급한 적이 있습니다")
    issue([g("000201", "000202", rrn=PARK)])
    assert sum(r["금액"] for r in STORE.data["영수증발급"]) == 460000
    # 합산해 발급한 뒤 뺀 사람만 따로 내면 알려 준다. 받는 사람도 함께 다시 내면 괜찮다
    assert says([g("000202", rrn=CHOI)], "000202", "이미 합산되어 있습니다")
    assert not says([g("000202", rrn=CHOI), g("000201", rrn=PARK)], "000202", "이미 합산되어 있습니다")


def test_wrong_groups_are_refused(db):
    for bad, word in (([g("000201", "000101")], "가족번호가 달라"),
                      ([g("000201", "000202"), g("000202")], "두 장에")):
        with pytest.raises(reports.ReportError) as e:
            reports.generate("receipt", {"year": Y, "groups": bad})
        assert word in str(e.value)


def test_blank_family_number_is_not_one_family(db):
    for c in ("000101", "000201"):
        STORE.member(c)["가족번호"] = ""
    assert receipt.default_holder("000201") == "000201"
    f = reports.generate("receipt", {"year": Y, "family": True})
    assert {"김목사", "박집사"} <= set(load_workbook(os.path.join(REPORT_DIR, f)).sheetnames)


def test_ledger_follows_member_number_change(db):
    import server
    issue([g("000201", "000202", rrn=PARK)])
    try:
        server.rename_codes({"000202": "000888"})
        assert receipt.merged_codes(STORE.data["영수증발급"][0]) == ["000888"]
    finally:
        server.rename_codes({"000888": "000202"})


# ---------- 검토 ----------
def test_clean_receipt_has_no_error(db):
    assert not [x for x in check(g("000201", rrn=PARK)).get("000201", []) if x[0] == "err"]


def test_missing_items_block_until_allowed(db):
    STORE.member("000201")["주소"] = ""
    assert ("err", "주소") in check(g("000201"))["000201"] and ("err", "주민번호") in check(g("000201"))["000201"]
    assert ("err", "주민번호") not in check(g("000201"), with_rrn=False)["000201"]
    with pytest.raises(reports.ReportError) as e:
        reports.generate("receipt", {"year": Y, "groups": [g("000201")]})
    assert "주소가 없습니다" in str(e.value) and "주민등록번호가 없습니다" in str(e.value)
    assert STORE.data["영수증발급"] == []        # 막힌 발급은 대장에 남지 않는다
    got, _ = issue([g("000201")], allow_incomplete=True)
    assert got["박집사"][1:3] == (None, None)


@pytest.mark.parametrize("no, level, word", [
    ("750621-123456", "err", "자릿수"), ("751321-1234567", "err", "생년월일이 잘못"), ("abc", "err", "자릿수"),
    (rrn("750622", 1), "warn", "교적 생일과 다릅니다"), (rrn("750621", 2), "warn", "교적은 남자"),
    (PARK[:-1] + str((int(PARK[-1]) + 1) % 10), "warn", "검증 숫자"), ("750621-1******", "warn", "가려져"),
    ("123-45-67890", "err", "사업자(고유)번호가 올바르지"),
])
def test_rrn_problems_are_found(db, no, level, word):
    res = receipt.check(Y, receipt.clean_groups([g("000201", rrn=no)]))["000201"]
    assert any(x["수준"] == level and word in x["말"] for x in res), res


def test_lunar_birthday_accepts_both_calendars(db):
    m = STORE.member("000102")                    # 음력 1962-11-03 = 양력 1962-11-29
    assert m["양음"] == "음"
    for front in ("621103", "621129"):
        assert receipt.check_rrn(rrn(front, 2), m) == []
    assert receipt.check_rrn(rrn("621104", 2), m)


def test_same_number_and_wrong_person_are_found(db):
    assert says([g("000201", rrn=PARK), g("000202", rrn=PARK)], "000202", "번호가 같습니다")
    t = next(x for x in STORE.transactions("202601") if x["교인번호"] == "000202")
    t["내역"] = "김목사"
    assert says([g("000202", rrn=CHOI)], "000202", "다른 교인 이름(김목사)")


@pytest.mark.parametrize("name, word", [("김철수2", "숫자·기호"), ("김철수A", "숫자·기호"), ("홍길동집사", "직분"), ("", "성명이 없습니다")])
def test_name_problems(name, word):
    assert any(word in msg for _, msg in receipt.check_name(name, {"재적구분": "등록교인"}, {}))
    assert receipt.check_name("김성도", {"재적구분": "등록교인"}, {}) == []


@pytest.mark.parametrize("addr, word", [("", "주소가 없습니다"), ("서울시 종로구 효자동", "번지"), ("101동 5호", "덜 적힌")])
def test_address_problems(addr, word):
    assert any(word in msg for _, msg in receipt.check_addr(addr, []))
    assert receipt.check_addr("경기도 용인시 수지구 풍덕천로 12, 101동 1203호", ["경기도 용인시 수지구 풍덕천로 12 101동 1203호"]) == []


def test_namesake_notice_goes_away_once_number_matches(db):
    STORE.member("000202")["성명"] = "박집사"
    assert says([g("000201")], "000201", "같은 이름이 교적에 2명")
    assert not says([g("000201", rrn=PARK)], "000201", "같은 이름이 교적에")


# ---------- 주민번호 붙여넣기 ----------
def test_paste_matches_people(db):
    twin = dict(STORE.member("000202"), 교인번호="000777", 생일="1990-01-01", _id=store.new_id())
    STORE.data["교인"].append(twin)
    try:
        r = receipt.parse_rrn_text("\n".join([
            "성명\t주민등록번호", f"김목사\t{KIM}", f"{PARK.replace('-', '')}\t201\t박집사", f"최권사 {CHOI}",
            f"3\t이사모\t{rrn('621103', 2)}", f"없는이\t{KIM}", "박청년\t", f"000101\t박집사\t{PARK}", "박청년\t40930312345"
        ]), ["000101", "000201"])
    finally:
        STORE.data["교인"].remove(twin)
    assert r["ok"] == {"000101": KIM, "000201": PARK, "000202": CHOI, "000102": rrn("621103", 2)}   # 동명이인은 생일로 구분
    assert [w for w, _ in r["bad"]] == ["없는이", "박청년", "박집사", "박청년"]


def test_api_permissions(app, master, finance_user, db):
    assert finance_user.post("/api/receipt/plan", json={"year": Y}).get_json()["교인"]
    r = master.post("/api/receipt/check", json={"year": Y, "groups": [g("000201", rrn=PARK), g("000201")]})
    assert r.status_code == 400 and "두 장에" in r.get_json()["error"]
    r = master.post("/api/receipt/rrn", json={"year": Y, "text": f"김목사 {KIM}"}).get_json()
    assert r["연결"] == {"000101": KIM}
    assert app.test_client().post("/api/receipt/plan", json={"year": Y}).status_code == 401
    master.post("/api/users", json={"아이디": "gyo2", "비밀번호": "abcd", "권한": "일반", "메뉴권한": "members"})
    from conftest import login
    c = app.test_client()
    login(c, "gyo2", "abcd")
    with c.session_transaction() as s:
        s["변경필요"] = False
    assert c.post("/api/receipt/plan", json={"year": Y}).status_code == 403


def test_print_view_leaves_ledger_unchecked(db):
    import printview
    f = reports.generate("receipt", {"year": Y, "groups": [g("000101", rrn=KIM), g("000201", rrn=PARK)]})
    page = printview.render(os.path.join(REPORT_DIR, f), f, "시험교회")
    assert page.count('data-off="1"') == 1 and page.count('data-own="1"') == 2
    assert KIM in page and PARK in page


# ---------- 교역자란(기도) 글에 적힌 번호 ----------
@pytest.fixture()
def notes(db):
    keep = STORE.data["기도"]
    STORE.data["기도"] = []

    def add(code, title, text, day="2006-02-14"):
        STORE.data["기도"].append({"일자": day, "교인번호": code, "제목": title, "내용": text, "비고": "", "_id": store.new_id()})
    yield add
    STORE.data["기도"] = keep


ALL = ["000101", "000102", "000201", "000202", "000203"]


def test_numbers_from_member_list_note(notes):
    notes("000101", "성도신상자료", f"김목사 {KIM}\n이사모\n박집사  {PARK}\n최권사 {CHOI}\n모르는이 {rrn('800101', 1)}")
    got, src = receipt.rrn_from_notes(ALL)
    assert got == {"000101": KIM, "000201": PARK, "000202": CHOI}
    assert src == [{"제목": "성도신상자료", "일자": "2006-02-14", "인원": 3}]
    assert receipt.rrn_from_notes(["000201"])[0] == {"000201": PARK}


def test_lone_number_needs_matching_birthday(notes):
    notes("000201", "출생신고", f"박집사 아기 {rrn('240101', 3)}")       # 가족의 번호
    notes("000202", "개인신상", f"주민번호 {CHOI}")
    assert receipt.rrn_from_notes(ALL)[0] == {"000202": CHOI}


def test_number_matching_birthday_wins_over_list(notes):
    wrong = rrn("750622", 1)
    notes("000101", "성도신상자료", f"김목사 {KIM}\n박집사 {wrong}\n최권사 {CHOI}", "2010-01-01")
    assert receipt.rrn_from_notes(ALL)[0]["000201"] == wrong             # 하나뿐이면 쓰되, 검토에서 생일이 다르다고 알린다
    notes("000201", "개인신상", PARK, "2005-01-01")
    assert receipt.rrn_from_notes(ALL)[0]["000201"] == PARK


def test_note_numbers_only_for_pastoral_accounts(notes, master, finance_user):
    notes("000101", "성도신상자료", f"김목사 {KIM}\n박집사 {PARK}\n최권사 {CHOI}")
    r = master.post("/api/receipt/plan", json={"year": Y}).get_json()
    assert r["번호"]["000201"] == PARK and r["번호출처"][0]["인원"] == 3
    raw = finance_user.post("/api/receipt/plan", json={"year": Y})
    assert raw.get_json()["번호"] is None and raw.get_json()["번호출처"] == 3
    assert PARK not in raw.get_data(as_text=True)
