"""Bathhouse's PEDAL / HIDDEN page as a stomp3d scene (0.2.0): the artwork, the hardware, in the flat page's own positions.
The navy pedal with its copper knobs, gold print and cyan name plate, and its midnight-blue hidden-options panel, lie side
by side on the desk. make_skin.py --scene exports it, tools/stomp3d/bake.py bakes it into tools/chassis/.
MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "stomp3d"))
import stomp3d  # noqa: E402
import gc_mark  # noqa: E402
import skin  # noqa: E402

SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
K = stomp3d.K

FACE = (10, 6, 612, 616)
HID = (658, 6, 612, 616)
STRIP = 204
K1Y, K2Y = 62, 225
HK1Y, HKNOB = 70, 76                      # hidden panel: its top row stands clear of the border
HNAME_DY, HWIN_DY = 48, 75
KNOB, INT_KNOB, EXP_KNOB = 82, 62, 66
NAME_DY, WIN_DY = 51, 79                 # printed name / value window centres below a knob's centre
NAME2_DY, WIN2_DY = 55, 83               # the same for the second row, clear of the interval rings
WIN_W, WIN_H = 108, 27
TOG_Y = 373
LEG_Y = 410                              # notes under the toggles
MOD_Y = 435                              # modulation icons
PLATE_Y, PLATE_W, PLATE_H = 468, 300, 42
SUB_Y = 501
LED_Y, FS_Y, FS = 523, 576, 72
HOLD_DX = 56
PRE_Y = 565
KEY_Y, KEY_D = 556, 108
RS_Y = 492                               # EXPRESSION knob
INT_SWEEP = 270.0                        # INT knobs: the pointer sweep matches the printed interval ring
# one name per detent, where it stands round the knob (right half; the left half mirrors it), and its true angle
INT_RIGHT = (("4th", 33, -49, 27), ("5th", 55, -33, 54), ("oct", 64, -12, 81), ("oct+5", 67, 10, 108), ("2", 57, 31, 135))

NAVY, NAVY_LO = (52, 56, 102), (32, 35, 72)
MID, MID_LO = (32, 35, 70), (17, 18, 40)
GOLD = (228, 194, 128)                   # foil, badges and lit notes
INK = (234, 206, 150)                    # small words: plain warm-gold ink
DARK = (28, 28, 58)
PLATE, PLATE_INK = (140, 208, 228), (20, 32, 72)
CYAN = (164, 216, 236)
HTEXT = (232, 236, 250)
HLINE = (172, 190, 232)
HPILL = (92, 104, 172)


def cx(panel, col):
    return panel[0] + STRIP // 2 + STRIP * col


# --- notes and modulation icons (d = anything that draws in the units given) ------------------------------------------
def note(d, kind, x, y, s, col):
    """A quarter, an eighth or a dotted eighth note, about 2 s tall, centred on (x, y)."""
    hx, hy = x - s * .22, y + s * .62
    head = [(hx + s * (.42 * math.cos(t) * .94 - .28 * math.sin(t) * -.34), hy + s * (.28 * math.sin(t) * .94 - .42 * math.cos(t) * .34))
            for t in (math.tau * i / 40 for i in range(40))]
    d.polygon(head, fill=col)
    sx, w = hx + s * .34, s * .15
    d.polygon([(sx - w / 2, hy - s * .1), (sx - w / 2, y - s), (sx + w / 2, y - s), (sx + w / 2, hy - s * .1)], fill=col)
    if kind != "quarter":
        top, bot = [], []
        for i in range(13):                                               # the flag: a curved, tapering stroke
            t = i / 12
            fx, fy = sx + s * .62 * math.sin(t * 1.9) * .98, y - s + s * .92 * t
            top.append((fx, fy))
            bot.append((fx - s * .02, fy + s * .34 * (1 - t) + s * .03))
        d.polygon(top + bot[::-1], fill=col)
    if kind == "dot8":
        q = s * .165
        d.ellipse([hx + s * 1.02 - q, hy - q, hx + s * 1.02 + q, hy + q], fill=col)


def note_legend(w, on):
    S = 8
    im = Image.new("RGBA", (w["w"] * S, w["h"] * S), tuple(w["hi"] if on else w["fg"]) + (0,))
    d = ImageDraw.Draw(im)
    if on:
        d.rounded_rectangle([S, S, im.width - S - 1, im.height - S - 1], radius=im.height / 2 - S, fill=tuple(w["hi"]) + (255,))
    note(d, w["note"], im.width / 2, im.height / 2, 9.6 * S, tuple(w["on_fg"] if on else w["fg"]) + (255,))
    return stomp3d.downsample(im, w["w"], w["h"])


def mod_icon(d, kind, x, y, s, col, w=2.2):
    """The modulation legends: steady / twitchy / abrupt, triangle / sine / square."""
    h = s * .62
    pts = {"steady": [(-s, h), (s, -h)],
           "twitchy": [(-s + k * s / 3.5, (h if k % 2 == 0 else -h) * (.45 + .55 * k / 7)) for k in range(8)],
           "abrupt": [(-s, h), (-s * .4, h), (-s * .4, 0), (s * .25, 0), (s * .25, -h), (s, -h)],
           "tri": [(-s, h), (0, -h), (s, h)],
           "sine": [(-s + 2 * s * k / 36, -h * math.sin(math.tau * k / 36)) for k in range(37)],
           "square": [(-s, h), (-s, -h), (0, -h), (0, h), (s, h), (s, -h)]}[kind]
    d.line([(x + a, y + b) for a, b in pts], fill=col, width=w)


def meander(x0, y0, u):
    """One Greek key, 4 x 4 units, as a polyline that runs on into the key below it."""
    return [(x0 + a * u, y0 + b * u) for a, b in ((0, 4.7), (0, 0), (4, 0), (4, 3.2), (1.5, 3.2), (1.5, 1.6), (2.7, 1.6))]


def gilt(pr, draw):
    """Gold rules: the same strokes as ink (always readable) and as foil (they glint)."""
    draw(pr.d, INK)
    with pr.layer(opacity=.7, foil=True) as f:
        draw(f, GOLD)


def name_plate(pr, x, y, w, h):
    """The raised cyan plate with the stencilled name sunk into it, and a Greek-key column at each end."""
    def mask(draw):
        m = Image.new("L", pr.im.size, 0)
        draw(stomp3d.ScaledDraw(m))
        return m
    box = (x - w / 2, y - h / 2, x + w / 2, y + h / 2)
    with pr.layer(opacity=.6, blur=2.2) as d:                               # it stands a little proud: a soft shadow
        d.rectangle([box[0] + 1, box[1] + 2, box[2] + 2, box[3] + 4], fill=(10, 12, 34, 255))
    grad = Image.new("RGBA", (1, 32))
    for i in range(32):
        t = i / 31
        grad.putpixel((0, i), tuple(int(a + (b - a) * t) for a, b in zip((142, 204, 224), (110, 176, 202))) + (255,))
    pr.paste(grad.resize((int(w * K), int(h * K)), Image.BICUBIC), box[0], box[1])
    pr.d.rectangle(box, outline=(214, 242, 250), width=1.1)
    pr.d.rectangle([box[0] + 3, box[1] + 3, box[2] - 3, box[3] - 3], outline=(70, 128, 158), width=.8)
    # the letters, then the stencil's bridges
    size, track = 34.5, 4.0
    f = ImageFont.truetype(SEMI, int(size * K))
    word = "BATHHOUSE"
    ws = [f.getlength(c) / K for c in word]
    tot = sum(ws) + track * (len(word) - 1)
    cap = f.getbbox("H")
    ch = (cap[3] - cap[1]) / K
    letters = Image.new("L", pr.im.size, 0)
    d = ImageDraw.Draw(letters)
    u, top = x - tot / 2, y - ch / 2
    for c, cw in zip(word, ws):
        d.text((u * K, top * K - cap[1]), c, font=f, fill=255)
        for at in {"E": (.44,), "B": (.47,), "T": (.27, .73)}.get(c, (.5,)):
            d.rectangle([(u + cw * at - 1.25) * K, (top - 1) * K, (u + cw * at + 1.25) * K, (top + ch + 1) * K], fill=0)
        u += cw + track
    ink = Image.new("RGBA", pr.im.size, PLATE_INK + (0,))
    ink.putalpha(letters)
    pr.im.alpha_composite(ink)
    pr.note(word, (x - tot / 2, y - ch / 2, x + tot / 2, y + ch / 2), size, PLATE_INK)
    # Greek-key columns
    unit = (h - 7) / 9.4
    keys = []

    def columns(d, fill=None, line=CYAN + (255,)):
        for s in (-1, 1):
            c = x + s * (w / 2 + 16)
            d.rectangle([c - 10.5, box[1], c + 10.5, box[3]], outline=line, width=1.5)
            for k in range(2):
                p = meander(c - 2 * unit * .93, box[1] + 3.7 + 4.7 * unit * k, unit)
                p = [((c + (a - c) * .93), b) for a, b in p]
                if k:
                    p[0] = (p[0][0], p[0][1] - .7 * unit)
                d.line([(2 * c - a, b) for a, b in p] if s > 0 else p, fill=line, width=1.6)
    columns(pr.d)
    pr.raise_mask(mask(lambda d: (d.rectangle(box, fill=255), columns(d, line=255))), 78)
    pr.raise_mask(letters, 20, .8)
    return keys


def build(widgets):
    """widgets = make_skin.face_widgets(): every live control in flat positions."""
    copper = dict(shape="spun", height=.30, skirt=(230, 164, 130), cap_color=(252, 208, 180), metal=1.0, rough=.33)
    sc = stomp3d.Scene(
        slabs=[dict(id="face", rect=list(FACE), height=.95, radius=30, color=NAVY, color2=NAVY_LO, finish="gloss", bevel=.085,
                    jacks=[[-1, 330], [-1, 440], [1, 330], [1, 440]], dips=[[210, 310], [322, 422]]),
               dict(id="hidden", rect=list(HID), height=.42, radius=24, color=MID, color2=MID_LO, finish="satin", bevel=.07)],
        styles={"copper": copper, "copper int": dict(copper, height=.26)})
    pr = sc.print
    f0, f1, f2 = (cx(FACE, c) for c in range(3))
    clip = Image.new("L", pr.im.size, 0)
    ImageDraw.Draw(clip).rounded_rectangle([v * K for v in (FACE[0] + 12, FACE[1] + 12, FACE[0] + FACE[2] - 12, FACE[1] + FACE[3] - 12)], radius=20 * K, fill=255)
    # ---- the pedal: rings on still water, tone on tone, spreading from the plate
    fade = Image.new("L", (1, 64))
    for i in range(64):
        fade.putpixel((0, i), int(255 * min(1, max(0, (i / 63 - .50) / .16))))
    fade = ImageChops.multiply(clip, fade.resize(pr.im.size, Image.BICUBIC))
    with pr.layer(opacity=.07, mask=fade) as d:
        for k in range(1, 16):
            a, b = 150 + 27 * k, 18 + 17 * k
            d.ellipse([f1 - a, PLATE_Y - b, f1 + a, PLATE_Y + b], outline=CYAN + (255,), width=2.0 - .05 * k)
    for c, names in ((f0, ("MIX (RAMP)", "GLIDE")), (f1, ("LPF", None)), (f2, ("REGEN", None))):
        for y, t in ((K1Y + NAME_DY, names[0]), (K2Y + NAME2_DY, names[1])):
            if t:
                pr.text((c, y), t, SEMI, 23, INK, track=1.8)
    for c, badge, alt in ((f1, "INT 1", "(SPEED)"), (f2, "INT 2", "(DEPTH)")):
        y = K2Y + NAME2_DY
        pr.d.rounded_rectangle([c - 63, y - 11, c - 4, y + 11], radius=11, fill=GOLD)
        pr.text((c - 33.5, y), badge, SEMI, 18.5, DARK, track=.8)
        pr.text((c + 33, y), alt, SEMI, 17.5, INK, track=.3)
        # the interval ring
        pr.text((c, K2Y - 55.5), "OFF", SEMI, 17.5, INK, track=.3)
        for t, dx, dy, deg in INT_RIGHT:
            for s in (-1, 1):
                name = {"2": "+2" if s > 0 else "-2"}.get(t, t)
                pr.text((c + s * dx, K2Y + dy), name, SEMI, 17.5, INK, track=0)
                if deg > 50:                                              # ticks, where the knob does not stand before them
                    a = math.radians(deg)
                    pr.d.line([(c + s * math.sin(a) * r, K2Y - math.cos(a) * r) for r in (36, 41)], fill=INK, width=1.7)
    for c, t in ((f0, "(TAP)"), (f1, "STEP 1"), (f2, "STEP 2")):
        y = TOG_Y - 37
        pr.text((c, y), t, SEMI, 18, INK, track=1.8)
        if c != f0:                                                       # gold bracket from the caption down to the toggle
            gilt(pr, lambda d, col: [d.line([(c + s * 38, y), (c + s * 59, y), (c + s * 59, y + 27)], fill=col, width=1.6) for s in (-1, 1)])
    for c, kinds in ((f1, ("steady", "twitchy", "abrupt")), (f2, ("tri", "sine", "square"))):
        for k, kind in enumerate(kinds):
            x = c + (k - 1) * 54
            mod_icon(pr.d, kind, x, MOD_Y, 11, INK)
            pr.note("mod icon " + kind, (x - 12, MOD_Y - 8, x + 12, MOD_Y + 8), None, INK)
        pr.text((c - 79, MOD_Y), "(", SEMI, 17.5, INK, track=0)
        pr.text((c + 79, MOD_Y), ")", SEMI, 17.5, INK, track=0)
    name_plate(pr, f1, PLATE_Y, PLATE_W, PLATE_H)
    pr.text((f1, SUB_Y), "ANALOG DELAY / PITCH SHIFTER", SEMI, 17.5, CYAN, track=-.35)
    pr.text((f0 - 44, LED_Y), "TAP", SEMI, 18, INK, track=1.2)
    pr.text((f2 + 53, LED_Y), "BYPASS", SEMI, 18, INK, track=1.0)
    pr.text((f1, 602), "PRESET", SEMI, 17.5, INK, track=2)
    pr.text((FACE[0] + 21, PLATE_Y), "OUT", SEMI, 18.5, INK, track=1.4, angle=90)
    pr.text((FACE[0] + FACE[2] - 21, PLATE_Y), "IN", SEMI, 18.5, INK, track=1.4, angle=90)
    # ---- the hidden panel
    h0, h1, h2 = (cx(HID, c) for c in range(3))
    pr.d.rounded_rectangle([HID[0] + 9, HID[1] + 9, HID[0] + HID[2] - 9, HID[1] + HID[3] - 9], radius=17, outline=HLINE, width=1.2)
    for c in (1, 2):
        for y in range(28, 600, 9):
            pr.d.ellipse([HID[0] + STRIP * c - 1.1, y, HID[0] + STRIP * c + 1.1, y + 2.2], fill=(98, 112, 158))
    pr.text((HID[0] + 23, 520), "HIDDEN OPTIONS", SEMI, 17.5, HLINE, track=3.2, angle=90)
    for c, names, under in ((h0, ("RAMP SPEED", "TIME"), ("MIX", "GLIDE")), (h1, ("DRIVE", "BBD NOISE"), ("LPF", "INT 1")), (h2, ("LEVEL", "WIDTH"), ("REGEN", "INT 2"))):
        for ky, ny, t, u in zip((HK1Y, K2Y), (HK1Y + HNAME_DY, K2Y + HNAME_DY), names, under):
            pr.text((c, ny), t, SEMI, 20, HTEXT, track=1.4)
            pr.text((c - 37, ky - 34), u, SEMI, 17.5, HLINE, track=.5, anchor="rm")
    for c, y, a, b in ((h0, HK1Y, "SLOW", "FAST"), (h1, HK1Y, "CLEAN", "HOT"), (h0, K2Y, "SHORT", "LONG"), (h2, K2Y, "MONO", "WIDE")):
        pr.text((c - 60, y + 30), a, SEMI, 17.5, HLINE, track=.4)
        pr.text((c + 60, y + 30), b, SEMI, 17.5, HLINE, track=.4)
    for k in range(8):                                                    # noise: hiss growing to the right
        x, h = h1 + 50 + k * 4, 1.8 + k * 1.35
        pr.d.line([(x, K2Y - 33 - h), (x, K2Y - 33 + h)], fill=HLINE, width=1.7)
    pr.note("noise icon", (h1 + 49, K2Y - 44, h1 + 79, K2Y - 22), None, HLINE)
    pr.text((h0, TOG_Y - 37), "CLOCK", SEMI, 19, HLINE, track=1.6)
    pr.text((h1, TOG_Y - 37), "STAGES (CHIPS)", SEMI, 19, HLINE, track=1.2)
    for k, t in enumerate(("MPC: TIME PICKS A", "NOTE VALUE AT THE", "SONG TEMPO, THE", "STEPS LOCK TO THE", "BAR. TAP ALWAYS", "WINS UNTIL YOU", "MOVE TIME.")):
        pr.text((h2, TOG_Y - 31 + 19 * k), t, SEMI, 17.5, HTEXT if k == 0 else HLINE, track=.3)
    pr.mark(gc_mark, h0, 450, 98, HTEXT)
    pr.text((h0, KEY_Y - 68), "SEQUENCER", SEMI, 18, HLINE, track=1.4)
    pr.text((h2, KEY_Y - 68), "EXPRESSION", SEMI, 18, HLINE, track=1.4)
    pr.text((h1, RS_Y + 48), "EXPRESSION", SEMI, 20, HTEXT, track=1.4)
    # ---- hardware from the live table
    on_face = lambda w: w["cx"] < 640  # noqa: E731
    skin.scene(sc, widgets, SEMI, window=lambda w: (20, 21, 50) if on_face(w) else (8, 9, 24),
               rim=lambda w: (120, 122, 170) if on_face(w) else (84, 94, 142), key=(36, 40, 82))
    return sc
