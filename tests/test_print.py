# -*- coding: utf-8 -*-
"""보고서 인쇄 화면 (/print/<파일>) — 엑셀과 같은 내용을 A4 HTML로 보여 주는지, 권한을 지키는지"""
import os
import re
import pytest
import reports
import printview
from store import REPORT_DIR
from test_reports_store import ALL


@pytest.mark.parametrize("rtype", sorted(ALL))
def test_every_report_renders_for_print(master, rtype):
    f = reports.generate(rtype, ALL[rtype])
    r = master.get(f"/print/{f}")
    assert r.status_code == 200, r.data[:300]
    page = r.get_data(as_text=True)
    assert r.mimetype == "text/html"
    assert 'class="src"' in page and "/static/print.js" in page
    assert "table class=\"x main\"" in page
    # 같은 파일의 엑셀 내려받기 단추가 함께 있다
    assert f"/download/{f}" in page


def test_print_keeps_values_merges_and_orientation(master):
    f = reports.generate("cashbook", {"book": "202601", "from": "2026-01-04", "to": "2026-01-10", "kind": "주간"})
    page = printview.render(os.path.join(REPORT_DIR, f), f, "은혜교회")
    assert 'data-land="1"' in page                  # 엑셀에서 가로로 정한 보고서는 가로
    assert "<thead>" in page and "r-head" in page     # 머리글 행은 쪽마다 반복
    assert 'class="sign"' in page                     # 결재란
    assert re.search(r'colspan="7"', page)            # 제목 병합


def test_receipt_print_has_one_template_per_sheet(master):
    from store import STORE
    from openpyxl import load_workbook
    keep = {k: STORE.setting(k, "") for k in ("고유번호", "담임목사")}
    try:
        STORE.set_setting("고유번호", "123-82-00000")
        STORE.set_setting("담임목사", "김목사")
        f = reports.generate("receipt", {"year": "2026"})
        page = master.get(f"/print/{f}").get_data(as_text=True)
        n = len(load_workbook(os.path.join(REPORT_DIR, f)).worksheets)
        assert page.count('<template class="src"') == n
        assert "발급대장" in page and "기 부 금  영 수 증" in page
    finally:   # 다른 테스트(설정 비었을 때 오류)에 영향 주지 않게 되돌림
        for k, v in keep.items():
            STORE.set_setting(k, v)
        STORE.data["영수증발급"] = []


def test_print_permissions(app, master, finance_user):
    f_mem = reports.generate("members", {"gubun": "활동교인"})
    assert finance_user.get(f"/print/{f_mem}").status_code == 403     # 재정 담당은 교적 명부를 볼 수 없음
    f_fin = reports.generate("cashbook", {"book": "202601"})
    assert finance_user.get(f"/print/{f_fin}").status_code == 200
    anon = app.test_client()
    assert anon.get(f"/print/{f_fin}").status_code == 401
    # 보고서 목록에 없는 파일: 일반 사용자는 권한 없음, 마스터는 파일 없음 (내려받기와 같은 규칙)
    assert finance_user.get("/print/없는파일.xlsx").status_code == 403
    assert master.get("/print/없는파일.xlsx").status_code == 404
    # 보고서 폴더 밖의 파일(교적DB 등)은 열 수 없다
    assert master.get("/print/..%2F데이터%2F교적DB.xlsx").status_code == 404


def test_report_title_and_money_format():
    assert printview.report_title("주간출납보고서_2026년_20261128_101500.xlsx") == "주간출납보고서 2026년"
    assert printview.report_title("가족명부_20261128_101500_2.xlsx") == "가족명부"
    assert printview.fmt_value(1234567, "#,##0;[Red]-#,##0") == ("1,234,567", True, False)
    assert printview.fmt_value(-500, "#,##0;[Red]-#,##0") == ("-500", True, True)
    assert printview.fmt_value(None, None) == ("", False, False)
