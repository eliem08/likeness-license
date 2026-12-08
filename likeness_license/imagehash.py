"""Perceptual fingerprints for photos, so a resized, recompressed or lightly edited copy still matches.

A difference hash (dHash): the image is reduced to 9x8 grey cells and each bit says whether a cell is brighter
than its right neighbour. Copies of one photo give hashes a few bits apart; different photos differ by about
half of the 64 bits. Two images match at MATCH_BITS or fewer differing bits.

What it does and does not do: it finds copies of the same photo (resized, re-saved as JPEG, colour-adjusted,
lightly cropped). It does not recognise the same person in a different photo; that needs a face model.

No dependencies: PNG is decoded with zlib, and baseline JPEG (what cameras and phones write) is read down to
each 8x8 block's average brightness, which is all the hash needs. Progressive JPEG, WebP and HEIC are refused
with a clear message.
"""

from __future__ import annotations

import struct
import zlib

MATCH_BITS = 10
MAX_PNG_PIXELS = 4_000_000  # PNG is decoded byte by byte in Python; photos are normally JPEG anyway


class ImageError(ValueError):
    pass


# ---------- PNG ----------


def _png_gray(data: bytes) -> tuple[int, int, list[float]]:
    pos, chunks, ihdr, plte = 8, [], None, None
    while pos + 8 <= len(data):
        n, kind = struct.unpack(">I4s", data[pos : pos + 8])
        body = data[pos + 8 : pos + 8 + n]
        if kind == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", body)
        elif kind == b"PLTE":
            plte = body
        elif kind == b"IDAT":
            chunks.append(body)
        elif kind == b"IEND":
            break
        pos += 12 + n
    if not ihdr:
        raise ImageError("damaged PNG")
    w, h, depth, ctype, _, _, interlace = ihdr
    if depth != 8 or interlace:
        raise ImageError("only 8-bit, non-interlaced PNG is read; re-save the image")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype)
    if channels is None or (ctype == 3 and not plte):
        raise ImageError("unsupported PNG colour type")
    if w * h > MAX_PNG_PIXELS:
        raise ImageError(f"PNG larger than {MAX_PNG_PIXELS // 1_000_000} megapixels; send it as a JPEG")
    raw = zlib.decompress(b"".join(chunks))
    stride, bpp = w * channels, channels
    prev = bytearray(stride)
    gray = []
    for y in range(h):
        f = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1 : (y + 1) * (stride + 1)])
        if f == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 255
        elif f == 2:
            line = bytearray((x + p) & 255 for x, p in zip(line, prev))
        elif f == 3:
            for i in range(stride):
                line[i] = (line[i] + (((line[i - bpp] if i >= bpp else 0) + prev[i]) >> 1)) & 255
        elif f == 4:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        if ctype == 3:
            gray.extend(0.299 * plte[3 * v] + 0.587 * plte[3 * v + 1] + 0.114 * plte[3 * v + 2] for v in line)
        elif channels >= 3:
            gray.extend(
                0.299 * r + 0.587 * g + 0.114 * b
                for r, g, b in zip(line[0::channels], line[1::channels], line[2::channels])
            )
        else:
            gray.extend(float(v) for v in line[0::channels])
        prev = line
    return w, h, gray


# ---------- baseline JPEG, luminance block averages only ----------


class _Bits:
    def __init__(self, data: bytes, pos: int):
        self.data, self.pos, self.acc, self.n = data, pos, 0, 0

    def bit(self) -> int:
        if self.n == 0:
            if self.pos >= len(self.data):
                raise ImageError("damaged JPEG")
            b = self.data[self.pos]
            self.pos += 1
            if b == 0xFF:
                nxt = self.data[self.pos] if self.pos < len(self.data) else 0
                if nxt == 0:
                    self.pos += 1
                else:
                    raise ImageError("damaged JPEG (unexpected marker)")
            self.acc, self.n = b, 8
        self.n -= 1
        return (self.acc >> self.n) & 1

    def bits(self, k: int) -> int:
        v = 0
        for _ in range(k):
            v = (v << 1) | self.bit()
        return v

    def restart(self):
        self.n = 0
        if self.pos + 1 < len(self.data) and self.data[self.pos] == 0xFF and 0xD0 <= self.data[self.pos + 1] <= 0xD7:
            self.pos += 2


def _decode(bits: _Bits, table: dict) -> int:
    code = 0
    for length in range(1, 17):
        code = (code << 1) | bits.bit()
        sym = table.get((length, code))
        if sym is not None:
            return sym
    raise ImageError("damaged JPEG (bad Huffman code)")


def _extend(v: int, s: int) -> int:
    return v - (1 << s) + 1 if s and v < (1 << (s - 1)) else v


def _jpeg_gray(data: bytes) -> tuple[int, int, list[float]]:
    pos, tables, comps, restart, w, h = 2, {}, [], 0, 0, 0
    while pos < len(data):
        if data[pos] != 0xFF:
            raise ImageError("damaged JPEG")
        marker = data[pos + 1]
        if marker == 0xFF:
            pos += 1
            continue
        n = struct.unpack(">H", data[pos + 2 : pos + 4])[0]
        seg = data[pos + 4 : pos + 2 + n]
        if marker in (0xC0, 0xC1):
            h, w, nc = struct.unpack(">HHB", seg[1:6])
            comps = [(seg[6 + 3 * i], seg[7 + 3 * i] >> 4, seg[7 + 3 * i] & 15) for i in range(nc)]
        elif marker in (0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            raise ImageError("progressive or lossless JPEG is not read; re-save it as a standard JPEG or PNG")
        elif marker == 0xC4:
            i = 0
            while i < len(seg):
                tc, th = seg[i] >> 4, seg[i] & 15
                counts = seg[i + 1 : i + 17]
                syms = seg[i + 17 : i + 17 + sum(counts)]
                table, code, k = {}, 0, 0
                for length, cnt in enumerate(counts, 1):
                    for _ in range(cnt):
                        table[(length, code)] = syms[k]
                        code, k = code + 1, k + 1
                    code <<= 1
                tables[(tc, th)] = table
                i += 17 + sum(counts)
        elif marker == 0xDD:
            restart = struct.unpack(">H", seg[:2])[0]
        elif marker == 0xDA:
            return _scan(data, pos + 2 + n, seg, comps, tables, restart, w, h)
        pos += 2 + n
    raise ImageError("damaged JPEG (no image data)")


def _scan(data, start, seg, comps, tables, restart, w, h):
    if not comps:
        raise ImageError("damaged JPEG (no frame header)")
    ns = seg[0]
    scan = [(seg[1 + 2 * i], seg[2 + 2 * i] >> 4, seg[2 + 2 * i] & 15) for i in range(ns)]
    by_id = {c[0]: c for c in comps}
    hmax, vmax = max(c[1] for c in comps), max(c[2] for c in comps)
    y_id = comps[0][0]
    if all(cid != y_id for cid, _, _ in scan):
        raise ImageError("unsupported JPEG layout")
    bits = _Bits(data, start)
    if ns == 1:  # one component per scan: its own block grid
        bw, bh = -(-w * by_id[y_id][1] // (8 * hmax)), -(-h * by_id[y_id][2] // (8 * vmax))
        layout = [(y_id, 1, 1)]
        mcux, mcuy = bw, bh
    else:
        mcux, mcuy = -(-w // (8 * hmax)), -(-h // (8 * vmax))
        layout = [(cid, by_id[cid][1], by_id[cid][2]) for cid, _, _ in scan]
        bw, bh = mcux * by_id[y_id][1], mcuy * by_id[y_id][2]
    tabs = {cid: (tables.get((0, td)), tables.get((1, ta))) for cid, td, ta in scan}
    if any(dc is None or ac is None for dc, ac in tabs.values()):
        raise ImageError("damaged JPEG (missing Huffman table)")
    grid = [0.0] * (bw * bh)
    pred = dict.fromkeys(tabs, 0)
    count = 0
    for my in range(mcuy):
        for mx in range(mcux):
            if restart and count and count % restart == 0:
                bits.restart()
                pred = dict.fromkeys(tabs, 0)
            count += 1
            for cid, hs, vs in layout:
                dc_t, ac_t = tabs[cid]
                for by in range(vs):
                    for bx in range(hs):
                        s = _decode(bits, dc_t)
                        pred[cid] += _extend(bits.bits(s), s)
                        k = 1
                        while k < 64:
                            rs = _decode(bits, ac_t)
                            r, s = rs >> 4, rs & 15
                            if s == 0:
                                if r != 15:
                                    break
                                k += 16
                                continue
                            k += r
                            bits.bits(s)
                            k += 1
                        if cid == y_id:
                            x, y = mx * hs + bx, my * vs + by
                            if x < bw and y < bh:
                                grid[y * bw + x] = float(pred[cid])
    return bw, bh, grid


# ---------- hashing ----------


def gray_image(data: bytes) -> tuple[int, int, list[float]]:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return _png_gray(data)
    if data.startswith(b"\xff\xd8"):
        return _jpeg_gray(data)
    raise ImageError("only JPEG and PNG photos are fingerprinted (not WebP, HEIC or GIF)")


def dhash(data: bytes) -> str:
    w, h, px = gray_image(data)
    if w < 9 or h < 8:
        raise ImageError("image too small to fingerprint")
    cells = []
    for cy in range(8):
        y0, y1 = cy * h // 8, max(cy * h // 8 + 1, (cy + 1) * h // 8)
        for cx in range(9):
            x0, x1 = cx * w // 9, max(cx * w // 9 + 1, (cx + 1) * w // 9)
            total = sum(px[y * w + x] for y in range(y0, y1) for x in range(x0, x1))
            cells.append(total / ((y1 - y0) * (x1 - x0)))
    v = 0
    for cy in range(8):
        for cx in range(8):
            v = (v << 1) | (cells[cy * 9 + cx] > cells[cy * 9 + cx + 1])
    return f"{v:016x}"


def distance(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")
