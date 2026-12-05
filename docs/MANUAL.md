# Bathhouse manual

Bathhouse is a stereo delay effect for standalone Akai MPCs. It models four 4096-stage bucket-brigade (BBD) chips in
series. A step sequencer changes the clock of the chips. When the clock changes, the audio in the line plays back at a
different speed, so the repeats change pitch. The layout and the MIDI CC values follow a Thermae-style pedal.

Not affiliated with or endorsed by the makers of the original hardware.

## How it works

The sequencer has three steps: BASE, INT 1 and INT 2. Then it goes back to BASE.

- BASE plays the echo at the base time.
- INT 1 shifts the pitch by the Int 1 interval.
- INT 2 shifts the pitch by the Int 2 interval, on top of Int 1.
- A step whose interval is Off is skipped.
- Each step lasts a quarter, a dotted eighth or an eighth of the base time. Its toggle sets the length.
- Glide slides the pitch from one step to the next.
- Regen feeds the output back into the line, so the pitch shifts stack.

The base time comes from one of three sources:

1. **Tap tempo.** Two touches of TAP set the base time (30 ms to 20 s apart).
2. **MPC tempo.** With Clock = MPC and no tap, Time sets a note value at the song tempo. While the song plays, the
   steps lock to the bar.
3. **Time knob.** With Clock = Free and no tap, Time sets the base time in seconds.

A tap time stays until you move Time.

## PEDAL page

| Control | Range | What it does |
|---|---|---|
| Mix | Dry, 1-99 %, Wet | Sets the balance between the dry and the wet signal. |
| LPF | 250 Hz to 18 kHz | Sets the low-pass filter on the repeats. |
| Regen | 0 to 106, Runaway | Sets the feedback. Near 3 o'clock the repeats start to grow. |
| Glide | 2 ms to 3 s | Sets the time of the pitch slide between steps. |
| Int 1 | -2 Oct, -Oct -5th, -Oct, -5th, -4th, Off, +4th, +5th, +Oct, +Oct +5th, +2 Oct | Sets the interval of step 2. With the Modulation dip on, it sets the LFO speed (0.05 to 12 Hz). |
| Int 2 | same as Int 1 | Sets the interval of step 3, added to Int 1. With the Modulation dip on, it sets the LFO depth (0 to 12 semitones). |
| Tap Div | Quarter, Dot 8th, Eighth | Sets the length of the BASE step. |
| Int 1 Div | Quarter, Dot 8th, Eighth | Sets the length of the INT 1 step. With the Modulation dip on: Steady, Twitchy, Abrupt randomness. |
| Int 2 Div | Quarter, Dot 8th, Eighth | Sets the length of the INT 2 step. With the Modulation dip on: Triangle, Sine, Square shape. |
| TAP | touch | Each touch is one tap. With the Step dip on, each touch moves to the next step. |
| Hold | Off, On | Sets the feedback above unity. The repeats grow until you turn it off. It latches. |
| Preset | Left, Live, Right | Live plays the controls. Left and Right recall a saved slot. |
| Bypass | Off, On | Turns the effect on or off. |

**Preset slots.** Save Left and Save Right (MIDI page) store the current settings. Set Preset to Left or Right to hear
a slot. The controls on the screen do not move. When you move a control, that control takes over from the slot. The
slots save with the project.

## HIDDEN page

| Control | Range | What it does |
|---|---|---|
| Ramp Speed | 30 s to 0.1 s | Sets the time of one ramp cycle. |
| Time | 25 ms to 8 s (Free); 1/16 to 2 Bars (MPC) | Sets the base time when there is no tap. |
| Clock | Free, MPC | MPC follows the song tempo. Free uses seconds. |
| Slowdown | Off, On | Doubles the length of each step. |
| Drive | -6 dB to +12 dB | Sets the level into the BBD model. |
| BBD Noise | Off to 100 % | Adds hiss inside the line, as in a real BBD. |
| Stages | 4K, 8K, 16K | Uses one, two or four chips. More chips give longer and cleaner repeats. |
| Width | Mono to 100 % | Sets the stereo width of the wet signal. |
| Level | Off to +6 dB (0 dB at 100) | Sets the output level. |
| Expression | 0 to 127 | The expression pedal value. Active only with Exp Active on. |
| Exp Active | Off, On | Expression moves the knobs that the dips select. With no dip on, it moves Mix. |

When you change Stages, the wet signal goes quiet for 12 ms.

## DIPS page

**Left bank: ramp and expression.**

| Dip | What it does |
|---|---|
| Ramp LPF, Ramp Regen, Ramp Glide, Ramp Int 1, Ramp Int 2 | That knob follows the ramp or the expression pedal. |
| Bounce | On: the ramp moves back and forth all the time. Off: one ramp each time you turn the effect on. |
| Trails | On: the repeats continue after bypass. Off: bypass cuts the repeats. |
| Mo To Byp | The BYPASS footswitch is momentary. The effect plays only while you hold it. |

**Right bank: direction and modes.**

| Dip | What it does |
|---|---|
| Pol LPF, Pol Regen, Pol Glide, Pol Int 1, Pol Int 2 | Rise or Fall: the direction of that knob's ramp. |
| Step | The sequence stops. Each TAP moves to the next step. |
| Modulation | An LFO moves the clock. Int 1 sets the speed, Int 2 the depth, the toggles the randomness and the shape. |
| Sweep | Bottom: the ramp moves from the knob down. Top: from the knob up to full. |

## MIDI page

| Control | Range | What it does |
|---|---|---|
| Expression | 0 to 127 | Same as on the HIDDEN page. |
| Ramp Speed | 30 s to 0.1 s | Same as on the HIDDEN page. |
| MIDI Ch | 1 to 16 | The channel for the CC chart. The plugin sends and receives no MIDI. |
| Ramping | Stop, Run | Stop holds the ramp where it is. |
| Exp On | Off, On | Same as Exp Active. |
| Save L, Save R | touch | Store the current settings in a preset slot. |

The page also shows the CC chart. See [CC-MAP.md](CC-MAP.md).

## BENT page

Plugin-only circuit bends. While Bend is down, the bends do nothing and the output is the same as the stock effect.

| Control | Range | What it does |
|---|---|---|
| Wobble | Off to 100 % | The clock drifts slowly and carries a 50 Hz hum. |
| Leak | Off to 100 % | The buckets lose charge. Long repeats fade and fizz. |
| Whine | Off to 100 % | Clock noise leaks into the audio. It changes with the pitch. |
| Cross | Off to 100 % | Loud input speeds up the clock, so loud notes bend the repeats up. |
| Starve | Off to 100 % | One-sided clipping. Quiet tails fall into a dead zone. |
| Skip | Off to 100 % | The sequencer misses steps and lands on random intervals. |
| Comp | Matched, Mistrack, Pumped | The compander tracks, mistracks or pumps. |
| Bend | Off, On | Turns all bends on or off. |

Starve, Mistrack and Pumped increase the loop gain. Decrease Regen when you use them.

## Program-mode Q-Links

| Q-Link | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| 1-4 | Tap Div | Int 1 Div | Int 2 Div | Hold |
| 5-8 | Drive | BBD Noise | Width | Level |
| 9-12 | Int 1 | Int 2 | Time | Ramp Speed |
| 13-16 | Mix | LPF | Regen | Glide |

## MPC Sample (Knob FX)

| Knob | Normal | SHIFT |
|---|---|---|
| 1 | Mix | LPF |
| 2 | Regen | Glide |
| 3 | Int 1 | Int 2 |

## Programs

| Program | What it shows |
|---|---|
| Init | The default settings. |
| Plain Echo | A plain echo with no pitch steps. |
| Octave Stairs | Octave steps up. |
| Fifth Ladder | Fifth steps up. |
| Deep Dive | Steps down. |
| Swing Harmony | A fifth and a fourth with mixed step lengths. |
| Slide Whistle | Two octaves up and down with a long glide. |
| Bendy Soup | Long glide and high regen. |
| Warble Tape | Modulation mode, slow and steady. |
| Seasick | Modulation mode, deep. |
| Steam Sweep | The ramp moves LPF back and forth. |
| Long Soak | A long base time, an octave down. |
| Runaway | Regen above unity. |
| Bubble Arp | 1/8 steps, up an octave and back, locked to the song. |
| Sauna Choir | Fifth and fourth on half notes, wide. |
| Cold Plunge | Two octaves down with Slowdown on. |
| Drip Drop | Three different step lengths. |
| Tide Pool | The ramp moves Int 1. |
| Hot Spring | Modulation mode as a lo-fi chorus. |
| Steam Pipes | One chip, high drive and noise. |
| Bent: Wet Fingers | Wobble and Cross. |
| Bent: Leaky Tub | Leak and Starve. |
| Bent: Clock Ghosts | Whine and Skip. |
| Bent: Drain Pump | Pumped compander and Skip. |

## Procedures

**Make an octave arpeggio that follows the song**

1. Set Clock to MPC.
2. Set Time to 1/8.
3. Set Int 1 to +Oct.
4. Set Int 2 to -5th.
5. Set Regen to about 80.
6. Start the song.

**Set the time by tap**

1. Touch TAP two times at the tempo you want.
2. To go back to the Time knob, move Time.

**Use the expression pedal on a knob**

1. On the DIPS page, turn on the dip for the knob (for example Ramp LPF).
2. Turn on Exp Active.
3. Move Expression with a Q-Link.

**Save a preset slot**

1. Set the controls.
2. On the MIDI page, touch Save L.
3. Set Preset to Left to recall it.

## Limits

- Up-only intervals at short step times climb out of hearing in about one second. Pair an up interval with a down
  interval to keep a short arpeggio in range.
- BBD Noise is about -80 dBFS at the default setting.
- Hold latches. It does not work as a hold-to-run footswitch.
- Mo To Byp uses a momentary switch on the touch screen. It is not verified on hardware.
- The manuals of the original pedal give no numbers. The LPF range, the regen curve, the delay range (10 ms to 40 s)
  and the just-intonation ratios are interpretations.

## CPU

On a desktop PC, the DSP test runs 90 to 160 times faster than real time. The CPU load on the MPC is not measured.
