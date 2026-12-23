# Bathhouse

Bathhouse is a stereo delay effect for standalone Akai MPCs. It models a bucket-brigade (BBD) delay whose clock steps
through up to three pitches, so the repeats change pitch in steps. It is a Thermae-style pedal effect.

![Bathhouse PEDAL page](docs/screenshots/bathhouse.png)

Not affiliated with or endorsed by the makers of the original hardware.

## Requirements

- MPC OS 3.10.1 or later.
- On the MPC, open **Preferences > Enhancements (Beta)**. Turn on **Enable Enhancements** and
  **External Plugin Support**. Then restart the MPC.

## Install

**With the OpenMPC Plugin Manager.** The [OpenMPC catalog](https://open-mpc.github.io/) lists Bathhouse with the id
`bathhouse`.

1. Install the Plugin Manager on the MPC. Follow [Install the Plugin Manager](https://open-mpc.github.io/install.html).
2. Open the Plugin Manager and select Bathhouse.
3. Push **Apply**. The MPC restarts once.

**By hand.**

1. Download `Bathhouse-<version>-mpc-sdk.zip` from the [Releases](../../releases) page.
2. Unzip it.
3. Copy the folder `GreasyCratez - VST - Bathhouse` into a folder named `VST2 Plugins` at the root of an MPC drive.
4. Restart the MPC.

To use it, add an insert effect: **External VST Plugins > GreasyCratez > Bathhouse**.

## MPC Sample (Knob FX)

Bathhouse runs on the MPC Sample as Knob FX.

1. Use MPC Sample firmware 1.4.0 or later.
2. Open **MIDI Config > Dev Enhancements (Beta)** and turn on **Custom Plug-In Support**.
3. Copy the plugin folder to the microSD card in SD Card Access mode.

| Knob | Normal | SHIFT |
|---|---|---|
| 1 | Mix | LPF |
| 2 | Regen | Glide |
| 3 | Int 1 | Int 2 |

## Pages and Q-Links

The PEDAL and HIDDEN pages use Q-Link columns. Each column is one bank, read from top to bottom. The DIPS, MIDI and
BENT pages use Q-Link rows, read from left to right.

**PEDAL**: the pedal face. The hidden panel is on the right of the same screen.

| Bank 1 | Bank 2 | Bank 3 |
|---|---|---|
| Mix | LPF | Regen |
| Glide | Int 1 | Int 2 |
| Tap Div | Int 1 Div | Int 2 Div |
| Hold | Preset | Bypass |

**HIDDEN**: the same screen. The Q-Links control the hidden panel.

| Bank 1 | Bank 2 | Bank 3 |
|---|---|---|
| Ramp Speed | Drive | Level |
| Time | BBD Noise | Width |
| Clock | Stages | Exp Active |
| Slowdown | Expression | - |

**DIPS**: the 16 dip switches.

| Row | Q-Links |
|---|---|
| 1 | Ramp LPF, Ramp Regen, Ramp Glide, Ramp Int 1 |
| 2 | Ramp Int 2, Bounce, Trails, Mo To Byp |
| 3 | Pol LPF, Pol Regen, Pol Glide, Pol Int 1 |
| 4 | Pol Int 2, Step, Modulation, Sweep |

**MIDI**: expression, ramp speed, MIDI channel, ramping, preset save and the CC chart.

| Row | Q-Links |
|---|---|
| 1 | Expression, Ramp Speed, MIDI Ch, Ramping |

**BENT**: circuit bends. All bends are off while Bend is down.

| Row | Q-Links |
|---|---|
| 1 | Wobble, Leak, Whine, Cross |
| 2 | Starve, Skip, Comp, Bend |

The full manual is [docs/MANUAL.md](docs/MANUAL.md). The MIDI CC map is [docs/CC-MAP.md](docs/CC-MAP.md).

| | |
|---|---|
| ![HIDDEN](docs/skin-preview/Bathhouse%20-%20HIDDEN.png) | ![DIPS](docs/skin-preview/Bathhouse%20-%20DIPS.png) |
| ![MIDI](docs/skin-preview/Bathhouse%20-%20MIDI.png) | ![BENT](docs/skin-preview/Bathhouse%20-%20BENT.png) |

## Tested on

From [tested.json](tested.json):

| Version | Device | MPC OS | Date |
|---|---|---|---|
| 0.1.0 | MPC Key 61 | 3.10.1.12 | 2026-12-05 |
| 0.1.1 | MPC Key 61 | 3.10.1.12 | 2026-12-06 |
| 0.1.3 | MPC Key 61 | 3.11.0.12 | 2026-12-20 |
| 0.2.0 | MPC Key 61 | 3.11.0.12 | 2026-12-22 |

The Key 61 ran this same build under the version number 0.1.2, before the bump to 0.1.3 (0.1.3 changes only the BENT page's logo).
Not tested on a 64-bit MPC or on the MPC Sample.

## Build from source

Put this repo in `plugins/Bathhouse` of Akai's MPC Plugin SDK, or set `MPC_SDK` to the SDK folder. Then run
`python tools/build_all.py` with a Python that has Pillow. Release steps: [docs/RELEASING.md](docs/RELEASING.md).

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez).

## Licence

MIT ([LICENSE](LICENSE)). All DSP is original. Fonts: Barlow Semi Condensed and Sedgwick Ave, SIL Open Font License
([tools/fonts/](tools/fonts/)). Built with Akai's MPC Plugin SDK. Thermae is a trademark of its owner.

## Changes

- **0.1.0** First release.
- **0.1.1 (2026-12-06)** Level-matched: switching it on no longer jumps in volume against the dry signal (Bent: Drain Pump LEVEL 74). Runaway is self-oscillating, exempt.
- **0.1.2 (2026-12-12)** Picking a preset in the MPC's PRESET menu now moves the knobs on the screen to the preset's values. Before, the sound changed but the knobs kept showing the old settings. Sound and parameters unchanged.
- **0.1.3 (2026-12-20)** BENT page: the Greasy.wtf mark replaces the old crate logo. Sound, parameters, Q-Links unchanged.
- **0.2.0 (2026-12-22)** The PEDAL and HIDDEN pages in 3D: the pedal and its hidden-options panel on a wooden desk, turned metal knobs, bigger print, glass value windows. Sound, parameters, Q-Links unchanged.
