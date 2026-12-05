// bath_params.h - Bathhouse parameter list and its map onto the Thermae-style pedal's MIDI CCs.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, Q-Links and the MPC Sample knob mapping depend
// on it). Only ever append.
//
// Knob parameters hold the pedal's own MIDI value (0..127) and every toggle the pedal's step, so a plugin value is the
// CC value the real pedal wants (MIDI manual: CC 14-25, 51, 93, 100, 102). kCC below is that map; it is also drawn on
// the skin's MIDI tab and printed in docs/CC-MAP.md. Default MIDI channel 2 (the pedal's default).
//
// Parameter 0 is LEVEL (output volume, on the hidden panel): the MPC nudges parameter 0 on every load, so it must be
// harmless.

#pragma once

namespace bathp {

enum P
{
    kLevel,                                    // output level (hidden panel, under REGEN)
    // --- pedal face: one column per vertical strip (the Q-Link banks of the PEDAL tab) -----------------------
    kMix, kGlide, kTogTap, kHold,              // left strip:   MIX (RAMP), GLIDE, (TAP) toggle, TAP/HOLD footswitch hold
    kLpf, kInt1, kTogInt1, kPreset,            // centre strip: LPF, INT 1 (SPEED), INT 1 toggle, preset toggle
    kRegen, kInt2, kTogInt2, kEngage,          // right strip:  REGEN, INT 2 (DEPTH), INT 2 toggle, BYPASS footswitch
    kTap,                                      // the TAP footswitch: every touch is a tap
    // --- hidden options (HIDDEN tab): plugin extras, each under the pedal control it belongs with -------------
    kRampSpeed, kTime, kClock, kSlowdown,      // under MIX / GLIDE: ramp speed, base TIME (the missing knob), clock, slowdown
    kDrive, kNoise, kStages,                   // under LPF / INT 1: BBD drive, BBD noise, bucket stages (chips)
    kWidth,                                    // under INT 2: stereo width of the wet path
    // --- dip switches: left bank (ramp / expression assign + customise), right bank (polarity + customise) ------
    kDipLpf, kDipRegen, kDipGlide, kDipInt1, kDipInt2, kDipBounce, kDipTrails, kDipMoToByp,
    kPolLpf, kPolRegen, kPolGlide, kPolInt1, kPolInt2, kDipStep, kDipMod, kDipSweep,
    // --- MIDI / misc --------------------------------------------------------------------------------------------
    kRamping, kExpression, kExpActive, kMidiCh, kSaveL, kSaveR,
    // --- BENT page: circuit bends on the bucket-brigade board, all inert while Bend is down ------------------
    kBWobble, kBLeak, kBWhine, kBCross, kBStarve, kBSkip, kBComp, kBend,
    kNumParams
};

// CC number per parameter (-1 = plugin only, no pedal CC).
constexpr int kCC[kNumParams] = {
    -1,
    14, 17, 21, 24,
    15, 18, 22, -1,
    16, 19, 23, 102,
    93,
    20, -1, 51, 25,
    -1, -1, -1,
    -1,
    -1, -1, -1, -1, -1, -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1,
    -1, 100, -1, -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1,
};

// Three-way toggles send 1 / 2 / 3 (left / centre / right) on the pedal (MIDI manual).
constexpr int kTriOut[3] = { 1, 2, 3 };

}  // namespace bathp
