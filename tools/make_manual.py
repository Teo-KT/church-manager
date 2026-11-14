# -*- coding: utf-8 -*-
"""사용설명서.md → 사용매뉴얼.html (오프라인으로 여는 매뉴얼). 외부 라이브러리 없음.

사용: python\\python.exe tools\\make_manual.py
"""
import html, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "사용설명서.md")
OUT = os.path.join(ROOT, "사용매뉴얼.html")


def inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', s)
    return s


def convert(md):
    lines = md.splitlines()
    out, toc, i = [], [], 0
    stack = []  # 열린 목록 (들여쓰기, 태그)

    def close_lists(level=-1):
        while stack and stack[-1][0] > level:
            out.append(f"</{stack.pop()[1]}>")

    while i < len(lines):
        ln = lines[i]
        if not ln.strip():
            close_lists()
            i += 1
            continue
        m = re.match(r"^(#{1,3})\s+(.*)", ln)
        if m:
            close_lists()
            lv, text = len(m.group(1)), m.group(2)
            hid = f"s{len(toc)}"
            if lv == 2:
                toc.append((hid, text))
            out.append(f'<h{lv} id="{hid}">{inline(text)}</h{lv}>')
            i += 1
            continue
        if ln.startswith("|"):
            close_lists()
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            out.append("<table><thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in rows[0]) + "</tr></thead><tbody>"
                       + "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in rows[1:])
                       + "</tbody></table>")
            continue
        m = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)", ln)
        if m:
            ind, tag = len(m.group(1)), "ol" if m.group(2)[0].isdigit() else "ul"
            if not stack or ind > stack[-1][0]:
                stack.append((ind, tag))
                out.append(f"<{tag}>")
            else:
                close_lists(ind)
                if not stack or stack[-1][0] < ind:
                    stack.append((ind, tag))
                    out.append(f"<{tag}>")
            out.append(f"<li>{inline(m.group(3))}</li>")
            i += 1
            continue
        close_lists()
        para = [ln.strip()]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r"^(#|\||\s*([-*]|\d+\.)\s)", lines[i]):
            para.append(lines[i].strip())
            i += 1
        out.append(f"<p>{inline(' '.join(para))}</p>")
    close_lists()
    return toc, "\n".join(out)


def main():
    with open(SRC, encoding="utf-8") as f:
        md = f.read()
    toc, body = convert(md)
    title = md.splitlines()[0].lstrip("# ").strip()
    nav = "".join(f'<a href="#{h}">{inline(t)}</a>' for h, t in toc)
    page = f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>
:root{{--navy:#1d2a40;--accent:#2f6fed;--line:#e1e6ef;--sub:#6d778b;--bg:#f6f8fc}}
*{{box-sizing:border-box}} body{{margin:0;font-family:'Malgun Gothic','맑은 고딕',sans-serif;color:#222838;line-height:1.75;background:#fff}}
header{{background:var(--navy);color:#fff;padding:22px 28px}} header h1{{margin:0;font-size:22px}} header p{{margin:4px 0 0;color:#b8c4da;font-size:13px}}
.wrap{{display:grid;grid-template-columns:240px 1fr;max-width:1200px;margin:0 auto}}
nav{{position:sticky;top:0;align-self:start;max-height:100vh;overflow:auto;padding:18px 14px;border-right:1px solid var(--line);background:var(--bg)}}
nav a{{display:block;color:#3a4356;text-decoration:none;font-size:13.5px;padding:5px 8px;border-radius:6px}} nav a:hover{{background:#e7efff;color:var(--accent)}}
main{{padding:10px 36px 80px;min-width:0}} main h1{{display:none}} h2{{font-size:19px;color:var(--navy);border-bottom:2px solid var(--line);padding-bottom:6px;margin-top:34px}}
h3{{font-size:16px;margin-top:22px}} code{{background:#eef2f9;border-radius:4px;padding:1px 6px;font-size:13px}}
table{{border-collapse:collapse;width:100%;margin:10px 0;font-size:14px}} th,td{{border:1px solid var(--line);padding:7px 10px;text-align:left;vertical-align:top}} th{{background:var(--bg)}}
li{{margin:3px 0}} a{{color:var(--accent)}}
@media (max-width:900px){{.wrap{{grid-template-columns:1fr}} nav{{position:static;max-height:none;border-right:none;border-bottom:1px solid var(--line)}} main{{padding:10px 18px 60px}}}}
@media print{{nav,header{{display:none}} .wrap{{display:block}}}}
</style></head><body>
<header><h1>{html.escape(title)}</h1><p>이 파일은 인터넷 없이 열리는 매뉴얼입니다 · 사용설명서.md 에서 만들어집니다</p></header>
<div class="wrap"><nav>{nav}</nav><main>{body}</main></div>
</body></html>"""
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(page)
    print("만들었습니다:", OUT)


if __name__ == "__main__":
    main()
