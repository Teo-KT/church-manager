# -*- coding: utf-8 -*-
"""공통 도우미: 날짜·주차·음력·파일명"""
import re
from datetime import date, datetime, timedelta


def parse_date(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v or "").strip()[:10]
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except ValueError:
        return None


def is_iso(v):
    return parse_date(v) is not None and len(str(v)) >= 10


def first_sunday(year):
    j1 = date(year, 1, 1)
    return j1 + timedelta(days=(6 - j1.weekday()) % 7)


def week_no(d):
    """연중 주차 = 그 해의 몇 번째 주일인지 (SC2000 출결 방식). 첫 주일 이전은 1주."""
    d = parse_date(d)
    if not d:
        return 0
    fs = first_sunday(d.year)
    if d < fs:
        return 1
    return min(53, (d - fs).days // 7 + 1)


def week_sunday(year, week):
    return first_sunday(int(year)) + timedelta(days=7 * (int(week) - 1))


def sunday_of(d):
    d = parse_date(d)
    return d - timedelta(days=(d.weekday() + 1) % 7) if d else None


def week_range(d):
    s = sunday_of(d)
    return (s, s + timedelta(days=6)) if s else (None, None)


def month_week_label(d):
    """'N월 M주' — 그 주의 주일이 그 달의 몇 번째 주일인지"""
    s = sunday_of(d)
    if not s:
        return ""
    return f"{s.month}월 {(s.day - 1) // 7 + 1}주"


# ---------- 음력 ----------
try:
    from korean_lunar_calendar import KoreanLunarCalendar
    HAS_LUNAR = True
except ImportError:  # pragma: no cover
    HAS_LUNAR = False


def lunar_to_solar(year, month, day, leap=False):
    """음력 (year, month, day) → 양력 date. 변환 불가 시 None"""
    if not HAS_LUNAR:
        return None
    try:
        cal = KoreanLunarCalendar()
        for dd in (day, day - 1, day - 2):  # 작은달(29일)이면 하루 당김
            if dd >= 1 and cal.setLunarDate(int(year), int(month), int(dd), bool(leap)):
                return date(cal.solarYear, cal.solarMonth, cal.solarDay)
    except Exception:
        return None
    return None


def birthday_in_year(birth, lunar, year):
    """올해(year)의 생일(양력) — 음력 생일이면 변환"""
    b = parse_date(birth)
    if not b:
        return None
    if lunar:
        r = lunar_to_solar(year, b.month, b.day)
        if r:
            return r
    try:
        return date(year, b.month, b.day)
    except ValueError:  # 2/29
        return date(year, 2, 28)


def age(birth, today=None):
    b = parse_date(birth)
    if not b:
        return None
    t = today or date.today()
    return t.year - b.year - ((t.month, t.day) < (b.month, b.day))


# ---------- 파일명 ----------
_BAD = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def safe_name(s, maxlen=80):
    s = _BAD.sub("-", str(s or "")).strip().strip(".")
    s = re.sub(r"\s+", "", s)
    return (s or "보고서")[:maxlen]


def one_newline(s):
    """줄바꿈(\\r\\n, \\r\\r\\n, \\r)을 모두 \\n 하나로"""
    return re.sub(r"\r+\n?", "\n", s)


def has_hangul(s):
    return bool(re.search(r"[가-힣]", str(s or "")))
