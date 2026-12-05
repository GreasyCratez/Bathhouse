# Bathhouse MIDI CC map

Source: the pedal's MIDI manual (CC 14-25, 51, 93, 100, 102). Default MIDI channel 2. Every Bathhouse parameter that
has a pedal CC holds the value the pedal expects on that CC. A setting copied from the plugin can therefore be sent
to a real pedal unchanged, from an MPC MIDI track pointed at the pedal. Bathhouse itself receives no MIDI, because
the MPC gives effects none.

| Plugin parameter | CC | Values the pedal reads | Bathhouse holds |
|---|---|---|---|
| Mix | 14 | 0-127 | value |
| LPF | 15 | 0-127 | value |
| Regen | 16 | 0-127 | value |
| Glide | 17 | 0-127 | value |
| Int 1 | 18 | 11 detents: -2 oct, -oct -5th, -oct, -5th, -4th, OFF (noon), +4th, +5th, +oct, +oct +5th, +2 oct | value; detent centres 0, 13, 25, 38, 51, 64, 76, 89, 102, 114, 127 |
| Int 2 | 19 | the same 11 detents, stacked on Int 1 | the same |
| Ramp Speed (hidden) | 20 | 0-127 | value |
| Tap Div (left toggle) | 21 | 1 quarter, 2 dotted eighth, 3 eighth | 1 / 2 / 3 |
| Int 1 Div (centre toggle) | 22 | 1 / 2 / 3 as above; with the MOD dip: randomness steady / twitchy / abrupt | 1 / 2 / 3 |
| Int 2 Div (right toggle) | 23 | 1 / 2 / 3 as above; with the MOD dip: shape triangle / sine / square | 1 / 2 / 3 |
| Hold | 24 | 0 off, 127 on | 0 / 127 |
| Slowdown (hidden) | 25 | 0 off, 127 on | 0 / 127 |
| Clock (hidden) | 51 | 0 ignore MIDI clock, >0 follow | Free 0 / MPC 127 |
| Tap | 93 | any value is a tap | every touch |
| Expression | 100 | 0-127 | value |
| Engage (BYPASS) | 102 | 0 bypass, 127 on | 0 / 127 |

The toggles are stored as 0 / 1 / 2 in the plugin (left / centre / right). The table gives what the pedal reads.

## Plugin-only parameters (no pedal CC)

Level, Time (the "missing knob": the base time when nobody has tapped), Drive, BBD Noise, Stages (1, 2 or 4 chips), Width, the 16 dip switches, Preset (L / LIVE / R), Ramping, Exp Active, MIDI Ch, Save Left / Save Right, and the eight BENT parameters.

The skin's MIDI tab prints this table.
