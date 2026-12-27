# -*- coding: utf-8 -*-
"""SC2000이 쓰는 파일 형식 쓰기: DBF(자료) · FPT(긴 글) · CDX(색인) · RAR(묶음)

- DBF: 레코드를 바이트 그대로 들고 있다가 바꾼 칸만 다시 쓴다. 이 프로그램이 모르는 칸은 원본대로 남는다.
- CDX: 색인이 자료와 어긋나면 SC2000의 찾기·정렬이 틀어지므로, 자료를 바꾼 표는 색인을 통째로 다시 만든다.
- RAR: 압축하지 않고 담기만(저장 방식) 한다. RAR의 압축 알고리즘은 쓰지 않으며, 옛 RAR 2.x 도 풀 수 있다.
"""
import os, re, struct, time, zlib, ctypes
from datetime import date, datetime
from functools import lru_cache

ENC = "cp949"


def fit(text, size):
    """칸 길이(바이트, 제한이 없으면 None)에 맞춘 글자. 한글이 반쪽으로 잘리지 않게 한다."""
    raw = str(text).encode(ENC, "replace")
    return raw[:size].decode(ENC, "ignore").strip()


# ================= DBF · FPT =================
class Table:
    def __init__(self, path):
        self.path = path
        with open(path, "rb") as f:
            b = f.read()
        n, hl, rl = struct.unpack_from("<IHH", b, 4)
        self.head, self.size = bytearray(b[:hl]), rl
        self.fields, o, pos = {}, 32, 1
        while b[o] != 0x0D:
            name = b[o:o + 11].split(b"\0")[0].decode("ascii").upper()
            self.fields[name] = (chr(b[o + 11]), pos, b[o + 16])
            pos += b[o + 16]
            o += 32
        self.rows = [bytearray(b[hl + i * rl:hl + (i + 1) * rl]) for i in range(n)]
        self.rows = [r for r in self.rows if r[:1] != b"*"]
        self.changed = len(self.rows) != n
        self.memo = None
        fpt = os.path.splitext(path)[0] + ".FPT"
        if any(t == "M" for t, _, _ in self.fields.values()):
            with open(fpt, "rb") as f:
                self.memo = bytearray(f.read())
            self.block = struct.unpack_from(">H", self.memo, 6)[0] or 1

    def get(self, row, name):
        """칸의 값: 글자 → str, 숫자 → int 또는 "", 날짜 → 'YYYY-MM-DD' 또는 "" """
        kind, pos, size = self.fields[name]
        raw = bytes(row[pos:pos + size])
        if kind == "M":
            no = struct.unpack("<I", raw)[0] if size == 4 else int(raw.strip() or b"0")
            if not no:
                return ""
            _, ln = struct.unpack_from(">II", self.memo, no * self.block)
            at = no * self.block + 8
            return self.memo[at:at + ln].decode(ENC, "replace").strip()
        text = raw.rstrip(b"\0 ").decode(ENC, "replace").strip()
        if kind == "N":
            try:
                return int(float(text)) if text else ""
            except ValueError:
                return ""
        if kind == "D":
            try:
                return date(int(text[:4]), int(text[4:6]), int(text[6:8])).isoformat() if text else ""
            except ValueError:
                return ""
        return text

    def put(self, row, name, value):
        kind, pos, size = self.fields[name]
        value = "" if value is None else value
        if kind == "M":
            raw = struct.pack("<I", self._add_memo(value)) if value else b"\0" * 4
        elif kind == "N":
            raw = str(value).encode("ascii").rjust(size)
            if len(raw) > size:
                raise RuntimeError(f"숫자 {value}가 SC2000의 {name} 칸({size}자리)보다 깁니다")
        elif kind == "D":
            raw = str(value).replace("-", "").encode("ascii").ljust(size)
        else:
            raw = fit(value, size).encode(ENC, "replace").ljust(size)
        row[pos:pos + size] = raw
        self.changed = True

    def new(self):
        row = bytearray(b" " * self.size)
        for kind, pos, size in self.fields.values():
            if kind in "MTI":
                row[pos:pos + size] = b"\0" * size
        self.rows.append(row)
        self.changed = True
        return row

    def _add_memo(self, text):
        raw = re.sub(r"\r\n?|\n", "\r\n", str(text)).encode(ENC, "replace")
        no = max(struct.unpack_from(">I", self.memo, 0)[0], -(-512 // self.block))
        need = -(-(len(raw) + 8) // self.block)
        self.memo[len(self.memo):] = b"\0" * max(0, no * self.block - len(self.memo))
        self.memo[no * self.block:] = (struct.pack(">II", 1, len(raw)) + raw).ljust(need * self.block, b"\0")
        struct.pack_into(">I", self.memo, 0, no + need)
        return no

    def save(self, path=None):
        """DBF(+FPT)를 쓰고, 색인이 있으면 다시 만든다."""
        path = path or self.path
        t = date.today()
        self.head[1:4] = bytes((t.year % 100, t.month, t.day))
        struct.pack_into("<I", self.head, 4, len(self.rows))
        with open(path, "wb") as f:
            f.write(self.head + b"".join(self.rows) + b"\x1a")
        if self.memo is not None:
            with open(os.path.splitext(path)[0] + ".FPT", "wb") as f:
                f.write(self.memo)
        cdx = os.path.splitext(self.path)[0] + ".CDX"
        if self.head[28] & 1 and os.path.exists(cdx):
            with open(cdx, "rb") as f:
                old = f.read()
            with open(os.path.splitext(path)[0] + ".CDX", "wb") as f:
                f.write(build_cdx(old, self))


# ================= CDX =================
@lru_cache(maxsize=200000)
def _korean_key(raw):
    """KOREAN 정렬 색인의 키: 뒤 빈칸을 뗀 글자를 윈도우의 한국어 정렬 키로 바꾼 것"""
    text = ctypes.create_unicode_buffer(raw.rstrip(b" ").decode(ENC, "replace") or " ")
    fn = ctypes.windll.kernel32.LCMapStringW
    fn.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_int]
    n = fn(0x0412, 0x400, text, len(text) - 1, None, 0)
    out = ctypes.create_string_buffer(n)
    fn(0x0412, 0x400, text, len(text) - 1, out, n)
    return out.raw[:n]


def _number_key(v):
    raw = struct.pack(">d", v)
    return bytes([raw[0] | 0x80]) + raw[1:] if v >= 0 else bytes(255 - x for x in raw)


def _expression(table, expr):
    """색인 식 → (종류, 레코드에서 키 바이트를 만드는 함수). SC2000이 쓰는 식만 지원한다."""
    def term(t):
        m = re.fullmatch(r"(?:(ALLTRIM)\()?(?:(STR|DTOC)\()?(\w+)\)*", t.strip().upper())
        if not m or m[3] not in table.fields:
            raise RuntimeError(f"지원하지 않는 SC2000 색인입니다: {expr}")
        kind, pos, size = table.fields[m[3]]
        if m[2] == "STR":
            f = lambda r: (r[pos:pos + size].strip() or b"0").rjust(10)
        elif m[2] == "DTOC":        # YY/MM/DD
            f = lambda r: b"/".join((r[pos + 2:pos + 4], r[pos + 4:pos + 6], r[pos + 6:pos + 8]))
        else:
            f = lambda r: r[pos:pos + size]
        return ("C" if m[2] else kind), ((lambda r: f(r).strip()) if m[1] else f)

    terms = [term(t) for t in expr.split("+")]
    if len(terms) > 1:
        if any(k != "C" for k, _ in terms):
            raise RuntimeError(f"지원하지 않는 SC2000 색인입니다: {expr}")
        return "C", lambda r: b"".join(f(r) for _, f in terms)
    kind, f = terms[0]
    if kind == "N":
        return kind, lambda r: _number_key(float(f(r).strip() or 0))
    if kind == "D":
        def day(r):
            v = bytes(f(r)).strip()
            return _number_key(float(date(int(v[:4]), int(v[4:6]), int(v[6:8])).toordinal() + 1721425) if v else 0.0)
        return kind, day
    return kind, f


def _leaves(keys, klen, pad):
    """[(키, 번호)] → 잎 쪽들 [(쪽 내용(이웃 주소 빼고), 마지막 키, 마지막 번호)]"""
    bits = klen.bit_length()
    top = max([rec for _, rec in keys], default=1).bit_length()
    width = 3
    while width * 8 - 2 * bits < max(12, top):
        width += 1
    rbits = width * 8 - 2 * bits
    out, i = [], 0
    while True:
        entries, tail, prev, first = b"", b"", b"", i
        while i < len(keys):
            key, rec = keys[i]
            trail = klen - len(key.rstrip(pad))
            dup, most = 0, min(klen - trail, len(prev))      # 앞 키의 뒤쪽 빈칸은 같은 글자로 치지 않는다
            while dup < most and key[dup] == prev[dup]:
                dup += 1
            part = key[dup:klen - trail]
            if 488 - len(entries) - len(tail) - width - len(part) < (12 if i > first else 0):
                break
            entries += (rec | dup << rbits | trail << (rbits + bits)).to_bytes(width, "little")
            tail = part + tail
            prev = key.rstrip(pad)
            i += 1
        body = struct.pack("<HIBBBBBB", 488 - len(entries) - len(tail), (1 << rbits) - 1, (1 << bits) - 1,
                           (1 << bits) - 1, rbits, bits, bits, width)
        last = keys[i - 1] if keys else (b"", 0)
        out.append((i - first, body + entries + b"\0" * (488 - len(entries) - len(tail)) + tail, *last))
        if i >= len(keys):
            return out


def _tree(keys, klen, pad, base):
    """색인 한 개의 쪽들을 base 주소부터 놓는다. (뿌리 주소, 바이트)"""
    level, pages, kind = _leaves(keys, klen, pad), [], 2
    while True:
        at = base + 512 * len(pages)
        up = []
        for i, (n, body, key, rec) in enumerate(level):
            left = at + 512 * (i - 1) if i else -1
            right = at + 512 * (i + 1) if i + 1 < len(level) else -1
            pages.append(struct.pack("<HHii", kind | (len(level) == 1), n, left, right) + body)
            up.append(key + struct.pack(">II", rec, at + 512 * i))
        if len(level) == 1:
            return at, b"".join(pages)
        per = 500 // (klen + 8)
        level = [(len(g), b"".join(g).ljust(500, b"\0"), level[i + len(g) - 1][2], level[i + len(g) - 1][3])
                 for i in range(0, len(up), per) for g in [up[i:i + per]]]
        kind = 0


def cdx_tags(b):
    """색인 파일에 든 색인들 [(이름, 머리 1024바이트)]"""
    root = struct.unpack_from("<I", b, 0)[0]
    return [(k, b[at:at + 1024]) for k, at in cdx_keys(b, 0, b" ")] if root else []


def cdx_keys(b, at, pad=None):
    """색인 하나를 처음부터 끝까지 읽은 [(키, 번호)] (점검용으로도 쓴다)"""
    page, klen = struct.unpack_from("<I", b, at)[0], struct.unpack_from("<H", b, at + 12)[0]
    pad = pad or b"\0"
    while not b[page] & 2:
        page = struct.unpack_from(">I", b, page + 12 + klen + 4)[0]
    out = []
    while page > 0:
        n, _, right = struct.unpack_from("<Hii", b, page + 2)
        _, rmask, dmask, tmask, rb, db, _, width = struct.unpack_from("<HIBBBBBB", b, page + 12)
        end, prev = page + 512, b""
        for i in range(n):
            v = int.from_bytes(b[page + 24 + i * width:page + 24 + (i + 1) * width], "little")
            dup, trail = v >> rb & dmask, v >> (rb + db) & tmask
            size = klen - dup - trail
            prev = prev[:dup] + b[end - size:end] + pad * trail
            end -= size
            out.append((prev, v & rmask))
        page = right
    return out


def build_cdx(old, table):
    """원래 색인(old)과 같은 이름·식으로 색인 파일을 새로 만든다."""
    parts, where, at = [], [], 1536
    for name, head in cdx_tags(old):
        klen, options, collated = struct.unpack_from("<HBB", head, 12)
        pool = head[512:].split(b"\0")
        if options & 9:              # 중복 제외·조건 색인은 SC2000에 없다
            raise RuntimeError(f"지원하지 않는 SC2000 색인입니다: {name.decode().strip()}")
        kind, make = _expression(table, pool[0].decode(ENC))
        korean = kind == "C" and collated == 2 and head[494:500] == b"KOREAN"
        pad = b" " if kind == "C" and not korean else b"\0"
        keys = []
        for i, row in enumerate(table.rows, 1):
            k = bytes(make(row))
            keys.append(((_korean_key(k) if korean else k)[:klen].ljust(klen, pad), i))
        keys.sort()
        root, body = _tree(keys, klen, pad, at + 1024)
        head = bytearray(head)
        struct.pack_into("<I", head, 0, root)
        jump = sum(abs(a[1] - b[1]) for a, b in zip(keys, keys[1:]))
        struct.pack_into("<III", head, 16, len(keys), len({k for k, _ in keys} - {b" " * klen}), jump)
        where.append((name, at))
        parts.append(bytes(head) + body)
        at += 1024 + len(body)
    top = bytearray(old[:1024])
    root, listing = _tree(where, 10, b" ", 1024)
    if len(listing) != 512:
        raise RuntimeError("SC2000 색인이 너무 많아 다시 만들지 못했습니다")
    struct.pack_into("<I", top, 0, root)
    return bytes(top) + listing + b"".join(parts)


# ================= RAR (저장 방식) =================
def _rar_block(kind, flags, body):
    head = struct.pack("<BHH", kind, flags, 7 + len(body)) + body
    return struct.pack("<H", zlib.crc32(head) & 0xFFFF) + head


def write_rar(path, files):
    """files: [(이름, 원본 경로)] → 압축하지 않고 묶은 RAR 파일"""
    with open(path, "wb") as out:
        out.write(b"Rar!\x1a\x07\x00" + _rar_block(0x73, 0, b"\0" * 6))
        for name, src in files:
            with open(src, "rb") as f:
                data = f.read()
            t = time.localtime(max(os.path.getmtime(src), datetime(1980, 1, 2).timestamp()))
            stamp = (t.tm_year - 1980) << 25 | t.tm_mon << 21 | t.tm_mday << 16 | t.tm_hour << 11 | t.tm_min << 5 | t.tm_sec // 2
            raw = name.encode("ascii")
            out.write(_rar_block(0x74, 0x8000, struct.pack("<IIBIIBBHI", len(data), len(data), 2, zlib.crc32(data),
                                                           stamp, 20, 0x30, len(raw), 0x20) + raw))
            out.write(data)
