"""Magix Kids Manim scene: storyboard-driven component library.

Run through kids.pipeline (it sets KIDS_BUILD_DIR). Each storyboard scene type maps to a
method named c_<type>. Timing comes from timeline.json (measured audio), never fixed.
Rules that keep it from looking like slides:
  * backgrounds are parallax layers that sway; clouds drift; everything alive bobs
  * entries use springy easing, characters hop, effects (hearts, Zs, confetti) move
  * ambient motion runs in a scene-level updater so it never freezes during animations
"""
from __future__ import annotations

import json
import math
import os
import random
from pathlib import Path

import manimpango
import numpy as np
from manim import (DOWN, LEFT, RIGHT, UP, ORIGIN, Circle, Ellipse, FadeIn, FadeOut, Group, ImageMobject, Line,
                   Polygon, RoundedRectangle, Scene, Text, UpdateFromAlphaFunc, VGroup, config, linear,
                   smooth, rate_functions, AnimationGroup, LaggedStart, Create, Rectangle, Square, Triangle,
                   Star, DrawBorderThenFill, ManimColor)
from PIL import Image

from kids import art
from kids.config import ROOT, load_config

CFG = load_config()
config.pixel_width = CFG["video"]["width"]
config.pixel_height = CFG["video"]["height"]
config.frame_width = 9
config.frame_height = 16
config.frame_rate = CFG["video"]["fps"]

PAL = CFG["palette"]
INK, CREAM = PAL["ink"], PAL["cream"]
WHITE = "#FFFFFF"
CONFETTI = [PAL["pink"], PAL["yellow"], PAL["mint"], PAL["sky"], PAL["lilac"], PAL["coral"], PAL["peach"]]
FPS = config.frame_rate
GROUND = -3.7           # characters' feet (front lane); safe-area bottom is -4.6
LANE_LIFT, LANE_SCALE = 1.25, 0.82
SAFE_TOP, SAFE_BOTTOM = CFG["video"]["safe_area"]["top_y"], CFG["video"]["safe_area"]["bottom_y"]
POS_X = {"start": -2.6, "left": -2.0, "center": 0.0, "middle": 0.7, "right": 2.0, "finish": 2.6}

for _f in CFG["font"]["files"]:
    manimpango.register_font(str(ROOT / _f))
FONT_B, FONT_R = CFG["font"]["family"], CFG["font"]["family_regular"]

# background layer recipes: (asset key, bottom y, depth)
BACKGROUNDS = {
    "meadow": {"sky": "bg_meadow_sky", "layers": [("bg_hills_far", -5.5, 0.4), ("bg_hills_near", -8.0, 1.0)], "sun": True, "clouds": 3},
    "forest": {"sky": "bg_meadow_sky", "layers": [("bg_forest_far", -5.0, 0.4), ("bg_forest_near", -8.0, 1.0)], "sun": False, "clouds": 2},
    "pastel": {"sky": "bg_pastel", "layers": [], "sun": False, "clouds": 0, "bubbles": 9},
}
BG_ASSET_KEYS = ["bg_meadow_sky", "bg_hills_far", "bg_hills_near", "bg_forest_far", "bg_forest_near",
                 "bg_pastel", "sun", "cloud", "star_badge", "heart"]


def ease_back(t):
    return rate_functions.ease_out_back(t)


class KidsVideo(Scene):
    # ------------------------------------------------------------------ setup
    def setup(self):
        self.build = Path(os.environ["KIDS_BUILD_DIR"])
        self.sb = json.loads((self.build / "storyboard.json").read_text(encoding="utf-8"))
        self.tl = {t["id"]: t for t in json.loads((self.build / "timeline.json").read_text(encoding="utf-8"))}
        self.manifest = json.loads((self.build / "assets.json").read_text(encoding="utf-8"))
        self.camera.background_color = CREAM
        self._clock = 0.0
        self._amb: list[dict] = []
        self.bg_name = None
        self.bg_mobs: list = []            # [(mobject, depth)]
        self.content: list = []            # scene-scoped mobjects (cleared between lessons)
        self.stage: dict = {}              # asset id -> image mobject
        self.lanes: dict = {}              # asset id -> 0 front / 1 back
        self.shadows: dict = {}
        self.props: list = []
        self.cam_state = {"scale": 1.0, "dx": 0.0}
        self.cur_end = 0.0
        self.rng = random.Random(self.sb["queue_id"])

    # ------------------------------------------------------------- main loop
    def construct(self):
        self.add_updater(self._tick)
        self.build_brand()
        scenes = self.sb["scenes"]
        print(f"KidsVideo: {self.sb['queue_id']} {self.sb['title']} | {len(scenes)} scenes", flush=True)
        for s in scenes:
            tl = self.tl[s["id"]]
            self.wait_until(tl["start"])
            self.cur_end = tl["end"]
            self.reset_camera(0.25)
            getattr(self, "c_" + s["type"])(s, tl)
            drift = self.time - tl["end"]
            if drift > 0.08:
                print(f"  WARNING: {s['id']} overran its audio by {drift:.2f}s", flush=True)
            self.wait_until(tl["end"])
        self.wait(0.4)

    # ---------------------------------------------------------------- timing
    def wait_until(self, t):
        remaining = t - self.time
        if remaining >= 1 / FPS:
            self.wait(remaining)

    def P(self, *anims, rt=0.5, rate=None):
        left = self.cur_end - self.time
        rt = max(1 / FPS, min(rt, left if left > 1 / FPS else rt))
        kw = {"run_time": rt}
        if rate:
            kw["rate_func"] = rate
        self.play(*anims, **kw)

    def at(self, t):
        self.wait_until(t)

    # --------------------------------------------------------------- ambient
    def ambient(self, mob, kind, **kw):
        self._amb.append({"m": mob, "kind": kind, "last": 0.0, **kw})
        return mob

    def forget(self, *mobs):
        ids = {id(m) for m in mobs}
        self._amb = [a for a in self._amb if id(a["m"]) not in ids and id(a.get("target")) not in ids]

    def _tick(self, dt):
        if dt <= 0:
            return
        self._clock += dt
        t = self._clock
        for a in self._amb:
            m, k = a["m"], a["kind"]
            if k == "bob":
                off = a["amp"] * math.sin(t * a["freq"] + a["ph"])
                m.shift(UP * (off - a["last"]))
                a["last"] = off
            elif k == "sway":
                off = a["amp"] * math.sin(t * a["freq"] + a["ph"])
                m.shift(RIGHT * (off - a["last"]))
                a["last"] = off
            elif k == "drift":
                m.shift(RIGHT * a["speed"] * dt)
                if m.get_center()[0] > a["wrap"]:
                    m.shift(LEFT * 2 * a["wrap"])
            elif k == "pulse":
                s = 1 + a["amp"] * math.sin(t * a["freq"] + a["ph"])
                m.scale(s / (a["last"] or 1.0))
                a["last"] = s
            elif k == "spin":
                m.rotate(a["speed"] * dt)
            elif k == "follow":  # soft ground shadow sits under its character's feet
                tg = a["target"]
                m.move_to([tg.get_center()[0], tg.get_bottom()[1] - 0.06, 0])

    # ------------------------------------------------------------ primitives
    def img(self, key, height=None, width=None) -> ImageMobject:
        path = self.build / self.manifest[key]
        m = ImageMobject(str(path))
        if height is not None:
            m.set_height(height)
        if width is not None:
            m.set_width(width)
        return m

    @staticmethod
    def wrap(s, limit=16):
        """Break text into lines of about `limit` characters at spaces (keeps text large on phones)."""
        s = str(s)
        if len(s) <= limit or " " not in s:
            return s
        lines, cur = [], ""
        for w in s.split():
            if cur and len(cur) + 1 + len(w) > limit:
                lines.append(cur)
                cur = w
            else:
                cur = (cur + " " + w).strip()
        lines.append(cur)
        return "\n".join(lines)

    def T(self, s, size=64, color=INK, bold=True, max_w=7.2):
        kw = {"line_spacing": 1.15} if "\n" in str(s) else {}      # Malayalam glyphs are tall
        t = Text(str(s), font=FONT_B if bold else FONT_R, font_size=size, color=color, **kw)
        if t.width > max_w:
            t.scale_to_fit_width(max_w)
        return t

    def card(self, w, h, fill=WHITE, stroke=None, r=0.5, shadow=True, sw=0):
        rr = RoundedRectangle(width=w, height=h, corner_radius=min(r, h / 2 - 0.01), fill_color=fill, fill_opacity=1,
                              stroke_color=stroke or fill, stroke_width=sw)
        if not shadow:
            return rr
        sh = RoundedRectangle(width=w, height=h, corner_radius=min(r, h / 2 - 0.01), fill_color="#7A5C4A",
                              fill_opacity=0.18, stroke_width=0).shift(DOWN * 0.14)
        return VGroup(sh, rr)

    def text_card(self, s, size=70, fill=WHITE, color=INK, pad=(0.9, 0.6), max_w=7.0, min_w=0.0):
        t = self.T(s, size, color, max_w=max_w - pad[0])
        w = max(t.width + pad[0], min_w)
        c = self.card(w, t.height + pad[1] + 0.25, fill=fill)
        t.move_to(c[1].get_center())
        return VGroup(c, t)

    def star_vm(self, r, color, op=1.0):
        return Polygon(*[(x / 100 * r, -y / 100 * r, 0) for x, y in art.star_pts(0, 0, 100, 45)],
                       fill_color=color, fill_opacity=op, stroke_width=0)

    def heart_vm(self, size, color, op=1.0):
        pts = [(x / 100 * size, -(y) / 100 * size, 0) for x, y in art.heart_pts(0, 0, 100)]
        return Polygon(*pts, fill_color=color, fill_opacity=op, stroke_width=0)

    def add_content(self, *mobs):
        self.content.extend(mobs)
        return mobs[0] if len(mobs) == 1 else mobs

    def fit_char(self, m, n_on_stage=1):
        maxh = {1: 5.0, 2: 4.2, 3: 3.4}.get(n_on_stage, 3.4)
        maxw = {1: 5.0, 2: 3.7, 3: 2.8}.get(n_on_stage, 2.8)
        s = min(maxh / m.height, maxw / m.width)
        m.scale(s)
        return m

    # ----------------------------------------------------------------- brand
    def build_brand(self):
        t = self.T(CFG["brand"]["page_name"], 30, INK, max_w=3.6)
        pill = self.card(t.width + 0.9, 0.62, fill=WHITE, r=0.3, shadow=False)
        star = self.star_vm(0.2, PAL["yellow"]).next_to(t, LEFT, buff=0.12)
        grp = VGroup(pill, star, t).move_to(UP * 5.0)
        t.move_to(pill.get_center() + RIGHT * 0.15)
        star.next_to(t, LEFT, buff=0.14)
        pill.set_fill(WHITE, 0.82)
        grp.set_z_index(60)
        self.add(grp)
        self.brand = grp

    # ------------------------------------------------------------ background
    def ensure_background(self, name, style="fade", rt=0.7):
        if self.bg_name == name:
            return
        old = list(self.bg_mobs)
        _, mobs = self.make_background(name)
        self.bg_name = name
        self.bg_mobs = mobs
        if not old:
            self.add(*[m for m, _ in mobs])
            return
        for m, _ in mobs:                      # draw the new layers just above the old ones
            m.set_z_index(m.z_index + 0.5)
        if style == "slide":
            for m, _ in mobs:
                m.shift(RIGHT * 9)
            self.add(*[m for m, _ in mobs])
            self.P(*[m.animate.shift(LEFT * 9) for m, _ in mobs], *[m.animate.shift(LEFT * 9) for m, _ in old], rt=rt, rate=smooth)
        else:
            self.P(*[FadeIn(m) for m, _ in mobs], rt=rt)
        self.forget(*[m for m, _ in old])
        self.remove(*[m for m, _ in old])

    def make_background(self, name):
        spec = BACKGROUNDS[name]
        mobs = []
        sky = self.img(spec["sky"], height=16.0)
        sky.set_z_index(-30)
        mobs.append((sky, 0.0))
        for key, bottom, depth in spec["layers"]:
            lay = self.img(key, width=12.6)
            lay.move_to([0, bottom + lay.height / 2, 0])
            lay.set_z_index(-25 + depth * 3)
            self.ambient(lay, "sway", amp=0.12 * depth, freq=0.5, ph=depth)
            mobs.append((lay, depth))
        if spec.get("sun"):
            sun = self.img("sun", height=2.6).move_to([2.5, 4.0, 0]).set_z_index(-28)
            self.ambient(sun, "pulse", amp=0.03, freq=1.2, ph=0)
            mobs.append((sun, 0.0))
        for i in range(spec.get("clouds", 0)):
            c = self.img("cloud", width=2.8 + 0.7 * (i % 2)).move_to([-4 + i * 4.2, 3.0 + (i % 2) * 1.5 - i * 0.2, 0])
            c.set_z_index(-27)
            self.ambient(c, "drift", speed=0.25 + 0.1 * i, wrap=6.5)
            mobs.append((c, 0.0))
        for i in range(spec.get("bubbles", 0)):
            r = self.rng.uniform(0.15, 0.45)
            b = Circle(radius=r, fill_color=self.rng.choice(CONFETTI), fill_opacity=0.28, stroke_width=0)
            b.move_to([self.rng.uniform(-4, 4), self.rng.uniform(-6, 6), 0]).set_z_index(-26)
            self.ambient(b, "bob", amp=self.rng.uniform(0.25, 0.6), freq=self.rng.uniform(0.5, 1.2), ph=self.rng.uniform(0, 6))
            self.ambient(b, "sway", amp=self.rng.uniform(0.1, 0.3), freq=self.rng.uniform(0.3, 0.8), ph=self.rng.uniform(0, 6))
            mobs.append((b, 0.0))
        return None, mobs

    # ---------------------------------------------------------------- camera
    def world_mobs(self):
        out = [(m, d) for m, d in self.bg_mobs if d > 0]
        out += [(m, 1.0) for m in list(self.stage.values()) + list(self.shadows.values()) + self.props]
        return out

    def cam(self, scale=1.0, dx=0.0, rt=1.0):
        cs = self.cam_state
        rel = scale / cs["scale"]
        ddx = dx - cs["dx"]
        anims = []
        for m, d in self.world_mobs():
            a = m.animate.scale(rel, about_point=ORIGIN)
            if abs(ddx) > 1e-6:
                a = a.shift(RIGHT * ddx * d)
            anims.append(a)
        sky = [m for m, d in self.bg_mobs if d == 0 and isinstance(m, ImageMobject)]
        cs["scale"], cs["dx"] = scale, dx
        if anims:
            self.P(*anims, rt=rt, rate=smooth)

    def reset_camera(self, rt=0.25):
        if abs(self.cam_state["scale"] - 1) > 1e-6 or abs(self.cam_state["dx"]) > 1e-6:
            self.cam(1.0, 0.0, rt)

    # ----------------------------------------------------------- content mgmt
    def clear_content(self, rt=0.3, keep_stage=False, keep_props=False):
        mobs = list(self.content)
        kept_props = list(self.props) if keep_props else []
        if not keep_stage:
            mobs += list(self.stage.values()) + list(self.shadows.values()) + [p for p in self.props if p not in kept_props]
        if mobs:
            self.play(*[FadeOut(m) for m in mobs], run_time=rt)
            self.forget(*mobs)
            self.remove(*mobs)
        self.content = []
        if not keep_stage:
            self.stage, self.shadows, self.props, self.lanes = {}, {}, kept_props, {}

    def pop_in(self, m, rt=0.55, scale=0.45, shift=ORIGIN):
        return FadeIn(m, scale=scale, shift=shift, rate_func=ease_back, run_time=rt)

    # ------------------------------------------------------------------ stage
    def place_char(self, asset, x, n_on_stage=1, key=None, lane=0):
        """lane 0 = front, lane 1 = back (higher, slightly smaller, drawn behind).
        Lanes let two characters share an x position (e.g. a race) without overlapping."""
        m = self.img(key or asset)
        self.fit_char(m, n_on_stage)
        ground = GROUND + LANE_LIFT * lane
        if lane:
            m.scale(LANE_SCALE)
        m.move_to([x, ground + m.height / 2, 0]).set_z_index(6 - lane * 2)
        sh = Ellipse(width=m.width * 0.8, height=0.34, fill_color="#5B4636", fill_opacity=0.22, stroke_width=0)
        sh.move_to([x, ground - 0.1, 0]).set_z_index(2 - lane)
        self.ambient(m, "bob", amp=0.05, freq=2.2, ph=self.rng.uniform(0, 6))
        self.ambient(sh, "follow", target=m, w=m.width * 0.8)
        self.lanes[asset] = lane
        return m, sh

    def free_lane(self, x, exclude=()):
        """Back lane if another on-stage character is within 1.8 units of x."""
        for a, m in self.stage.items():
            if a not in exclude and abs(m.get_center()[0] - x) < 1.8 and self.lanes.get(a, 0) == 0:
                return 1
        return 0

    def stage_xs(self, n):
        return {1: [0.0], 2: [-2.0, 2.0], 3: [-2.7, 0.0, 2.7]}[n]

    def set_stage(self, assets, rt=0.8, positions=None):
        n = len(assets)
        anims = []
        xs = [POS_X[p] for p in positions] if positions else self.stage_xs(n)
        for i, (a, x) in enumerate(zip(assets, xs)):
            lane = 1 if any(abs(x - px) < 1.8 for px in xs[:i]) else 0
            m, sh = self.place_char(a.split(":")[0], x, n, key=a, lane=lane)
            self.stage[a.split(":")[0]] = m
            self.shadows[a.split(":")[0]] = sh
            side = LEFT if x <= 0 else RIGHT
            self.add(sh)
            anims.append(FadeIn(m, shift=side * 2.2 + DOWN * 0.0, scale=0.9, rate_func=ease_back, run_time=rt))
        self.add(*self.shadows.values())
        return anims

    def add_props(self, props):
        anims = []
        for p in props or []:
            m = self.img(p["asset"], height=3.2 * p.get("scale", 1.0))
            m.move_to([p.get("x", 3.0), GROUND + m.height / 2 - 0.05, 0]).set_z_index(3)
            self.props.append(m)
            anims.append(FadeIn(m, shift=UP * 0.5, scale=0.8, run_time=0.6))
        return anims

    def caption(self, s, y=3.6, size=64):
        c = self.text_card(self.wrap(s, 18), size, fill=WHITE, max_w=7.4)
        c.move_to([0, y, 0]).set_z_index(30)
        self.add_content(c)
        return c

    # ============================================================ BRANDING
    def c_kids_hook(self, s, tl):
        self.clear_content()
        self.ensure_background("pastel")
        title = self.text_card(s["title"], 92, fill=WHITE, max_w=7.6, pad=(1.1, 0.8)).move_to(UP * 2.9).set_z_index(12)
        hero = self.img(s.get("hero", "star_badge"), height=3.8).move_to(DOWN * 1.9).set_z_index(10)
        stars = []
        # decorative stars only in the side margins so they never cover text or the hero
        for i in range(7):
            st = self.star_vm(self.rng.uniform(0.18, 0.35), self.rng.choice(CONFETTI), 0.9)
            side = -1 if i % 2 else 1
            st.move_to([side * self.rng.uniform(3.4, 4.0), self.rng.uniform(-4.0, 4.0), 0]).set_z_index(4)
            self.ambient(st, "pulse", amp=0.25, freq=self.rng.uniform(2, 4), ph=self.rng.uniform(0, 6))
            self.ambient(st, "spin", speed=self.rng.uniform(-0.6, 0.6))
            stars.append(st)
        self.add_content(title, hero, *stars)
        self.P(self.pop_in(title, 0.6), *[FadeIn(st, scale=0.2) for st in stars], rt=0.6)
        self.ambient(hero, "bob", amp=0.12, freq=2.4, ph=0)
        anims = [self.pop_in(hero, 0.6, 0.3)]
        if s.get("subtitle"):
            sub = self.text_card(s["subtitle"], 52, fill=PAL["peach"], max_w=7.0, pad=(0.8, 0.4)).move_to(UP * 0.55).set_z_index(10)
            self.add_content(sub)
            anims.append(FadeIn(sub, shift=UP * 0.6, run_time=0.6))
        self.P(*anims, rt=0.6)
        self.ambient(title, "pulse", amp=0.02, freq=2.0, ph=0)

    def c_kids_outro(self, s, tl):
        self.clear_content()
        self.ensure_background("pastel")
        badge = self.img("star_badge", height=3.4).move_to(UP * 2.9).set_z_index(10)
        name = self.text_card(CFG["brand"]["page_name"], 84, fill=WHITE, max_w=7.6, pad=(1.0, 0.7)).move_to(UP * 0.3).set_z_index(10)
        msg = self.text_card(s.get("message", CFG["brand"]["outro_message"]), 50, fill=PAL["pink"], color=WHITE,
                             max_w=7.4, pad=(0.8, 0.45)).move_to(DOWN * 1.7).set_z_index(10)
        hearts = []
        for i in range(6):
            h = self.heart_vm(self.rng.uniform(0.3, 0.55), self.rng.choice([PAL["pink"], PAL["coral"], PAL["lilac"]]), 0.9)
            h.move_to([self.rng.uniform(-3.6, 3.6), self.rng.uniform(-4.2, -1.0), 0]).set_z_index(4)
            self.ambient(h, "bob", amp=0.35, freq=self.rng.uniform(1.0, 2.0), ph=self.rng.uniform(0, 6))
            hearts.append(h)
        self.add_content(badge, name, msg, *hearts)
        self.P(self.pop_in(badge, 0.6, 0.3), *[FadeIn(h, scale=0.2) for h in hearts], rt=0.6)
        self.ambient(badge, "bob", amp=0.14, freq=2.4, ph=0)
        self.P(self.pop_in(name, 0.55), rt=0.55)
        self.P(FadeIn(msg, shift=UP * 0.6), rt=0.55)
        self.ambient(msg, "pulse", amp=0.03, freq=3.0, ph=0)

    # ========================================================= STORYTELLING
    def c_story_intro(self, s, tl):
        self.clear_content()
        self.ensure_background(s["background"])
        title = self.text_card(s["title"], 88, fill=WHITE, max_w=7.6, pad=(1.0, 0.7)).move_to(UP * 3.5).set_z_index(30)
        self.add_content(title)
        prop_anims = self.add_props(s.get("props"))
        char_anims = self.set_stage(s["characters"], 0.9, s.get("positions"))
        self.P(self.pop_in(title, 0.6), *char_anims, *prop_anims, rt=0.9)
        self.cam(1.05, 0.0, max(0.5, self.cur_end - self.time - 0.6))
        # the title belongs to the opening only; clear it so later scenes have room for bubbles
        self.wait_until(self.cur_end - 0.4)
        self.play(FadeOut(title, shift=UP * 0.5), run_time=0.35)
        self.remove(title)
        self.content.remove(title)

    def c_story_scene(self, s, tl):
        new_bg = s.get("background") and s["background"] != self.bg_name
        if new_bg:
            self.ensure_background(s["background"], "fade")
        # props (e.g. the finish flag) belong to the place, so keep them unless the place changes
        self.clear_content(keep_props=not new_bg)
        cap_anims = []
        if s.get("caption"):
            c = self.caption(s["caption"])
            cap_anims.append(self.pop_in(c, 0.5))
        anims = self.set_stage(s["characters"], 0.8, s.get("positions"))
        self.P(*anims, *cap_anims, rt=0.8)
        mode = s.get("camera", "push")
        left = max(0.5, self.cur_end - self.time - 0.15)
        if mode == "push":
            self.cam(1.07, 0.0, left)
        elif mode == "pan":
            self.cam(1.04, -0.5, left)

    def c_character_enter(self, s, tl):
        a = s["asset"].split(":")[0]
        if a in self.stage:
            return
        n = len(self.stage) + 1
        pos = POS_X[s["position"]]
        lane = self.free_lane(pos)
        m, sh = self.place_char(a, pos, n, key=s["asset"], lane=lane)
        if "scale" in s:
            m.scale(s["scale"])
            m.move_to([pos, GROUND + LANE_LIFT * lane + m.height / 2, 0])
        side = {"left": LEFT * 5, "right": RIGHT * 5, "top": UP * 6}[s.get("from", "left" if pos <= 0 else "right")]
        self.stage[a], self.shadows[a] = m, sh
        self.add(sh)
        self.P(FadeIn(m, shift=side, rate_func=ease_back, run_time=0.9), FadeIn(sh, run_time=0.9), rt=0.9)

    def move_anim(self, m, x1, style, rt):
        x0, y0 = m.get_center()[0], m.get_center()[1]
        hops, h = {"hop": (5, 0.5), "run": (9, 0.45), "slow_walk": (7, 0.1), "slide": (0, 0.0)}[style]

        def f(mob, a):
            e = smooth(a) if style == "slide" else a
            y = y0 + (h * abs(math.sin(a * math.pi * hops)) if hops else 0)
            mob.move_to([x0 + (x1 - x0) * e, y, 0])
        return UpdateFromAlphaFunc(m, f, run_time=rt, rate_func=linear if style != "slide" else linear)

    def c_character_move(self, s, tl):
        a = s["asset"].split(":")[0]
        m = self.stage[a]
        style = s.get("style", "hop")
        x1 = POS_X[s["to"]]
        # travel for most of the narration so the motion is visible while it is described
        rt = max(0.8, (tl["speech_end"] - self.time) * (0.95 if style == "slow_walk" else 0.6))
        self.P(self.move_anim(m, x1, style, rt), rt=rt)

    def c_character_dialogue(self, s, tl):
        a = s["asset"].split(":")[0]
        m = self.stage[a]
        t = self.T(self.wrap(s["text"], 16), 60, INK, max_w=6.4)
        bubble = self.card(t.width + 0.9, t.height + 0.8, fill=WHITE, stroke=INK, r=0.5, sw=5)
        # keep the whole bubble on screen: frame half-width 4.5 minus a 0.35 margin
        limit = max(0.0, 4.15 - bubble.width / 2)
        cx = m.get_center()[0]
        x = max(-limit, min(limit, cx))
        y = min(3.6, m.get_top()[1] + 1.0)
        tail = Polygon([-0.25, 0, 0], [0.25, 0, 0], [0.0, -0.45, 0], fill_color=WHITE, fill_opacity=1, stroke_color=INK, stroke_width=5)
        # tail points at the speaker even when the bubble is clamped
        tail.move_to([max(x - bubble.width / 2 + 0.5, min(x + bubble.width / 2 - 0.5, cx)), y - bubble.height / 2 - 0.15, 0])
        bubble.move_to([x, y, 0])
        t.move_to(bubble[1].get_center())
        grp = VGroup(bubble, tail, t).set_z_index(40)
        self.add(grp)
        self.P(FadeIn(grp, scale=0.5, rate_func=ease_back, run_time=0.5), rt=0.5)
        self.wait_until(tl["end"] - 0.35)
        self.play(FadeOut(grp), run_time=0.3)
        self.remove(grp)

    def c_environment_transition(self, s, tl):
        self.ensure_background(s["background"], s.get("style", "fade"), 0.9)
        anims = self.add_props(s.get("props"))
        if anims:
            self.P(*anims, rt=0.6)

    def c_emotion_reveal(self, s, tl):
        a = s["asset"].split(":")[0]
        old = self.stage[a]
        new = self.img(f"{a}:{s['emotion']}")
        new.set_height(old.height).move_to(old.get_center()).set_z_index(5)
        self.ambient(new, "bob", amp=0.05, freq=2.2, ph=1.0)
        for amb in self._amb:               # shadow now follows the new image
            if amb.get("target") is old:
                amb["target"] = new
        self._amb = [amb for amb in self._amb if amb["m"] is not old]
        self.stage[a] = new
        self.add(new)
        self.P(FadeOut(old, run_time=0.3), FadeIn(new, scale=1.08, run_time=0.3), rt=0.3)
        top, cx = new.get_top(), new.get_center()[0]
        emo = s["emotion"]
        fx = []
        if emo == "sleepy":
            for i in range(3):
                z = self.T("Z", 56 + i * 18, PAL["lilac"], max_w=1.5).move_to([cx + 0.7 + i * 0.35, top[1] - 0.6, 0]).set_z_index(30)
                fx.append((z, UP * (1.4 + i * 0.3) + RIGHT * 0.5, i * 0.45))
            self.run_fx(fx, tl)
        elif emo == "sad":
            for i, dx in enumerate((-0.6, 0.6)):
                d = Ellipse(width=0.22, height=0.34, fill_color=PAL["sky"], fill_opacity=0.95, stroke_width=0)
                d.move_to([cx + dx, new.get_center()[1] + 0.9, 0]).set_z_index(30)
                fx.append((d, DOWN * 1.6, i * 0.3))
                fx.append((d.copy().shift(RIGHT * 0.05), DOWN * 1.6, 0.9 + i * 0.3))
            self.run_fx(fx, tl)
        elif emo == "surprised":
            ex = self.T("!", 140, PAL["coral"], max_w=1.2).move_to([cx + 1.4, top[1] + 0.2, 0]).set_z_index(30)
            self.add(ex)
            self.P(FadeIn(ex, scale=0.3, rate_func=ease_back), rt=0.4)
            self.wait_until(tl["end"] - 0.3)
            self.play(FadeOut(ex), run_time=0.25)
            self.remove(ex)
        else:
            for i in range(4):
                h = self.heart_vm(0.35, PAL["pink"]).move_to([cx + (i - 1.5) * 0.7, top[1] - 0.2, 0]).set_z_index(30)
                fx.append((h, UP * 1.8, i * 0.3))
            self.run_fx(fx, tl)

    def run_fx(self, fx, tl, dur=1.6):
        """Rising/falling effect particles that loop gently until the scene ends."""
        for mob, vec, delay in fx:
            mob.save_state()
        group = [m for m, _, _ in fx]
        t_end = tl["end"] - 0.25
        n = 0
        while self.time < t_end - 0.4 and n < 4:
            self.add(*group)
            for m in group:
                m.restore()
            anims = [m.animate.shift(v).set_opacity(0) if not isinstance(m, ImageMobject) else m.animate.shift(v)
                     for m, v, _ in fx]
            self.play(LaggedStart(*anims, lag_ratio=0.25), run_time=min(dur + 0.4, max(0.4, t_end - self.time)))
            self.remove(*group)
            n += 1

    def c_moral_message(self, s, tl):
        self.clear_content(keep_stage=False)
        self.ensure_background(self.bg_name or "pastel")
        badge = self.img(s.get("asset", "star_badge"), height=2.8).move_to(UP * 3.0).set_z_index(10)
        # wrap into short lines (about 18 characters) so the text stays large on a phone
        lines, cur = [], ""
        for w in s["text"].split():
            if cur and len(cur) + 1 + len(w) > 18:
                lines.append(cur)
                cur = w
            else:
                cur = (cur + " " + w).strip()
        lines.append(cur)
        txt = Text("\n".join(lines), font=FONT_B, font_size=72, color=INK, line_spacing=0.9)
        if txt.width > 6.8:
            txt.scale_to_fit_width(6.8)
        card = VGroup(self.card(txt.width + 1.0, txt.height + 1.0, fill=WHITE), txt)
        txt.move_to(card[0][1].get_center())
        card.move_to(DOWN * 0.9).set_z_index(10)
        spark = []
        for i in range(8):
            ang = i * math.tau / 8
            st = self.star_vm(0.22, PAL["yellow"]).move_to([2.6 * math.cos(ang), 2.8 + 2.3 * math.sin(ang), 0]).set_z_index(6)
            self.ambient(st, "pulse", amp=0.3, freq=3.0, ph=i)
            spark.append(st)
        self.add_content(badge, card, *spark)
        self.P(self.pop_in(badge, 0.6, 0.2), *[FadeIn(st, scale=0.1) for st in spark], rt=0.7)
        self.ambient(badge, "bob", amp=0.12, freq=2.2, ph=0)
        self.P(FadeIn(card, shift=UP * 0.8, run_time=0.7), rt=0.7)

    # ============================================================== LEARNING
    def learn_bg(self):
        self.clear_content()
        self.ensure_background("pastel")

    def c_letter_reveal(self, s, tl):
        self.learn_bg()
        col = s.get("color", PAL["coral"])
        card = self.card(6.4, 5.4, fill=WHITE, r=0.8).move_to(UP * 2.2).set_z_index(10)
        letter = self.T(s["letter"], 330, col, max_w=4.6).move_to(card[1].get_center() + DOWN * 0.05).set_z_index(11)
        pic = self.img(s["asset"], height=3.4).move_to(DOWN * 2.5).set_z_index(10)
        self.add_content(card, letter, pic)
        self.P(self.pop_in(card, 0.5, 0.6), rt=0.5)
        outline = letter.copy().set_fill(opacity=0).set_stroke(col, 5)
        self.play(DrawBorderThenFill(letter, run_time=min(1.4, max(0.6, (tl["speech_end"] - self.time) * 0.4))))
        self.ambient(letter, "pulse", amp=0.03, freq=3.0, ph=0)
        self.P(self.pop_in(pic, 0.6, 0.3), rt=0.6)
        self.ambient(pic, "bob", amp=0.1, freq=2.2, ph=0)

    def split_highlight(self, word, hl, size, base=INK, color=PAL["coral"], max_w=6.4):
        """Single Text object (so shaping stays correct) with the first letter(s) coloured by Pango."""
        kw = {"t2c": {hl: color}} if hl and word.startswith(hl) else {}
        t = Text(word, font=FONT_B, font_size=size, color=base, **kw)
        if t.width > max_w:
            t.scale_to_fit_width(max_w)
        return VGroup(t)

    def c_word_reveal(self, s, tl):
        self.learn_bg()
        word = s["word"]
        hl = s.get("highlight", word[:1] if self.sb["category"] == "malayalam_alphabet" else "")
        g = self.split_highlight(word, hl, 140)
        card = self.card(max(5.4, g.width + 1.2), g.height + 1.2, fill=WHITE, r=0.8).move_to(UP * 2.6).set_z_index(10)
        g.move_to(card[1].get_center()).set_z_index(11)
        mobs = [card, g]
        anims = [self.pop_in(card, 0.5, 0.6), FadeIn(g, shift=UP * 0.4, run_time=0.6)]
        if s.get("asset"):
            pic = self.img(s["asset"], height=3.8).move_to(DOWN * 2.3).set_z_index(10)
            mobs.append(pic)
            anims.append(self.pop_in(pic, 0.6, 0.3))
            self.ambient(pic, "bob", amp=0.1, freq=2.2, ph=0)
        self.add_content(*mobs)
        self.P(*anims, rt=0.7)
        self.P(g.animate.scale(1.1), rt=0.35, rate=rate_functions.there_and_back)

    def c_object_reveal(self, s, tl):
        self.learn_bg()
        pic = self.img(s["asset"], height=5.4)
        if pic.width > 6.6:
            pic.scale_to_fit_width(6.6)
        pic.move_to(UP * 0.8).set_z_index(10)
        mobs = [pic]
        anims = [self.pop_in(pic, 0.7, 0.3)]
        if s.get("label"):
            lab = self.text_card(s["label"], 88, fill=WHITE, max_w=7.2, pad=(1.0, 0.7)).move_to(DOWN * 3.2).set_z_index(10)
            mobs.append(lab)
            anims.append(FadeIn(lab, shift=UP * 0.6, run_time=0.7))
        self.add_content(*mobs)
        self.ambient(pic, "bob", amp=0.14, freq=2.2, ph=0)
        self.P(*anims, rt=0.7)
        for i in range(6):
            # sparkles on the upper half of a ring around the picture: never over a face and
            # never over the word card below it (drawn behind the card as well)
            ang = math.radians(10 + i * 32)
            rx = min(3.9, pic.width / 2 + 0.5)
            ry = pic.height / 2 + 0.45
            st = self.star_vm(self.rng.uniform(0.15, 0.3), PAL["yellow"]).move_to(
                pic.get_center() + np.array([rx * math.cos(ang), ry * math.sin(ang), 0])).set_z_index(9)
            self.ambient(st, "pulse", amp=0.35, freq=self.rng.uniform(3, 5), ph=i)
            self.add_content(st)
            self.add(st)

    def c_object_counting(self, s, tl):
        self.learn_bg()
        n = s["count"]
        labels = s.get("labels") or [str(i + 1) for i in range(n)]
        cols = 3 if n > 4 else 2 if n > 1 else 1
        if n == 5:
            layout = [(-2.3, 2.4), (0.0, 2.4), (2.3, 2.4), (-1.15, -0.4), (1.15, -0.4)]
            size = 2.6
        else:
            rows = math.ceil(n / cols)
            size = min(2.3, 5.2 / rows)
            layout = [((c - (min(cols, n - r * cols) - 1) / 2) * 2.2, 2.3 - r * (size + 0.4)) for r in range(rows) for c in range(min(cols, n - r * cols))]
        objs, badges = [], []
        for i, (x, y) in enumerate(layout):
            m = self.img(s["asset"], height=size)
            m.move_to([x, y, 0]).set_z_index(10)
            # badges always show the digit: a word like "ഒന്ന്" is unreadable at badge size
            b = VGroup(Circle(radius=0.38, fill_color=PAL["yellow"], fill_opacity=1, stroke_color=WHITE, stroke_width=4),
                       self.T(str(i + 1), 44, INK, max_w=0.6))
            b[1].move_to(b[0])
            b.move_to(m.get_corner(UP + RIGHT) + LEFT * 0.12 + DOWN * 0.12).set_z_index(15)
            objs.append(m)
            badges.append(b)
        self.add_content(*objs, *badges)
        beats = tl["beats"] or [tl["speech_start"] + i * 0.7 for i in range(n)]
        big = None
        for i in range(n):
            self.wait_until(beats[i] - 0.06)
            gap = (beats[i + 1] - beats[i]) if i + 1 < n else 0.6
            rt = max(0.25, min(0.4, gap - 0.08))
            num = self.T(labels[min(i, len(labels) - 1)], 200, PAL["coral"], max_w=2.4).move_to(DOWN * 3.5).set_z_index(20)
            if big is not None:          # swap numerals cleanly so two digits never overlap
                self.remove(big)
                self.forget(big)
            anims = [FadeIn(objs[i], scale=0.3, shift=DOWN * 0.8, rate_func=ease_back), FadeIn(badges[i], scale=0.2),
                     FadeIn(num, scale=0.4, rate_func=ease_back)]
            self.play(*anims, run_time=rt)
            big = num
            self.add_content(num)
            self.ambient(objs[i], "bob", amp=0.06, freq=2.4, ph=i)
        self.big_num = big

    def c_number_reveal(self, s, tl):
        self.learn_bg()
        circle = Circle(radius=2.4, fill_color=PAL["sky"], fill_opacity=1, stroke_color=WHITE, stroke_width=14).move_to(UP * 1.7).set_z_index(10)
        num = self.T(str(s["number"]), 420, WHITE, max_w=3.2).move_to(circle).set_z_index(11)
        word = self.text_card(s["word"], 110, fill=WHITE, max_w=7.0, pad=(1.0, 0.7)).move_to(DOWN * 1.9).set_z_index(10)
        self.add_content(circle, num, word)
        self.P(FadeIn(circle, scale=0.2, rate_func=ease_back), FadeIn(num, scale=0.4, rate_func=ease_back), rt=0.7)
        self.P(FadeIn(word, shift=UP * 0.6), rt=0.5)
        self.ambient(circle, "pulse", amp=0.025, freq=3.0, ph=0)
        if s.get("asset"):
            for i in range(3):
                m = self.img(s["asset"], height=1.5).move_to([(i - 1) * 2.0, -4.0 + 0.0, 0]).set_z_index(10)
                self.add_content(m)
                self.ambient(m, "bob", amp=0.08, freq=2.4, ph=i)
                self.play(FadeIn(m, scale=0.3, rate_func=ease_back), run_time=0.25)

    def c_color_reveal(self, s, tl):
        self.learn_bg()
        splash = Circle(radius=0.1, fill_color=s["color"], fill_opacity=1, stroke_width=0).move_to(UP * 1.6).set_z_index(8)
        self.add_content(splash)
        self.P(splash.animate.scale(36), rt=0.9, rate=ease_back)
        name = self.text_card(s["name"], 120, fill=WHITE, max_w=7.0, pad=(1.0, 0.7)).move_to(DOWN * 2.9).set_z_index(12)
        self.add_content(name)
        anims = [FadeIn(name, shift=UP * 0.6)]
        if s.get("asset"):
            pic = self.img(s["asset"], height=4.2).move_to(UP * 1.8).set_z_index(12)
            self.add_content(pic)
            anims.append(self.pop_in(pic, 0.6, 0.3))
            self.ambient(pic, "bob", amp=0.12, freq=2.2, ph=0)
        self.P(*anims, rt=0.6)

    def shape_vm(self, shape, color):
        kw = dict(fill_color=color, fill_opacity=0.95, stroke_color=WHITE, stroke_width=12)
        if shape == "circle":
            return Circle(radius=2.1, **kw)
        if shape == "square":
            return Square(side_length=3.8, **kw)
        if shape == "rectangle":
            return Rectangle(width=5.2, height=3.0, **kw)
        if shape == "triangle":
            return Triangle(**kw).scale_to_fit_width(4.6)
        if shape == "star":
            return Polygon(*[(x / 100 * 2.3, -y / 100 * 2.3, 0) for x, y in art.star_pts(0, 0, 100, 45)], **kw)
        return Polygon(*[(x / 100 * 2.5, -y / 100 * 2.5, 0) for x, y in art.heart_pts(0, 0, 100)], **kw)

    def c_shape_reveal(self, s, tl):
        self.learn_bg()
        shp = self.shape_vm(s["shape"], s.get("color", PAL["sky"])).move_to(UP * 1.9).set_z_index(10)
        name = self.text_card(s["name"], 110, fill=WHITE, max_w=7.0, pad=(1.0, 0.7)).move_to(DOWN * 2.8).set_z_index(10)
        self.add_content(shp, name)
        outline = shp.copy().set_fill(opacity=0)
        self.play(Create(outline), run_time=0.8)
        self.add(shp)
        self.play(FadeIn(shp, run_time=0.4), FadeIn(name, shift=UP * 0.6, run_time=0.5))
        self.remove(outline)
        self.ambient(shp, "pulse", amp=0.04, freq=3.0, ph=0)
        self.ambient(shp, "spin", speed=0.0)

    def c_matching_objects(self, s, tl):
        self.learn_bg()
        pairs = s["pairs"]
        ys = {2: [1.8, -1.8], 3: [2.6, 0.0, -2.6]}[len(pairs)]
        lefts, rights = [], []
        for (p, y) in zip(pairs, ys):
            l = self.img(p["left"], height=2.1).move_to([-2.3, y, 0]).set_z_index(10)
            r = self.img(p["right"], height=2.1).move_to([2.3, y, 0]).set_z_index(10)
            lefts.append(l)
            rights.append(r)
        self.add_content(*lefts, *rights)
        self.P(*[self.pop_in(m, 0.5, 0.4) for m in lefts + rights], rt=0.6)
        span = max(0.6, tl["speech_end"] - self.time - 0.3)
        for i, (l, r) in enumerate(zip(lefts, rights)):
            line = Line(l.get_right() + RIGHT * 0.15, r.get_left() + LEFT * 0.15, stroke_color=CONFETTI[i], stroke_width=14).set_z_index(9)
            self.add_content(line)
            self.P(Create(line), rt=min(0.7, span / len(pairs)))
            self.play(l.animate.scale(1.12), r.animate.scale(1.12), run_time=0.2, rate_func=rate_functions.there_and_back)

    def c_object_comparison(self, s, tl):
        self.learn_bg()
        big = s.get("bigger", "left")
        l = self.img(s["left"], height=3.2).move_to([-2.0, 0.6, 0]).set_z_index(10)
        r = self.img(s["right"], height=3.2).move_to([2.0, 0.6, 0]).set_z_index(10)
        ll = self.text_card(s["left_label"], 64, fill=WHITE, max_w=3.6, pad=(0.7, 0.5)).move_to([-2.0, -2.2, 0]).set_z_index(10)
        rl = self.text_card(s["right_label"], 64, fill=WHITE, max_w=3.6, pad=(0.7, 0.5)).move_to([2.0, -2.2, 0]).set_z_index(10)
        self.add_content(l, r, ll, rl)
        self.P(self.pop_in(l, 0.5, 0.4), self.pop_in(r, 0.5, 0.4), FadeIn(ll, shift=UP * 0.4), FadeIn(rl, shift=UP * 0.4), rt=0.6)
        self.wait_until(tl["speech_start"] + (tl["speech_end"] - tl["speech_start"]) * 0.45)
        b, sm = (l, r) if big == "left" else (r, l)
        self.P(b.animate.scale(1.35).shift(UP * 0.5), sm.animate.scale(0.7).shift(DOWN * 0.3), rt=0.7, rate=ease_back)

    # ============================================================ INTERACTIVE
    def silhouette(self, key):
        src = self.build / self.manifest[key]
        dst = src.with_name("sil_" + src.name)
        if not dst.exists():
            im = Image.open(src).convert("RGBA")
            a = np.array(im)
            a[..., :3] = (142, 124, 195)
            Image.fromarray(a).save(dst)
        m = ImageMobject(str(dst))
        return m

    def c_guess_object(self, s, tl):
        self.learn_bg()
        clue = self.text_card(self.wrap(s["clue"], 18), 60, fill=WHITE, max_w=7.4, pad=(0.9, 0.7)).move_to(UP * 3.4).set_z_index(10)
        sil = self.silhouette(s["asset"]).set_height(4.4).move_to(DOWN * 0.3).set_z_index(10)
        q = self.T("?", 260, PAL["coral"], max_w=2.4).move_to(UP * 1.6 + RIGHT * 1.5).set_z_index(20)
        self.add_content(clue, sil, q)
        self.P(self.pop_in(clue, 0.5), FadeIn(sil, scale=0.4, rate_func=ease_back), rt=0.6)
        self.P(FadeIn(q, scale=0.2, rate_func=ease_back), rt=0.4)
        self.ambient(q, "pulse", amp=0.12, freq=4.0, ph=0)
        self.ambient(sil, "bob", amp=0.1, freq=2.0, ph=0)

    def c_multiple_choice(self, s, tl):
        self.learn_bg()
        q = self.text_card(self.wrap(s["question"], 18), 60, fill=WHITE, max_w=7.4, pad=(0.9, 0.7)).move_to(UP * 3.9).set_z_index(10)
        self.add_content(q)
        self.P(self.pop_in(q, 0.5), rt=0.5)
        opts = s["options"]
        ys = {2: [1.5, -1.0], 3: [1.7, -0.5, -2.7]}[len(opts)]
        beats = tl["beats"]
        for i, (o, y) in enumerate(zip(opts, ys)):
            c = self.card(6.4, 1.9, fill=WHITE, r=0.6, stroke=CONFETTI[i], sw=8)
            badge = VGroup(Circle(radius=0.5, fill_color=CONFETTI[i], fill_opacity=1, stroke_width=0), self.T(str(i + 1), 56, WHITE, max_w=0.6))
            badge[1].move_to(badge[0])
            badge.move_to(c[1].get_left() + RIGHT * 0.9)
            txt = self.T(o["text"], 70, INK, max_w=3.4)
            parts = [c, badge, txt]
            if o.get("asset"):
                pic = self.img(o["asset"], height=1.4)
                pic.move_to(c[1].get_right() + LEFT * 1.0)
                txt.move_to(c[1].get_center() + LEFT * 0.4)
                parts.append(pic)
            else:
                txt.move_to(c[1].get_center() + RIGHT * 0.2)
            grp = Group(*parts).move_to([0, y, 0]).set_z_index(10)
            self.add_content(grp)
            if beats and i < len(beats):
                self.wait_until(beats[i] - 0.1)
            self.P(FadeIn(grp, shift=RIGHT * 2, rate_func=ease_back), rt=0.5)

    def c_countdown(self, s, tl):
        self.learn_bg()
        n = s["from"]
        beats = tl["beats"] or [tl["speech_start"] + i * max(0.7, (tl["speech_end"] - tl["speech_start"]) / n) for i in range(n)]
        clock = Circle(radius=2.7, fill_color=WHITE, fill_opacity=1, stroke_color=PAL["sky"], stroke_width=16).move_to(UP * 1.6).set_z_index(10)
        self.add_content(clock)
        self.P(FadeIn(clock, scale=0.3, rate_func=ease_back), rt=0.5)
        prev = None
        for i in range(n):
            self.wait_until(beats[min(i, len(beats) - 1)] - 0.05)
            num = self.T(str(n - i), 400, CONFETTI[i % len(CONFETTI)], max_w=3.0).move_to(clock).set_z_index(11)
            anims = [FadeIn(num, scale=1.6, rate_func=ease_back)]
            if prev is not None:
                anims.append(FadeOut(prev, scale=0.5))
            self.play(*anims, run_time=0.3)
            if prev is not None:
                self.remove(prev)
            prev = num
            self.add_content(num)

    def c_answer_reveal(self, s, tl):
        self.learn_bg()
        rays = VGroup(*[Polygon([0, 0, 0], [6 * math.cos(a - 0.12), 6 * math.sin(a - 0.12), 0], [6 * math.cos(a + 0.12), 6 * math.sin(a + 0.12), 0],
                                fill_color=PAL["yellow"], fill_opacity=0.35, stroke_width=0)
                        for a in [i * math.tau / 12 for i in range(12)]]).move_to(UP * 1.3).set_z_index(5)
        pic = self.img(s["asset"], height=5.0)
        if pic.width > 6.4:
            pic.scale_to_fit_width(6.4)
        pic.move_to(UP * 1.3).set_z_index(10)
        txt = self.text_card(s["text"], 96, fill=WHITE, max_w=7.2, pad=(1.0, 0.7)).move_to(DOWN * 3.3).set_z_index(10)
        self.add_content(rays, pic, txt)
        self.ambient(rays, "spin", speed=0.35)
        self.P(FadeIn(rays), self.pop_in(pic, 0.7, 0.2), rt=0.7)
        self.ambient(pic, "bob", amp=0.12, freq=2.2, ph=0)
        self.P(FadeIn(txt, shift=UP * 0.6), rt=0.5)

    def c_celebration(self, s, tl):
        self.learn_bg()
        badge = self.img("star_badge", height=4.2).move_to(UP * 1.8).set_z_index(10)
        self.add_content(badge)
        anims = [self.pop_in(badge, 0.6, 0.2)]
        if s.get("text"):
            txt = self.text_card(s["text"], 84, fill=WHITE, max_w=7.2, pad=(1.0, 0.7)).move_to(DOWN * 1.9).set_z_index(10)
            self.add_content(txt)
            anims.append(FadeIn(txt, shift=UP * 0.6))
        self.P(*anims, rt=0.6)
        self.ambient(badge, "pulse", amp=0.05, freq=4.0, ph=0)
        pieces = []
        for i in range(44):
            if i % 3 == 0:
                p = Circle(radius=0.11, fill_color=CONFETTI[i % 7], fill_opacity=1, stroke_width=0)
            else:
                p = Rectangle(width=0.2, height=0.34, fill_color=CONFETTI[i % 7], fill_opacity=1, stroke_width=0)
            p.rotate(self.rng.uniform(0, 3)).move_to([self.rng.uniform(-4.4, 4.4), self.rng.uniform(8.6, 12.5), 0]).set_z_index(25)
            pieces.append(p)
        self.add(*pieces)
        self.content.extend(pieces)
        fall = max(1.0, min(3.0, tl["end"] - self.time - 0.1))
        self.play(*[p.animate.shift(DOWN * self.rng.uniform(17, 21) + RIGHT * self.rng.uniform(-1.2, 1.2)).rotate(self.rng.uniform(-6, 6))
                    for p in pieces], run_time=fall, rate_func=linear)
        self.remove(*pieces)
        self.content = [c for c in self.content if c not in pieces]
