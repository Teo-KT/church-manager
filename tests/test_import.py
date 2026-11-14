# -*- coding: utf-8 -*-
from collections import Counter
import store
from store import STORE
from fixture_dbf import EXPECT


def test_import_counts_and_totals(imported):
    assert imported["장부수"] == EXPECT["books"]
    assert imported["거래건수"] == EXPECT["trans"]
    # 수입: 300000+200000+15000+10000+50000-20000 = 555000 /장부, 202601 에 전년이월 1,000,000 추가
    assert imported["수입합계"] == 555000 * 4 + 1000000
    assert imported["지출합계"] == 165000 * 4


def test_members_groups_and_restored(imported):
    by = {m["교인번호"]: m for m in STORE.data["교인"]}
    assert by["000401"]["재적구분"] == "단체"          # 헌금 집계용 단체
    assert by["000901"]["재적구분"] == "과거교인"      # 헌금 기록에서 복원
    assert by["000901"]["성명"] == "옛교인"
    assert by["000102"]["양음"] == "음"
    assert by["000301"]["전출일"] == "2025-05-01"
    assert not store.is_active(by["000401"]) and not store.is_active(by["000901"])


def test_attendance_keeps_meetings(imported):
    rows = [r for r in STORE.data["출결"] if r["연도"] == 2026]
    keys = Counter((r["교인번호"], r["모임"]) for r in rows)
    assert max(keys.values()) == 1                      # (교인, 연도, 모임) 중복 없음
    r = next(r for r in rows if r["교인번호"] == "000201" and r["모임"] == "주일대예배")
    assert [w for w in range(1, 54) if r[f"주{w}"]] == [1, 2, 5]   # 중복 행 병합
    assert any(r["모임"] == "수요기도회" for r in rows)


def test_transaction_kinds_and_books(imported):
    t = STORE.transactions("202601")
    kinds = Counter((x["구분"], x["유형"]) for x in t)
    assert kinds[("수입", "성도")] == 4 and kinds[("수입", "무명")] == 1 and kinds[("수입", "방문")] == 2
    assert kinds[("지출", "")] == 2
    b = STORE.book("202601")
    assert b["구분"] == "일반예산" and int(b["전년이월"]) == 1000000
    b2 = STORE.book("202602")
    assert b2["시작일"] == "2026-01-01" and "원본 기간" in b2["비고"]   # 연도와 다른 기간 보정
    b3 = STORE.book("202502")
    assert b3["구분"] == "목적헌금" and "복원" in b3["비고"]           # MON_YEAR 에 없는 장부


def test_import_warnings(imported):
    text = " ".join(imported["경고"])
    assert "과거교인" in text and "단체" in text and "보정" in text


def test_codes_and_extras(imported):
    assert any(c["분류명"] == "예배" and c["내용"] == "주일대예배" for c in STORE.data["기초코드"])
    assert STORE.meetings()[0] == "주일대예배"
    assert any(g["이름"] == "창립기념일" for g in STORE.data["기념일"])
    assert any(r["내용"] == "주간 메모" for r in STORE.data["행사연혁"])
    assert STORE.setting("교회명") == "시험교회"
