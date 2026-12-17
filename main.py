#!/usr/bin/env python3
"""Proud little robot baker: flour-dusted, hoisting a hilariously
lopsided sourdough loaf on a board, victory flag and all.

Pure standard library. Soft vector-like primitives rendered at 2x and
box-downscaled, PNG encoded by hand. Deterministic fixed-seed speckles.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor for anti-aliased edges


def hx(code):
    code = code.lstrip("#")
    return tuple(int(code[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    """Tiny software rasterizer: filled shapes, thick strokes, alpha."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 3)

    def _blend_row(self, y, x0, x1, color, alpha):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        base = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.px[base:base + n * 3] = bytes(color) * n
        else:
            inv = 255 - alpha
            r, g, b = color
            px = self.px
            for i in range(base, base + n * 3, 3):
                px[i] = (r * alpha + px[i] * inv) // 255
                px[i + 1] = (g * alpha + px[i + 1] * inv) // 255
                px[i + 2] = (b * alpha + px[i + 2] * inv) // 255

    def vgradient(self, top, bottom, y0=0, y1=None):
        y1 = self.h if y1 is None else y1
        span = max(1, y1 - y0)
        for y in range(y0, y1):
            c = mix(top, bottom, (y - y0) / span)
            self._blend_row(y, 0, self.w - 1, c, 255)

    def rect(self, x, y, w, h, color, alpha=255):
        x, y, w, h = (round(v * SS) for v in (x, y, w, h))
        for yy in range(y, y + h):
            self._blend_row(yy, x, x + w - 1, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255):
        cx, cy, rx, ry = (v * SS for v in (cx, cy, rx, ry))
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y + 0.5 - cy) / ry
            if abs(t) >= 1:
                continue
            half = rx * math.sqrt(1 - t * t)
            self._blend_row(y, round(cx - half), round(cx + half), color, alpha)

    def circle(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha)

    def rounded_rect(self, x, y, w, h, r, color, alpha=255):
        self.rect(x + r, y, w - 2 * r, h, color, alpha)
        self.rect(x, y + r, w, h - 2 * r, color, alpha)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, color, alpha)

    def polygon(self, points, color, alpha=255):
        pts = [(x * SS, y * SS) for x, y in points]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            yc = y + 0.5
            nodes = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    nodes.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._blend_row(y, round(nodes[i]), round(nodes[i + 1]), color, alpha)

    def capsule(self, x1, y1, x2, y2, width, color, alpha=255):
        r = width / 2
        steps = max(2, int(math.hypot(x2 - x1, y2 - y1) / 3))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, color, alpha)

    def polyline(self, points, width, color, alpha=255, close=False):
        pts = list(points) + ([points[0]] if close else [])
        for i in range(len(pts) - 1):
            self.capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                         width, color, alpha)

    def bezier(self, p0, p1, p2, p3, width, color, alpha=255):
        prev = p0
        for i in range(1, 41):
            t = i / 40
            mt = 1 - t
            x = mt**3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t**3 * p3[0]
            y = mt**3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t**3 * p3[1]
            self.capsule(prev[0], prev[1], x, y, width, color, alpha)
            prev = (x, y)

    def blob(self, cx, cy, rx, ry, wobble, color, alpha=255, rot=0.0):
        pts = []
        n = len(wobble)
        for i in range(72):
            a = i / 72 * 2 * math.pi
            f = i / 72 * n
            i0, frac = int(f) % n, f - int(f)
            w = wobble[i0] * (1 - frac) + wobble[(i0 + 1) % n] * frac
            x, y = math.cos(a) * rx * w, math.sin(a) * ry * w
            pts.append((cx + x * math.cos(rot) - y * math.sin(rot),
                        cy + x * math.sin(rot) + y * math.cos(rot)))
        self.polygon(pts, color, alpha)

    def ring(self, cx, cy, r, width, color, alpha=255, a0=0.0, a1=2 * math.pi,
             ry=None):
        ry = r if ry is None else ry
        steps = max(8, int(abs(a1 - a0) * r / 4))
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            p = (cx + math.cos(a) * r, cy + math.sin(a) * ry)
            if prev is not None:
                self.capsule(prev[0], prev[1], p[0], p[1], width, color, alpha)
            prev = p

    def dashed_ring(self, cx, cy, r, width, color, alpha=255, dashes=64):
        for i in range(dashes):
            a0 = i / dashes * 2 * math.pi
            a1 = a0 + 0.55 / dashes * 2 * math.pi
            self.ring(cx, cy, r, width, color, alpha, a0, a1)

    def star(self, cx, cy, r, color, alpha=255, points=4, rot=0.0, inner=0.32):
        pts = []
        for i in range(points * 2):
            a = rot + i / (points * 2) * 2 * math.pi - math.pi / 2
            rad = r if i % 2 == 0 else r * inner
            pts.append((cx + math.cos(a) * rad, cy + math.sin(a) * rad))
        self.polygon(pts, color, alpha)

    def heart(self, cx, cy, size, color, alpha=255, rot=0.0, squash=1.0,
              lopsided=0.0):
        """Heart from two cubic beziers; lopsided raises/shrinks the right lobe."""
        pts = []
        for (p0, p1, p2, p3) in (
                ((0, 0.32), (-0.62, -0.05), (-0.5, -0.62), (0, -0.28)),
                ((0, -0.28), (0.5, -0.62 - lopsided), (0.62, -0.05 + lopsided * 0.4),
                 (0, 0.32))):
            for i in range(25):
                t = i / 24
                mt = 1 - t
                x = mt**3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t**3 * p3[0]
                y = mt**3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t**3 * p3[1]
                pts.append((x, y * squash))
        out = []
        for x, y in pts:
            out.append((cx + (x * math.cos(rot) - y * math.sin(rot)) * size,
                        cy + (x * math.sin(rot) + y * math.cos(rot)) * size))
        self.polygon(out, color, alpha)

    def downscale(self):
        out = bytearray(W * H * 3)
        src, sw = self.px, self.w
        for y in range(H):
            r0 = (2 * y) * sw * 3
            r1 = r0 + sw * 3
            dst = y * W * 3
            for x in range(W):
                i0 = r0 + 6 * x
                i1 = r1 + 6 * x
                o = dst + 3 * x
                out[o] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3] + 2) >> 2
                out[o + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4] + 2) >> 2
                out[o + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5] + 2) >> 2
        return bytes(out)


class Rng:
    def __init__(self, seed):
        self.s = seed

    def next(self):
        self.s = (self.s * 1103515245 + 12345) & 0x7FFFFFFF
        return self.s / 0x7FFFFFFF


# Stroke letters on a 4x6 grid. Each letter is a list of strokes.
LETTERS = {
    "A": [[(0, 6), (2, 0), (4, 6)], [(1, 4), (3, 4)]],
    "B": [[(0, 6), (0, 0), (3, 0), (4, 1), (4, 2), (3, 3), (0, 3)],
          [(3, 3), (4, 4), (4, 5), (3, 6), (0, 6)]],
    "C": [[(4, 1), (3, 0), (1, 0), (0, 1), (0, 5), (1, 6), (3, 6), (4, 5)]],
    "D": [[(0, 6), (0, 0), (2.6, 0), (4, 1.6), (4, 4.4), (2.6, 6), (0, 6)]],
    "E": [[(4, 0), (0, 0), (0, 6), (4, 6)], [(0, 3), (3, 3)]],
    "F": [[(0, 6), (0, 0), (4, 0)], [(0, 3), (3, 3)]],
    "G": [[(4, 1), (3, 0), (1, 0), (0, 1), (0, 5), (1, 6), (3, 6), (4, 5),
           (4, 3.4), (2.4, 3.4)]],
    "H": [[(0, 0), (0, 6)], [(4, 0), (4, 6)], [(0, 3), (4, 3)]],
    "I": [[(2, 0), (2, 6)], [(0.6, 0), (3.4, 0)], [(0.6, 6), (3.4, 6)]],
    "J": [[(4, 0), (4, 5), (3, 6), (1, 6), (0, 5)]],
    "K": [[(0, 0), (0, 6)], [(4, 0), (0.4, 3.2)], [(1.4, 2.4), (4, 6)]],
    "L": [[(0, 0), (0, 6), (4, 6)]],
    "M": [[(0, 6), (0, 0), (2, 3), (4, 0), (4, 6)]],
    "N": [[(0, 6), (0, 0), (4, 6), (4, 0)]],
    "O": [[(1, 0), (3, 0), (4, 1), (4, 5), (3, 6), (1, 6), (0, 5), (0, 1),
           (1, 0)]],
    "P": [[(0, 6), (0, 0), (3, 0), (4, 1), (4, 2.4), (3, 3.4), (0, 3.4)]],
    "Q": [[(1, 0), (3, 0), (4, 1), (4, 5), (3, 6), (1, 6), (0, 5), (0, 1),
           (1, 0)], [(2.6, 4.4), (4.2, 6.2)]],
    "R": [[(0, 6), (0, 0), (3, 0), (4, 1), (4, 2.4), (3, 3.4), (0, 3.4)],
          [(2.2, 3.4), (4, 6)]],
    "S": [[(4, 1), (3, 0), (1, 0), (0, 1), (0, 2), (1, 3), (3, 3), (4, 4),
           (4, 5), (3, 6), (1, 6), (0, 5)]],
    "T": [[(0, 0), (4, 0)], [(2, 0), (2, 6)]],
    "U": [[(0, 0), (0, 5), (1, 6), (3, 6), (4, 5), (4, 0)]],
    "V": [[(0, 0), (2, 6), (4, 0)]],
    "W": [[(0, 0), (0.9, 6), (2, 2.6), (3.1, 6), (4, 0)]],
    "X": [[(0, 0), (4, 6)], [(4, 0), (0, 6)]],
    "Y": [[(0, 0), (2, 3), (4, 0)], [(2, 3), (2, 6)]],
    "Z": [[(0, 0), (4, 0), (0, 6), (4, 6)]],
    "0": [[(1, 0), (3, 0), (4, 1), (4, 5), (3, 6), (1, 6), (0, 5), (0, 1),
           (1, 0)]],
    "1": [[(1, 1.2), (2.4, 0), (2.4, 6)], [(0.8, 6), (3.8, 6)]],
    "2": [[(0, 1.2), (1, 0), (3, 0), (4, 1.2), (4, 2.4), (0, 6), (4, 6)]],
    "3": [[(0, 1), (1, 0), (3, 0), (4, 1.4), (3, 3), (1.6, 3)],
          [(3, 3), (4, 4.6), (3, 6), (1, 6), (0, 5)]],
    "4": [[(2.8, 6), (2.8, 0), (0, 4), (4, 4)]],
    "5": [[(4, 0), (0.4, 0), (0, 2.6), (2.8, 2.4), (4, 3.6), (4, 5),
           (3, 6), (1, 6), (0, 5)]],
    "6": [[(3.6, 0.8), (1.6, 0.4), (0.2, 2.6), (0, 5), (1, 6), (3, 6),
           (4, 5), (4, 3.8), (3, 3), (0.6, 3.4)]],
    "7": [[(0, 0), (4, 0), (1.6, 6)]],
    "8": [[(1.2, 0), (2.8, 0), (3.8, 1.2), (3, 3), (1, 3), (0.2, 1.2),
           (1.2, 0)], [(1, 3), (3, 3), (4, 4.6), (3, 6), (1, 6), (0, 4.6),
           (1, 3)]],
    "9": [[(0.4, 5.2), (2.4, 5.6), (3.8, 3.4), (4, 1), (3, 0), (1, 0),
           (0, 1), (0, 2.2), (1, 3), (3.4, 2.6)]],
    "!": [[(2, 0), (2, 4)]],
    ".": [],
    ":": [],
    "-": [[(0.6, 3), (3.4, 3)]],
    "'": [[(2, 0), (1.8, 1.4)]],
    " ": [],
}


def text_width(text, size):
    return len(text) * size * 1.35 - size * 0.35


def draw_text(cv, text, x, y, size, color, width=5, alpha=255):
    """size is cap height in px; (x, y) is the top-left of the first letter."""
    cx = x
    for ch in text:
        for stroke in LETTERS.get(ch, []):
            for i in range(len(stroke) - 1):
                cv.capsule(cx + stroke[i][0] * size / 6,
                           y + stroke[i][1] * size / 6,
                           cx + stroke[i + 1][0] * size / 6,
                           y + stroke[i + 1][1] * size / 6, width, color, alpha)
        if ch == "!":
            cv.circle(cx + size / 3, y + size * 0.95, width * 0.7, color, alpha)
        if ch == ".":
            cv.circle(cx + size / 3, y + size * 0.95, width * 0.7, color, alpha)
        if ch == ":":
            cv.circle(cx + size / 3, y + size * 0.32, width * 0.7, color, alpha)
            cv.circle(cx + size / 3, y + size * 0.82, width * 0.7, color, alpha)
        cx += size * 1.35 * (2 / 3) + size * 0.35
    return cx


def draw_text_centered(cv, text, cx, y, size, color, width=5, alpha=255):
    # advance per letter in draw_text is size*1.25; letter width is size*2/3
    total = len(text) * size * 1.25 - size * (1.25 - 2 / 3)
    draw_text(cv, text, cx - total / 2, y, size, color, width, alpha)


def draw_arc_text(cv, text, cx, cy, radius, size, color, width=6,
                  center_angle=-math.pi / 2, flip=False, alpha=255):
    """Letters along a circular arc, upright relative to the radius.
    flip=True for bottom arcs so letters read left-to-right, tops inward."""
    advance = size * 1.28
    total = advance * len(text)
    for idx, ch in enumerate(text):
        offset = (idx + 0.5) * advance - total / 2
        if flip:
            a = center_angle - offset / radius
            rot = a - math.pi / 2
        else:
            a = center_angle + offset / radius
            rot = a + math.pi / 2
        px = cx + math.cos(a) * radius
        py = cy + math.sin(a) * radius
        # letter local coords: u right, v down, origin at letter centre
        def place(gx, gy):
            u = (gx - 2) * size / 6
            v = (gy - 3) * size / 6
            return (px + u * math.cos(rot) - v * math.sin(rot),
                    py + u * math.sin(rot) + v * math.cos(rot))
        for stroke in LETTERS.get(ch, []):
            for i in range(len(stroke) - 1):
                p1 = place(*stroke[i])
                p2 = place(*stroke[i + 1])
                cv.capsule(p1[0], p1[1], p2[0], p2[1], width, color, alpha)
        if ch in "!.:":
            p = place(2, 5.7)
            cv.circle(p[0], p[1], width * 0.7, color, alpha)


def speckles(cv, rng, cx, cy, rx, ry, count, color, alpha=220, rmax=5):
    for _ in range(count):
        a = rng.next() * 2 * math.pi
        d = math.sqrt(rng.next())
        cv.circle(cx + math.cos(a) * rx * d, cy + math.sin(a) * ry * d,
                  1.5 + rng.next() * rmax, color, alpha)


def encode_png(rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(
            ">I", zlib.crc32(body) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def save(png):
    try:
        os.makedirs("/output", exist_ok=True)
        with open("/output/entry.png", "wb") as fh:
            fh.write(png)
        print("wrote /output/entry.png", len(png), "bytes")
    except OSError:
        path = os.path.join(os.getcwd(), "entry.png")
        with open(path, "wb") as fh:
            fh.write(png)
        print("wrote", path, len(png), "bytes")


def flour_puff(cv, cx, cy, scale, alpha=235):
    white = hx("#fffaf0")
    for dx, dy, r in ((-46, 8, 34), (-16, -14, 42), (20, -10, 38),
                      (48, 10, 30), (0, 14, 40)):
        cv.circle(cx + dx * scale, cy + dy * scale, r * scale, white, alpha)


def draw():
    cv = Canvas(W * SS, H * SS)
    rng = Rng(20261217)

    # --- dawn kitchen: sage wall, big arched window glow ------------------
    cv.vgradient(hx("#f7d9a8"), hx("#eebd7f"))
    cv.rounded_rect(222, 40, 580, 760, 290, hx("#ffe9bd"))
    cv.rounded_rect(252, 70, 520, 730, 260, hx("#fff3d2"))
    cv.ellipse(512, 430, 330, 360, hx("#fffaf0"), 110)
    # window muntins, quiet behind the hero
    cv.rect(506, 70, 12, 730, hx("#e3b978"), 90)
    cv.rect(252, 420, 520, 12, hx("#e3b978"), 90)
    # bunting across the top corners
    for side in (-1, 1):
        pts = [(512 + side * 512, 6), (512 + side * 350, 92),
               (512 + side * 190, 66), (512 + side * 40, 16)]
        for i in range(3):
            mid = ((pts[i][0] + pts[i + 1][0]) / 2,
                   max(pts[i][1], pts[i + 1][1]) + 26)
            cv.bezier(pts[i], mid, mid, pts[i + 1], 5, hx("#a9713f"), 200)
        flag_cols = [hx("#d95f43"), hx("#3fa7a0"), hx("#f2c14e")]
        for i in range(7):
            t = i / 7
            x = 512 + side * (492 - 430 * t)
            y = 14 + 78 * math.sin(t * math.pi * 0.85)
            cv.polygon([(x - 24, y), (x + 24, y), (x, y + 52)],
                       flag_cols[i % 3], 235)
    # shelves with jars at both sides
    for sx in (36, 836):
        for sy in (330, 520):
            cv.rounded_rect(sx, sy, 152, 16, 6, hx("#a9713f"))
            for j, (jw, jh, col) in enumerate(
                    ((40, 66, "#d95f43"), (34, 50, "#3fa7a0"), (44, 78, "#f2c14e"))):
                jx = sx + 12 + j * 48
                cv.rounded_rect(jx, sy - jh, jw, jh, 9, hx(col))
                cv.rounded_rect(jx + 4, sy - jh + 8, jw - 18, jh - 22, 7,
                                hx("#ffffff"), 90)
                cv.rect(jx + 3, sy - jh - 10, jw - 6, 12, hx("#7a4a2b"))
    # hanging ladles
    for ux in (112, 912):
        cv.capsule(ux, 600, ux, 680, 8, hx("#9c6642"), 210)
        cv.ellipse(ux, 712, 27, 38, hx("#b57a4a"), 210)
        cv.ellipse(ux, 706, 18, 27, hx("#c98a52"), 210)

    # --- counter ------------------------------------------------------------
    cv.rect(0, 876, 1024, 148, hx("#9c6236"))
    cv.rect(0, 876, 1024, 24, hx("#c98a52"))
    cv.rect(0, 900, 1024, 6, hx("#7c4c28"))
    for gy in (944, 988):
        cv.rect(0, gy, 1024, 4, hx("#7c4c28"), 120)

    # tipped flour sack, left; rolling pin + dough, right
    cv.ellipse(150, 918, 122, 22, hx("#6e4525"), 120)
    cv.ellipse(176, 910, 112, 21, hx("#fff6e6"))
    cv.blob(126, 848, 76, 82, [1, .96, .9, .94, 1.02, 1.05, .98, .92],
            hx("#e8d3ac"), rot=0.5)
    cv.blob(106, 830, 56, 62, [1, .95, .92, .97, 1.03, 1, .96, .94],
            hx("#f4e4c0"), rot=0.5)
    cv.ellipse(178, 788, 42, 24, hx("#fffaf0"))
    for i in range(4):
        wy = 830 + i * 16
        cv.capsule(116, wy + 11, 102, wy, 6, hx("#c98a3d"))
        cv.capsule(116, wy + 11, 130, wy, 6, hx("#c98a3d"))
    cv.capsule(116, 900, 116, 830, 6, hx("#c98a3d"))
    cv.rounded_rect(78, 884, 80, 30, 8, hx("#c95f3d"), 225)  # sack label
    cv.rect(90, 896, 56, 6, hx("#fdf3dd"), 225)
    cv.ellipse(862, 920, 116, 20, hx("#6e4525"), 120)
    cv.capsule(776, 906, 948, 886, 34, hx("#dda468"))
    cv.capsule(748, 910, 782, 904, 18, hx("#b57a4a"))
    cv.capsule(942, 887, 976, 881, 18, hx("#b57a4a"))
    cv.blob(862, 856, 56, 32, [1, .94, .98, 1.04, 1, .95, .97, 1.02],
            hx("#f7e3ba"))
    speckles(cv, rng, 862, 850, 44, 18, 14, hx("#fffaf0"), 230, 4)

    # --- stool the tiny robot stands on ------------------------------------
    cv.ellipse(512, 934, 190, 26, hx("#6e4525"), 130)
    for lx, dx in ((420, -26), (604, 26)):
        cv.capsule(lx, 852, lx + dx, 928, 26, hx("#7c4c28"))
    cv.capsule(408, 902, 616, 902, 14, hx("#8a532c"))
    cv.ellipse(512, 858, 168, 30, hx("#8a532c"))
    cv.ellipse(512, 848, 168, 30, hx("#b57a4a"))
    cv.ellipse(512, 844, 138, 22, hx("#c98a52"))

    # --- legs: one planted, one kicked out with pride ----------------------
    cv.capsule(472, 748, 466, 826, 42, hx("#2e6f6a"))
    cv.capsule(556, 748, 636, 796, 42, hx("#2e6f6a"))
    cv.ellipse(452, 840, 54, 22, hx("#d95f43"))
    cv.ellipse(452, 829, 47, 16, hx("#e87a5c"))
    cv.blob(672, 806, 52, 21, [1, .9, .95, 1.05, 1, .92], hx("#d95f43"), rot=-0.5)
    cv.blob(666, 795, 44, 15, [1, .92, .97, 1.03, 1, .94], hx("#e87a5c"), rot=-0.5)

    # --- arms hoisting the board -------------------------------------------
    for sx, ex, hxx in ((398, 300, 326), (626, 724, 698)):
        cv.capsule(sx, 640, ex, 486, 52, hx("#35918a"))
        cv.capsule(ex, 486, hxx, 356, 46, hx("#3fa7a0"))
        cv.circle(ex, 486, 33, hx("#2e6f6a"))
        cv.circle(ex, 486, 16, hx("#f2c14e"))
        cv.circle(sx, 640, 39, hx("#2e6f6a"))

    # --- round body, striped apron, bow tie --------------------------------
    cv.blob(512, 676, 162, 148, [1, .97, .94, .97, 1.01, 1.03, .99, .96],
            hx("#3fa7a0"))
    cv.blob(466, 648, 112, 112, [1, .96, .95, .98, 1.02, 1, .97, .96],
            hx("#55bcb2"), 140)
    cv.polygon([(434, 592), (590, 592), (626, 816), (398, 816)], hx("#fdf3dd"))
    cv.ellipse(512, 816, 114, 20, hx("#fdf3dd"))
    for i in range(5):  # apron stripes
        x0 = 452 + i * 30
        cv.capsule(x0, 606, x0 - 14 + i * 7, 806, 11, hx("#f2c14e"), 190)
    cv.capsule(450, 598, 488, 548, 19, hx("#fdf3dd"))
    cv.capsule(574, 598, 536, 548, 19, hx("#fdf3dd"))
    cv.capsule(434, 626, 590, 626, 10, hx("#e8d3ac"))
    cv.rounded_rect(464, 724, 96, 70, 14, hx("#f7e7c8"))
    cv.rect(464, 724, 96, 12, hx("#e8d3ac"))
    cv.heart(512, 762, 52, hx("#d95f43"))
    # bow tie
    cv.polygon([(512, 580), (462, 556), (462, 604)], hx("#d95f43"))
    cv.polygon([(512, 580), (562, 556), (562, 604)], hx("#d95f43"))
    cv.circle(512, 580, 15, hx("#b84a32"))
    # flour handprints + dust on the apron
    speckles(cv, rng, 512, 706, 100, 112, 40, hx("#ffffff"), 215, 5)
    for hxx, hy in ((452, 680), (576, 656)):
        cv.ellipse(hxx, hy, 16, 19, hx("#ffffff"), 160)
        for fx in (-15, -5, 5, 14):
            cv.capsule(hxx + fx, hy - 15, hxx + fx * 1.3, hy - 38, 9,
                       hx("#ffffff"), 160)

    # --- head: cream shell, dark face, eyes up at the loaf -----------------
    cv.circle(344, 486, 33, hx("#e07a3d"))
    cv.circle(680, 486, 33, hx("#e07a3d"))
    cv.circle(344, 486, 15, hx("#f2c14e"))
    cv.circle(680, 486, 15, hx("#f2c14e"))
    cv.rounded_rect(352, 352, 320, 278, 84, hx("#f2e7d5"))
    cv.ellipse(442, 398, 100, 40, hx("#ffffff"), 130)
    cv.rounded_rect(386, 394, 252, 190, 62, hx("#26324a"))
    cv.ellipse(462, 432, 82, 29, hx("#3d4f73"), 150)
    # both eyes wide, pupils lifted toward the loaf; right one squints a bit
    cv.ellipse(458, 478, 30, 35, hx("#ffc94d"))
    cv.ellipse(458, 466, 15, 19, hx("#26324a"))
    cv.circle(466, 452, 10, hx("#fff6d8"))
    cv.ellipse(568, 482, 28, 27, hx("#ffc94d"))
    cv.ellipse(568, 472, 14, 16, hx("#26324a"))
    cv.circle(575, 459, 9, hx("#fff6d8"))
    cv.bezier((532, 462), (556, 444), (588, 444), (606, 460), 10, hx("#26324a"))
    cv.bezier((428, 428), (452, 414), (478, 414), (492, 426), 9, hx("#8fa3c7"))
    cv.bezier((538, 424), (562, 410), (590, 412), (604, 426), 9, hx("#8fa3c7"))
    # open delighted grin
    cv.blob(512, 536, 34, 27, [1, .82, .66, .82, 1, 1.04, 1, .96], hx("#7a3b2e"))
    cv.ellipse(512, 552, 21, 11, hx("#f28b82"))
    cv.ellipse(512, 522, 27, 8, hx("#ffffff"))
    cv.bezier((468, 518), (492, 556), (532, 556), (556, 518), 12, hx("#ffd9a0"))
    cv.ellipse(416, 530, 29, 17, hx("#f5a08c"), 190)
    cv.ellipse(608, 530, 29, 17, hx("#f5a08c"), 190)
    speckles(cv, rng, 512, 490, 114, 84, 20, hx("#ffffff"), 190, 3.5)
    cv.blob(598, 424, 32, 22, [1, .9, 1.05, .95, 1, .92], hx("#ffffff"), 215)

    # chef hat, flopped sideways, dusted with flour
    cv.blob(452, 330, 118, 62, [1, .94, .9, .96, 1.03, 1.05, .98, .94],
            hx("#ffffff"), rot=-0.14)
    cv.blob(392, 300, 66, 52, [1, .93, .9, .97, 1.04, 1, .95, .94],
            hx("#ffffff"), rot=-0.2)
    cv.blob(512, 306, 62, 48, [1, .94, .91, .97, 1.03, 1, .96, .95],
            hx("#fdf6e9"), rot=0.1)
    cv.blob(452, 348, 104, 34, [1, .96, .94, .98, 1.02, 1, .97, .96],
            hx("#f7ecd8"), rot=-0.1)
    cv.rounded_rect(372, 348, 196, 40, 16, hx("#fdf3dd"))
    cv.rect(372, 376, 196, 7, hx("#e8d3ac"))
    speckles(cv, rng, 452, 318, 96, 44, 26, hx("#f2e2c4"), 200, 4)
    cv.capsule(606, 352, 640, 300, 10, hx("#2e6f6a"))  # bent antenna
    cv.circle(644, 294, 15, hx("#f2c14e"))
    cv.circle(644, 294, 27, hx("#ffd98a"), 90)

    # --- board, tilted under its burden -------------------------------------
    cv.ellipse(512, 338, 312, 45, hx("#8a532c"))
    cv.ellipse(512, 326, 312, 45, hx("#c98a52"))
    cv.ellipse(512, 320, 276, 35, hx("#dda468"))
    for gx in (330, 440, 560, 680):
        cv.bezier((gx - 60, 326), (gx - 20, 314), (gx + 30, 338), (gx + 70, 324),
                  5, hx("#b57a4a"), 160)
    speckles(cv, rng, 512, 320, 264, 29, 30, hx("#fffaf0"), 220, 4)

    # --- THE LOAF: tall proud peak left, collapsed droop right --------------
    loaf = [1.0, 0.98, 0.94, 0.9, 0.95, 1.04, 1.1, 1.06, 0.99, 0.96]
    cv.blob(496, 238, 246, 118, loaf, hx("#b96a2c"), rot=0.05)
    cv.blob(484, 220, 234, 108, loaf, hx("#d98a3d"), rot=0.05)
    cv.blob(448, 190, 186, 82, loaf, hx("#eda856"), 235, rot=0.04)
    cv.blob(408, 164, 122, 52, loaf, hx("#f7c877"), 220, rot=0.03)
    # the proud peak, way off-centre
    cv.blob(372, 126, 84, 52, loaf, hx("#f2b968"), rot=-0.16)
    cv.blob(352, 108, 48, 34, loaf, hx("#f7c877"), rot=-0.2)
    # collapsed right end sagging over the board edge, one slow drip
    cv.blob(744, 292, 64, 60, [1, .92, .88, .95, 1.05, 1.02, .96, .94],
            hx("#c97a34"), rot=0.42)
    cv.blob(730, 278, 48, 43, [1, .93, .9, .97, 1.04, 1, .95, .94],
            hx("#e09a4a"), rot=0.42)
    cv.ellipse(770, 348, 16, 27, hx("#c97a34"))
    cv.circle(770, 380, 11, hx("#c97a34"))
    # scoring slashes following the slope
    for sx, sy, ln in ((330, 176, 100), (452, 156, 112), (572, 190, 94)):
        cv.bezier((sx, sy), (sx + ln * 0.35, sy - 16), (sx + ln * 0.7, sy + 26),
                  (sx + ln, sy + 34), 14, hx("#f7e3ba"))
        cv.bezier((sx + 6, sy + 2), (sx + ln * 0.38, sy - 12),
                  (sx + ln * 0.7, sy + 24), (sx + ln - 8, sy + 32), 8,
                  hx("#fff3d4"))
    speckles(cv, rng, 484, 192, 196, 64, 56, hx("#fffaf0"), 215, 5)
    speckles(cv, rng, 500, 256, 214, 62, 34, hx("#9c5522"), 150, 4)
    cv.bezier((292, 292), (420, 322), (620, 322), (722, 298), 10,
              hx("#9c5522"), 150)

    # little victory flag planted in the peak
    cv.capsule(368, 118, 348, 22, 7, hx("#7a4a2b"))
    cv.polygon([(348, 22), (566, 36), (552, 88), (354, 86)], hx("#d95f43"))
    cv.polygon([(348, 22), (566, 36), (560, 60), (352, 52)], hx("#e87a5c"))
    draw_text(cv, "TA-DA!", 368, 41, 28, hx("#fdf3dd"), 5)

    # flour clouds still settling + sparkles of triumph
    flour_puff(cv, 226, 320, 0.78, 222)
    flour_puff(cv, 806, 276, 0.68, 218)
    flour_puff(cv, 292, 566, 0.52, 198)
    flour_puff(cv, 740, 566, 0.52, 198)
    speckles(cv, rng, 512, 340, 436, 300, 52, hx("#ffffff"), 165, 3.5)
    for sx, sy, sr in ((196, 180, 26), (838, 150, 30), (882, 430, 22),
                       (150, 452, 20), (512, 96, 18)):
        cv.star(sx, sy, sr, hx("#f2c14e"), 235)

    # hands gripping the board's front edge
    for hxx in (326, 698):
        cv.ellipse(hxx, 360, 36, 27, hx("#f2e7d5"))
        cv.ellipse(hxx, 352, 30, 18, hx("#ffffff"), 160)
        for fx in (-22, -8, 8, 22):
            cv.capsule(hxx + fx, 348, hxx + fx, 326, 14, hx("#f2e7d5"))

    # chalk sign on the counter: the punchline
    cv.rounded_rect(716, 902, 284, 110, 14, hx("#8a532c"))
    cv.rounded_rect(728, 914, 260, 86, 10, hx("#33544a"))
    draw_text_centered(cv, "FIRST", 858, 920, 28, hx("#fdf3dd"), 5)
    draw_text_centered(cv, "LOAF!", 858, 958, 28, hx("#ffd98a"), 5)

    return cv.downscale()


def main():
    save(encode_png(draw()))


if __name__ == "__main__":
    main()
