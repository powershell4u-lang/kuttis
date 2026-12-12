"""Procedural storybook illustrations (Pillow). No network, no paid APIs.

Every function returns a transparent RGBA image. All art is drawn at 2x and
down-sampled for smooth edges. Images contain no text.
"""
from __future__ import annotations

import math
from typing import Callable

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

K = 2          # supersampling factor
S = 1024       # default canvas size (square assets)
OUT = "#6B4430"  # soft brown outline used by every character/object


def _rgb(c):
    if isinstance(c, str):
        c = c.lstrip("#")
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    return tuple(c[:3])


class Canvas:
    def __init__(self, w: int = S, h: int = S):
        self.w, self.h = w, h
        self.im = Image.new("RGBA", (w * K, h * K), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    # ---- primitives -------------------------------------------------
    def _b(self, box):
        return [v * K for v in box]

    def ell(self, cx, cy, rx, ry, fill=None, line=OUT, lw=8):
        self.d.ellipse(self._b([cx - rx, cy - ry, cx + rx, cy + ry]), fill=fill,
                       outline=line if lw else None, width=int(lw * K))

    def poly(self, pts, fill=None, line=OUT, lw=8):
        p = [(x * K, y * K) for x, y in pts]
        self.d.polygon(p, fill=fill)
        if line and lw:
            self.d.line(p + [p[0]], fill=line, width=int(lw * K), joint="curve")
            for x, y in p:  # round joins
                r = lw * K / 2
                self.d.ellipse([x - r, y - r, x + r, y + r], fill=line)

    def line(self, pts, fill=OUT, lw=8):
        p = [(x * K, y * K) for x, y in pts]
        self.d.line(p, fill=fill, width=int(lw * K), joint="curve")
        r = lw * K / 2
        for x, y in (p[0], p[-1]):
            self.d.ellipse([x - r, y - r, x + r, y + r], fill=fill)

    def rrect(self, box, r, fill=None, line=OUT, lw=8):
        self.d.rounded_rectangle(self._b(box), radius=r * K, fill=fill,
                                 outline=line if lw else None, width=int(lw * K))

    def arc(self, box, a0, a1, fill=OUT, lw=8):
        self.d.arc(self._b(box), a0, a1, fill=fill, width=int(lw * K))
        # round caps
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        rx, ry = (box[2] - box[0]) / 2, (box[3] - box[1]) / 2
        r = lw * K / 2
        for a in (a0, a1):
            x = (cx + rx * math.cos(math.radians(a))) * K
            y = (cy + ry * math.sin(math.radians(a))) * K
            self.d.ellipse([x - r, y - r, x + r, y + r], fill=fill)

    def overlay(self, fn: Callable[[ImageDraw.ImageDraw], None]):
        """Draw semi-transparent shapes using alpha compositing."""
        layer = Image.new("RGBA", self.im.size, (0, 0, 0, 0))
        fn(ImageDraw.Draw(layer))
        self.im = Image.alpha_composite(self.im, layer)
        self.d = ImageDraw.Draw(self.im)

    def blush(self, cx, cy, rx=42, ry=26, rgba=(255, 120, 140, 120)):
        def f(d):
            d.ellipse(self._b([cx - rx, cy - ry, cx + rx, cy + ry]), fill=rgba)
        self.overlay(f)

    def grad_poly(self, pts, c1, c2, outline=OUT, lw=8, angle_pts=None):
        """Polygon filled with a vertical gradient c1 (top) -> c2 (bottom)."""
        ys = [p[1] for p in pts]
        y0, y1 = min(ys), max(ys)
        mask = Image.new("L", self.im.size, 0)
        ImageDraw.Draw(mask).polygon([(x * K, y * K) for x, y in pts], fill=255)
        h = self.im.size[1]
        t = np.clip((np.arange(h) / K - y0) / max(1, (y1 - y0)), 0, 1)[:, None]
        a, b = np.array(_rgb(c1), float), np.array(_rgb(c2), float)
        col = (a[None, :] * (1 - t) + b[None, :] * t).astype(np.uint8)
        arr = np.repeat(col[:, None, :], self.im.size[0], axis=1)
        grad = Image.fromarray(arr, "RGB").convert("RGBA")
        grad.putalpha(mask)
        self.im = Image.alpha_composite(self.im, grad)
        self.d = ImageDraw.Draw(self.im)
        if outline and lw:
            self.poly(pts, fill=None, line=outline, lw=lw)

    def clipped(self, mask_pts, fn):
        """Run fn(canvas) on a scratch canvas and keep only what's inside mask_pts."""
        scratch = Canvas(self.w, self.h)
        fn(scratch)
        mask = Image.new("L", self.im.size, 0)
        ImageDraw.Draw(mask).polygon([(x * K, y * K) for x, y in mask_pts], fill=255)
        a = np.array(scratch.im.split()[3], dtype=np.uint16)
        m = np.array(mask, dtype=np.uint16)
        scratch.im.putalpha(Image.fromarray((a * m // 255).astype(np.uint8)))
        self.im = Image.alpha_composite(self.im, scratch.im)
        self.d = ImageDraw.Draw(self.im)

    def result(self, size=None) -> Image.Image:
        out = self.im.resize((self.w, self.h), Image.LANCZOS)
        return out.resize(size, Image.LANCZOS) if size else out


# ---- geometry helpers -------------------------------------------------
def ellipse_pts(cx, cy, rx, ry, deg=0.0, n=120, egg=0.0):
    pts = []
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    for i in range(n):
        t = 2 * math.pi * i / n
        x = rx * math.cos(t)
        y = ry * math.sin(t) * (1 + egg * math.cos(t))
        pts.append((cx + x * c - y * s, cy + x * s + y * c))
    return pts


def star_pts(cx, cy, ro, ri, n=5, rot=-90):
    pts = []
    for i in range(n * 2):
        r = ro if i % 2 == 0 else ri
        a = math.radians(rot + i * 180 / n)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def heart_pts(cx, cy, size):
    pts = []
    for i in range(120):
        t = math.pi * 2 * i / 120
        x = 16 * math.sin(t) ** 3
        y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((cx + x * size / 32, cy + y * size / 32))
    return pts


# ---- faces ------------------------------------------------------------
def eyes(c: Canvas, lx, rx_, y, mood="happy", r=26):
    for x in (lx, rx_):
        if mood == "sleepy":
            c.arc([x - r, y - r * 0.6, x + r, y + r * 0.9], 15, 165, lw=9)
        elif mood == "sad":
            c.ell(x, y, r * 0.9, r * 1.15, fill="#3A2418", line=None, lw=0)
            c.ell(x - 7, y - 10, 8, 8, fill="white", line=None, lw=0)
            c.ell(x + 8, y + 8, 4, 4, fill="white", line=None, lw=0)
        elif mood == "surprised":
            c.ell(x, y, r * 1.15, r * 1.3, fill="white", lw=7)
            c.ell(x, y, r * 0.65, r * 0.8, fill="#3A2418", line=None, lw=0)
            c.ell(x - 5, y - 7, 6, 6, fill="white", line=None, lw=0)
        else:
            c.ell(x, y, r, r * 1.25, fill="#3A2418", line=None, lw=0)
            c.ell(x - 8, y - 12, 9, 9, fill="white", line=None, lw=0)
            c.ell(x + 8, y + 9, 4.5, 4.5, fill="white", line=None, lw=0)
    if mood == "sad":
        c.line([(lx - 30, y - 50), (lx + 24, y - 66)], lw=7)
        c.line([(rx_ + 30, y - 50), (rx_ - 24, y - 66)], lw=7)


def mouth(c: Canvas, cx, y, mood="happy", w=60):
    if mood in ("happy", "sleepy"):
        c.arc([cx - w, y - w * 0.55, cx + w, y + w * 0.7], 20, 160, lw=8)
    elif mood == "sad":
        c.arc([cx - w * 0.7, y, cx + w * 0.7, y + w * 0.9], 200, 340, lw=8)
    elif mood == "surprised":
        c.ell(cx, y + 10, 24, 30, fill="#9C3F4E", lw=7)


# ---- objects ----------------------------------------------------------
def leaf(c: Canvas, x, y, deg, length=170, width=70, color="#58B368"):
    pts = []
    for i in range(0, 41):
        t = i / 40
        pts.append((t * length, -math.sin(t * math.pi) * width / 2 * (1 - 0.2 * t)))
    for i in range(40, -1, -1):
        t = i / 40
        pts.append((t * length, math.sin(t * math.pi) * width / 2 * (1 - 0.2 * t)))
    a = math.radians(deg)
    rot = [(x + px * math.cos(a) - py * math.sin(a), y + px * math.sin(a) + py * math.cos(a)) for px, py in pts]
    c.poly(rot, fill=color, lw=7)
    c.line([(x, y), (x + length * 0.9 * math.cos(a), y + length * 0.9 * math.sin(a))], fill="#3C8A4C", lw=4)


def mango() -> Image.Image:
    c = Canvas()
    body = ellipse_pts(512, 590, 290, 330, deg=-28, egg=0.12)
    c.grad_poly(body, "#FFE15A", "#FF9A3C", lw=9)
    # red blush on the sun side
    def _blush(sc):
        lay = Image.new("RGBA", sc.im.size, (0, 0, 0, 0))
        ImageDraw.Draw(lay).ellipse([600 * K, 330 * K, 900 * K, 720 * K], fill=(255, 90, 70, 150))
        sc.im = Image.alpha_composite(sc.im, lay.filter(ImageFilter.GaussianBlur(40 * K)))
    c.clipped(body, _blush)
    c.poly(body, fill=None, lw=9)
    c.overlay(lambda d: d.ellipse([310 * K, 380 * K, 400 * K, 520 * K], fill=(255, 255, 255, 150)))
    c.line([(560, 270), (580, 215)], fill="#7A4B2A", lw=18)
    leaf(c, 580, 225, -30, 230, 95)
    return c.result()


def apple() -> Image.Image:
    c = Canvas()
    body = ellipse_pts(512, 600, 320, 300, deg=0, egg=0.0)
    body = [(x, y + 28 * math.exp(-((x - 512) / 80) ** 2)) for x, y in body]
    c.grad_poly(body, "#FF7A7A", "#E5383B", lw=9)
    c.overlay(lambda d: d.ellipse([290 * K, 400 * K, 380 * K, 540 * K], fill=(255, 255, 255, 140)))
    c.line([(512, 330), (530, 250)], fill="#7A4B2A", lw=18)
    leaf(c, 535, 270, -20, 200, 85)
    return c.result()


def _banana_shape(cx, cy, length, width, bend_deg, rot_deg):
    """One banana: a curved spine with a body that tapers to both ends (fatter near the stem side).
    Returns (outline points, spine points, stem end, tip end)."""
    R = length / math.radians(bend_deg)                  # arc radius giving the wanted length
    a0, a1 = math.radians(90 - bend_deg / 2), math.radians(90 + bend_deg / 2)
    rot = math.radians(rot_deg)
    n = 60
    top, bottom, spine = [], [], []
    for i in range(n + 1):
        t = i / n
        a = a0 + (a1 - a0) * t
        w = width * (math.sin(math.pi * t) ** 0.75) * (1.0 - 0.18 * t)   # taper, slightly thinner at tip
        sx, sy = R * math.cos(a), -R * math.sin(a) + R
        nx, ny = math.cos(a), -math.sin(a)                                # outward normal of the arc
        for lst, k in ((top, -0.5), (bottom, 0.5)):
            lst.append((sx + nx * w * k, sy + ny * w * k))
        spine.append((sx, sy))

    def place(p):
        x, y = p
        return (cx + x * math.cos(rot) - y * math.sin(rot), cy + x * math.sin(rot) + y * math.cos(rot))
    outline = [place(p) for p in top + bottom[::-1]]
    spine = [place(p) for p in spine]
    return outline, spine, spine[0], spine[-1]


def banana() -> Image.Image:
    c = Canvas()
    outline, spine, stem_end, tip_end = _banana_shape(512, 380, 780, 210, 95, -20)
    c.grad_poly(outline, "#FFF27D", "#F7C531", lw=9)
    # soft shading along the inner curve and a ridge line, the way a real banana looks
    inner = outline[len(outline) // 2:]
    c.clipped(outline, lambda s: s.poly(inner + [spine[i] for i in range(len(spine) - 1, -1, -1)],
                                        fill=(236, 178, 40, 110), line=None, lw=0))
    c.line(spine[6:-6], fill="#D9A21E", lw=6)
    c.poly(outline, fill=None, lw=9)
    # stem (green-brown) and dark tip
    sx, sy = stem_end
    dx, dy = spine[0][0] - spine[3][0], spine[0][1] - spine[3][1]
    d = math.hypot(dx, dy) or 1
    ux, uy = dx / d, dy / d
    c.poly([(sx - uy * 22, sy + ux * 22), (sx + uy * 22, sy - ux * 22),
            (sx + ux * 70 + uy * 16, sy + uy * 70 - ux * 16), (sx + ux * 70 - uy * 16, sy + uy * 70 + ux * 16)],
           fill="#8C7A3A", lw=7)
    c.ell(sx + ux * 72, sy + uy * 72, 20, 20, fill="#5E4A2A", lw=6)
    c.ell(*tip_end, 18, 18, fill="#5E4A2A", lw=6)
    c.overlay(lambda dr: dr.ellipse([(spine[20][0] - 70) * K, (spine[20][1] - 46) * K,
                                     (spine[20][0] + 10) * K, (spine[20][1] - 18) * K], fill=(255, 255, 255, 130)))
    return c.result()


def carrot() -> Image.Image:
    c = Canvas()
    c.grad_poly([(380, 330), (640, 330), (512, 930)], "#FFA24A", "#F26B1D", lw=9)
    for y, w in ((470, 90), (600, 60), (720, 40)):
        c.line([(512 - w, y), (512 - w + 40, y + 6)], fill="#D95A12", lw=6)
    leaf(c, 512, 330, -100, 230, 80)
    leaf(c, 512, 330, -65, 200, 70)
    leaf(c, 512, 330, -135, 200, 70)
    return c.result()


def ball() -> Image.Image:
    c = Canvas()
    c.ell(512, 540, 330, 330, fill="#5BC0EB", lw=9)
    cols = ["#FFD23F", "#FF6B6B", "#7BD389"]
    for i, col in enumerate(cols):
        a = math.radians(i * 120 - 90)
        pts = [(512, 540), (512 + 330 * math.cos(a - 0.5), 540 + 330 * math.sin(a - 0.5)),
               (512 + 330 * math.cos(a + 0.5), 540 + 330 * math.sin(a + 0.5))]
        c.clipped(ellipse_pts(512, 540, 326, 326), lambda s, p=pts, col=col: s.poly(p, fill=col, line=None, lw=0))
    c.ell(512, 540, 330, 330, fill=None, lw=9)
    c.overlay(lambda d: d.ellipse([330 * K, 330 * K, 440 * K, 440 * K], fill=(255, 255, 255, 140)))
    return c.result()


def flower() -> Image.Image:
    c = Canvas()
    c.line([(512, 560), (512, 940)], fill="#3C8A4C", lw=22)
    leaf(c, 512, 800, -40, 170, 70)
    for i in range(6):
        a = math.radians(i * 60)
        c.ell(512 + 150 * math.cos(a), 430 + 150 * math.sin(a), 95, 95, fill="#FF9EC4", lw=7)
    c.ell(512, 430, 85, 85, fill="#FFD84A", lw=7)
    return c.result()


def star_badge() -> Image.Image:
    c = Canvas()
    c.grad_poly(star_pts(512, 540, 430, 200), "#FFE680", "#FFB703", lw=12)
    eyes(c, 420, 604, 540, "happy", 22)
    mouth(c, 512, 600, "happy", 50)
    c.blush(360, 590, 36, 22)
    c.blush(664, 590, 36, 22)
    return c.result()


def heart() -> Image.Image:
    c = Canvas()
    c.grad_poly(heart_pts(512, 520, 800), "#FF9AA2", "#F0476B", lw=10)
    c.overlay(lambda d: d.ellipse([260 * K, 330 * K, 350 * K, 410 * K], fill=(255, 255, 255, 150)))
    return c.result()


def tree() -> Image.Image:
    c = Canvas()
    c.poly([(450, 520), (574, 520), (590, 960), (434, 960)], fill="#B07A4B", lw=8)
    for cx, cy, r in ((512, 330, 250), (330, 450, 190), (700, 450, 190), (512, 520, 200)):
        c.ell(cx, cy, r, r * 0.92, fill="#7BD389", lw=0)
    c.ell(512, 330, 250, 230, fill=None, lw=8)
    c.overlay(lambda d: d.ellipse([330 * K, 190 * K, 520 * K, 320 * K], fill=(255, 255, 255, 70)))
    return c.result()


def sun() -> Image.Image:
    c = Canvas()
    c.overlay(lambda d: d.ellipse([20 * K, 20 * K, 1004 * K, 1004 * K], fill=(255, 226, 120, 70)))
    c.ell(512, 512, 300, 300, fill="#FFD84A", lw=9)
    eyes(c, 430, 594, 480, "happy", 20)
    mouth(c, 512, 560, "happy", 56)
    c.blush(370, 545, 40, 24)
    c.blush(654, 545, 40, 24)
    return c.result()


def cloud() -> Image.Image:
    c = Canvas(1024, 512)
    for cx, cy, rx, ry in ((260, 330, 170, 130), (430, 250, 190, 170), (620, 270, 190, 160), (780, 340, 150, 120), (520, 360, 330, 110)):
        c.ell(cx, cy, rx, ry, fill="#FFFFFF", line=None, lw=0)
    return c.result()


def trophy() -> Image.Image:
    c = Canvas()
    c.poly([(330, 250), (694, 250), (640, 560), (512, 640), (384, 560)], fill="#FFD23F", lw=9)
    c.arc([200, 280, 360, 460], 90, 270, lw=14)
    c.arc([664, 280, 824, 460], -90, 90, lw=14)
    c.line([(512, 640), (512, 760)], fill=OUT, lw=22)
    c.rrect([360, 760, 664, 860], 20, fill="#B07A4B", lw=9)
    c.poly(star_pts(512, 420, 90, 40), fill="#FFF3B0", lw=6)
    return c.result()


def finish_flag() -> Image.Image:
    c = Canvas()
    c.rrect([300, 160, 330, 960], 12, fill="#B07A4B", lw=7)
    cells = 4
    for r in range(3):
        for k in range(cells):
            x0, y0 = 340 + k * 85, 170 + r * 85
            c.rrect([x0, y0, x0 + 85, y0 + 85], 0, fill="#3A2418" if (r + k) % 2 else "#FFFFFF", lw=0)
    c.rrect([340, 170, 340 + cells * 85, 170 + 255], 0, fill=None, lw=7)
    c.ell(315, 150, 28, 28, fill="#FFD23F", lw=7)
    return c.result()


# ---- characters -------------------------------------------------------
def rabbit(mood="happy") -> Image.Image:
    c = Canvas()
    fur, inner = "#FFFDF8", "#FFC1CF"
    # ears
    for cx, deg in ((405, -9), (619, 9)):
        c.poly(ellipse_pts(cx, 170, 62, 165, deg), fill=fur, lw=8)
        c.poly(ellipse_pts(cx, 185, 30, 120, deg), fill=inner, line=None, lw=0)
    if mood == "sad":  # droopy ears
        c.im.paste((0, 0, 0, 0), (0, 0, c.im.size[0], 300 * K))
        for cx, deg in ((350, -50), (674, 50)):
            c.poly(ellipse_pts(cx, 300, 62, 150, deg), fill=fur, lw=8)
            c.poly(ellipse_pts(cx, 310, 30, 105, deg), fill=inner, line=None, lw=0)
    # body, feet, arms
    c.ell(512, 760, 205, 210, fill=fur, lw=9)
    c.ell(512, 790, 120, 140, fill="#FFF0E1", line=None, lw=0)
    c.ell(395, 940, 92, 48, fill=fur, lw=8)
    c.ell(629, 940, 92, 48, fill=fur, lw=8)
    c.poly(ellipse_pts(340, 760, 46, 100, 12), fill=fur, lw=8)
    c.poly(ellipse_pts(684, 760, 46, 100, -12), fill=fur, lw=8)
    # head
    c.ell(512, 480, 235, 205, fill=fur, lw=9)
    eyes(c, 425, 599, 465, mood, 27)
    c.blush(350, 535)
    c.blush(674, 535)
    c.ell(512, 520, 26, 18, fill="#FF8FA3", lw=6)
    c.line([(512, 538), (512, 565)], lw=6)
    mouth(c, 512, 560, "happy" if mood in ("happy", "sleepy") else mood, 48)
    if mood in ("happy", "sleepy"):
        c.rrect([492, 590, 532, 640], 8, fill="#FFFFFF", lw=5)
        c.line([(512, 592), (512, 638)], lw=4)
    for sgn in (-1, 1):
        for dy in (-12, 12):
            c.line([(512 + sgn * 160, 540), (512 + sgn * 255, 540 + dy * 2)], fill="#C9A98F", lw=4)
    return c.result()


def tortoise(mood="happy") -> Image.Image:
    c = Canvas()
    skin = "#A9DC7B"
    # tail & legs
    c.poly([(215, 770), (120, 800), (215, 830)], fill=skin, lw=8)
    for cx in (330, 650):
        c.ell(cx, 850, 70, 82, fill=skin, lw=8)
    for cx in (260, 560):
        c.ell(cx, 860, 62, 72, fill="#8FCB62", lw=8)
    # neck and head
    c.poly(ellipse_pts(735, 690, 70, 110, -25), fill=skin, lw=8)
    c.ell(800, 600, 112, 100, fill=skin, lw=8)
    eyes(c, 835, 835, 575, mood, 22)
    c.blush(770, 640, 34, 20)
    mouth(c, 855, 622, "happy" if mood in ("happy", "sleepy") else mood, 38)
    # shell dome
    dome = [(480 + 320 * math.cos(math.radians(a)), 770 - 330 * math.sin(math.radians(a))) for a in range(0, 181, 2)]
    c.grad_poly(dome, "#6FCB7D", "#3FA45B", lw=9)

    def pattern(s: Canvas):
        for hx, hy, r in ((480, 560, 92), (330, 640, 70), (630, 640, 70), (400, 450, 62), (570, 450, 62)):
            hexp = [(hx + r * math.cos(math.radians(60 * i + 30)), hy + r * math.sin(math.radians(60 * i + 30))) for i in range(6)]
            s.poly(hexp, fill="#A6E5A0", line="#2E8A4B", lw=7)
    c.clipped(dome, pattern)
    c.poly(dome, fill=None, lw=9)
    c.rrect([160, 735, 800, 805], 34, fill="#F6DDA3", lw=9)
    return c.result()


def amma(mood="happy") -> Image.Image:
    c = Canvas()
    skin, hair = "#E6A778", "#2B1B17"
    # bun with jasmine flowers
    c.ell(512, 105, 100, 84, fill=hair, lw=8)
    # body: saree
    c.grad_poly([(150, 1024), (210, 760), (512, 690), (814, 760), (874, 1024)], "#2BB5A0", "#1E8F80", lw=9)
    c.poly([(280, 720), (512, 690), (560, 1024), (400, 1024)], fill="#F6B93B", lw=8)  # pallu
    c.poly([(512, 690), (770, 750), (790, 1024), (640, 1024)], fill="#E0446E", line=OUT, lw=8)
    # neck + hair back + face
    c.ell(512, 640, 75, 95, fill=skin, lw=8)
    c.ell(512, 360, 238, 280, fill=hair, lw=8)
    c.ell(512, 420, 195, 220, fill=skin, lw=9)
    c.d.pieslice(c._b([317, 205, 707, 560]), 188, 352, fill=hair, outline=hair)
    c.arc([317, 205, 707, 560], 188, 352, fill=OUT, lw=8)
    for cx in (330, 694):
        c.ell(cx, 455, 20, 20, fill="#FFD23F", lw=5)  # earrings
    eyes(c, 430, 594, 440, mood, 24)
    for sgn, x in ((-1, 430), (1, 594)):  # lashes
        c.line([(x + sgn * 28, 418), (x + sgn * 42, 402)], lw=5)
    c.ell(512, 330, 14, 14, fill="#D62839", line=None, lw=0)  # bindi
    c.blush(365, 500, 44, 28)
    c.blush(659, 500, 44, 28)
    c.ell(512, 480, 14, 10, fill="#C4825A", line=None, lw=0)
    mouth(c, 512, 530, "happy", 62)
    for i in range(5):  # jasmine flowers on bun
        a = math.radians(200 + i * 35)
        c.ell(512 + 95 * math.cos(a), 150 + 70 * math.sin(a) * 0.5, 22, 22, fill="#FFFFFF", lw=5)
    return c.result()


# ---- backgrounds ------------------------------------------------------
def _hills(w, h, base, amp, color, shade, phase=0.0, flowers=False, trees=False):
    c = Canvas(w, h)
    pts = [(0, h)]
    for x in range(0, w + 20, 20):
        y = base + amp * math.sin(x / w * 2 * math.pi * 1.3 + phase) + amp * 0.4 * math.sin(x / w * 2 * math.pi * 3 + phase * 2)
        pts.append((x, y))
    pts.append((w, h))
    c.grad_poly(pts, color, shade, outline=None, lw=0)
    if flowers:
        import random
        rnd = random.Random(7)
        for _ in range(26):
            x = rnd.randint(30, w - 30)
            ytop = base + amp * math.sin(x / w * 2 * math.pi * 1.3 + phase) + amp * 0.4 * math.sin(x / w * 2 * math.pi * 3 + phase * 2)
            y = rnd.randint(int(ytop) + 70, h - 20)
            col = rnd.choice(["#FFFFFF", "#FFD1E8", "#FFF3A0"])
            for k in range(5):
                a = math.radians(k * 72)
                c.ell(x + 11 * math.cos(a), y + 11 * math.sin(a), 8, 8, fill=col, line=None, lw=0)
            c.ell(x, y, 6, 6, fill="#FFB703", line=None, lw=0)
    if trees:
        import random
        rnd = random.Random(3)
        for i in range(9):
            x = 80 + i * (w - 160) / 8 + rnd.randint(-20, 20)
            ytop = base + amp * math.sin(x / w * 2 * math.pi * 1.3 + phase) + amp * 0.4 * math.sin(x / w * 2 * math.pi * 3 + phase * 2)
            hgt = rnd.randint(260, 380)
            c.rrect([x - 14, ytop - hgt * 0.35, x + 14, ytop + 20], 8, fill="#8B6B4A", line=None, lw=0)
            c.ell(x, ytop - hgt * 0.55, hgt * 0.26, hgt * 0.32, fill=color, line=None, lw=0)
    return c.result()


def bg_meadow_sky():
    w, h = 1080, 1920
    t = np.linspace(0, 1, h)[:, None, None]
    a, b = np.array(_rgb("#B9E6FF"), float), np.array(_rgb("#FFF1D6"), float)
    arr = np.repeat((a * (1 - t) + b * t).astype(np.uint8), w, axis=1)
    return Image.fromarray(arr, "RGB").convert("RGBA")


def bg_hills_far():
    return _hills(1500, 900, 360, 70, "#C6EDB4", "#A8DE9A", phase=0.6, trees=True)


def bg_hills_near():
    return _hills(1500, 760, 200, 55, "#97DB8F", "#6FC27B", phase=2.0, flowers=True)


def bg_forest_far():
    c = Canvas(1500, 1000)
    import random
    rnd = random.Random(11)
    for layer, col in ((0, "#8FCB9B"), (1, "#6FB588")):
        for i in range(11):
            x = 60 + i * 135 + rnd.randint(-30, 30) + layer * 60
            hgt = rnd.randint(420, 640)
            c.rrect([x - 18, 1000 - hgt * 0.4, x + 18, 1010], 8, fill="#7A5A3C", line=None, lw=0)
            for k in range(3):
                c.poly([(x - 110 + k * 12, 1000 - hgt * 0.30 - k * hgt * 0.2),
                        (x + 110 - k * 12, 1000 - hgt * 0.30 - k * hgt * 0.2),
                        (x, 1000 - hgt * 0.30 - (k + 1.25) * hgt * 0.2)], fill=col, line=None, lw=0)
    return c.result()


def bg_forest_near():
    return _hills(1500, 760, 220, 40, "#8CCB7A", "#5FAE6A", phase=1.2, flowers=True)


def bg_pastel():
    w, h = 1080, 1920
    t = np.linspace(0, 1, h)[:, None, None]
    a, b = np.array(_rgb("#FFE9F1"), float), np.array(_rgb("#FFF6D8"), float)
    arr = np.repeat((a * (1 - t) + b * t).astype(np.uint8), w, axis=1)
    im = Image.fromarray(arr, "RGB").convert("RGBA")
    c = Canvas(w, h)
    import random
    rnd = random.Random(5)
    cols = [(255, 214, 224, 140), (214, 240, 255, 140), (255, 240, 180, 140), (214, 255, 225, 140)]
    for _ in range(14):
        x, y, r = rnd.randint(0, w), rnd.randint(0, h), rnd.randint(50, 170)
        col = rnd.choice(cols)
        c.overlay(lambda d, x=x, y=y, r=r, col=col: d.ellipse([(x - r) * K, (y - r) * K, (x + r) * K, (y + r) * K], fill=col))
    return Image.alpha_composite(im, c.result())


def brand_mascot():
    return star_badge()


PROCEDURAL: dict[str, Callable[..., Image.Image]] = {
    "mango": mango, "apple": apple, "banana": banana, "carrot": carrot, "ball": ball,
    "flower": flower, "star_badge": star_badge, "heart": heart, "tree": tree, "sun": sun,
    "cloud": cloud, "trophy": trophy, "finish_flag": finish_flag,
    "rabbit": rabbit, "tortoise": tortoise, "amma": amma,
    "bg_meadow_sky": bg_meadow_sky, "bg_hills_far": bg_hills_far, "bg_hills_near": bg_hills_near,
    "bg_forest_far": bg_forest_far, "bg_forest_near": bg_forest_near, "bg_pastel": bg_pastel,
}
MOODS = {"rabbit", "tortoise", "amma"}

# What each illustration actually shows. A character/object asset may only use an illustration when
# its id or prompt names one of these words, so an elephant can never be drawn as a trophy.
SUBJECTS = {
    "mango": ["mango", "മാമ്പഴം", "മാങ്ങ"], "apple": ["apple", "ആപ്പിൾ"], "banana": ["banana", "വാഴപ്പഴം", "പഴം"],
    "carrot": ["carrot", "കാരറ്റ്"], "ball": ["ball", "പന്ത്"], "flower": ["flower", "പൂവ്", "പൂക്കൾ"],
    "star_badge": ["star", "നക്ഷത്രം"], "heart": ["heart", "love", "സ്നേഹം"], "tree": ["tree", "മരം"],
    "sun": ["sun", "സൂര്യൻ"], "cloud": ["cloud", "മേഘം"], "trophy": ["trophy", "cup", "prize"],
    "finish_flag": ["flag", "finish"], "rabbit": ["rabbit", "hare", "bunny", "മുയൽ"],
    "tortoise": ["tortoise", "turtle", "ആമ"], "amma": ["mother", "amma", "mom", "അമ്മ"],
}
DECORATIVE = {"star_badge", "heart", "sun", "cloud", "trophy", "finish_flag", "tree", "flower"}


from .art_more import MORE, MORE_MOODS, MORE_SUBJECTS  # noqa: E402  (needs the helpers above)

PROCEDURAL.update(MORE)
MOODS |= MORE_MOODS
SUBJECTS.update(MORE_SUBJECTS)

MOOD_VARIANTS = ["happy", "sleepy", "sad", "surprised"]
_BBOX_CACHE: dict = {}


def _union_bbox(asset: str):
    if asset not in _BBOX_CACHE:
        variants = MOOD_VARIANTS if asset in MOODS else [None]
        boxes = [(PROCEDURAL[asset](v) if v else PROCEDURAL[asset]()).getbbox() for v in variants]
        _BBOX_CACHE[asset] = (min(b[0] for b in boxes), min(b[1] for b in boxes),
                              max(b[2] for b in boxes), max(b[3] for b in boxes))
    return _BBOX_CACHE[asset]


def render(asset: str, variant: str | None = None) -> Image.Image:
    """Render an asset. Non-background assets are cropped to a shared tight box
    (union over mood variants) so swapping a mood never shifts the character."""
    if asset not in PROCEDURAL:
        raise KeyError(f"No procedural illustration for '{asset}'. Known: {sorted(PROCEDURAL)}")
    fn = PROCEDURAL[asset]
    im = fn(variant or "happy") if asset in MOODS else fn()
    if asset.startswith("bg_"):
        return im
    x0, y0, x1, y1 = _union_bbox(asset)
    pad = 6
    return im.crop((max(0, x0 - pad), max(0, y0 - pad), min(im.width, x1 + pad), min(im.height, y1 + pad)))
