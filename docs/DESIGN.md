# Bathhouse engineering notes

Engineering notes: signal flow, algorithms, limits. The user manual is [MANUAL.md](MANUAL.md).

Sources: the product page, manual and MIDI manual of the original pedal, and photos of its panel. All DSP is original
and MIT-licensed. No code was copied.

## Files

* `src/bath_engine.h`: the DSP, with no framework dependency. It holds the BBD line, the step sequencer, the LFO, the
  ramper and the BENT bends.
* `src/bath_params.h`: the frozen parameter order and the CC map.
* `src/Bathhouse.cpp`: parameters, tap tempo, MPC sync, ramping/expression, the preset hold, staged state load and
  programs.
* `tools/make_skin.py`: the whole skin from code (PEDAL, HIDDEN, DIPS, MIDI), with layout checks and previews.
* `tools/bent_board.py` (the shared BENT page renderer) and `tools/bent_spec.py` (this board: slate mask, duck).
* `tests/dsp_test.cpp`: timing, pitch, sequence, bypass/trails, Bend-off bit identity, modulation, stability and CPU.
* `tests/plugin_e2e.cpp`: the real library under Linux. It checks for no host calls or threads, the preset hold, and
  UI-vs-audio stress.

## Engine

* **The BBD line.** Up to 16384 buckets (four 4096-stage chips). The ring advances r buckets per output sample:
  `r = stages / (delay x fs)`, clamped between `stages / (40 s x fs)` and 32. It is written through an interpolated
  input and read as the average of the buckets that pass in one sample. Below r = 1 the buckets hold, so long and
  low steps turn grainy, as on the pedal.
* **Filters around the chips.** Anti-alias and reconstruction SVFs track the clock (0.42 of the bucket rate, capped at
  12 kHz). After them come the LPF knob (resonant SVF), a 40 Hz high-pass and an NE570-style 2:1
  compander around the chain. Hiss enters inside the line (BBD Noise), so the expander breathes it.
* **Why it pitch-shifts.** Changing r re-times audio that is already in the buckets, so it comes out at the new
  speed. The pitch ratio is exactly the clock ratio. Audio that enters later is only delayed by the new time.
* **Sequencer.** The steps are BASE, then INT 1, then INT 2. A step whose INT is OFF (noon) is skipped. The delay of
  each step is `base / cumulative ratio`, so INT 2 stacks on INT 1. Each step's length is the tap time × 1, 0.75 or
  0.5, set by its own toggle. SLOWDOWN doubles every length. STEP mode advances one step per tap instead of in time.
  With CLOCK = MPC and the transport running, the cycle position comes from the song position, so the steps lock to
  the bar.
* **Glide.** The clock slides in the log-delay domain, so every glide sounds like a musical portamento, whatever the
  interval.
* **Regen.** `1.16 × s^0.85`, so it passes unity at about 3 o'clock. Above that, a soft clip in the loop keeps the
  runaway bounded. HOLD sets the feedback to 1.18 (the pedal's runaway).
* **Modulation dip.** INT 1 sets the LFO speed (0.05-12 Hz) and INT 2 the depth (0 to ±12 semitones, squared
  curve). The centre toggle sets the randomness: steady, twitchy, or abrupt. Randomness applies only in the second
  half of each cycle, as the manual describes. The right toggle sets the shape (triangle, sine, square). The LFO
  moves the clock.
* **Bypass.** With TRAILS on, the input closes and the echoes ring out. With TRAILS off, the wet path fades and the
  buckets are cleared once silent. MO TO BYP turns the BYPASS footswitch into a momentary switch.
* **Stages switch.** Switching re-reads the ring at another length, so the wet output ducks for 12 ms.
* **Ramping.** The left dip bank chooses which knobs ramp: LPF, Regen, Glide, Int 1, Int 2. Each has a Rise or Fall
  dip on the right bank. BOUNCE loops the ramp, SWEEP picks Bottom or Top, and RAMP SPEED sets the period. With
  Exp Active, the expression knob drives the same knobs. With no dips assigned, expression drives MIX.
* **Preset toggle.** L and R recall a slot; LIVE plays the knobs. A recalled value keeps playing until its control
  moves, then the control takes over. Save L and Save R store the slots.

## Interpretations (the manuals give no numbers)

| What | Bathhouse |
|---|---|
| TIME knob (plugin-only "missing knob") | 25 ms to 8 s, exponential; synced: 1/16 to 2 Bars |
| Longest delay | 40 s (four chips at the lowest clock) |
| LPF | 250 Hz to 18 kHz, exponential |
| Regen runaway | about 3 o'clock; HOLD = 1.18 |
| Glide | 2 ms to 3 s |
| Intervals | just ratios (1/4, 1/3, 1/2, 2/3, 3/4, 4/3, 3/2, 2, 3, 4) |
| Level | 100 = 0 dB, 127 = +6 dB |

## BENT (REV GC-10, slate board, rubber duck)

| Bend | What it does |
|---|---|
| Wobble | A finger on the clock oscillator: slow drift plus 50 Hz hum on the clock. |
| Leak | The buckets lose charge, so long echoes fade and fizz. |
| Whine | Clock bleed-through, aliased into the audio band. It steps with the pitch. |
| Cross | The input envelope speeds up the clock, so loud notes bend the repeats up. |
| Starve | Starved bias: one-sided clipping, and quiet tails fall into a dead zone. |
| Skip | The sequencer misses steps and lands on random intervals. |
| Comp | The compander tracks normally (Matched), mistracks (Mistrack), or pumps (Pumped). |

The bends use their own random generator and run only while Bend is up. `testBendOff` proves that Bend down is
bit-identical to the stock path.

## Threads

* No host calls, no threads, and no parameter writes from the plugin.
* TAP and SAVE act on any change of their parameter.
* prepare and reset only raise a flag; the audio thread resets the engine at the start of the next block.
* setState stages the values; the audio thread applies them.

## 3D face (0.2.0, 2026-12-22)

Skin only; `skins/Q-Links.json` is byte-identical to 0.1.3's. PEDAL and HIDDEN are one baked page: `tools/face3d.py` holds the
artwork and the flat positions, `tools/stomp3d/` is the family kit (its README has the loop), `tools/chassis/` the checked-in
results. Re-bake with `python tools/stomp3d/bake.py` (Blender 5.1); `build_all.py` never needs Blender.
INT 1 and INT 2 are 62 px knobs (the others on the pedal 82, on the hidden panel 76), so every interval name of their rings stays readable. One physical LED over TAP shows
SLOWDOWN (green) and HOLD (red); HOLD is a real key. The BYPASS pair for MOTOBYP shares one rendered switch and LED (`twin` in the table).
The Greasy.wtf mark stands on the hidden panel, where it has room to be read.
