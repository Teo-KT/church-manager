# -*- coding: utf-8 -*-
import os
from openpyxl import load_workbook
import setup_excel
import store
from store import STORE
from conftest import fresh_import


def _fill(path):
    wb = load_workbook(path)
    ws = wb[setup_excel.SHEET_INFO]
    for r in ws.iter_rows(min_row=2):
        if r[0].value == "교회명":
            r[1].value = "새교회"
        if r[0].value == "시작연도":
            r[1].value = 2027
    ws = wb[setup_excel.SHEET_AREA]
    ws.append(["1교구", "1구역", ""])      # 예시와 같은 이름이지만 실제 구역
    ws = wb[setup_excel.SHEET_MEMBER]
    ws.append(["0001", "홍길동", "본인", "등록교인", "남", "1975.6.21", 1012345678, "주소", "", "", "", "1구역", "", "", ""])
    ws.append(["", "새교인", "본인", "새신자", "여", "1990-01-01", "", "", "", "", "", "없는구역", "", "", ""])
    wb.save(path)


def test_template_import_overwrite(tmp_path):
    fresh_import()
    path = setup_excel.make_template(str(tmp_path / "t.xlsx"))
    _fill(path)
    res = setup_excel.import_workbook(path, overwrite=True)
    assert res["교인"] == 2 and res["구역"] == 1            # 예시 줄(표식)만 건너뜀
    m = next(x for x in STORE.data["교인"] if x["성명"] == "홍길동")
    assert m["생일"] == "1975-06-21" and m["휴대폰"] == "01012345678" and m["구역번호"]
    assert any("없는구역" in w for w in res["경고"])
    assert any("예시 이름" in w for w in res["경고"]) is False    # 표식 열이 있는 새 서식
    assert len(STORE.data["장부"]) == 1 and STORE.data["심방"] == [] and STORE.data["출결"] == []
    assert not os.path.exists(os.path.join(store.TRANS_DIR, "거래_202601.xlsx"))
    fresh_import()


def test_template_header_check(tmp_path):
    path = setup_excel.make_template(str(tmp_path / "t2.xlsx"))
    wb = load_workbook(path)
    for r in wb[setup_excel.SHEET_INFO].iter_rows(min_row=2):
        if r[0].value == "교회명":
            r[1].value = "새교회"
    ws = wb[setup_excel.SHEET_MEMBER]
    ws.cell(row=1, column=2, value="이름")
    wb.save(path)
    try:
        setup_excel.import_workbook(path, overwrite=True)
        assert False
    except ValueError as e:
        assert "제목" in str(e)
