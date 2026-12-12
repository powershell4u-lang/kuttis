"""More storybook illustrations for the 100-day plan (same style as art.py).

Every function returns an RGBA image on a 1024 canvas. Characters accept a mood
(happy / sleepy / sad / surprised). No text is ever drawn into an image.
"""
from __future__ import annotations

import math

from PIL import Image

from .art import Canvas, K, OUT, ellipse_pts, eyes, heart_pts, leaf, mouth, star_pts


# ---- shared bits -------------------------------------------------------
def face(c: Canvas, cx, cy, s=1.0, mood="happy", blush=True, gap=72):
    eyes(c, cx - gap * s, cx + gap * s, cy, mood, int(24 * s))
    if blush:
        c.blush(cx - (gap + 52) * s, cy + 52 * s, 34 * s, 20 * s)
        c.blush(cx + (gap + 52) * s, cy + 52 * s, 34 * s, 20 * s)
    mouth(c, cx, cy + 62 * s, "happy" if mood in ("happy", "sleepy") else mood, int(42 * s))


def side_eye(c: Canvas, x, y, mood="happy", r=22):
    eyes(c, x, x, y, mood, r)


def shine(c: Canvas, x0, y0, x1, y1, a=140):
    c.overlay(lambda d: d.ellipse([x0 * K, y0 * K, x1 * K, y1 * K], fill=(255, 255, 255, a)))


def tube(c: Canvas, pts, w0, w1, fill, lw=8, cap=True):
    """Smooth tapered tube along a polyline (trunks, tails, necks). Points are smoothed with
    Catmull-Rom so a few control points give a soft curve."""
    sm = []
    P = [pts[0]] + list(pts) + [pts[-1]]
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(12):
            t = k / 12
            t2, t3 = t * t, t * t * t
            sm.append(tuple(0.5 * ((2 * p1[j]) + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2
                                   + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    sm.append(pts[-1])
    left, right = [], []
    n = len(sm)
    for i, (x, y) in enumerate(sm):
        a = sm[max(0, i - 1)]
        b = sm[min(n - 1, i + 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        d = math.hypot(dx, dy) or 1
        nx, ny = -dy / d, dx / d
        w = (w0 + (w1 - w0) * i / (n - 1)) / 2
        left.append((x + nx * w, y + ny * w))
        right.append((x - nx * w, y - ny * w))
    c.poly(left + right[::-1], fill=fill, lw=lw)
    if cap:
        c.ell(sm[-1][0], sm[-1][1], w1 / 2, w1 / 2, fill=fill, lw=lw)


def legs(c: Canvas, xs, top, bottom, w, fill):
    for x in xs:
        c.rrect([x - w / 2, top, x + w / 2, bottom], w / 2.4, fill=fill, lw=8)


# ---- animals -------------------------------------------------------------
def elephant(mood="happy"):
    c = Canvas()
    g, gd, pink = "#AEBBD8", "#93A3C8", "#F4B6C6"
    c.ell(512, 760, 250, 190, fill=g, lw=9)                         # body
    legs(c, (380, 470, 560, 650), 800, 975, 86, g)
    c.line([(745, 740), (800, 800)], lw=10)                         # tail
    for sx in (-1, 1):                                              # big ears
        c.ell(512 + sx * 230, 400, 165, 190, fill=g, lw=9)
        c.ell(512 + sx * 225, 410, 110, 135, fill=pink, line=None, lw=0)
    c.ell(512, 400, 215, 200, fill=g, lw=9)                         # head
    tube(c, [(512, 440), (512, 560), (530, 660), (590, 700), (640, 660)], 110, 52, g, lw=9)   # trunk
    for y in (530, 580, 625):
        c.arc([470, y - 14, 556, y + 14], 20, 160, fill=gd, lw=5)
    face(c, 512, 360, 1.0, mood, gap=105)
    return c.result()


def cat(mood="happy"):
    c = Canvas()
    o, od, pink = "#F6B26B", "#E39A4E", "#FFB9C9"
    tube(c, [(690, 860), (820, 840), (880, 740), (850, 640)], 60, 44, o, lw=8)               # tail
    c.ell(512, 770, 210, 190, fill=o, lw=9)
    c.ell(512, 800, 120, 130, fill="#FFE3C4", line=None, lw=0)
    c.ell(420, 945, 80, 40, fill=o, lw=8)
    c.ell(604, 945, 80, 40, fill=o, lw=8)
    for sx in (-1, 1):
        c.poly([(512 + sx * 120, 300), (512 + sx * 210, 140), (512 + sx * 230, 330)], fill=o, lw=8)
        c.poly([(512 + sx * 140, 300), (512 + sx * 200, 190), (512 + sx * 210, 310)], fill=pink, line=None, lw=0)
    c.ell(512, 430, 235, 205, fill=o, lw=9)
    for sx in (-1, 1):                                              # stripes
        c.line([(512 + sx * 40, 240), (512 + sx * 30, 290)], fill=od, lw=10)
    face(c, 512, 420, 1.0, mood)
    c.ell(512, 470, 18, 12, fill="#FF8FA3", lw=5)
    for sx in (-1, 1):
        for dy in (-14, 14):
            c.line([(512 + sx * 150, 485), (512 + sx * 245, 485 + dy * 2)], fill="#8A5A3B", lw=4)
    return c.result()


def dog(mood="happy"):
    c = Canvas()
    b, br, cream = "#E8C39E", "#9C6B47", "#FFF1DE"
    c.line([(700, 760), (800, 660)], fill=b, lw=34)                 # tail
    c.line([(700, 760), (800, 660)], fill=OUT, lw=4)
    c.ell(512, 770, 210, 185, fill=b, lw=9)
    c.ell(512, 800, 115, 125, fill=cream, line=None, lw=0)
    c.ell(420, 945, 80, 40, fill=b, lw=8)
    c.ell(604, 945, 80, 40, fill=b, lw=8)
    c.ell(512, 420, 225, 200, fill=b, lw=9)
    for sx in (-1, 1):                                              # floppy ears
        c.poly(ellipse_pts(512 + sx * 215, 430, 70, 150, sx * 18), fill=br, lw=8)
    c.ell(512, 500, 120, 85, fill=cream, lw=7)                      # snout
    c.ell(512, 460, 36, 26, fill="#3A2418", line=None, lw=0)
    eyes(c, 430, 594, 380, mood, 24)
    c.blush(360, 460, 34, 20)
    c.blush(664, 460, 34, 20)
    mouth(c, 512, 505, "happy" if mood in ("happy", "sleepy") else mood, 40)
    c.ell(560, 330, 46, 38, fill=br, line=None, lw=0)               # patch
    return c.result()


def cow(mood="happy"):
    c = Canvas()
    w, pink = "#FFFFFF", "#F7B7C3"
    c.ell(512, 770, 240, 180, fill=w, lw=9)
    c.clipped(ellipse_pts(512, 770, 236, 176), lambda s: (s.ell(400, 720, 90, 70, fill="#3B3B45", line=None, lw=0),
                                                           s.ell(640, 820, 80, 60, fill="#3B3B45", line=None, lw=0)))
    legs(c, (390, 470, 555, 635), 820, 975, 80, w)
    for sx in (-1, 1):
        c.poly([(512 + sx * 120, 250), (512 + sx * 170, 150), (512 + sx * 190, 175), (512 + sx * 160, 270)], fill="#F4E3B2", lw=7)  # horns
        c.poly(ellipse_pts(512 + sx * 235, 330, 90, 45, sx * 20), fill=w, lw=8)                                                        # ears
    c.ell(512, 400, 200, 190, fill=w, lw=9)
    c.ell(420, 330, 60, 50, fill="#3B3B45", line=None, lw=0)
    c.ell(512, 520, 150, 95, fill=pink, lw=8)
    c.ell(470, 520, 18, 24, fill="#C9798A", line=None, lw=0)
    c.ell(554, 520, 18, 24, fill="#C9798A", line=None, lw=0)
    eyes(c, 440, 584, 400, mood, 24)
    mouth(c, 512, 560, "happy" if mood in ("happy", "sleepy") else mood, 36)
    return c.result()


def fish(mood="happy"):
    c = Canvas()
    body = ellipse_pts(470, 512, 300, 210)
    c.poly([(720, 512), (930, 340), (900, 512), (930, 690)], fill="#FF9F43", lw=9)      # tail
    c.grad_poly(body, "#FFC163", "#FF8A3D", lw=9)
    c.poly([(420, 320), (540, 230), (600, 330)], fill="#FF9F43", lw=8)                    # top fin
    c.clipped(body, lambda s: [s.arc([x - 60, y - 60, x + 60, y + 60], 200, 340, fill="#E8742C", lw=6)
                               for x in (480, 580, 680) for y in (440, 560)])
    c.poly(body, fill=None, lw=9)
    side_eye(c, 300, 460, mood, 30)
    c.blush(300, 545, 36, 20)
    c.arc([220, 520, 320, 600], 20, 120, lw=7)
    shine(c, 330, 360, 420, 410)
    return c.result()


def parrot(mood="happy"):
    c = Canvas()
    gr, grd = "#6CC56C", "#4DA65A"
    c.rrect([180, 830, 860, 880], 25, fill="#A0703F", lw=8)                               # perch
    for i, col in enumerate(("#4DA65A", "#3F8FD0", "#4DA65A")):                           # tail
        c.poly(ellipse_pts(560 + i * 28, 900, 34, 120, -10 + i * 10), fill=col, lw=7)
    c.poly(ellipse_pts(512, 640, 190, 240, 0, egg=0.08), fill=gr, lw=9)                   # body
    c.poly(ellipse_pts(600, 650, 100, 200, -15), fill=grd, lw=8)                           # wing
    c.ell(512, 360, 175, 170, fill=gr, lw=9)                                               # head
    c.poly([(380, 370), (300, 380), (285, 450), (340, 470), (390, 430)], fill="#E94B4B", lw=8)   # curved beak
    c.ell(540, 300, 40, 40, fill="#FFE27A", line=None, lw=0)
    side_eye(c, 470, 330, mood, 26)
    c.blush(500, 410, 30, 18)
    for x in (470, 560):
        c.line([(x, 860), (x, 820)], fill="#E9A04B", lw=12)
    return c.result()


def butterfly():
    c = Canvas()
    for sx in (-1, 1):
        c.poly(ellipse_pts(512 + sx * 210, 380, 200, 170, sx * 25), fill="#FF9EC4", lw=9)
        c.poly(ellipse_pts(512 + sx * 170, 650, 140, 120, -sx * 20), fill="#B79CED", lw=9)
        for (dx, dy, r) in ((230, 360, 46), (150, 300, 26), (170, 660, 36)):
            c.ell(512 + sx * dx, dy, r, r, fill="#FFF3A0", lw=5)
    c.ell(512, 520, 46, 220, fill="#5E3B2E", lw=8)
    c.ell(512, 300, 58, 58, fill="#5E3B2E", lw=8)
    for sx in (-1, 1):
        c.arc([512 + sx * 20 - (120 if sx < 0 else 0), 120, 512 + sx * 20 + (0 if sx < 0 else 120), 280],
              180 if sx < 0 else 270, 270 if sx < 0 else 360, lw=7)
        c.ell(512 + sx * 125, 190, 16, 16, fill="#5E3B2E", lw=5)
    eyes(c, 490, 534, 295, "happy", 9)
    return c.result()


def duck(mood="happy"):
    c = Canvas()
    y, yd = "#FFE066", "#F7C531"
    c.poly(ellipse_pts(540, 680, 300, 200, 0), fill=y, lw=9)
    c.poly([(820, 600), (900, 520), (880, 640)], fill=y, lw=8)                              # tail tip
    c.poly(ellipse_pts(600, 680, 150, 100, -10), fill=yd, lw=8)                             # wing
    c.ell(360, 400, 160, 150, fill=y, lw=9)                                                 # head
    c.poly(ellipse_pts(210, 440, 95, 42, 8), fill="#FF9F43", lw=8)                          # beak
    side_eye(c, 360, 370, mood, 26)
    c.blush(400, 450, 32, 18)
    for x in (480, 600):
        c.line([(x, 870), (x, 930)], fill="#FF9F43", lw=12)
        c.poly([(x - 40, 940), (x + 40, 940), (x, 910)], fill="#FF9F43", lw=6)
    return c.result()


def crow(mood="happy"):
    c = Canvas()
    bk, gy = "#3B3F4A", "#5B6170"
    c.poly([(760, 600), (930, 520), (940, 600), (930, 680)], fill=bk, lw=8)                 # tail
    c.poly(ellipse_pts(560, 640, 260, 190, -8), fill=bk, lw=9)
    c.poly(ellipse_pts(600, 640, 150, 110, -12), fill=gy, lw=8)                              # wing
    c.ell(360, 420, 165, 150, fill=bk, lw=9)
    c.poly([(220, 410), (110, 450), (225, 480)], fill="#9AA0AA", lw=8)                       # beak
    c.ell(355, 395, 40, 44, fill="#FFFFFF", line=None, lw=0)                                 # eye white
    side_eye(c, 355, 395, mood, 22)
    for x in (500, 610):
        c.line([(x, 810), (x, 920)], fill="#9AA0AA", lw=10)
    return c.result()


def monkey(mood="happy"):
    c = Canvas()
    br, fc = "#A9744F", "#F2D3B0"
    c.line([(700, 820), (860, 760), (880, 640), (820, 610)], fill=br, lw=30)                # tail
    c.ell(512, 760, 200, 190, fill=br, lw=9)
    c.ell(512, 790, 120, 120, fill=fc, line=None, lw=0)
    c.ell(420, 945, 75, 40, fill=br, lw=8)
    c.ell(604, 945, 75, 40, fill=br, lw=8)
    for sx in (-1, 1):
        c.ell(512 + sx * 215, 400, 70, 70, fill=br, lw=8)
        c.ell(512 + sx * 215, 400, 40, 40, fill=fc, line=None, lw=0)
    c.ell(512, 410, 205, 195, fill=br, lw=9)
    c.poly(heart_pts(512, 430, 300), fill=fc, line=None, lw=0)
    c.ell(512, 500, 120, 70, fill=fc, lw=6)
    eyes(c, 445, 579, 400, mood, 22)
    c.ell(492, 480, 8, 8, fill=OUT, line=None, lw=0)
    c.ell(532, 480, 8, 8, fill=OUT, line=None, lw=0)
    mouth(c, 512, 505, "happy" if mood in ("happy", "sleepy") else mood, 40)
    return c.result()


def hen(mood="happy"):
    c = Canvas()
    w = "#FFFDF8"
    for i, col in enumerate(("#E0553B", "#F29B38", "#3E7CC9")):                               # tail feathers
        c.poly(ellipse_pts(760 + i * 20, 470 + i * 40, 50, 150, 30 + i * 12), fill=col, lw=7)
    c.poly(ellipse_pts(540, 650, 260, 210), fill=w, lw=9)
    c.poly(ellipse_pts(590, 650, 130, 100, -15), fill="#F1E6D6", lw=7)
    c.ell(360, 400, 140, 140, fill=w, lw=9)
    for i in range(3):                                                                       # comb
        c.ell(320 + i * 45, 270 - (i % 2) * 15, 34, 40, fill="#E94B4B", lw=6)
    c.poly([(230, 400), (150, 430), (230, 455)], fill="#F5A623", lw=7)
    c.ell(255, 490, 26, 40, fill="#E94B4B", lw=6)                                            # wattle
    side_eye(c, 350, 385, mood, 24)
    for x in (480, 590):
        c.line([(x, 850), (x, 940)], fill="#F5A623", lw=11)
    return c.result()


def mouse(mood="happy"):
    c = Canvas()
    g, pink = "#BDBDCC", "#FFC1CF"
    c.line([(690, 820), (820, 760), (880, 820), (930, 760)], fill="#B07A88", lw=10)          # tail
    c.ell(512, 770, 190, 170, fill=g, lw=9)
    c.ell(512, 800, 110, 110, fill="#E6E6EF", line=None, lw=0)
    for sx in (-1, 1):
        c.ell(512 + sx * 190, 250, 130, 130, fill=g, lw=9)
        c.ell(512 + sx * 190, 255, 85, 85, fill=pink, line=None, lw=0)
    c.ell(512, 440, 200, 180, fill=g, lw=9)
    face(c, 512, 420, 0.95, mood, gap=70)
    c.ell(512, 470, 26, 20, fill="#FF8FA3", lw=6)
    for sx in (-1, 1):
        for dy in (-12, 12):
            c.line([(512 + sx * 40, 480), (512 + sx * 170, 480 + dy * 2)], fill="#7F7F90", lw=4)
    return c.result()


def lion(mood="happy"):
    c = Canvas()
    gold, mane = "#F4C14F", "#D98A2B"
    c.line([(700, 820), (850, 780), (880, 700)], fill=gold, lw=26)
    c.ell(880, 690, 34, 34, fill=mane, lw=6)
    c.ell(512, 790, 200, 170, fill=gold, lw=9)
    c.ell(420, 945, 80, 40, fill=gold, lw=8)
    c.ell(604, 945, 80, 40, fill=gold, lw=8)
    for i in range(14):                                                                     # mane petals
        a = math.radians(i * 360 / 14)
        c.ell(512 + 215 * math.cos(a), 420 + 205 * math.sin(a), 95, 95, fill=mane, lw=7)
    c.ell(512, 420, 200, 190, fill=gold, lw=9)
    for sx in (-1, 1):
        c.ell(512 + sx * 150, 270, 42, 42, fill=gold, lw=7)
    c.ell(512, 500, 110, 70, fill="#FFE7B0", lw=6)
    c.poly([(482, 465), (542, 465), (512, 500)], fill="#8A4B2A", lw=5)
    eyes(c, 440, 584, 400, mood, 24)
    c.blush(375, 470, 34, 20)
    c.blush(649, 470, 34, 20)
    mouth(c, 512, 520, "happy" if mood in ("happy", "sleepy") else mood, 36)
    return c.result()


def ant(mood="happy"):
    c = Canvas()
    r, rd = "#C0473B", "#9E3A30"
    for i, (x, rx) in enumerate(((750, 160), (520, 120))):
        c.ell(x, 600, rx, rx * 0.85, fill=r if i else rd, lw=9)
    for x in (470, 540, 610):                                                               # legs
        c.line([(x, 660), (x - 40, 820), (x - 70, 850)], lw=10)
    c.ell(300, 520, 150, 140, fill=r, lw=9)                                                 # head
    for sx in (-30, 40):
        c.line([(300 + sx, 395), (260 + sx * 1.5, 260), (230 + sx * 2, 250)], lw=8)
        c.ell(230 + sx * 2, 250, 18, 18, fill=r, lw=5)
    face(c, 300, 500, 0.8, mood, gap=55)
    return c.result()


def fly():
    c = Canvas()
    for sx in (-1, 1):
        c.overlay(lambda d, sx=sx: d.ellipse([(512 + sx * 170 - 150) * K, 230 * K, (512 + sx * 170 + 150) * K, 470 * K],
                                             fill=(190, 225, 255, 170)))
        c.ell(512 + sx * 170, 350, 150, 120, fill=None, lw=7)
    c.ell(512, 620, 170, 200, fill="#5B6170", lw=9)
    for y in (560, 640, 720):
        c.line([(370, y), (654, y)], fill="#8A92A6", lw=10)
    c.ell(512, 420, 150, 130, fill="#5B6170", lw=9)
    for sx in (-1, 1):
        c.ell(512 + sx * 70, 400, 55, 60, fill="#C9384A", lw=7)
        c.ell(512 + sx * 60, 385, 14, 14, fill="#FFFFFF", line=None, lw=0)
    mouth(c, 512, 470, "happy", 30)
    return c.result()


def camel(mood="happy"):
    c = Canvas()
    s, sd = "#E3B776", "#C99C5C"
    tube(c, [(800, 600), (850, 680), (860, 760)], 26, 18, s, lw=7)                          # tail
    legs(c, (430, 510, 660, 740), 700, 960, 62, s)
    c.ell(480, 520, 120, 130, fill=s, lw=9)                                                  # humps
    c.ell(680, 520, 110, 120, fill=s, lw=9)
    c.ell(590, 660, 270, 150, fill=s, lw=9)                                                  # body
    c.ell(480, 560, 110, 90, fill=s, line=None, lw=0)                                        # hide hump seams
    c.ell(680, 560, 100, 80, fill=s, line=None, lw=0)
    tube(c, [(380, 640), (310, 540), (270, 420), (270, 330)], 120, 90, s, lw=9)              # neck
    c.poly(ellipse_pts(230, 300, 120, 78, -8), fill=s, lw=9)                                 # head
    c.ell(140, 320, 13, 9, fill=OUT, line=None, lw=0)
    c.ell(300, 230, 30, 22, fill=sd, lw=6)                                                   # ear
    side_eye(c, 240, 280, mood, 20)
    c.blush(225, 335, 26, 15)
    return c.result()


def peacock():
    c = Canvas()
    for i in range(11):                                                                       # fan
        a = math.radians(180 + 10 + i * 16)
        x, y = 512 + 360 * math.cos(a), 600 + 360 * math.sin(a)
        c.line([(512, 600), (x, y)], fill="#4DA65A", lw=14)
        c.ell(x, y, 62, 74, fill="#3FAE7A", lw=6)
        c.ell(x, y, 32, 38, fill="#3E7CC9", line=None, lw=0)
        c.ell(x, y + 4, 14, 16, fill="#FFD23F", line=None, lw=0)
    c.poly(ellipse_pts(512, 700, 120, 210, 0, egg=0.1), fill="#2F6FBF", lw=9)
    c.ell(512, 470, 90, 90, fill="#2F6FBF", lw=9)
    for i in range(3):
        c.line([(490 + i * 22, 385), (480 + i * 30, 320)], fill="#2F6FBF", lw=6)
        c.ell(480 + i * 30, 315, 14, 14, fill="#3FAE7A", lw=4)
    c.poly([(500, 500), (524, 500), (512, 540)], fill="#F5A623", lw=5)
    eyes(c, 480, 544, 460, "happy", 15)
    for x in (480, 545):
        c.line([(x, 905), (x, 960)], fill="#9AA0AA", lw=10)
    return c.result()


def _child(mood, girl):
    c = Canvas()
    skin, hair = "#E9AE82", "#2B1B17"
    shirt = "#FF8FB1" if girl else "#6EC6FF"
    c.ell(445, 960, 60, 32, fill="#7A4B2A", lw=7)                                   # shoes
    c.ell(579, 960, 60, 32, fill="#7A4B2A", lw=7)
    c.rrect([420, 800, 470, 950], 22, fill=skin, lw=7)
    c.rrect([554, 800, 604, 950], 22, fill=skin, lw=7)
    if girl:
        c.poly([(330, 830), (400, 600), (624, 600), (694, 830)], fill=shirt, lw=9)  # frock
    else:
        c.rrect([400, 760, 624, 850], 30, fill="#3E5C8A", lw=8)                      # shorts
        c.rrect([380, 590, 644, 790], 60, fill=shirt, lw=9)
    for sx in (-1, 1):                                                              # arms
        c.poly(ellipse_pts(512 + sx * 175, 690, 40, 105, sx * 14), fill=skin, lw=7)
    c.ell(512, 560, 50, 40, fill=skin, lw=7)                                         # neck
    if girl:
        for sx in (-1, 1):
            c.ell(512 + sx * 205, 380, 60, 90, fill=hair, lw=7)                      # ponytails
            c.ell(512 + sx * 180, 310, 26, 26, fill="#FF6B6B", lw=5)
    c.ell(512, 370, 195, 190, fill=hair, lw=8)
    c.ell(512, 405, 168, 165, fill=skin, lw=9)
    c.d.pieslice(c._b([344, 215, 680, 470]), 190, 350, fill=hair, outline=hair)
    c.arc([344, 215, 680, 470], 190, 350, lw=8)
    face(c, 512, 420, 0.92, mood, gap=66)
    return c.result()


def boy(mood="happy"):
    return _child(mood, girl=False)


def girl(mood="happy"):
    return _child(mood, girl=True)


# ---- food ------------------------------------------------------------
def orange():
    c = Canvas()
    body = ellipse_pts(512, 560, 320, 310)
    c.grad_poly(body, "#FFB347", "#FF8A1F", lw=9)
    c.clipped(body, lambda s: [s.ell(x, y, 6, 6, fill="#F07A15", line=None, lw=0)
                               for x in range(260, 780, 60) for y in range(300, 860, 60)])
    c.poly(body, fill=None, lw=9)
    c.line([(512, 255), (520, 205)], fill="#7A4B2A", lw=16)
    leaf(c, 520, 220, -30, 190, 80)
    shine(c, 330, 380, 430, 470)
    return c.result()


def grapes():
    c = Canvas()
    c.line([(512, 260), (530, 170)], fill="#7A4B2A", lw=16)
    leaf(c, 525, 190, -20, 200, 85)
    rows = [(4, 330), (4, 430), (3, 530), (3, 625), (2, 720), (1, 810)]
    for n, y in rows:
        for i in range(n):
            x = 512 + (i - (n - 1) / 2) * 112
            c.ell(x, y, 62, 62, fill="#8E5BD6", lw=7)
            shine(c, x - 35, y - 35, x - 10, y - 12, 150)
    return c.result()


def watermelon():
    c = Canvas()
    slice_ = [(160, 330), (864, 330), (512, 900)]
    c.poly([(140, 310), (884, 310), (512, 930)], fill="#4DA65A", lw=9)
    c.poly([(175, 335), (849, 335), (512, 880)], fill="#F4FBEA", line=None, lw=0)
    c.poly([(195, 345), (829, 345), (512, 855)], fill="#FF6B6B", line=None, lw=0)
    for (x, y) in ((420, 420), (512, 470), (604, 420), (470, 560), (556, 560), (512, 660)):
        c.poly(ellipse_pts(x, y, 12, 20, 0), fill="#3A2418", line=None, lw=0)
    c.poly([(140, 310), (884, 310), (512, 930)], fill=None, lw=9)
    return c.result()


def tomato():
    c = Canvas()
    body = ellipse_pts(512, 580, 330, 290)
    c.grad_poly(body, "#FF7A6B", "#E5383B", lw=9)
    c.poly(star_pts(512, 330, 120, 45, 6), fill="#4DA65A", lw=7)
    c.line([(512, 320), (520, 250)], fill="#3C8A4C", lw=14)
    shine(c, 320, 420, 420, 520)
    return c.result()


def pineapple():
    c = Canvas()
    for a in (-55, -30, -10, 10, 30, 55):
        leaf(c, 512, 330, -90 + a, 230 - abs(a) * 1.5, 70, "#4DA65A")
    body = ellipse_pts(512, 630, 230, 300)
    c.grad_poly(body, "#FFD84A", "#F5A623", lw=9)

    def hatch(s):
        for k in range(-8, 9):
            s.line([(300 + k * 60, 330), (700 + k * 60, 930)], fill="#D98B12", lw=6)
            s.line([(700 + k * 60, 330), (300 + k * 60, 930)], fill="#D98B12", lw=6)
    c.clipped(body, hatch)
    c.poly(body, fill=None, lw=9)
    return c.result()


def pumpkin():
    c = Canvas()
    for dx, rx in ((-200, 170), (200, 170), (-90, 170), (90, 170), (0, 170)):
        c.ell(512 + dx, 600, rx, 280, fill="#FF9F43", lw=8)
    c.rrect([480, 250, 545, 350], 18, fill="#7A9A3A", lw=7)
    leaf(c, 545, 300, -15, 170, 70)
    shine(c, 330, 450, 400, 560)
    return c.result()


def icecream():
    c = Canvas()
    cone = [(370, 520), (654, 520), (512, 960)]
    c.poly(cone, fill="#E8B26A", lw=9)
    c.clipped(cone, lambda s: [s.line([(300 + k * 55, 500), (560 + k * 55, 980)], fill="#C98E45", lw=5) for k in range(-6, 8)] +
                              [s.line([(720 - k * 55, 500), (460 - k * 55, 980)], fill="#C98E45", lw=5) for k in range(-6, 8)])
    c.poly(cone, fill=None, lw=9)
    c.ell(512, 440, 190, 150, fill="#FF9EC4", lw=9)
    c.ell(512, 300, 150, 120, fill="#9EE6C9", lw=9)
    c.ell(512, 170, 45, 45, fill="#E94B4B", lw=7)
    c.line([(512, 128), (545, 80)], fill="#3C8A4C", lw=6)
    return c.result()


def water_glass():
    c = Canvas()
    c.poly([(330, 230), (694, 230), (640, 930), (384, 930)], fill="#EAF6FF", lw=9)
    c.poly([(352, 440), (672, 440), (640, 900), (384, 900)], fill="#7CC7F2", line=None, lw=0)
    c.poly([(330, 230), (694, 230), (640, 930), (384, 930)], fill=None, lw=9)
    shine(c, 380, 300, 420, 800, 120)
    return c.result()


# ---- objects ------------------------------------------------------------
def balloon():
    c = Canvas()
    c.line([(512, 760), (480, 850), (540, 930), (500, 1000)], fill="#8A6A55", lw=5)
    c.grad_poly(ellipse_pts(512, 430, 250, 320, 0, egg=-0.05), "#FF8A8A", "#E5383B", lw=9)
    c.poly([(480, 755), (544, 755), (512, 720)], fill="#E5383B", lw=6)
    shine(c, 360, 230, 440, 380)
    return c.result()


def umbrella():
    c = Canvas()
    c.line([(512, 380), (512, 860)], fill="#5E4A3A", lw=18)
    c.arc([512, 790, 640, 920], 0, 180, fill="#5E4A3A", lw=18)
    cols = ["#FF6B6B", "#FFD23F", "#6EC6FF", "#7BD389", "#B79CED"]
    for i in range(5):
        a0, a1 = 180 + i * 36, 180 + (i + 1) * 36
        pts = [(512, 420)] + [(512 + 380 * math.cos(math.radians(a)), 420 + 330 * math.sin(math.radians(a)))
                              for a in range(a0, a1 + 1, 3)]
        c.poly(pts, fill=cols[i], line=None, lw=0)
    outline = [(512 + 380 * math.cos(math.radians(a)), 420 + 330 * math.sin(math.radians(a))) for a in range(180, 361, 3)]
    c.line(outline + [(132, 420)], lw=9)
    for i in range(5):
        x0 = 132 + i * 152
        c.arc([x0, 380, x0 + 152, 460], 0, 180, lw=9)
    c.ell(512, 80, 16, 16, fill="#5E4A3A", lw=5)
    return c.result()


def house():
    c = Canvas()
    c.rrect([230, 470, 794, 930], 20, fill="#FFE8C2", lw=9)
    c.poly([(170, 500), (512, 180), (854, 500)], fill="#E5603B", lw=9)
    c.rrect([640, 220, 710, 380], 10, fill="#B07A4B", lw=7)
    c.rrect([450, 680, 574, 930], 20, fill="#B07A4B", lw=8)
    c.ell(545, 810, 10, 10, fill="#FFD23F", lw=4)
    for x in (300, 620):
        c.rrect([x, 560, x + 110, 670], 12, fill="#9AD8FF", lw=7)
        c.line([(x + 55, 560), (x + 55, 670)], lw=5)
        c.line([(x, 615), (x + 110, 615)], lw=5)
    return c.result()


def boat():
    c = Canvas()
    c.line([(512, 220), (512, 650)], fill="#7A4B2A", lw=14)
    c.poly([(530, 240), (800, 620), (530, 620)], fill="#FFFFFF", lw=8)
    c.poly([(495, 300), (300, 620), (495, 620)], fill="#FF9EC4", lw=8)
    c.poly([(170, 660), (854, 660), (740, 820), (284, 820)], fill="#B07A4B", lw=9)
    c.line([(230, 720), (794, 720)], fill="#8A5A30", lw=6)
    for i in range(4):
        x = 150 + i * 190
        c.arc([x, 830, x + 190, 920], 200, 340, fill="#4FA8E8", lw=12)
    return c.result()


def moon():
    c = Canvas()
    outer = ellipse_pts(512, 512, 360, 360)
    c.overlay(lambda d: d.ellipse([60 * K, 60 * K, 964 * K, 964 * K], fill=(255, 236, 150, 60)))
    pts = [(512 + 360 * math.cos(math.radians(a)), 512 + 360 * math.sin(math.radians(a))) for a in range(60, 301, 3)]
    inner = [(650 + 300 * math.cos(math.radians(a)), 470 + 300 * math.sin(math.radians(a))) for a in range(265, 94, -3)]
    c.grad_poly(pts + inner, "#FFF0A0", "#FFD23F", lw=9)
    eyes(c, 300, 300, 470, "sleepy", 24)
    c.blush(290, 560, 30, 18)
    c.arc([250, 560, 330, 620], 20, 160, lw=7)
    for (x, y, r) in ((760, 230, 40), (820, 420, 26), (720, 760, 34)):
        c.poly(star_pts(x, y, r, r * 0.45), fill="#FFE680", lw=5)
    return c.result()


def leaf_big():
    c = Canvas()
    pts = []
    for i in range(0, 61):
        t = i / 60
        pts.append((512 + 300 * math.sin(math.pi * t) * (1 - 0.15 * t), 120 + 780 * t))
    for i in range(60, -1, -1):
        t = i / 60
        pts.append((512 - 300 * math.sin(math.pi * t) * (1 - 0.15 * t), 120 + 780 * t))
    c.grad_poly(pts, "#8BD67A", "#4DA65A", lw=9)
    c.line([(512, 150), (512, 960)], fill="#3C8A4C", lw=10)
    for k in range(1, 7):
        y = 160 + k * 110
        w = 260 * math.sin(math.pi * (y - 120) / 780)
        for sx in (-1, 1):
            c.line([(512, y + 40), (512 + sx * w * 0.85, y - 30)], fill="#3C8A4C", lw=6)
    return c.result()


def toothbrush():
    c = Canvas()
    import math as m
    ang = m.radians(-30)

    def rot(x, y):
        return (512 + (x - 512) * m.cos(ang) - (y - 512) * m.sin(ang), 512 + (x - 512) * m.sin(ang) + (y - 512) * m.cos(ang))
    handle = [rot(*p) for p in ((150, 470), (720, 470), (720, 555), (150, 555))]
    c.poly(handle, fill="#6EC6FF", lw=9)
    head = [rot(*p) for p in ((700, 455), (880, 455), (880, 570), (700, 570))]
    c.poly(head, fill="#6EC6FF", lw=9)
    for k in range(6):
        x = 710 + k * 28
        c.poly([rot(x, 455), rot(x + 22, 455), rot(x + 22, 330), rot(x, 330)], fill="#FFFFFF", lw=5)
    c.poly(ellipse_pts(*rot(795, 300), 95, 45, -30), fill="#9EE6C9", lw=7)                 # toothpaste
    return c.result()


def soap():
    c = Canvas()
    c.rrect([210, 480, 814, 800], 120, fill="#FF9EC4", lw=9)
    c.rrect([290, 540, 734, 600], 30, fill="#FFC1D9", line=None, lw=0)
    for (x, y, r) in ((300, 380, 70), (430, 290, 50), (560, 360, 85), (700, 260, 55), (760, 400, 40)):
        c.overlay(lambda d, x=x, y=y, r=r: d.ellipse([(x - r) * K, (y - r) * K, (x + r) * K, (y + r) * K], fill=(214, 240, 255, 170)))
        c.ell(x, y, r, r, fill=None, line="#7FB7E0", lw=5)
        shine(c, x - r * 0.5, y - r * 0.6, x - r * 0.1, y - r * 0.25, 200)
    return c.result()


def pot():
    c = Canvas()
    body = ellipse_pts(512, 620, 300, 280)
    c.grad_poly(body, "#D9875A", "#B8653A", lw=9)
    c.rrect([400, 260, 624, 380], 30, fill="#C9754A", lw=9)                                  # neck
    c.rrect([360, 220, 664, 280], 30, fill="#D9875A", lw=9)                                   # rim
    c.clipped(body, lambda s: s.rrect([200, 560, 824, 610], 0, fill="#F4C9A0", line=None, lw=0))
    c.poly(body, fill=None, lw=9)
    shine(c, 330, 480, 400, 620, 90)
    return c.result()


def pebble():
    c = Canvas()
    for (x, y, rx, ry, col) in ((330, 650, 170, 120, "#A6AAB4"), (650, 680, 190, 130, "#8E939F"), (500, 470, 150, 110, "#BFC3CC")):
        c.ell(x, y, rx, ry, fill=col, lw=8)
        shine(c, x - rx * 0.5, y - ry * 0.6, x - rx * 0.1, y - ry * 0.3, 110)
    return c.result()


def book():
    c = Canvas()
    c.rrect([210, 260, 814, 820], 30, fill="#FFF6E3", lw=9)                                    # pages
    c.rrect([190, 230, 790, 790], 30, fill="#5B8DEF", lw=9)                                    # cover
    c.rrect([190, 230, 260, 790], 20, fill="#3E6FCF", lw=8)                                    # spine
    c.poly(star_pts(525, 510, 120, 50), fill="#FFD23F", lw=7)
    return c.result()


def ladder():
    c = Canvas()
    for x in (330, 694):
        c.rrect([x - 25, 120, x + 25, 950], 18, fill="#C98E45", lw=8)
    for k in range(6):
        y = 220 + k * 140
        c.rrect([330, y - 18, 694, y + 18], 12, fill="#E0A85C", lw=7)
    return c.result()


def swing():
    c = Canvas()
    c.line([(160, 960), (300, 130), (724, 130), (864, 960)], fill="#B07A4B", lw=26)
    c.line([(160, 960), (300, 130), (724, 130), (864, 960)], fill=OUT, lw=4)
    for x in (400, 624):
        c.line([(x, 140), (x, 700)], fill="#8A6A55", lw=7)
    c.rrect([360, 690, 664, 750], 18, fill="#FF8FB1", lw=8)
    return c.result()


def flute():
    c = Canvas()
    import math as m
    ang = m.radians(-35)

    def rot(x, y):
        return (512 + (x - 512) * m.cos(ang) - (y - 512) * m.sin(ang), 512 + (x - 512) * m.sin(ang) + (y - 512) * m.cos(ang))
    tube = [rot(*p) for p in ((90, 470), (934, 470), (934, 554), (90, 554))]
    c.poly(tube, fill="#D9B26A", lw=9)
    for x in (200, 860):
        c.poly([rot(x, 466), rot(x + 26, 466), rot(x + 26, 558), rot(x, 558)], fill="#B07A4B", lw=5)
    for k in range(6):
        cx, cy = rot(430 + k * 70, 512)
        c.ell(cx, cy, 16, 16, fill="#5E3B2E", line=None, lw=0)
    return c.result()


MORE = {
    "elephant": elephant, "cat": cat, "dog": dog, "cow": cow, "fish": fish, "parrot": parrot,
    "butterfly": butterfly, "duck": duck, "crow": crow, "monkey": monkey, "hen": hen, "mouse": mouse,
    "lion": lion, "ant": ant, "fly": fly, "camel": camel, "peacock": peacock, "boy": boy, "girl": girl,
    "orange": orange, "grapes": grapes, "watermelon": watermelon, "tomato": tomato, "pineapple": pineapple,
    "pumpkin": pumpkin, "icecream": icecream, "water_glass": water_glass, "balloon": balloon,
    "umbrella": umbrella, "house": house, "boat": boat, "moon": moon, "leaf": leaf_big,
    "toothbrush": toothbrush, "soap": soap, "pot": pot, "pebble": pebble, "book": book,
    "ladder": ladder, "swing": swing, "flute": flute,
}
MORE_MOODS = {"elephant", "cat", "dog", "cow", "fish", "parrot", "duck", "crow", "monkey", "hen", "mouse",
              "lion", "ant", "camel", "boy", "girl"}
MORE_SUBJECTS = {
    "elephant": ["elephant", "ആന"], "cat": ["cat", "kitten", "പൂച്ച"], "dog": ["dog", "puppy", "നായ"],
    "cow": ["cow", "പശു"], "fish": ["fish", "മീൻ"], "parrot": ["parrot", "തത്ത"], "butterfly": ["butterfly", "ശലഭം"],
    "duck": ["duck", "താറാവ്"], "crow": ["crow", "കാക്ക"], "monkey": ["monkey", "കുരങ്ങ"], "hen": ["hen", "chicken", "കോഴി"],
    "mouse": ["mouse", "rat", "എലി"], "lion": ["lion", "സിംഹം"], "ant": ["ant", "ഉറുമ്പ്"], "fly": ["fly", "ഈച്ച"],
    "camel": ["camel", "ഒട്ടകം"], "peacock": ["peacock", "മയിൽ"], "boy": ["boy", "child", "kid", "ആൺകുട്ടി"],
    "girl": ["girl", "child", "kid", "പെൺകുട്ടി"], "orange": ["orange", "ഓറഞ്ച്"], "grapes": ["grape", "മുന്തിരി"],
    "watermelon": ["watermelon", "തണ്ണിമത്തൻ", "triangle"], "tomato": ["tomato", "തക്കാളി"],
    "pineapple": ["pineapple", "കൈതച്ചക്ക"], "pumpkin": ["pumpkin", "മത്തങ്ങ"], "icecream": ["ice cream", "icecream", "ഐസ്ക്രീം"],
    "water_glass": ["water", "glass", "വെള്ളം"], "balloon": ["balloon", "ബലൂൺ"], "umbrella": ["umbrella", "കുട"],
    "house": ["house", "home", "വീട്"], "boat": ["boat", "വള്ളം", "തോണി"], "moon": ["moon", "ചന്ദ്രൻ", "അമ്പിളി"],
    "leaf": ["leaf", "ഇല"], "toothbrush": ["toothbrush", "brush", "ബ്രഷ്"], "soap": ["soap", "സോപ്പ്"],
    "pot": ["pot", "കുടം"], "pebble": ["pebble", "stone", "കല്ല്"], "book": ["book", "പുസ്തകം", "rectangle"],
    "ladder": ["ladder", "ഏണി"], "swing": ["swing", "ഊഞ്ഞാൽ"], "flute": ["flute", "ഓടക്കുഴൽ"],
}
