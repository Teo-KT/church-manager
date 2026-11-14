# -*- coding: utf-8 -*-
import os
from openpyxl import load_workbook, Workbook
import pytest
import store
from store import STORE, REPORT_DIR
import reports


ALL = {
    "cashbook": {"book": "202601", "from": "2026-01-04", "to": "2026-01-10", "kind": "주간"},
    "ledger": {"book": "202601"}, "summary": {"book": "202601"}, "balance": {"book": "202601"},
    "budget": {"book": "202601", "gubun": "전체"}, "budget_list": {"book": "202601"},
    "yoy": {"book": "202601", "prev": "202501"}, "personal": {"book": "202601"},
    "members": {"gubun": "활동교인"}, "families": {}, "areas": {}, "birthdays": {"month": 1},
    "newcomers": {"from": "2010-01-01", "to": "2026-12-31"}, "attendance": {"year": 2026},
    "attendance_card": {"code": "000101"}, "visits": {"from": "2026-01-01", "to": "2026-12-31"},
    "visit_card": {"code": "000201"}, "equipment": {}, "sunday_stats": {"book": "202601"},
    "expense_detail": {"book": "202601"}, "sunday_donors": {"book": "202601", "date": "2026-01-04"},
    "history_log": {}, "personal_card": {"code": "000201"}, "member_card": {"code": "000201"},
    "family_card": {"fcode": "0002"}, "absentees": {"year": 2026, "n": 2}, "leaders": {}, "codes": {},
    "schedule": {"year": 2026, "month": 5}, "labels": {"target": "가족"},
}


@pytest.mark.parametrize("rtype", sorted(ALL))
def test_every_report(imported, rtype):
    f = reports.generate(rtype, ALL[rtype])
    path = os.path.join(REPORT_DIR, f)
    wb = load_workbook(path)
    ws = wb.worksheets[0]
    assert int(ws.page_setup.paperSize) == 9
    assert reports.type_of_file(f) == rtype


def test_receipt_needs_settings_then_stable_serial(imported):
    with pytest.raises(reports.ReportError) as e:
        reports.generate("receipt", {"year": "2026"})
    assert "고유번호" in str(e.value)
    STORE.set_setting("고유번호", "123-82-00000")
    STORE.set_setting("담임목사", "김목사")
    f1 = reports.generate("receipt", {"year": "2026", "codes": ["000201"], "rrn": "750621-1******"})
    s1 = next(r["일련번호"] for r in STORE.data["영수증발급"] if r["교인번호"] == "000201")
    reports.generate("receipt", {"year": "2026"})
    s2 = next(r["일련번호"] for r in STORE.data["영수증발급"] if r["교인번호"] == "000201")
    assert s1 == s2
    wb = load_workbook(os.path.join(REPORT_DIR, f1))
    ws = wb["박집사"]
    vals = [c for row in ws.iter_rows(values_only=True) for c in row if c is not None]
    assert 360000 in vals, vals   # (200,000 - 20,000 정정) × 장부 2개(예산·건축적립) 합산
    assert "750621-1******" in vals
    # 전년이월(자본수입)·교인번호 없는 헌금은 영수증 대상이 아님
    assert "000000" not in STORE.data["영수증발급"]


def test_receipt_family_total(imported):
    STORE.set_setting("고유번호", "123-82-00000")
    reports.generate("receipt", {"year": "2025", "family": True, "detail": "건별"})


def test_kor_amount():
    assert reports.kor_amount(1234000) == "일백이십삼만사천"
    assert reports.kor_amount(0) == "영"
    assert reports.kor_amount(-5000).startswith("마이너스")


def test_store_normalizes_and_maps_headers(tmp_path, imported):
    # 열 순서를 바꾸고 앞자리 0이 빠진 번호·쉼표 금액·점 날짜가 있어도 읽힌다
    wb = Workbook()
    ws = wb.active
    ws.title = "거래"
    ws.append(["금액", "날짜", "번호", "구분", "계정코드", "교인번호", "내역"])
    ws.append(["50,000", "2026.3.1", 1, "수입", 20101, 201, "테스트"])
    path = os.path.join(store.TRANS_DIR, "거래_209901.xlsx")
    wb.save(path)
    rows = STORE.transactions("209901")
    t = rows[0]
    assert t["금액"] == 50000 and t["날짜"] == "2026-03-01" and t["교인번호"] == "000201" and t["계정코드"] == "020101"
    os.remove(path)
    STORE.trans_cache.pop("209901")


def test_norm_helpers():
    assert store.norm_date("2026년 3월 1일") == "2026-03-01"
    assert store.norm_date("20260301") == "2026-03-01"
    assert store.to_int("1,500,000원") == 1500000
    assert store.norm_code(101.0, 6) == "000101"


def test_pending_json_recovers_after_crash(imported):
    """엑셀 저장 전에 프로그램이 꺼져도 대기본(JSON)으로 복구"""
    STORE.flush()
    STORE.debounce = 5           # 백그라운드 저장을 일부러 늦춤 (비정상 종료 흉내)
    try:
        t = STORE.transactions("202601")
        t.append({"번호": 9999, "날짜": "2026-12-01", "구분": "수입", "유형": "무명", "계정코드": "010101",
                  "관": "주일헌금", "항": "1-1", "목": "주일대예배", "내역": "", "교인번호": "", "금액": 777,
                  "비고": "", "_id": store.new_id()})
        STORE.save_transactions("202601")
        other = store.Store()    # 새로 켠 프로그램
        assert any(x["금액"] == 777 for x in other.transactions("202601"))
    finally:
        STORE.debounce = 0.4
        t.pop()
        STORE.save_transactions("202601")
        STORE.flush()
