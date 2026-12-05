"""bent_spec.py - Bathhouse's BENT page: what goes on the slate board (drawn by tools/bent_board.py).

The board is the bucket brigade: four BBD chips U1-U4 in series, their two-phase clock driver U5 on the clock
oscillator (crystal Y1), the sequencer micro U6 that steps the clock, and the compander U7 around the chain. A rubber
duck floats in the copper. The bends:
  WOBBLE    two brass body contacts on the clock oscillator   -> the pitch wanders, mains hum rides the clock
  LEAK      a bodge resistor bleeding the bucket chain to ground -> long echoes fade and fizz
  WHINE     a wire from the clock line into the output        -> clock bleed-through, folded into the audio band
  CROSS     a photocell lit by an LED on the input            -> loud notes speed the clock (the repeats bend up)
  STARVE    a trimmer on the BBD bias                          -> one-sided clipping, quiet tails fall into a dead zone
  SKIP      a scratched trace on the sequencer's step pin      -> missed steps, random intervals
  COMP      the compander: matched / mistracking / pumped
  BEND      the toggle that switches all of it in (down = the stock pedal)

Slate solder mask (bathhouse stone), a rubber duck in the copper, REV GC-10. The slate mask and the duck are
registered here, not in bent_board.py, so that file stays identical in every plugin (Revolver's way).
"""

import bent_board as bb

bb.MASKS.setdefault("slate", dict(sub=(18, 26, 32), pour=(54, 70, 82), hi=(66, 84, 98), hi2=(92, 112, 128),
                                  hatch=(86, 106, 122), panel=(12, 16, 20), line=(210, 220, 228), dim=(188, 200, 210),
                                  edge=(8, 12, 16), bevel=(80, 98, 114)))

_mascot_mask = bb.mascot_mask


def _duck_mask(kind, x, y, s=1.0):
    """A rubber duck bobbing on a ripple (Bathhouse's mascot)."""
    if kind != "duck":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def ell(cx, cy, rx, ry, fill=255):
        ax, ay = T(cx, cy)
        bb._ell(d, ax, ay, rx * s, ry * s, fill)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    ell(104, 100, 78, 40)                                                  # body
    poly([(30, 100), (14, 58), (36, 66), (56, 84)])                        # tail
    ell(150, 48, 34, 32)                                                   # head
    poly([(176, 44), (214, 50), (204, 60), (176, 62)])                     # beak
    ell(158, 40, 5.5, 5.5, 0)                                              # eye
    ell(98, 96, 40, 20, 0); ell(98, 96, 33, 14)                            # wing (cut, then filled smaller)
    for k in range(3):                                                     # ripples under it
        y0 = 150 + k * 14
        extras.append((bb.bezier(T(10 + k * 20, y0), T(70, y0 - 10), T(140, y0 + 10), T(200 - k * 20, y0), 30), 1.6))
    for k in range(4):                                                     # bubbles
        dots.append((T(226 + k * 10, 30 - k * 12)[0], T(226 + k * 10, 30 - k * 12)[1], (3.6 - k * 0.6) * s))
    return m, extras, dots


bb.mascot_mask = _duck_mask

Y1 = (108, 250)      # clock crystal
U5 = (290, 300)      # two-phase clock driver
BBD_X = (446, 556, 666, 776)   # U1..U4, the bucket chain
BBD_Y = 262
LDR = (1086, 228)    # CROSS photocell
LED = (1150, 228)    # its LED
BIAS = (150, 412)    # STARVE trimmer
U6 = (520, 418)      # sequencer micro
U7 = (800, 418)      # compander


def parts(d, lyr):
    _ = lyr
    # the clock: crystal, two body contacts (WOBBLE) and the driver
    bb.crystal(d, Y1[0], Y1[1], "1.000")
    bb.silk_text(d, (Y1[0] - 12, Y1[1] - 32), "Y1", 13)
    bb.body_contact(d, 188, 214)
    bb.body_contact(d, 238, 214)
    bb.dip(d, U5[0], U5[1], 8, 86, 40, ["CLK", "2-PHASE"], print_size=12)
    bb.silk_text(d, (U5[0] - 64, U5[1] + 26), "U5", 13)
    bb.ceramic(d, Y1[0] + 54, Y1[1] + 6, 9, "33p")
    # the bucket brigade: four chips in series
    for k, bx in enumerate(BBD_X):
        bb.dip(d, bx, BBD_Y, 8, 86, 40, ["BBD", "4096"], print_size=12)
        bb.silk_text(d, (bx - 40, BBD_Y + 26), "U%d" % (k + 1), 13)
    bb.resistor(d, 470, 528, 214)                       # LEAK: the bodge resistor to ground
    bb.silk_text(d, (536, 206), "R?", 13)
    bb.electrolytic(d, 860, 226, 13, "10u")
    bb.film_box(d, 850, 300, 40, 18, "4n7")
    # CROSS: the photocell and the LED that lights it
    bb.ldr(d, LDR[0], LDR[1])
    bb.led(d, LED[0], LED[1], 9)
    bb.silk_text(d, (LDR[0] - 12, LDR[1] + 20), "LDR1", 12)
    # STARVE: the bias trimmer
    bb.trimpot(d, BIAS[0], BIAS[1], 28, 120)
    bb.silk_text(d, (BIAS[0] - 22, BIAS[1] + 20), "BIAS", 13)
    # the sequencer micro and the compander
    bb.dip(d, U6[0], U6[1], 20, 170, 52, ["STEP SEQ", "MCU"], print_size=14)
    bb.silk_text(d, (U6[0] - 106, U6[1] - 6), "U6", 14)
    bb.dip(d, U7[0], U7[1], 16, 120, 46, ["COMPANDER", "2:1"], print_size=12)
    bb.silk_text(d, (U7[0] - 82, U7[1] - 6), "U7", 14)


PRODUCT = "Bathhouse"
TABS = ["PEDAL", "HIDDEN", "DIPS", "MIDI", "BENT"]
ACTIVE = 4
DEMO = {"Wobble": (0.45, "45 %"), "Leak": (0.3, "30 %"), "Whine": (0.0, "Off"), "Cross": (0.55, "55 %"),
        "Starve": (0.2, "20 %"), "Skip": (0.6, "60 %"), "Comp": (1, ""), "Bend": (1, "")}

SPEC = dict(
    mask="slate",
    title="BATHHOUSE",
    rev="REV GC-10",
    mascot=("duck", 1030, 292, 0.58),
    seed=10,
    top=[
        dict(kind="knob", param="Wobble", name="Wobble", to=(213, 200), pad_dx=213 - 23),
        dict(kind="knob", param="Leak", name="Leak", to=(499, 200), pad_dx=499 - 343),
        dict(kind="knob", param="Whine", name="Whine", to=(810, 196), pad_dx=810 - 663),
        dict(kind="knob", param="Cross", name="Cross", to=(LDR[0], 200), pad_dx=LDR[0] - 983),
    ],
    bottom=[
        dict(kind="knob", param="Starve", name="Starve", to=(BIAS[0], 432), pad_dx=BIAS[0] - 23),
        dict(kind="knob", param="Skip", name="Skip", to=(U6[0], 434), pad_dx=U6[0] - 343),
        dict(kind="seg", param="Comp", name="Comp", options=["Match", "Mistrk", "Pump"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(Y1[0] + 30, Y1[1]), (180, 250), (210, 280), (U5[0] - 44, 280)],          # crystal -> clock driver
        [(U5[0] + 44, 292), (360, 292), (380, 272), (BBD_X[0] - 44, 272)],          # clock -> the chain
        [(BBD_X[0] + 44, 252), (BBD_X[1] - 44, 252)],                              # U1 -> U2
        [(BBD_X[1] + 44, 252), (BBD_X[2] - 44, 252)],                              # U2 -> U3
        [(BBD_X[2] + 44, 252), (BBD_X[3] - 44, 252)],                              # U3 -> U4
        [(BBD_X[3] + 44, 270), (830, 270), (850, 290)],                            # U4 -> output filter
        [(U6[0] + 86, 396), (640, 396), (660, 376), (660, 330), (U5[0] + 30, 330), (U5[0] + 30, 322)],   # MCU -> clock
        [(U7[0] - 60, 410), (U6[0] + 86, 410)],
    ],
    parts=parts,
    wires=[
        ((200, 222), (240, 280), (250, 300), (U5[0] - 40, U5[1] + 6), (236, 236, 236)),              # body contacts -> clock
        ((U5[0] + 40, U5[1] + 14), (520, 340), (760, 330), (850, 300), (60, 160, 236)),               # WHINE: clock -> output
        ((LED[0], LED[1] + 12), (1120, 300), (980, 330), (U7[0] + 58, U7[1] - 10), (240, 200, 40)),   # CROSS: input -> LED
    ],
    leads=[((LDR[0] - 10, LDR[1] + 14), (U5[0] + 20, U5[1] - 22), 200, 340, (220, 40, 40), 60)],
    glue=[(LDR[0] + 30, LDR[1], 46, 20)],
    kapton=[(U6[0] + 40, U6[1] + 24, 46, 14, 8, 31)],
    sticker=(1206, 400),
    notes=[
        (150, 156, "touch me", 20, -4),
        (486, 156, "leaky", 20, 3),
        (764, 156, "clock bleed", 19, -2),
        (1024, 160, "louder = higher", 18, 3),
        (60, 440, "starve it", 20, -5),
        (350, 452, "skips a step", 19, -3, bb.PAINT_RED),
        (680, 446, "breathing...", 19, -3),
        (1090, 446, "flip it", 20, -5),
    ],
    arrows=[[(1040, 196), (1060, 210), (1074, 222)]],
    circles=[(U6[0], U6[1], 104, 40)],
    skulls=[(1236, 190, 10)],
    stars=[(40, 186), (1244, 456)],
    tag=(940, 196),
    legend=(566, 316),
)
