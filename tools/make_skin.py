#!/usr/bin/env python3
"""Bathhouse skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

Built the GenLoss / MoodRing way (same geometry, same widgets, same five tabs), in the Thermae-style pedal's colours:
a blue-violet navy enclosure, copper knurled knobs, tan-gold print, a light-cyan name plate between Greek-key columns.

Five tabs (function keys):
  PEDAL   the pedal face as three vertical strips, like the real enclosure: left (MIX, GLIDE, the TAP toggle, the
          TAP/HOLD footswitch), centre (LPF, INT 1, its toggle, the preset toggle), right (REGEN, INT 2, its toggle,
          the BYPASS footswitch). Each strip is one Q-Link bank (a column of four), as on MoodRing and GenLoss.
          To its right the HIDDEN OPTIONS panel (plugin extras), each option under the pedal control it goes with.
  HIDDEN  the same screen; the Q-Links now drive the three hidden columns (one bank each).
  DIPS    the two red dip switch banks, laid out like the pedal's top edge: touch switches, and four Q-Link banks of
          four adjacent switches.
  MIDI    expression, ramp speed, MIDI channel (one Q-Link row), ramping, expression source, preset save, CC chart.
  BENT    the circuit-bent bucket-brigade board (tools/bent_board.py, shared by the family; tools/bent_spec.py).

One layout table drives both the TUI.json and the preview renders, so the previews show exactly the geometry the MPC
gets (text is approximate: the MPC draws labels in Titillium Web).

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--marker-font <path, mock-ups only>]
"""
import argparse
import json
import math
import os
import shutil
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/bath_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Level",
          "Mix", "Glide", "Tap Div", "Hold",
          "LPF", "Int 1", "Int 1 Div", "Preset",
          "Regen", "Int 2", "Int 2 Div", "Engage",
          "Tap",
          "Ramp Speed", "Time", "Clock", "Slowdown",
          "Drive", "BBD Noise", "Stages", "Width",
          "Ramp LPF", "Ramp Regen", "Ramp Glide", "Ramp Int 1", "Ramp Int 2", "Bounce", "Trails", "Mo To Byp",
          "Pol LPF", "Pol Regen", "Pol Glide", "Pol Int 1", "Pol Int 2", "Step", "Modulation", "Sweep",
          "Ramping", "Expression", "Exp Active", "MIDI Ch", "Save Left", "Save Right",
          "Wobble", "Leak", "Whine", "Cross", "Starve", "Skip", "Comp", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
DIV = ["Quarter", "Dot 8th", "Eighth"]
RF = ["Rise", "Fall"]
CHOICES = {"Tap Div": DIV, "Int 1 Div": DIV, "Int 2 Div": DIV, "Preset": ["Left", "Live", "Right"],
           "Clock": ["Free", "MPC"], "Stages": ["4K", "8K", "16K"], "Pol LPF": RF, "Pol Regen": RF, "Pol Glide": RF,
           "Pol Int 1": RF, "Pol Int 2": RF, "Sweep": ["Bottom", "Top"], "Ramping": ["Stop", "Run"],
           "Comp": ["Matched", "Mistrack", "Pumped"]}
BOOLS = ["Hold", "Engage", "Tap", "Slowdown", "Ramp LPF", "Ramp Regen", "Ramp Glide", "Ramp Int 1", "Ramp Int 2",
         "Bounce", "Trails", "Mo To Byp", "Step", "Modulation", "Exp Active", "Save Left", "Save Right", "Bend"]


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette: the pedal's blue-violet navy, copper knobs, tan-gold print, cyan plate
# ------------------------------------------------------------------------------------------------------------------
BODY_HI = (60, 63, 108)       # navy enclosure, lighter at the top
BODY_LO = (38, 40, 76)
BODY_EDGE = (20, 24, 52)
PRINT = (204, 184, 150)       # tan-gold print
PRINT_SOFT = (150, 134, 110)
GOLD_PILL = (196, 170, 120)
COP_HI = (246, 196, 160)      # copper knob
COP = (200, 124, 86)
COP_LO = (112, 62, 40)
POINTER = (44, 26, 22)
PLATE = (140, 208, 228)       # the light-cyan name plate
PLATE_INK = (22, 34, 74)
MEANDER = (150, 206, 230)
HID_BG_TOP, HID_BG_BOT = (34, 36, 70), (16, 17, 38)
HID_LINE = (150, 170, 214)
HID_TEXT = (228, 232, 246)
HID_HI = (86, 96, 156)
DIP_RED = (204, 52, 46)
DIP_RED_HI = (226, 82, 72)
DIP_RED_LO = (150, 30, 30)
RED_LED = (255, 70, 60)
GREEN_LED = (90, 240, 120)
BG_TOP, BG_BOT = (22, 24, 40), (8, 9, 18)
W, HT = 1280, 628
SS = 4

# Geometry: two enclosures side by side, three 204 px strips each (MoodRing's)
FACE_X, HID_X, PANEL_W, STRIP = 10, 658, 612, 204
K1Y, K2Y = 66, 222            # knob centres
KNOB = 92
TOG_Y = 362
PLATE_Y = 471                 # name plate centre
LED_Y = 524
FS_Y = 576
FS = 80
HID_BTN_Y = 560               # bottom row of the hidden panel
RS_Y = 494                    # EXPRESSION knob (hidden, bottom centre)
NAME_DY, PILL_DY = 10, 22     # printed name centre / value pill top, below the knob's bottom edge
VAL_H = 22
INT_SWEEP = 270.0             # INT knobs: the pointer sweep matches the printed interval scale
INT_LABELS = ["-2", "oct+5", "oct", "5th", "4th", "OFF", "4th", "5th", "oct", "oct+5", "+2"]


def cx_of(panel_x, col):
    return panel_x + STRIP // 2 + STRIP * col


def font(path, size):
    return ImageFont.truetype(path, size)


def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def text_width(text, fnt, track):
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    return sum(tmp.textlength(ch, font=fnt) for ch in text) + track * (len(text) - 1)


def rotated_text(text, fnt, fill, track=1.5, pad=4):
    """Text rotated 90 degrees counter-clockwise (reads bottom to top), as an RGBA image."""
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    widths = [tmp.textlength(ch, font=fnt) for ch in text]
    total = int(sum(widths) + track * (len(text) - 1)) + 2 * pad
    asc, desc = fnt.getmetrics()
    im = Image.new("RGBA", (total, asc + desc + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    tracked(d, (pad, pad), text, fnt, fill, track, anchor="lt")
    return im.rotate(90, expand=True, resample=Image.BICUBIC)


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def radial(size, inner, outer, centre=(0.5, 0.5), power=1.0):
    im = Image.new("RGB", (size, size))
    px = im.load()
    cx, cy = centre[0] * size, centre[1] * size
    r = size / 2
    for y in range(size):
        for x in range(size):
            t = min(1.0, math.hypot(x - cx, y - cy) / r) ** power
            px[x, y] = mix(inner, outer, t)
    return im


def linear(w, h, c1, c2, angle_deg=90):
    """Linear gradient; angle 90 = top to bottom, 0 = left to right."""
    im = Image.new("RGB", (w, h))
    px = im.load()
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    proj = [x * dx + y * dy for x, y in ((0, 0), (w, 0), (0, h), (w, h))]
    lo, hi = min(proj), max(proj)
    for y in range(h):
        for x in range(w):
            px[x, y] = mix(c1, c2, (x * dx + y * dy - lo) / (hi - lo))
    return im


def circle_mask(size, r, cx=None, cy=None):
    m = Image.new("L", (size, size), 0)
    cx = size / 2 if cx is None else cx
    cy = size / 2 if cy is None else cy
    ImageDraw.Draw(m).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    return m


# ------------------------------------------------------------------------------------------------------------------
# Hardware pieces
# ------------------------------------------------------------------------------------------------------------------
def knob_strip(size, frames=127, sweep=300.0):
    """The pedal's knob: copper, a knurled skirt, a domed top with a raised inner ring and a dark slot pointer."""
    big = size * SS
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([big * 0.06, big * 0.10, big * 0.96, big * 1.0], fill=(4, 6, 20, 150))
    base = Image.alpha_composite(base, sh.filter(ImageFilter.GaussianBlur(big * 0.035)))
    rim_r = big * 0.46
    c, cy = big / 2, big * 0.48
    rim = linear(big, big, mix(COP_HI, COP, 0.35), COP_LO, 55)
    base.paste(rim, (0, 0), circle_mask(big, rim_r, c, cy))
    d = ImageDraw.Draw(base)
    d.ellipse([c - rim_r, cy - rim_r, c + rim_r, cy + rim_r], outline=rgba(mix(COP_LO, (0, 0, 0), 0.3), 230), width=int(SS * 1.2))
    for k in range(60):   # fine knurling on the skirt
        a = 2 * math.pi * k / 60
        r0, r1 = rim_r * 0.80, rim_r * 0.985
        col = (255, 222, 196, 70) if math.cos(a + 0.8) > 0 else (60, 28, 14, 70)
        d.line([(c + math.cos(a) * r0, cy + math.sin(a) * r0), (c + math.cos(a) * r1, cy + math.sin(a) * r1)], fill=col, width=SS)
    top_r = big * 0.33
    top = radial(big, COP_HI, mix(COP, COP_LO, 0.15), centre=(0.40, 0.36), power=0.9)
    base.paste(top, (0, 0), circle_mask(big, top_r, c, cy))
    d = ImageDraw.Draw(base)
    d.ellipse([c - top_r, cy - top_r, c + top_r, cy + top_r], outline=rgba(COP_LO, 200), width=int(SS * 1.2))
    ring_r = top_r * 0.62   # the raised inner ring
    d.ellipse([c - ring_r, cy - ring_r, c + ring_r, cy + ring_r], outline=rgba(mix(COP_HI, (255, 255, 255), 0.3), 150), width=int(SS * 1.4))
    d.ellipse([c - ring_r - SS, cy - ring_r - SS, c + ring_r + SS, cy + ring_r + SS], outline=rgba(COP_LO, 120), width=SS)
    d.arc([c - top_r - SS * 2, cy - top_r - SS * 2, c + top_r + SS * 2, cy + top_r + SS * 2], 200, 340, fill=(255, 236, 220, 150), width=SS * 2)
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        v = fi / (frames - 1)
        ang = math.radians(-90 - sweep / 2 + sweep * v)
        im = base.copy()
        dd = ImageDraw.Draw(im)
        p0 = (c + math.cos(ang) * rim_r * 0.10, cy + math.sin(ang) * rim_r * 0.10)
        p1 = (c + math.cos(ang) * rim_r * 0.97, cy + math.sin(ang) * rim_r * 0.97)
        w_ = int(big * 0.05)
        dd.line([p0, p1], fill=rgba(POINTER), width=w_)
        for p in (p0, p1):
            dd.ellipse([p[0] - w_ / 2, p[1] - w_ / 2, p[0] + w_ / 2, p[1] + w_ / 2], fill=rgba(POINTER))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def chrome(big, r, cx, cy, light=(245, 245, 248), dark=(120, 118, 124)):
    layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    g = linear(big, big, light, dark, 60)
    layer.paste(g, (0, 0), circle_mask(big, r, cx, cy))
    return layer


def hex_points(cx, cy, r, rot=0.0):
    return [(cx + r * math.cos(math.radians(60 * k + rot)), cy + r * math.sin(math.radians(60 * k + rot))) for k in range(6)]


def toggle_strip(size, positions):
    """Mini bat toggle seen from above. positions: list of lever directions per frame: -1 left, 0 centre, 1 right."""
    big = size * SS
    c = big / 2
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).polygon(hex_points(c + SS * 2, c + SS * 4, big * 0.34, 30), fill=(4, 6, 20, 120))
    base = Image.alpha_composite(base, sh.filter(ImageFilter.GaussianBlur(SS * 3)))
    nut = linear(big, big, (232, 232, 236), (122, 120, 128), 50)
    m = Image.new("L", (big, big), 0)
    ImageDraw.Draw(m).polygon(hex_points(c, c, big * 0.34, 30), fill=255)
    base.paste(nut, (0, 0), m)
    d = ImageDraw.Draw(base)
    d.polygon(hex_points(c, c, big * 0.34, 30), outline=(90, 88, 96, 255), width=SS)
    base = Image.alpha_composite(base, chrome(big, big * 0.21, c, c, (210, 210, 216), (90, 88, 96)))
    d = ImageDraw.Draw(base)
    d.ellipse([c - big * 0.13, c - big * 0.13, c + big * 0.13, c + big * 0.13], fill=(40, 36, 44, 255))
    strip = Image.new("RGBA", (size, size * len(positions)), (0, 0, 0, 0))
    for fi, pos in enumerate(positions):
        im = base.copy()
        dd = ImageDraw.Draw(im)
        tip = (c + pos * big * 0.30, c)
        if pos:
            for k in range(14, 0, -1):
                t = k / 14
                w_ = big * (0.075 + 0.04 * (1 - t))
                px_ = c + (tip[0] - c) * t
                col = mix((250, 250, 252), (130, 128, 136), 0.25 + 0.5 * (1 - t))
                dd.ellipse([px_ - w_, c - w_, px_ + w_, c + w_], fill=rgba(col))
            dd.ellipse([tip[0] - big * 0.10, tip[1] - big * 0.10, tip[0] + big * 0.10, tip[1] + big * 0.10], fill=(236, 236, 240, 255),
                       outline=(110, 108, 116, 255), width=SS)
            dd.ellipse([tip[0] - big * 0.05, tip[1] - big * 0.07, tip[0] + big * 0.02, tip[1] - big * 0.01], fill=(255, 255, 255, 200))
        else:
            im = Image.alpha_composite(im, chrome(big, big * 0.12, c, c, (255, 255, 255), (130, 128, 136)))
            dd = ImageDraw.Draw(im)
            dd.ellipse([c - big * 0.12, c - big * 0.12, c + big * 0.12, c + big * 0.12], outline=(100, 98, 106, 255), width=SS)
            dd.ellipse([c - big * 0.06, c - big * 0.08, c + big * 0.01, c - big * 0.02], fill=(255, 255, 255, 220))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def stomp(size, pressed=False):
    """3PDT footswitch from above: dark hex nut, chrome ring, domed chrome cap."""
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([big * 0.04, big * 0.08, big * 0.98, big * 1.0], fill=(4, 6, 20, 150))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(big * 0.03)))
    d = ImageDraw.Draw(im)
    d.ellipse([big * 0.03, big * 0.03, big * 0.97, big * 0.97], fill=(28, 26, 30, 255))
    im = Image.alpha_composite(im, chrome(big, big * 0.40, c, c, (238, 238, 242), (96, 94, 102)))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.40, c - big * 0.40, c + big * 0.40, c + big * 0.40], outline=(70, 68, 76, 255), width=SS)
    capr = big * (0.27 if not pressed else 0.255)
    im = Image.alpha_composite(im, chrome(big, capr, c, c + (SS * 2 if pressed else 0), (252, 252, 254), (140, 138, 146)))
    d = ImageDraw.Draw(im)
    for k, a in enumerate((0.22, 0.16)):
        d.ellipse([c - big * a, c - big * a, c + big * a, c + big * a], outline=(150, 148, 156, 160 - 40 * k), width=SS)
    d.ellipse([c - big * 0.15, c - big * 0.20, c - big * 0.02, c - big * 0.10], fill=(255, 255, 255, 170))
    return downsample(im, size, size)


def led_strip(size, colours, bezel=True):
    """LED: chrome bezel and a lens per frame (None = dark; 'clear' = fully transparent, for an LED on top of another)."""
    big = size * SS
    c = big / 2
    strip = Image.new("RGBA", (size, size * len(colours)), (0, 0, 0, 0))
    for fi, col in enumerate(colours):
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        if col == "clear":
            strip.paste(downsample(im, size, size), (0, fi * size))
            continue
        if col:
            glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse([c - big * 0.48, c - big * 0.48, c + big * 0.48, c + big * 0.48], fill=rgba(col, 150))
            im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(big * 0.10)))
        if bezel:
            im = Image.alpha_composite(im, chrome(big, big * 0.27, c, c, (240, 240, 244), (100, 98, 106)))
        d = ImageDraw.Draw(im)
        lens = col if col else (60, 44, 50)
        d.ellipse([c - big * 0.17, c - big * 0.17, c + big * 0.17, c + big * 0.17], fill=rgba(lens))
        if col:
            d.ellipse([c - big * 0.09, c - big * 0.09, c + big * 0.09, c + big * 0.09], fill=rgba(mix(col, (255, 255, 255), 0.6)))
        d.ellipse([c - big * 0.10, c - big * 0.13, c - big * 0.01, c - big * 0.06], fill=(255, 255, 255, 150))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


# --- printed music notes and modulation icons (vector, so no special font is needed) ---------------------------
def draw_note(d, kind, cx, cy, s, col):
    """A quarter, an eighth or a dotted eighth note, about 2 s tall, centred on (cx, cy)."""
    hx, hy = cx - s * 0.25, cy + s * 0.55
    d.ellipse([hx - s * 0.36, hy - s * 0.26, hx + s * 0.36, hy + s * 0.26], fill=col)
    sx = hx + s * 0.30
    d.line([(sx, hy), (sx, cy - s * 0.95)], fill=col, width=max(1, int(s * 0.14)))
    if kind in ("eighth", "dot8"):
        d.line([(sx, cy - s * 0.95), (sx + s * 0.55, cy - s * 0.35)], fill=col, width=max(1, int(s * 0.16)))
    if kind == "dot8":
        d.ellipse([hx + s * 0.62, hy - s * 0.12, hx + s * 0.86, hy + s * 0.12], fill=col)


def draw_mod_icon(d, kind, cx, cy, s, col, w=2):
    """The modulation legends: steady / twitchy / abrupt, triangle / sine / square."""
    if kind == "steady":
        d.line([(cx - s, cy + s * 0.6), (cx + s, cy - s * 0.6)], fill=col, width=w)
    elif kind == "twitchy":
        pts = [(cx - s + k * s / 3.5, cy + (s * 0.6 if k % 2 else -s * 0.6) * (0.4 + 0.6 * (k / 7))) for k in range(8)]
        d.line(pts, fill=col, width=w)
    elif kind == "abrupt":
        pts = [(cx - s, cy + s * 0.6), (cx - s * 0.4, cy + s * 0.6), (cx - s * 0.4, cy), (cx + s * 0.2, cy), (cx + s * 0.2, cy - s * 0.6),
               (cx + s, cy - s * 0.6)]
        d.line(pts, fill=col, width=w)
    elif kind == "tri":
        d.line([(cx - s, cy + s * 0.6), (cx, cy - s * 0.6), (cx + s, cy + s * 0.6)], fill=col, width=w)
    elif kind == "sine":
        pts = [(cx - s + 2 * s * k / 24, cy - s * 0.6 * math.sin(2 * math.pi * k / 24)) for k in range(25)]
        d.line(pts, fill=col, width=w)
    elif kind == "square":
        d.line([(cx - s, cy + s * 0.6), (cx - s, cy - s * 0.6), (cx, cy - s * 0.6), (cx, cy + s * 0.6), (cx + s, cy + s * 0.6),
                (cx + s, cy - s * 0.6)], fill=col, width=w)


def legend_button(content, on, w, h, colours, size=14):
    """A printed legend that lights up when its position is selected (touch to select). content: text or ('note', kind)."""
    fg, hi_bg, hi_fg = colours
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    if on:
        d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=h * SS // 2 - SS, fill=rgba(hi_bg, 240))
    col = rgba(hi_fg if on else fg)
    if isinstance(content, tuple):
        draw_note(d, content[1], w * SS / 2, h * SS / 2, h * SS * 0.32, col)
    else:
        tracked(d, (w * SS / 2, h * SS / 2), content, font(FONT_SEMI, size * SS), col, track=1.2 * SS)
    return downsample(big, w, h)


def round_button(size, label, on, colour, ring=HID_LINE, off_fill=(20, 22, 46), off_text=None):
    """Hidden-panel buttons (SLOWDOWN, EXP)."""
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    if on:
        glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([big * 0.02, big * 0.02, big * 0.98, big * 0.98], fill=rgba(colour, 150))
        im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(big * 0.06)))
    d = ImageDraw.Draw(im)
    d.ellipse([big * 0.08, big * 0.08, big * 0.92, big * 0.92], fill=rgba(colour) if on else rgba(off_fill),
              outline=rgba(ring), width=int(SS * 2.5))
    fnt = font(FONT_SEMI, int(big * (0.19 if len(label) < 6 else 0.15)))
    tracked(d, (c, c), label, fnt, (14, 18, 40, 255) if on else rgba(off_text or ring), track=SS)
    return downsample(im, size, size)


def pill_button(text, on, w, h, colour, text_on=(22, 24, 48)):
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=h * SS / 2 - SS,
                        fill=rgba(colour) if on else (0, 0, 0, 60), outline=rgba(colour), width=int(SS * 2))
    tracked(d, (w * SS / 2, h * SS / 2), text, font(FONT_SEMI, int(h * SS * 0.46)),
            rgba(text_on) if on else rgba(colour), track=SS * 1.2)
    return downsample(big, w, h)


def dip_switch(on, w, h):
    """One slot of a red dip switch bank: a dark recess with a white slider (ON = slider down, as MoodRing draws it)."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    bw, bh = w * SS, h * SS
    d.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=SS * 4, fill=rgba(DIP_RED_LO))
    d.rounded_rectangle([SS * 2, SS * 2, bw - SS * 2, bh - SS * 2], radius=SS * 3, fill=(110, 18, 20, 255))
    sh = int(bh * 0.46)
    y0 = bh - SS * 3 - sh if on else SS * 3
    d.rounded_rectangle([SS * 4, y0 + SS * 2, bw - SS * 4, y0 + sh + SS * 2], radius=SS * 3, fill=(60, 8, 10, 160))
    d.rounded_rectangle([SS * 4, y0, bw - SS * 4, y0 + sh], radius=SS * 3, fill=(248, 246, 244, 255))
    for k in range(3):
        yy = y0 + sh * (0.35 + 0.15 * k)
        d.line([(SS * 8, yy), (bw - SS * 8, yy)], fill=(200, 196, 196, 255), width=SS)
    return downsample(big, w, h)


# ------------------------------------------------------------------------------------------------------------------
# Backgrounds
# ------------------------------------------------------------------------------------------------------------------
def enclosure(im, x0, y0, w, h, top, bot, outline, radius=30):
    """Rounded enclosure with a soft drop shadow and an edge highlight."""
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 3, y0 + 6, x0 + w + 3, y0 + h + 6], radius=radius, fill=(0, 0, 0, 140))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(7)))
    body = linear(w, h, top, bot, 90).convert("RGBA")
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    im.paste(body, (x0, y0), m)
    # darker at the edges, like the powder coat on the photos
    vig = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(vig).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, outline=rgba(BODY_EDGE, 120), width=18)
    vig = vig.filter(ImageFilter.GaussianBlur(10))
    vig.putalpha(ImageChops.multiply(vig.getchannel("A"), m))
    im.alpha_composite(vig, (x0, y0))
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x0, y0, x0 + w - 1, y0 + h - 1], radius=radius, outline=rgba(outline, 200), width=2)
    d.rounded_rectangle([x0 + 3, y0 + 3, x0 + w - 4, y0 + h - 4], radius=radius - 3, outline=(255, 255, 255, 40), width=1)
    return m


def meander_column(d, x0, y0, w, h, col, width=2):
    """A Greek-key (meander) band running down a narrow column."""
    d.rectangle([x0, y0, x0 + w, y0 + h], outline=col, width=width)
    u = (w - 6) / 3.0
    y = y0 + 4
    while y + 3 * u < y0 + h - 2:
        x = x0 + 3
        pts = [(x, y + 3 * u), (x, y), (x + 3 * u, y), (x + 3 * u, y + 2 * u), (x + u, y + 2 * u), (x + u, y + u), (x + 2 * u, y + u)]
        d.line(pts, fill=col, width=width)
        y += 3 * u + 2


def name_plate(im, cx, cy, w, h):
    """The light-cyan plate with the name in a stencil face, Greek-key columns either side."""
    S2 = 3
    big = Image.new("RGBA", ((w + 80) * S2, (h + 10) * S2), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    px0, py0 = 40 * S2, 5 * S2
    d.rectangle([px0, py0, px0 + w * S2, py0 + h * S2], fill=rgba(PLATE), outline=rgba(mix(PLATE, PLATE_INK, 0.35)), width=S2)
    # stencil lettering: the name, then thin bridges cut through every letter
    fnt = font(FONT_SEMI, int(h * 0.74) * S2)
    text = "BATHHOUSE"
    tw = text_width(text, fnt, 4 * S2)
    txt = Image.new("RGBA", big.size, (0, 0, 0, 0))
    td = ImageDraw.Draw(txt)
    tracked(td, (big.width / 2, py0 + h * S2 / 2 + 1 * S2), text, fnt, rgba(PLATE_INK), track=4 * S2)
    bridges = ImageDraw.Draw(txt)
    bx0 = big.width / 2 - tw / 2
    for k in range(len(text)):
        cw = text_width(text[:k + 1], fnt, 4 * S2) - text_width(text[k], fnt, 0) / 2 - 2 * S2
        bx = bx0 + cw
        bridges.rectangle([bx - 1.2 * S2, py0 + h * S2 * 0.18, bx + 1.2 * S2, py0 + h * S2 * 0.86], fill=(0, 0, 0, 0))
    big.alpha_composite(txt)
    # the Greek-key columns
    for x in (px0 - 24 * S2, px0 + w * S2 + 6 * S2):
        meander_column(d, x, py0, 18 * S2, h * S2, rgba(MEANDER), width=int(1.4 * S2))
    out = downsample(big, w + 80, h + 10)
    im.alpha_composite(out, (int(cx - (w + 80) / 2), int(cy - (h + 10) / 2)))


def int_scale(d, cx, cy):
    """The printed interval scale around an INT knob, one label per detent, '-' and '+' at the ends."""
    fnt = font(FONT_MED, 11)
    for k, t in enumerate(INT_LABELS):
        a = math.radians(-INT_SWEEP / 2 + INT_SWEEP * k / 10.0)
        r = 63 if t not in ("-2", "+2") else 60
        x, y = cx + r * math.sin(a), cy - r * math.cos(a)
        tracked(d, (x, y), t.upper() if t == "OFF" else t, fnt, rgba(PRINT, 230), track=0.3)
        # a tick between the label and the knob
        tx0, ty0 = cx + 49 * math.sin(a), cy - 49 * math.cos(a)
        tx1, ty1 = cx + 53 * math.sin(a), cy - 53 * math.cos(a)
        d.line([(tx0, ty0), (tx1, ty1)], fill=rgba(PRINT, 150), width=1)


def draw_face(im):
    x0, y0, w, h = FACE_X, 6, PANEL_W, HT - 12
    enclosure(im, x0, y0, w, h, BODY_HI, BODY_LO, BODY_EDGE)
    d = ImageDraw.Draw(im, "RGBA")
    # the red dip switch banks peeking over the top edge
    for xx in (x0 + 200, x0 + 312):
        d.rounded_rectangle([xx, y0 - 4, xx + 100, y0 + 4], radius=3, fill=rgba(DIP_RED))
    lab = font(FONT_SEMI, 21)
    ny1 = K1Y + KNOB // 2 + NAME_DY
    ny2 = K2Y + KNOB // 2 + NAME_DY
    # row 1: MIX (RAMP), LPF, REGEN
    for col, name in enumerate(("MIX (RAMP)", "LPF", "REGEN")):
        tracked(d, (cx_of(FACE_X, col), ny1), name, lab, rgba(PRINT), track=2)
    # row 2: GLIDE, then the INT badges with their secondary names and the interval scales
    tracked(d, (cx_of(FACE_X, 0), ny2), "GLIDE", lab, rgba(PRINT), track=2)
    small = font(FONT_SEMI, 15)
    for col, (badge, alt) in ((1, ("INT 1", "(SPEED)")), (2, ("INT 2", "(DEPTH)"))):
        cx = cx_of(FACE_X, col)
        bw = text_width(badge, small, 1.5) + 16
        d.rounded_rectangle([cx - bw / 2 - 18, ny2 - 11, cx + bw / 2 - 18, ny2 + 11], radius=11, fill=rgba(GOLD_PILL))
        tracked(d, (cx - 18, ny2), badge, small, rgba(BODY_LO), track=1.5)
        tracked(d, (cx + bw / 2 + 12, ny2), alt, font(FONT_SEMI, 12), rgba(PRINT), track=1)
        int_scale(d, cx, K2Y)
    # toggle captions and the modulation legends printed under the INT toggles
    cap = font(FONT_SEMI, 13)
    for col, txt in enumerate(("(TAP)", "STEP 1", "STEP 2")):
        cx = cx_of(FACE_X, col)
        tracked(d, (cx, TOG_Y - 41), txt, cap, rgba(PRINT), track=2.5)
        if col:   # gold bracket from the caption down to the toggle, as on the pedal
            d.line([(cx - 44, TOG_Y - 41), (cx - 58, TOG_Y - 41), (cx - 58, TOG_Y - 14)], fill=rgba(PRINT, 170), width=1)
            d.line([(cx + 44, TOG_Y - 41), (cx + 58, TOG_Y - 41), (cx + 58, TOG_Y - 14)], fill=rgba(PRINT, 170), width=1)
    icons = {1: ("steady", "twitchy", "abrupt"), 2: ("tri", "sine", "square")}
    for col, kinds in icons.items():
        cx = cx_of(FACE_X, col)
        d.text((cx - 98, TOG_Y + 66), "(", font=font(FONT_MED, 14), fill=rgba(PRINT_SOFT))
        d.text((cx + 92, TOG_Y + 66), ")", font=font(FONT_MED, 14), fill=rgba(PRINT_SOFT))
        for k, kind in enumerate(kinds):
            draw_mod_icon(d, kind, cx + (k - 1) * LEG_W, TOG_Y + 75, 9, rgba(PRINT_SOFT), w=2)
    # the name plate and the line under it
    name_plate(im, x0 + w // 2, PLATE_Y, 300, 44)
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (x0 + w // 2, PLATE_Y + 34), "ANALOG DELAY  /  PITCH SHIFTER", font(FONT_SEMI, 12), rgba(MEANDER), track=2.5)
    # footswitch captions and the preset caption
    tiny = font(FONT_SEMI, 13)
    for col, txt in ((0, "TAP"), (2, "BYPASS")):
        cx = cx_of(FACE_X, col)
        tracked(d, (cx - 66, LED_Y), txt, tiny, rgba(PRINT), track=2.5, anchor="lm") if col == 0 else \
            tracked(d, (cx + 26, LED_Y), txt, tiny, rgba(PRINT), track=2.5, anchor="lm")
    tracked(d, (cx_of(FACE_X, 1), HT - 20), "PRESET", tiny, rgba(PRINT), track=2.5)
    # the side jacks, printed sideways on the edges (IN on the right, OUT on the left, as on the pedal)
    for x, t in ((x0 + 6, "OUT"), (x0 + w - 22, "IN")):
        r = rotated_text(t, font(FONT_SEMI, 12), rgba(PRINT_SOFT), track=2)
        im.alpha_composite(r, (x, PLATE_Y - r.height // 2))


def draw_hidden(im, active):
    x0, y0, w, h = HID_X, 6, PANEL_W, HT - 12
    enclosure(im, x0, y0, w, h, HID_BG_TOP, HID_BG_BOT, HID_LINE)
    title = rotated_text("HIDDEN OPTIONS", font(FONT_SEMI, 19), rgba(HID_TEXT if active else HID_LINE), track=4)
    im.alpha_composite(title, ((FACE_X + PANEL_W + HID_X) // 2 - title.width // 2, HT // 2 - title.height // 2))
    d = ImageDraw.Draw(im, "RGBA")
    for col in (1, 2):
        xx = HID_X + STRIP * col
        for yy in range(24, HT - 20, 9):
            d.ellipse([xx - 1, yy, xx + 1, yy + 2], fill=rgba(HID_LINE, 70))
    lab = font(FONT_SEMI, 19)
    names = (("RAMP SPEED", "TIME"), ("DRIVE", "BBD NOISE"), ("LEVEL", "WIDTH"))
    under = (("MIX", "GLIDE"), ("LPF", "INT 1"), ("REGEN", "INT 2"))
    ny1 = K1Y + KNOB // 2 + NAME_DY
    ny2 = K2Y + KNOB // 2 + NAME_DY
    tiny = font(FONT_MED, 12)
    for col in range(3):
        cx = cx_of(HID_X, col)
        tracked(d, (cx, ny1), names[col][0], lab, rgba(HID_TEXT), track=1.5)
        tracked(d, (cx, ny2), names[col][1], lab, rgba(HID_TEXT), track=1.5)
        for ky, u in zip((K1Y, K2Y), under[col]):
            tracked(d, (cx - 92, ky - 40), u, tiny, rgba(HID_LINE, 150), track=1.2, anchor="lm")
    c0, c1, c2 = cx_of(HID_X, 0), cx_of(HID_X, 1), cx_of(HID_X, 2)
    # scale marks
    tracked(d, (c0 - 60, K1Y + 40), "SLOW", tiny, rgba(HID_LINE), track=1)
    tracked(d, (c0 + 60, K1Y + 40), "FAST", tiny, rgba(HID_LINE), track=1)
    tracked(d, (c0 - 62, K2Y + 40), "SHORT", tiny, rgba(HID_LINE), track=1)
    tracked(d, (c0 + 62, K2Y + 40), "LONG", tiny, rgba(HID_LINE), track=1)
    tracked(d, (c1 - 60, K1Y + 40), "CLEAN", tiny, rgba(HID_LINE), track=1)
    tracked(d, (c1 + 60, K1Y + 40), "HOT", tiny, rgba(HID_LINE), track=1)
    for k in range(7):   # noise: hiss lines growing to the right
        xx = c1 + 50 + k * 3
        hh = 2 + k * 1.6
        d.line([(xx, K2Y - 30 - hh), (xx, K2Y - 30 + hh)], fill=rgba(HID_LINE, 120 + 18 * k), width=1)
    tracked(d, (c2 - 62, K2Y + 40), "MONO", tiny, rgba(HID_LINE), track=1)
    tracked(d, (c2 + 62, K2Y + 40), "WIDE", tiny, rgba(HID_LINE), track=1)
    # toggle row: CLOCK under GLIDE / TIME, STAGES under INT 1; a note under REGEN
    tracked(d, (c0, TOG_Y - 44), "CLOCK", font(FONT_SEMI, 16), rgba(HID_LINE), track=2)
    tracked(d, (c1, TOG_Y - 44), "STAGES (CHIPS)", font(FONT_SEMI, 16), rgba(HID_LINE), track=2)
    notes = ("MPC: TIME PICKS A NOTE", "VALUE AT THE SONG TEMPO,", "THE STEPS LOCK TO THE BAR.", "TAP ALWAYS WINS UNTIL", "YOU MOVE TIME.")
    for k, t in enumerate(notes):
        tracked(d, (c2, TOG_Y - 34 + k * 18), t, tiny, rgba(HID_LINE, 200 if k == 0 else 150), track=1.2)
    for col, txt in ((0, "SEQUENCER"), (2, "EXPRESSION")):
        tracked(d, (cx_of(HID_X, col), HID_BTN_Y - 56), txt, tiny, rgba(HID_LINE, 190), track=2)
    tracked(d, (c1, RS_Y + 38 + NAME_DY), "EXPRESSION", font(FONT_SEMI, 17), rgba(HID_TEXT), track=1.5)


def draw_pedal_tab(active_hidden):
    im = Image.new("RGBA", (W, HT), BG_BOT + (255,))
    im.alpha_composite(linear(W, HT, BG_TOP, BG_BOT, 90).convert("RGBA"))
    draw_face(im)
    draw_hidden(im, active_hidden)
    return im


# --- DIPS ---------------------------------------------------------------------------------------------------------
DIP_W, DIP_H, DIP_PITCH = 50, 104, 60
DIP_Y = 250
DIP_BANKS = [
    ("RAMP  /  EXPRESSION", ["Ramp LPF", "Ramp Regen", "Ramp Glide", "Ramp Int 1", "Ramp Int 2", "Bounce", "Trails", "Mo To Byp"],
     ["LPF", "REGEN", "GLIDE", "INT 1", "INT 2", "BOUNCE", "TRAILS", "MOTOBYP"]),
    ("RISE / FALL  +  MODES", ["Pol LPF", "Pol Regen", "Pol Glide", "Pol Int 1", "Pol Int 2", "Step", "Modulation", "Sweep"],
     ["LPF", "REGEN", "GLIDE", "INT 1", "INT 2", "STEP", "MOD", "SWEEP"]),
]
BLOCK_W = 8 * DIP_PITCH + 22
BLOCK_X = [(W - 2 * BLOCK_W - 56) // 2, (W - 2 * BLOCK_W - 56) // 2 + BLOCK_W + 56]


def dip_x(bank, k):
    return BLOCK_X[bank] + 11 + k * DIP_PITCH + (DIP_PITCH - DIP_W) // 2


DIP_NOTES = [
    ("LPF ... INT 2", "Left bank: the knobs that ramp / follow expression"),
    ("BOUNCE", "On: they sweep back and forth.  Off: one ramp when engaged"),
    ("TRAILS", "On: echoes ring on after bypass.  Off: true bypass, cut"),
    ("MOTOBYP", "BYPASS is momentary: the effect plays while held"),
    ("R / F", "Right bank 1-5: that knob rises or falls with the ramp"),
    ("STEP", "The sequence stops: each TAP moves to the next step"),
    ("MOD", "INT 1 = LFO speed, INT 2 = depth, toggles = random, shape"),
    ("SWEEP", "B: from the knob down.  T: from the knob up to full"),
]


def draw_dips_tab():
    im = Image.new("RGBA", (W, HT), (0, 0, 0, 255))
    im.alpha_composite(linear(W, HT, mix(BODY_HI, (0, 0, 0), 0.05), mix(BODY_LO, (0, 0, 0), 0.45), 90).convert("RGBA"))
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (W / 2, 28), "DIP SWITCHES", font(FONT_SEMI, 24), rgba(PRINT), track=4)
    tracked(d, (W / 2, 52), "THE PEDAL'S TOP EDGE  -  SAVED WITH EACH PRESET", font(FONT_MED, 14), rgba(PRINT, 190), track=2)
    lab = font(FONT_SEMI, 17)
    for b, (bank, _, legends) in enumerate(DIP_BANKS):
        bx = BLOCK_X[b]
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle([bx + 4, DIP_Y - 18 + 8, bx + BLOCK_W + 4, DIP_Y + DIP_H + 40 + 8], radius=8, fill=(0, 0, 20, 150))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)))
        body = linear(BLOCK_W, DIP_H + 58, DIP_RED_HI, DIP_RED, 90).convert("RGBA")
        m = Image.new("L", body.size, 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, body.size[0] - 1, body.size[1] - 1], radius=8, fill=255)
        im.paste(body, (bx, DIP_Y - 18), m)
        d = ImageDraw.Draw(im, "RGBA")
        d.rounded_rectangle([bx, DIP_Y - 18, bx + BLOCK_W - 1, DIP_Y + DIP_H + 39], radius=8, outline=rgba(DIP_RED_LO), width=2)
        for k in range(8):
            x = dip_x(b, k)
            tracked(d, (x + DIP_W / 2, DIP_Y - 8), str(k + 1), font(FONT_SEMI, 14), (255, 225, 220, 230), track=0)
            col = (255, 214, 120) if legends[k] in ("MOD", "STEP") else (246, 240, 228)
            t = rotated_text(legends[k], lab, rgba(col), track=1.4)
            im.alpha_composite(t, (int(x + DIP_W / 2 - t.width / 2), DIP_Y - 26 - t.height))
        tracked(d, (bx + BLOCK_W / 2, DIP_Y + DIP_H + 22), "ON", font(FONT_SEMI, 13), (255, 225, 220, 220), track=3)
        d.text((bx - 40, DIP_Y + 4), "OFF", font=font(FONT_SEMI, 15), fill=rgba(PRINT))
        d.text((bx - 34, DIP_Y + DIP_H - 22), "ON", font=font(FONT_SEMI, 15), fill=rgba(PRINT))
        yy = DIP_Y + DIP_H + 58
        d.line([(bx + 10, yy), (bx + BLOCK_W - 10, yy)], fill=rgba(PRINT, 200), width=2)
        tracked(d, (bx + BLOCK_W / 2, yy + 18), bank, font(FONT_SEMI, 18), rgba(PRINT), track=4)
        marks = ((0, "R / F"), (1, "R / F"), (2, "R / F"), (3, "R / F"), (4, "R / F"), (7, "B / T")) if b == 1 else ()
        for k, txt in marks:
            tracked(d, (dip_x(b, k) + DIP_W / 2, DIP_Y + DIP_H + 44), txt, font(FONT_SEMI, 11), (255, 225, 220, 255), track=0.5)
    nf, bf = font(FONT_MED, 15), font(FONT_SEMI, 15)
    y0 = DIP_Y + DIP_H + 104
    for i, (k, txt) in enumerate(DIP_NOTES):
        col, row = i // 4, i % 4
        x = 40 + col * 620
        y = y0 + row * 26
        d.text((x, y), k, font=bf, fill=rgba(PRINT))
        d.text((x + 120, y), txt, font=nf, fill=(232, 234, 246, 220))
    return im


# --- MIDI ---------------------------------------------------------------------------------------------------------
MIDI_ROW_Y = 150
MIDI_X = [150, 380, 610]
MIDI_KNOB = 84


def draw_midi_tab():
    im = Image.new("RGBA", (W, HT), (0, 0, 0, 255))
    im.alpha_composite(linear(W, HT, BG_TOP, BG_BOT, 90).convert("RGBA"))
    enclosure(im, 10, 6, 740, HT - 12, BODY_HI, BODY_LO, BODY_EDGE)
    enclosure(im, 768, 6, 502, HT - 12, HID_BG_TOP, HID_BG_BOT, HID_LINE)
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (380, 30), "MIDI  &  RAMP", font(FONT_SEMI, 22), rgba(PRINT), track=4)
    lab = font(FONT_SEMI, 18)
    for x, n in zip(MIDI_X, ("EXPRESSION", "RAMP SPEED", "MIDI CH")):
        tracked(d, (x, MIDI_ROW_Y + 54), n, lab, rgba(PRINT), track=1.5)
    d.rounded_rectangle([24, 92, 736, 264], radius=22, outline=rgba(PRINT_SOFT, 200), width=2)
    cap = font(FONT_SEMI, 16)
    for (x, y, t) in ((150, 300, "RAMPING"), (150, 400, "EXPRESSION SOURCE"), (520, 300, "SAVE PRESET SLOT")):
        tracked(d, (x, y), t, cap, rgba(PRINT), track=2)
    name_plate(im, 560, 430, 200, 34)
    d = ImageDraw.Draw(im, "RGBA")
    tiny = font(FONT_MED, 13)
    notes = ["Ramping runs whenever a left-bank dip picks a knob; Stop freezes the ramp where it is.",
             "Exp On: EXPRESSION moves the dip-picked knobs (no dips on: it is a MIX pedal).",
             "Save stores the current settings in the preset toggle's L or R slot (the toggle recalls them)."]
    for i, t in enumerate(notes):
        d.text((26, 556 + i * 19), t, font=tiny, fill=rgba(PRINT))
    tracked(d, (1019, 30), "PEDAL  CC MAP", font(FONT_SEMI, 20), rgba(HID_TEXT), track=3)
    tracked(d, (1019, 50), "MIDI CH 2 BY DEFAULT  -  VALUE = PLUGIN VALUE", font(FONT_MED, 12), rgba(HID_LINE, 200), track=1.5)
    rows = [("14", "MIX"), ("15", "LPF"), ("16", "REGEN"), ("17", "GLIDE"), ("18", "INT 1 (SPEED)"), ("19", "INT 2 (DEPTH)"),
            ("20", "RAMP SPEED"), ("21", "TAP TOGGLE 1/2/3"), ("22", "INT 1 TOGGLE 1/2/3"), ("23", "INT 2 TOGGLE 1/2/3"),
            ("24", "HOLD (127 = on)"), ("25", "SLOWDOWN"), ("51", "MIDI CLOCK"), ("93", "TAP (any value)"),
            ("100", "EXPRESSION"), ("102", "BYPASS"), ("PC", "1 = R, 2 = L slot")]
    cf, nf = font(FONT_SEMI, 15), font(FONT_MED, 15)
    for i, (c, n) in enumerate(rows):
        col, row = i // 9, i % 9
        x = 786 + col * 244
        y = 78 + row * 52
        d.rounded_rectangle([x, y, x + 50, y + 28], radius=6, fill=rgba(HID_LINE, 40))
        tracked(d, (x + 25, y + 14), c, cf, rgba(HID_TEXT), track=0.5)
        d.text((x + 58, y + 5), n, font=nf, fill=rgba(HID_TEXT, 230))
    return im


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
TOG = 66
LEG_W, LEG_H = 54, 24
FACE_PILL = (0, 0, 0, 70)
HID_PILL = (255, 255, 255, 26)


def face_widgets():
    """PEDAL / HIDDEN tabs (same screen)."""
    wg = []
    face_knobs = (("Mix", "Glide"), ("LPF", "Int 1"), ("Regen", "Int 2"))
    hid_knobs = (("Ramp Speed", "Time"), ("Drive", "BBD Noise"), ("Level", "Width"))
    for col in range(3):
        for r, ky in enumerate((K1Y, K2Y)):
            p = face_knobs[col][r]
            strip = "knob_int.png" if p in ("Int 1", "Int 2") else "knob_face.png"
            wg.append(dict(kind="knob", param=p, cx=cx_of(FACE_X, col), cy=ky, size=KNOB, strip=strip,
                           pill=PILL_DY, pw=104, vcol=PRINT, pillc=FACE_PILL))
            wg.append(dict(kind="knob", param=hid_knobs[col][r], cx=cx_of(HID_X, col), cy=ky, size=KNOB, strip="knob_face.png",
                           pill=PILL_DY, pw=96, vcol=HID_TEXT, pillc=HID_PILL))
    # the three step toggles, each with its printed notes below (touch a note to select it; drag the lever too)
    notes = (("note", "quarter"), ("note", "dot8"), ("note", "eighth"))
    for col, p in enumerate(("Tap Div", "Int 1 Div", "Int 2 Div")):
        cx = cx_of(FACE_X, col)
        wg.append(dict(kind="lever", param=p, cx=cx, cy=TOG_Y, strip="tog3_lcr.png", frames=3))
        for k, t in enumerate(notes):
            wg.append(dict(kind="legend", param=p, idx=k, n=3, x=cx - LEG_W * 3 // 2 + k * LEG_W, y=TOG_Y + 36, w=LEG_W, h=LEG_H,
                           img="lg_f%d_%d" % (col, k), text=t, colours=(PRINT, GOLD_PILL, BODY_LO)))
    # preset toggle (small) with L / LIVE / R
    mid_cx = cx_of(FACE_X, 1)
    wg.append(dict(kind="lever", param="Preset", cx=mid_cx, cy=FS_Y - 8, strip="tog3_small.png", frames=3, size=52))
    for k, t in enumerate(("L", "LIVE", "R")):
        wg.append(dict(kind="legend", param="Preset", idx=k, n=3, x=mid_cx - 28 + (k - 1) * 66, y=FS_Y - 8 - (12 if k != 1 else 56),
                       w=56, h=24, img="lg_preset_%d" % k, text=t, colours=(PRINT, GOLD_PILL, BODY_LO)))
    # TAP/HOLD footswitch: TAP taps; HOLD (runaway) is its own touch key beside it. LEDs: green = slowdown, red = hold
    c0, c2 = cx_of(FACE_X, 0), cx_of(FACE_X, 2)
    wg.append(dict(kind="led", param="Slowdown", cx=c0, cy=LED_Y, size=34, strip="led_green.png", frames=2))
    wg.append(dict(kind="led", param="Hold", cx=c0, cy=LED_Y, size=34, strip="led_hold.png", frames=2))
    wg.append(dict(kind="stomp", param="Tap", cx=c0, cy=FS_Y, size=FS))
    wg.append(dict(kind="pill", param="Hold", idx=1, n=1, x=c0 + 28, y=LED_Y - 18, w=60, h=26, img="pill_hold", text="HOLD"))
    # BYPASS: latching, or momentary with the MOTOBYP dip (two widgets, one shown at a time)
    wg.append(dict(kind="led", param="Engage", cx=c2, cy=LED_Y, size=34, strip="led_red.png", frames=2, when=("Mo To Byp", 0)))
    wg.append(dict(kind="led", param="Engage", cx=c2, cy=LED_Y, size=34, strip="led_red_inv.png", frames=2, when=("Mo To Byp", 1)))
    wg.append(dict(kind="stomp", param="Engage", cx=c2, cy=FS_Y, size=FS, when=("Mo To Byp", 0)))
    wg.append(dict(kind="stomp", param="Engage", cx=c2, cy=FS_Y, size=FS, when=("Mo To Byp", 1), momentary=True))
    # hidden: CLOCK and STAGES toggles
    wg.append(dict(kind="lever", param="Clock", cx=cx_of(HID_X, 0), cy=TOG_Y, strip="tog2_lr.png", frames=2))
    for k, t in enumerate(("FREE", "MPC")):
        wg.append(dict(kind="legend", param="Clock", idx=k, n=2, x=cx_of(HID_X, 0) - 62 + k * 66, y=TOG_Y + 36, w=58, h=LEG_H,
                       img="lg_clock_%d" % k, text=t, colours=(HID_LINE, HID_HI, (255, 255, 255))))
    c1 = cx_of(HID_X, 1)
    wg.append(dict(kind="lever", param="Stages", cx=c1, cy=TOG_Y, strip="tog3_lcr.png", frames=3))
    for k, t in enumerate(("4K", "8K", "16K")):
        wg.append(dict(kind="legend", param="Stages", idx=k, n=3, x=c1 - 62 * 3 // 2 + k * 62, y=TOG_Y + 36, w=62, h=LEG_H,
                       img="lg_stages_%d" % k, text=t, colours=(HID_LINE, HID_HI, (255, 255, 255))))
    # hidden bottom row
    wg.append(dict(kind="button", param="Slowdown", cx=cx_of(HID_X, 0), cy=HID_BTN_Y, size=86, on="btn_slow_on.png", off="btn_slow_off.png"))
    wg.append(dict(kind="button", param="Exp Active", cx=cx_of(HID_X, 2), cy=HID_BTN_Y, size=86, on="btn_exp_on.png", off="btn_exp_off.png"))
    wg.append(dict(kind="knob", param="Expression", cx=c1, cy=RS_Y, size=76, strip="knob_small.png", pill=38, pw=96, vcol=HID_TEXT,
                   pillc=HID_PILL))
    return wg


def dips_widgets():
    wg = []
    for b, (_, params, _) in enumerate(DIP_BANKS):
        for k, p in enumerate(params):
            wg.append(dict(kind="dip", param=p, x=dip_x(b, k), y=DIP_Y, w=DIP_W, h=DIP_H))
    return wg


def midi_widgets():
    wg = []
    for x, p in zip(MIDI_X, ("Expression", "Ramp Speed", "MIDI Ch")):
        wg.append(dict(kind="knob", param=p, cx=x, cy=MIDI_ROW_Y, size=MIDI_KNOB, strip="knob_mid.png", pill=PILL_DY + 14, pw=96,
                       vcol=PRINT, pillc=FACE_PILL))
    for k, t in enumerate(("STOP", "RUN")):
        wg.append(dict(kind="pill", param="Ramping", idx=k, n=2, x=40 + k * 112, y=322, w=104, h=40, img="pill_ramping_%d" % k, text=t))
    wg.append(dict(kind="pill", param="Exp Active", idx=1, n=1, x=96, y=422, w=104, h=40, img="pill_exp", text="EXP ON"))
    wg.append(dict(kind="pill", param="Save Left", idx=1, n=1, x=420, y=322, w=96, h=44, img="pill_savel", text="SAVE L"))
    wg.append(dict(kind="pill", param="Save Right", idx=1, n=1, x=526, y=322, w=96, h=44, img="pill_saver", text="SAVE R"))
    return wg


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay, qlink=True, double_click=True):
    a = []
    if qlink:
        a.append(action("Mouse Down", "Q-Link", "Data", ""))
    if double_click:
        a.append(action("Double Click", "Show Overlay", "Data", overlay))
    a.append(action("Enter Pressed", "Show Overlay", "Data", overlay))
    return a


def knob_w(wd):
    return max(wd["size"] + 40, 150)


def knob_cell_def(strip, size, vcol, pill_dy, pw):
    """Knob + value readout. The cell is the knob plus a strip below it (the printed name is in the background)."""
    w = max(size + 40, 150)
    h = size + pill_dy + VAL_H
    kx = (w - size) // 2
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(strip, 127), "%d 0 %d %d" % (kx, size, size), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(vcol), 21.0), "%d %d %d %d" % ((w - pw) // 2, size + pill_dy - 1, pw, VAL_H),
                      "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000"), w, h


def lever_def(strip, size, frames):
    children = [focus_child(size, size),
                entry("lever", "Knob", knob_filmstrip_data(strip, frames, drag="Horizontal"), "0 0 %d %d" % (size, size),
                      "No", "Show", "Always")]
    return component_definition(acts("menu overlay"), children, "00000000")


cell_defs_size = {}


def cell_name(wd):
    return "knob_%s_%d_%d_%d_%s" % (wd["strip"].split(".")[0], wd["size"], wd["pill"], wd["pw"], argb(wd["vcol"]))


def when_handles(wd):
    """additionalInvalidatingHandles for a widget shown only at one step of a switch (the MOTOBYP pair)."""
    if "when" not in wd:
        return None
    p, step = wd["when"]
    n = len(CHOICES[p]) if p in CHOICES else 2
    return ["IndexedEnabling/%d/%d/%s" % (step, n, H(p))]


def build_tui(widgets_by_tab, cell_defs):
    defs = list(cell_defs.items())
    bgc = "ff10122a"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))

    def children_for(widgets):
        ch = []
        for wd in widgets:
            p = wd["param"]
            data_handle = ("ResetOnGestureEnd/" + H(p)) if wd.get("momentary") else H(p)
            remap = [("Data", data_handle)]
            inval = when_handles(wd)
            k = wd["kind"]
            if k == "knob":
                name = cell_name(wd)
                cw, chh = cell_defs_size[name]
                ch.append(entry(p, name, obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2, cw, chh), "Yes", "Hide", "Always", remap=remap))
            elif k == "lever":
                size = wd.get("size", TOG)
                name = "lever_%s" % wd["strip"].split(".")[0]
                ch.append(entry(p + " lever", name, obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (wd["cx"] - size // 2, wd["cy"] - size // 2, size, size), "Yes", "Hide", "Always", remap=remap))
            elif k in ("legend", "pill"):
                bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
                ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
            elif k in ("stomp", "button"):
                s = wd["size"]
                on, off = (("stomp_on.png", "stomp_off.png") if k == "stomp" else (wd["on"], wd["off"]))
                if k == "stomp" and p == "Tap":
                    on = "stomp_off.png"   # TAP flips its parameter on every touch: both states look the same
                ch.append(entry(p + (" momentary" if wd.get("momentary") else ""), "Button", button_data(on, off, 1, 1),
                                "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "No", "Hide", "Always", remap=remap,
                                invalidating=inval))
            elif k == "led":
                s = wd["size"]
                strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                            ("numFrames", wd["frames"]), ("handleName", "Data"))
                ch.append(entry(p + " led " + wd["strip"].split(".")[0], "Image", strip,
                                "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "No", "Hide", "Always",
                                remap=remap, invalidating=inval))
            elif k == "dip":
                ch.append(entry(p, "Button", button_data("dip_on.png", "dip_off.png", 1, 1),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        return ch

    tabs = []
    specs = [("PEDAL", 0, "bg_pedal.png", widgets_by_tab["face"], [face_qrect(FACE_X, c) for c in range(3)]),
             ("HIDDEN", 1, "bg_hidden.png", widgets_by_tab["face"], [hidden_qrect(c) for c in range(3)]),
             ("DIPS", 2, "bg_dips.png", widgets_by_tab["dips"], [dip_qrect(g) for g in range(4)]),
             ("MIDI", 3, "bg_midi.png", widgets_by_tab["midi"], [midi_qrect()])]
    for name, fk, bg, widgets, rects in specs:
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", 0),
                        ("componentDefinition", component_definition([], children_for(widgets), bgc, bg_image=bg)),
                        ("qlinkBoundsData", rects)))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 4), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, bgc, bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = []
    for n, ch in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(ch))))
    for n in BOOLS:
        replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def face_qrect(panel_x, col):
    return column_qrect(panel_x, col)


def widget_box(wd):
    k = wd["kind"]
    if k == "knob":
        cw = knob_w(wd)
        return wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2, cw, wd["size"] + wd["pill"] + VAL_H
    if k in ("lever", "stomp", "button", "led"):
        s = wd.get("size", TOG)
        return wd["cx"] - s // 2, wd["cy"] - s // 2, s, s
    return wd["x"], wd["y"], wd["w"], wd["h"]


def hidden_qrect(col):
    return column_qrect(HID_X, col)


def column_qrect(panel_x, col):
    """A strip's controls, with the same 10 px gap on every side."""
    x0, x1 = panel_x + STRIP * col, panel_x + STRIP * (col + 1)
    boxes = [widget_box(wd) for wd in face_widgets() if x0 <= (wd.get("cx", wd.get("x", 0) + wd.get("w", 0) // 2)) < x1]
    l = min(b[0] for b in boxes) - 10
    t = min(b[1] for b in boxes) - 10
    r = max(b[0] + b[2] for b in boxes) + 10
    btm = max(b[1] + b[3] for b in boxes) + 10
    return "%d %d %d %d" % (l, t, r - l, btm - t)


def dip_qrect(g):
    b, k0 = g // 2, (g % 2) * 4
    x0 = dip_x(b, k0) - 6
    x1 = dip_x(b, k0 + 3) + DIP_W + 6
    return "%d %d %d %d" % (x0, DIP_Y - 6, x1 - x0, DIP_H + 12)


def midi_qrect():
    return "%d %d %d %d" % (MIDI_X[0] - 100, MIDI_ROW_Y - 52, MIDI_X[2] - MIDI_X[0] + 200, 160)


def build_qlinks():
    def qmap(groups):
        m = {}
        for c, params in enumerate(groups):
            for r, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    def qmap_rows(rows):
        m = {}
        for r, params in enumerate(rows):
            for c, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    face = [["Mix", "Glide", "Tap Div", "Hold"], ["LPF", "Int 1", "Int 1 Div", "Preset"], ["Regen", "Int 2", "Int 2 Div", "Engage"]]
    hidden = [["Ramp Speed", "Time", "Clock", "Slowdown"], ["Drive", "BBD Noise", "Stages", "Expression"],
              ["Level", "Width", "Exp Active"]]
    dips = [DIP_BANKS[0][1][0:4], DIP_BANKS[0][1][4:8], DIP_BANKS[1][1][0:4], DIP_BANKS[1][1][4:8]]
    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(face))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(hidden))),
               obj(("Tab", 3), ("SubTab", 1), ("Bank Direction", "RowTopDown"), ("Q-Links", qmap_rows(dips))),
               obj(("Tab", 4), ("SubTab", 1), ("Bank Direction", "RowTopDown"),
                   ("Q-Links", qmap_rows([["Expression", "Ramp Speed", "MIDI Ch", "Ramping"]]))),
               obj(("Tab", 5), ("SubTab", 1), ("Bank Direction", "RowTopDown"),
                   ("Q-Links", qmap_rows(bent_board.qlink_rows(bent_spec.SPEC))))]
    prog = qmap_rows([["Mix", "LPF", "Regen", "Glide"], ["Int 1", "Int 2", "Time", "Ramp Speed"],
                      ["Drive", "BBD Noise", "Width", "Level"], ["Tap Div", "Int 1 Div", "Int 2 Div", "Hold"]])
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))


# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Level": 100, "Mix": 56, "Glide": 18, "Tap Div": 0, "Hold": 0, "LPF": 88, "Int 1": 102, "Int 1 Div": 0, "Preset": 1,
        "Regen": 46, "Int 2": 64, "Int 2 Div": 0, "Engage": 1, "Ramp Speed": 64, "Time": 64, "Clock": 1, "Slowdown": 0,
        "Drive": 42, "BBD Noise": 40, "Stages": 2, "Width": 64, "Trails": 1, "Ramp LPF": 1, "Bounce": 1, "Pol Regen": 1,
        "Ramping": 1, "Expression": 0, "Exp Active": 0, "MIDI Ch": 2, "Mo To Byp": 0}
KNOB_RANGE = {"MIDI Ch": (1, 16)}
DEMO_TEXT = {"Level": "+0.0 dB", "Mix": "44 %", "Glide": "17 ms", "LPF": "5.4 kHz", "Int 1": "+Oct", "Regen": "46",
             "Int 2": "Off", "Ramp Speed": "1.4 s", "Time": "1/4", "Drive": "+0.0 dB", "BBD Noise": "31 %", "Width": "50 %",
             "Expression": "0", "MIDI Ch": "2"}


def norm_of(p):
    v = DEMO.get(p, 0)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    if p in BOOLS:
        return float(v)
    lo, hi = KNOB_RANGE.get(p, (0, 127))
    return (v - lo) / (hi - lo)


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def shown(wd):
    if "when" not in wd:
        return True
    p, step = wd["when"]
    return int(DEMO.get(p, 0)) == step


def render_preview(bg, widgets, assets, qrect=None):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 17)
    for wd in widgets:
        if not shown(wd):
            continue
        p, k = wd["param"], wd["kind"]
        if k == "knob":
            s = wd["size"]
            fi = int(round(norm_of(p) * 126))
            im.alpha_composite(frame(assets[wd["strip"]], fi, 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            py_ = wd["cy"] - s // 2 + s + wd["pill"]
            tracked(d, (wd["cx"], py_ + VAL_H / 2), DEMO_TEXT.get(p, str(DEMO.get(p, ""))), vf, rgba(wd["vcol"]), track=0.5)
        elif k == "lever":
            s = wd.get("size", TOG)
            n = wd["frames"]
            fi = int(round(norm_of(p) * (n - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, n), (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k in ("legend", "pill"):
            if wd["n"] > 1:
                on = int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"]
            else:
                on = norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k in ("stomp", "button"):
            s = wd["size"]
            on = norm_of(p) >= 0.5 and p != "Tap"
            img = assets["stomp_on.png" if on else "stomp_off.png"] if k == "stomp" else assets[wd["on"] if on else wd["off"]]
            im.alpha_composite(img, (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k == "led":
            s = wd["size"]
            im.alpha_composite(frame(assets[wd["strip"]], int(DEMO.get(p, 0)), wd["frames"]), (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k == "dip":
            im.alpha_composite(assets["dip_on.png" if DEMO.get(p, 0) else "dip_off.png"], (wd["x"], wd["y"]))
    if qrect:
        x, y, w, h = map(int, qrect.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------
def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in CHOICES and p.get("choices") and p["choices"] != CHOICES[p["name"]]:
            sys.exit("make_skin: choices of %s differ: %s" % (p["name"], p["choices"]))


def check_layout():
    """Widgets of one screen must not overlap (the stacked MOTOBYP / LED pairs are meant to)."""
    boxes = []
    for wd in face_widgets():
        if wd["kind"] == "led" or wd.get("when", ("", 0))[1] == 1:
            continue
        boxes.append((wd["param"] + ":" + wd["kind"], widget_box(wd)))
    bad = []
    for i, (na, a) in enumerate(boxes):
        for nb, b in boxes[i + 1:]:
            if a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]:
                bad.append("%s overlaps %s" % (na, nb))
        if a[0] < 0 or a[1] < 0 or a[0] + a[2] > W or a[1] + a[3] > HT:
            bad.append("%s is off the page" % na)
    if bad:
        sys.exit("make_skin: layout:\n  " + "\n  ".join(bad))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    check_layout()
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    save("knob_face.png", knob_strip(KNOB))
    save("knob_int.png", knob_strip(KNOB, sweep=INT_SWEEP))
    save("knob_small.png", knob_strip(76))
    save("knob_mid.png", knob_strip(MIDI_KNOB))
    save("tog3_lcr.png", toggle_strip(TOG, [-1, 0, 1]))
    save("tog2_lr.png", toggle_strip(TOG, [-1, 1]))
    save("tog3_small.png", toggle_strip(52, [-1, 0, 1]))
    save("stomp_off.png", stomp(FS))
    save("stomp_on.png", stomp(FS, pressed=True))
    save("led_red.png", led_strip(34, [None, RED_LED]))
    save("led_red_inv.png", led_strip(34, [RED_LED, None]))
    save("led_green.png", led_strip(34, [None, GREEN_LED]))
    save("led_hold.png", led_strip(34, ["clear", RED_LED]))
    for wd in face_widgets():
        if wd["kind"] == "legend":
            for on in (0, 1):
                save(wd["img"] + ("_on.png" if on else "_off.png"), legend_button(wd["text"], on, wd["w"], wd["h"], wd["colours"]))
        if wd["kind"] == "pill":
            save(wd["img"] + "_on.png", pill_button(wd["text"], True, wd["w"], wd["h"], (255, 120, 100)))
            save(wd["img"] + "_off.png", pill_button(wd["text"], False, wd["w"], wd["h"], PRINT))
    save("btn_slow_on.png", round_button(86, "SLOW", True, (120, 240, 150)))
    save("btn_slow_off.png", round_button(86, "SLOWDOWN", False, (120, 240, 150)))
    save("btn_exp_on.png", round_button(86, "EXP ON", True, (255, 196, 110)))
    save("btn_exp_off.png", round_button(86, "EXP", False, (255, 196, 110)))
    for wd in midi_widgets():
        if wd["kind"] == "pill":
            momentary = wd["param"] in ("Save Left", "Save Right")
            save(wd["img"] + "_on.png", pill_button(wd["text"], not momentary, wd["w"], wd["h"], PRINT))
            save(wd["img"] + "_off.png", pill_button(wd["text"], False, wd["w"], wd["h"], PRINT))
    save("dip_on.png", dip_switch(True, DIP_W, DIP_H))
    save("dip_off.png", dip_switch(False, DIP_W, DIP_H))

    def pill_img(pw, rgba_):
        big = Image.new("RGBA", (pw * SS, VAL_H * SS), (0, 0, 0, 0))
        ImageDraw.Draw(big).rounded_rectangle([0, 0, pw * SS - 1, VAL_H * SS - 1], radius=VAL_H * SS // 2, fill=rgba_)
        return downsample(big, pw, VAL_H)

    bg_pedal, bg_hidden = draw_pedal_tab(False), draw_pedal_tab(True)
    bg_dips, bg_midi = draw_dips_tab(), draw_midi_tab()
    # Value pills are printed into the backgrounds (an Image widget under the value label was not drawn on the MPC)
    for bg, widgets in ((bg_pedal, face_widgets()), (bg_hidden, face_widgets()), (bg_midi, midi_widgets())):
        for wd in widgets:
            if wd["kind"] == "knob":
                bg.alpha_composite(pill_img(wd["pw"], wd["pillc"]), (wd["cx"] - wd["pw"] // 2, wd["cy"] - wd["size"] // 2 + wd["size"] + wd["pill"]))
    for n, im in (("bg_pedal.png", bg_pedal), ("bg_hidden.png", bg_hidden), ("bg_dips.png", bg_dips), ("bg_midi.png", bg_midi)):
        im.convert("RGB").save(os.path.join(a.out, n), optimize=True)

    # BENT page: the circuit-bent board (tools/bent_board.py + tools/bent_spec.py)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cell_defs = {}
    for wd in face_widgets() + midi_widgets():
        if wd["kind"] == "knob":
            name = cell_name(wd)
            if name not in cell_defs:
                cd, cw, chh = knob_cell_def(wd["strip"], wd["size"], wd["vcol"], wd["pill"], wd["pw"])
                cell_defs[name] = cd
                cell_defs_size[name] = (cw, chh)
        if wd["kind"] == "lever":
            name = "lever_%s" % wd["strip"].split(".")[0]
            cell_defs[name] = lever_def(wd["strip"], wd.get("size", TOG), wd["frames"])
    tui = build_tui({"face": face_widgets(), "dips": dips_widgets(), "midi": midi_widgets()}, cell_defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for name, bg, wg, qr in (("PEDAL", bg_pedal, face_widgets(), face_qrect(FACE_X, 0)),
                                 ("HIDDEN", bg_hidden, face_widgets(), hidden_qrect(1)),
                                 ("DIPS", bg_dips, dips_widgets(), dip_qrect(0)),
                                 ("MIDI", bg_midi, midi_widgets(), midi_qrect())):
            render_preview(bg, wg, assets, qr).convert("RGB").save(os.path.join(a.preview, "Bathhouse - %s.png" % name))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Bathhouse - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
