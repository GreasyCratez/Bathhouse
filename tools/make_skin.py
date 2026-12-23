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
import face3d      # noqa: E402  the PEDAL / HIDDEN page as a 3D scene (tools/stomp3d)
import stomp3d     # noqa: E402
import skin        # noqa: E402  (tools/stomp3d/skin.py)

CHASSIS = os.path.join(HERE, "chassis")
CH = None           # stomp3d.Chassis, loaded in main()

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
PRINT_LIT = (250, 230, 190)   # live values in the pedal's windows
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

FACE_X, HID_X, STRIP = face3d.FACE[0], face3d.HID[0], face3d.STRIP
PILL_DY = 22                  # MIDI page: value pill top, below the knob's bottom edge
VAL_H = 22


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
def draw_pedal_tab():
    return CH.background()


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
FACE_PILL = (0, 0, 0, 70)


def face_widgets():
    """PEDAL / HIDDEN tabs (same screen), in FLAT page positions: tools/face3d.py builds the 3D scene from this table
    and skin.place() moves every control to where it landed on the baked page."""
    F, wg = face3d, []
    face_knobs = (("Mix", "Glide"), ("LPF", "Int 1"), ("Regen", "Int 2"))
    hid_knobs = (("Ramp Speed", "Time"), ("Drive", "BBD Noise"), ("Level", "Width"))
    for col in range(3):
        for r, (ky, dy) in enumerate(((F.K1Y, F.WIN_DY), (F.K2Y, F.WIN2_DY))):
            for px, names in ((FACE_X, face_knobs), (HID_X, hid_knobs)):
                p = names[col][r]
                if px == HID_X:
                    y = F.HK1Y if r == 0 else F.K2Y
                    wg.append(dict(kind="knob", param=p, cx=cx_of(px, col), cy=y, wy=y + F.HWIN_DY, size=F.HKNOB, style="copper",
                                   ww=F.WIN_W, wh=F.WIN_H))
                    continue
                ring = p in ("Int 1", "Int 2")         # smaller, so its ring of interval names stays clear
                wg.append(dict(kind="knob", param=p, cx=cx_of(px, col), cy=ky, wy=ky + dy, size=F.INT_KNOB if ring else F.KNOB,
                               style="copper int" if ring else "copper", ww=F.WIN_W, wh=F.WIN_H))
    c0, c1, c2 = (cx_of(FACE_X, c) for c in range(3))
    h0, h1, h2 = (cx_of(HID_X, c) for c in range(3))
    wg.append(dict(kind="knob", param="Expression", cx=h1, cy=F.RS_Y, wy=F.RS_Y + 74, size=F.EXP_KNOB, style="copper", ww=F.WIN_W, wh=F.WIN_H))

    def legend(param, k, n, img, text, x, y, w, h=26, face=True, **kw):
        fg, hi, on = (F.INK, F.GOLD, F.DARK) if face else (F.HLINE, F.HPILL, (255, 255, 255))
        wg.append(dict(kind="legend", param=param, idx=k, n=n, x=int(x), y=int(y), w=w, h=h, img=img, text=text, fg=fg, hi=hi, on_fg=on,
                       size=18, track=1.0, **kw))

    # the three step toggles, each with its printed notes below (touch a note to select it; drag the lever too)
    for col, p in enumerate(("Tap Div", "Int 1 Div", "Int 2 Div")):
        x = cx_of(FACE_X, col)
        wg.append(dict(kind="lever", param=p, cx=x, cy=F.TOG_Y, pos=(-1, 0, 1), frames=3))
        for k, kind in enumerate(("quarter", "dot8", "eighth")):
            legend(p, k, 3, "lg_f%d_%d" % (col, k), kind, x + (k - 1) * 54 - 26, F.LEG_Y - 13, 52, note=kind, draw=face3d.note_legend)
    wg.append(dict(kind="lever", param="Preset", cx=c1, cy=F.PRE_Y, pos=(-1, 0, 1), s=0.8, frames=3))
    for k, (t, dx, y, w) in enumerate((("L", -66, F.PRE_Y, 40), ("LIVE", 0, F.LED_Y + 2, 58), ("R", 66, F.PRE_Y, 40))):
        legend("Preset", k, 3, "lg_preset_%d" % k, t, c1 + dx - w / 2, y - 13, w)
    # TAP/HOLD footswitch: TAP taps; HOLD (runaway) is its own key beside it. One LED: green = slowdown, red = hold
    wg.append(dict(kind="led", param="Slowdown", id="Tap LED", cx=c0, cy=F.LED_Y, colors=[GREEN_LED, RED_LED], strip="led_green.png", frames=2))
    wg.append(dict(kind="led", param="Hold", id="Hold", base="Tap LED", twin=True, seq=(0, 2), cx=c0, cy=F.LED_Y, strip="led_hold.png", frames=2))
    wg.append(dict(kind="button", param="Hold", cx=c0 + F.HOLD_DX, cy=F.LED_Y, w=58, h=29, trim=(9, 8), text="HOLD", sizes=[17], lit=(255, 96, 80),
                   ink=F.INK, ink_on=(44, 8, 12), on="btn_hold_on.png", off="btn_hold_off.png"))
    wg.append(dict(kind="stomp", param="Tap", cx=c0, cy=F.FS_Y, size=F.FS))
    # BYPASS: latching, or momentary with the MOTOBYP dip (two widgets, one shown at a time)
    wg.append(dict(kind="led", param="Engage", cx=c2, cy=F.LED_Y, colors=[RED_LED], strip="led_red.png", frames=2, when=("Mo To Byp", 0)))
    wg.append(dict(kind="led", param="Engage", id="Engage momentary", base="Engage", twin=True, seq=(1, 0), cx=c2, cy=F.LED_Y,
                   strip="led_red_inv.png", frames=2, when=("Mo To Byp", 1)))
    wg.append(dict(kind="stomp", param="Engage", cx=c2, cy=F.FS_Y, size=F.FS, when=("Mo To Byp", 0)))
    wg.append(dict(kind="stomp", param="Engage", id="Engage momentary", twin=True, cx=c2, cy=F.FS_Y, size=F.FS, when=("Mo To Byp", 1), momentary=True))
    # hidden: CLOCK and STAGES toggles, the SLOWDOWN and EXP keys
    wg.append(dict(kind="lever", param="Clock", cx=h0, cy=F.TOG_Y, pos=(-1, 1), frames=2))
    for k, t in enumerate(("FREE", "MPC")):
        legend("Clock", k, 2, "lg_clock_%d" % k, t, h0 - 64 + k * 68, F.LEG_Y - 13, 60, face=False)
    wg.append(dict(kind="lever", param="Stages", cx=h1, cy=F.TOG_Y, pos=(-1, 0, 1), frames=3))
    for k, t in enumerate(("4K", "8K", "16K")):
        legend("Stages", k, 3, "lg_stages_%d" % k, t, h1 + (k - 1) * 62 - 29, F.LEG_Y - 13, 58, face=False)
    wg.append(dict(kind="button", param="Slowdown", cx=h0, cy=F.KEY_Y, size=F.KEY_D, lines=["SLOW", "DOWN"], text_on="SLOW", sizes=[19, 19], lit=(120, 240, 150),
                   ink=F.HTEXT, ink_on=(10, 34, 26), on="btn_slow_on.png", off="btn_slow_off.png"))
    wg.append(dict(kind="button", param="Exp Active", cx=h2, cy=F.KEY_Y, size=F.KEY_D, text="EXP", text_on="EXP ON", sizes=[20], lit=(255, 196, 110),
                   ink=F.HTEXT, ink_on=(44, 26, 8), on="btn_exp_on.png", off="btn_exp_off.png"))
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


cell_defs_size = {}


def value_colour(w):
    return PRINT_LIT if w["cx"] < 640 else HID_TEXT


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
            if skin.baked(wd):
                ch.append(skin.entry_for(wd, H, remap, inval))
            elif k == "knob":
                name = cell_name(wd)
                cw, chh = cell_defs_size[name]
                ch.append(entry(p, name, obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2, cw, chh), "Yes", "Hide", "Always", remap=remap))
            elif k in ("legend", "pill"):
                bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
                ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
            elif k == "dip":
                ch.append(entry(p, "Button", button_data("dip_on.png", "dip_off.png", 1, 1),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        return ch

    tabs = []
    specs = [("PEDAL", 0, "bg_pedal.png", widgets_by_tab["face"], face_qrects(widgets_by_tab["face"], FACE_COLS)),
             ("HIDDEN", 1, "bg_pedal.png", widgets_by_tab["face"], face_qrects(widgets_by_tab["face"], HID_COLS, True)),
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


# Q-Link columns, one bank each, top to bottom
FACE_COLS = [["Mix", "Glide", "Tap Div", "Hold"], ["LPF", "Int 1", "Int 1 Div", "Preset"], ["Regen", "Int 2", "Int 2 Div", "Engage"]]
HID_COLS = [["Ramp Speed", "Time", "Clock", "Slowdown"], ["Drive", "BBD Noise", "Stages", "Expression"], ["Level", "Width", "Exp Active"]]


def face_qrects(face, cols, hidden=False):
    """One frame per column. The TAP footswitch belongs to the first one; the SLOWDOWN light stands on the other box."""
    side = [w for w in face if (w.get("cx", w.get("x", 0)) > 640) == hidden]
    return [skin.qrect(side, c + (["Tap"] if "Hold" in c else []), ch=CH) for c in cols]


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

    dips = [DIP_BANKS[0][1][0:4], DIP_BANKS[0][1][4:8], DIP_BANKS[1][1][0:4], DIP_BANKS[1][1][4:8]]
    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(FACE_COLS))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(HID_COLS))),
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
        if skin.baked(wd):
            skin.preview(im, wd, assets, norm_of, DEMO_TEXT.get(p, str(DEMO.get(p, ""))), font(FONT_SEMI, 21), value_colour)
        elif k == "knob":
            s = wd["size"]
            fi = int(round(norm_of(p) * 126))
            im.alpha_composite(frame(assets[wd["strip"]], fi, 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            py_ = wd["cy"] - s // 2 + s + wd["pill"]
            tracked(d, (wd["cx"], py_ + VAL_H / 2), DEMO_TEXT.get(p, str(DEMO.get(p, ""))), vf, rgba(wd["vcol"]), track=0.5)
        elif k in ("legend", "pill"):
            if wd["n"] > 1:
                on = int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"]
            else:
                on = norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--scene", help="only write the 3D scene for tools/stomp3d/bake.py into this folder")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    if a.scene:
        face3d.build(face_widgets()).export(a.scene)
        return
    global CH
    CH = stomp3d.Chassis(CHASSIS)
    face = skin.place(CH, face_widgets())
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    save("knob_mid.png", knob_strip(MIDI_KNOB))
    line = dict(color=POINTER, width=5.0, edge=(255, 226, 204, 130), r1=.80)
    skin.save_parts(CH, face, save, {"copper": line, "copper int": dict(line, sweep=face3d.INT_SWEEP, width=4.6)}, FONT_SEMI)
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

    bg_pedal = draw_pedal_tab()
    bg_dips, bg_midi = draw_dips_tab(), draw_midi_tab()
    # Value pills are printed into the backgrounds (an Image widget under the value label was not drawn on the MPC)
    for bg, widgets in ((bg_midi, midi_widgets()),):
        for wd in widgets:
            if wd["kind"] == "knob":
                bg.alpha_composite(pill_img(wd["pw"], wd["pillc"]), (wd["cx"] - wd["pw"] // 2, wd["cy"] - wd["size"] // 2 + wd["size"] + wd["pill"]))
    for n, im in (("bg_pedal.png", bg_pedal), ("bg_dips.png", bg_dips), ("bg_midi.png", bg_midi)):
        im.convert("RGB").save(os.path.join(a.out, n), optimize=True)

    # BENT page: the circuit-bent board (tools/bent_board.py + tools/bent_spec.py)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cell_defs = {}
    for wd in midi_widgets():
        if wd["kind"] == "knob":
            name = cell_name(wd)
            if name not in cell_defs:
                cd, cw, chh = knob_cell_def(wd["strip"], wd["size"], wd["vcol"], wd["pill"], wd["pw"])
                cell_defs[name] = cd
                cell_defs_size[name] = (cw, chh)
    cell_defs.update(skin.defs(face, value_colour))
    tui = build_tui({"face": face, "dips": dips_widgets(), "midi": midi_widgets()}, cell_defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for name, bg, wg, qr in (("PEDAL (clean)", bg_pedal, face, None), ("PEDAL", bg_pedal, face, face_qrects(face, FACE_COLS)[0]),
                                 ("HIDDEN", bg_pedal, face, face_qrects(face, HID_COLS, True)[1]),
                                 ("DIPS", bg_dips, dips_widgets(), dip_qrect(0)),
                                 ("MIDI", bg_midi, midi_widgets(), midi_qrect())):
            render_preview(bg, wg, assets, qr).convert("RGB").save(os.path.join(a.preview, "Bathhouse - %s.png" % name))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Bathhouse - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
