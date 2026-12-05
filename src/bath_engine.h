// bath_engine.h - Bathhouse DSP: an analog (bucket-brigade) delay that pitch-shifts its repeats by changing its own
// clock in steps, modelled on the Chase Bliss Thermae.
//
// SPDX-License-Identifier: MIT
//
// Header-only and free of the plugin framework so tests/dsp_test.cpp can drive it directly. Knob values are the
// pedal's MIDI values (0..127 floats). All DSP is original; see docs/DESIGN.md for the interpretations.
//
// How the pedal works, and how this models it
// -------------------------------------------
// The Thermae is not a pitch shifter in the digital sense. It is a chain of BBD chips (4 x 4096 buckets) whose clock
// a microcontroller moves. A BBD delays by (stages / clock rate); audio already inside the chips is clocked out
// faster or slower when the rate changes, so it comes out pitched up or down. New audio that enters after the change
// is not re-pitched; it is just delayed by the new time. A little sequencer steps the clock:
//
//     BASE (tap time)  ->  INT 1  ->  INT 2  ->  BASE ...      (an INT at noon = OFF is skipped)
//
// Step k's delay is base / (r1 [* r2]): INT 2 stacks on INT 1. Each step lasts tap x (1, 3/4 or 1/2) from its own
// toggle (left = base, centre = step 1, right = step 2). GLIDE slides the clock between steps. With REGEN, an echo is
// re-pitched at every step it lives through, so the tail stacks into harmonies.
//
// Signal path (per channel; L and R are two identical lines on one clock, the pedal is mono):
//
//   in -> drive + (feedback) -> NE570-style compressor -> anti-alias LP (tracks the clock) -> BUCKETS
//      -> reconstruction LP (tracks the clock) -> expander -> resonant LPF (LPF knob) -> high-pass 40 Hz -> wet
//      wet -> REGEN x soft clip -> back to the input;  out = dry x cos(MIX) + wet x sin(MIX) x LEVEL
//
// The bucket ring is written and read at the clock rate, which runs from ~400 Hz (40 s delays) to 32 buckets per
// output sample. Below the audio rate the buckets hold (sample-and-hold) and the filters cannot remove all the images:
// long and low steps get dark, gritty and noisy, as on the pedal. Above it, several buckets are averaged per sample.
//
// MODULATION (dip): INT 1 = LFO speed, INT 2 = LFO depth, the centre toggle = randomness (steady / twitchy / abrupt,
// only in the second half of each cycle), the right toggle = shape (triangle / sine / square). The LFO moves the clock.
//
// BENT page: WOBBLE (finger on the clock oscillator), LEAK (buckets lose charge), WHINE (clock bleed-through, aliased
// into the audio band), CROSS (loud input speeds the clock), STARVE (starved bias: one-sided clipping, gating), SKIP
// (the sequencer misses steps and lands on random intervals) and COMP (compander matched / mistracking / pumped). They
// have their own random generator and are skipped while BEND is down, so the stock output never changes (tests).

#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

namespace bath {

constexpr float kPi = 3.14159265358979f;
constexpr int kMaxStages = 16384;        // 4 x MN3005-style chips in series
constexpr int kCtl = 32;                 // control-rate block (samples)
constexpr float kMaxRate = 32.0f;        // buckets per output sample (CPU cap; ~10 ms at 16K stages, 48 kHz)
constexpr float kMaxDelaySec = 40.0f;

// ----------------------------------------------------------------------------------------------------------------
// Intervals (INT 1 / INT 2): 11 detents, noon = OFF. Just ratios (the BBD clock is set by a ratio; the manual's
// "octave and a 2nd" for two fifths down reads as (3/2)^2).
// ----------------------------------------------------------------------------------------------------------------
constexpr int kNumIntervals = 11;
constexpr int kIntOff = 5;
constexpr float kIntRatio[kNumIntervals] = { 0.25f, 1.0f / 3.0f, 0.5f, 2.0f / 3.0f, 0.75f, 1.0f, 4.0f / 3.0f, 1.5f, 2.0f, 3.0f, 4.0f };
constexpr const char* kIntName[kNumIntervals] = { "-2 Oct", "-Oct -5th", "-Oct", "-5th", "-4th", "Off",
                                                  "+4th", "+5th", "+Oct", "+Oct +5th", "+2 Oct" };
inline int intervalOf(float v) { return std::clamp((int)std::lround(std::clamp(v, 0.0f, 127.0f) / 12.7f), 0, kNumIntervals - 1); }
// The CC value at the centre of each detent (programs and tests use these).
inline float intervalCC(int k) { return std::round((float)k * 12.7f); }

constexpr float kStepLen[3] = { 1.0f, 0.75f, 0.5f };   // toggle: quarter, dotted eighth, eighth (of the tap time)
constexpr int kStagesN[3] = { 4096, 8192, 16384 };      // STAGES: 1, 2 or 4 chips

// MPC-tempo divisions for TIME when the clock follows the MPC (in quarter notes)
constexpr int kNumDivs = 11;
constexpr float kDivQ[kNumDivs] = { 0.25f, 1.0f / 3.0f, 0.5f, 2.0f / 3.0f, 0.75f, 1.0f, 4.0f / 3.0f, 1.5f, 2.0f, 4.0f, 8.0f };
constexpr const char* kDivName[kNumDivs] = { "1/16", "1/8T", "1/8", "1/4T", "1/8.", "1/4", "1/2T", "1/4.", "1/2", "1 Bar", "2 Bars" };
inline int divOf(float v) { return std::clamp((int)std::lround(std::clamp(v, 0.0f, 127.0f) / 12.7f), 0, kNumDivs - 1); }

// ----------------------------------------------------------------------------------------------------------------
// Value maps (the manuals give no numbers; see docs/DESIGN.md "Interpretations")
// ----------------------------------------------------------------------------------------------------------------
inline float clamp127(float v) { return std::clamp(v, 0.0f, 127.0f); }
inline float timeSec(float v) { return 0.025f * std::pow(320.0f, clamp127(v) / 127.0f); }            // 25 ms .. 8 s
inline float lpfHz(float v) { return 250.0f * std::pow(72.0f, clamp127(v) / 127.0f); }               // 250 Hz .. 18 kHz
inline float regenGain(float v) { const float s = clamp127(v) / 127.0f; return 1.16f * std::pow(s, 0.85f); }  // runs away ~3 o'clock
inline float glideSec(float v) { return 0.002f * std::pow(1500.0f, clamp127(v) / 127.0f); }           // 2 ms .. 3 s
inline float lfoHz(float v) { return 0.05f * std::pow(240.0f, clamp127(v) / 127.0f); }                // 0.05 .. 12 Hz
inline float lfoSemis(float v) { const float s = clamp127(v) / 127.0f; return 12.0f * s * s; }        // 0 .. +-12 st
inline float levelGain(float v) { v = clamp127(v); return v <= 100.0f ? std::pow(v / 100.0f, 1.7f) : 1.0f + (v - 100.0f) / 27.0f; }  // 100 = 0 dB, 127 = +6 dB
inline float driveGain(float v) { return 0.5f * std::pow(8.0f, clamp127(v) / 127.0f); }               // 0.5 .. 4
inline float noiseAmp(float v) { const float s = clamp127(v) / 127.0f; return 0.006f * s * s; }

enum Shape { kTri, kSine, kSquare };
enum Rand { kSteady, kTwitchy, kAbrupt };
enum Comp { kMatched, kMistrack, kPumped };

// ----------------------------------------------------------------------------------------------------------------
// Small helpers
// ----------------------------------------------------------------------------------------------------------------
struct Rng
{
    uint32_t s = 0x9E3779B9u;
    explicit Rng(uint32_t seed = 0x9E3779B9u) : s(seed ? seed : 1u) {}
    float next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return (float)(s >> 8) * (1.0f / 8388608.0f) - 1.0f; }   // -1..1
    float uni() { return 0.5f * next() + 0.5f; }
};

inline float softClip(float x)   // transparent below ~0.25, never above 1
{
    if (x > -0.25f && x < 0.25f) return x * (1.0f - 0.2963f * x * x);
    x = std::clamp(x, -3.0f, 3.0f);
    return x * (27.0f + x * x) / (27.0f + 9.0f * x * x);
}

// TPT state-variable filter, low-pass output (coefficients set at control rate).
struct SvfC { float g = 0.5f, k = 1.414f, a1 = 0.0f, a2 = 0.0f, a3 = 0.0f; };
inline SvfC svfLow(float hz, float q, float fs)
{
    SvfC c;
    hz = std::clamp(hz, 10.0f, 0.45f * fs);
    c.g = std::tan(kPi * hz / fs);
    c.k = 1.0f / std::max(q, 0.3f);
    c.a1 = 1.0f / (1.0f + c.g * (c.g + c.k));
    c.a2 = c.g * c.a1;
    c.a3 = c.g * c.a2;
    return c;
}
struct Svf
{
    float s1 = 0.0f, s2 = 0.0f;
    void reset() { s1 = s2 = 0.0f; }
    float lp(const SvfC& c, float x)
    {
        const float v3 = x - s2;
        const float v1 = c.a1 * s1 + c.a2 * v3;
        const float v2 = s2 + c.a2 * s1 + c.a3 * v3;
        s1 = 2.0f * v1 - s1;
        s2 = 2.0f * v2 - s2;
        return v2;
    }
};

struct OnePole
{
    float a = 1.0f, z = 0.0f;
    void setHz(float hz, float fs) { a = 1.0f - std::exp(-2.0f * kPi * std::min(hz, 0.49f * fs) / fs); }
    float run(float x) { z += a * (x - z); return z; }
};

// ----------------------------------------------------------------------------------------------------------------
// Settings: everything the engine reads, already resolved (ramping / expression / presets applied by the plugin)
// ----------------------------------------------------------------------------------------------------------------
struct Settings
{
    float mix = 64.0f, lpf = 90.0f, regen = 40.0f, glide = 20.0f, int1 = 63.5f, int2 = 63.5f;
    int togTap = 0, togInt1 = 0, togInt2 = 0;
    bool hold = false, active = true, trails = true, step = false, mod = false, slowdown = false;
    double tapSec = 0.5;               // base time (TIME knob, tap or the MPC's tempo, already decided)
    bool advance = false;              // STEP mode: a tap moves to the next step (one-shot)
    double cyclePos = -1.0;            // >= 0: lock the sequence to this position (quarter notes into a cycle)
    double quarterSec = 0.5;           // used with cyclePos
    float level = 100.0f, drive = 40.0f, noise = 40.0f, width = 64.0f;
    int stages = 2;
    // BENT
    bool bend = false;
    float bWobble = 0, bLeak = 0, bWhine = 0, bCross = 0, bStarve = 0, bSkip = 0;
    int bComp = kMatched;
};

// ----------------------------------------------------------------------------------------------------------------
// One bucket-brigade line
// ----------------------------------------------------------------------------------------------------------------
struct Line
{
    std::vector<float> b;
    int n = kMaxStages, idx = 0;
    double ph = 0.0;                   // bucket clock phase within the current output sample
    float xPrev = 0.0f, out = 0.0f;

    Line() : b((size_t)kMaxStages, 0.0f) {}
    void reset() { std::fill(b.begin(), b.end(), 0.0f); idx = 0; ph = 0.0; xPrev = 0.0f; out = 0.0f; }

    // Advance the clock by r buckets (one output sample). x = this sample's (filtered) input.
    template <class Leak>
    float run(float x, float r, Leak&& leak)
    {
        ph += r;
        int crossings = (int)ph;
        if (crossings > 0)
        {
            ph -= crossings;
            // the buckets clocked in during this sample sample the input between the previous and this sample
            const float inv = 1.0f / r;
            float acc = 0.0f;
            float t = 1.0f - (float)ph * inv - (float)(crossings - 1) * inv;   // position of the first crossing
            for (int c = 0; c < crossings; ++c)
            {
                const float in = xPrev + (x - xPrev) * std::clamp(t, 0.0f, 1.0f);
                float& bk = b[(size_t)idx];
                acc += leak(bk);
                bk = in;
                if (++idx >= n) idx = 0;
                t += inv;
            }
            out = acc / (float)crossings;
        }
        xPrev = x;
        return out;
    }
};

// ----------------------------------------------------------------------------------------------------------------
// Ramping (BOUNCE / RAMP) and expression: moves the knobs whose left-bank dips are on. (GenLoss's, same pedal family.)
// ----------------------------------------------------------------------------------------------------------------
class Ramper
{
public:
    // RAMP (CC20): 0 = one cycle in 30 s, 127 = ten cycles a second.
    static double periodSec(float speed) { return 30.0 * std::pow(1.0 / 300.0, std::clamp(speed, 0.0f, 127.0f) / 127.0); }

    void trigger() { rampPos_ = 0.0; }   // BOUNCE off: one movement when the pedal is engaged
    void reset() { phase_ = 0.0; rampPos_ = 1.0; }

    float advance(double dt, float speed, bool bounce, bool running)
    {
        const double P = periodSec(speed);
        if (!bounce)
        {
            if (running && rampPos_ < 1.0) rampPos_ = std::min(1.0, rampPos_ + dt / (0.5 * P));
            return (float)rampPos_;
        }
        if (running)
        {
            phase_ += dt / P;
            while (phase_ >= 1.0) phase_ -= 1.0;
        }
        const float ph = (float)phase_;
        return ph < 0.5f ? 2.0f * ph : 2.0f - 2.0f * ph;   // triangle
    }

    // Where a knob sits for modulation position w. SWEEP B = the knob to the bottom (0..knob), SWEEP T = the knob to
    // the top (knob..127). A falling knob (polarity dip) runs the other way.
    static float apply(float knob, float w, bool sweepTop, bool fall)
    {
        if (fall) w = 1.0f - w;
        return sweepTop ? knob + (127.0f - knob) * w : knob * (1.0f - w);
    }

private:
    double phase_ = 0.0, rampPos_ = 1.0;
};

// ----------------------------------------------------------------------------------------------------------------
// The engine
// ----------------------------------------------------------------------------------------------------------------
class Engine
{
public:
    Engine() = default;

    void prepare(float fs)   // no allocation: the lines are sized in the constructor
    {
        fs_ = std::max(8000.0f, fs);
        reset();
    }

    void reset()
    {
        for (auto& l : line_) l.reset();
        for (auto& f : aa_) f.reset();
        for (auto& f : rc_) f.reset();
        for (auto& f : lp_) f.reset();
        for (auto& f : hp_) f.z = 0.0f;
        for (int c = 0; c < 2; ++c) { fb_[c] = 0.0f; envIn_[c] = envOut_[c] = 0.01f; }
        step_ = 0; stepLeft_ = -1.0; logD_ = std::log(0.5f); haveD_ = false;
        lfoPh_ = 0.0f; lfoSm_ = 0.0f; lfoHeld_ = 0.0f; lfoTw_ = 0.0f; lastHalf_ = 0;
        wetG_ = 0.0f; dryG_ = 1.0f; actG_ = 1.0f; duck_ = 1.0f; curStages_ = -1;
        ctl_ = 0;
        bReset();
    }

    void set(const Settings& s) { s_ = s; }

    // Current sequencer step (0 = base) and the delay time in seconds, for tests and the display.
    int step() const { return step_; }
    float delaySec() const { return std::exp(logD_); }
    float bucketsPerSample() const { return rate_; }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        for (int i = 0; i < n; ++i)
        {
            if (ctl_ == 0) control();
            if (++ctl_ >= kCtl) ctl_ = 0;
            tickSequencer();

            const float xl = inL[i], xr = inR[i];
            // glide the clock (log domain), then the LFO and the bends on top
            logD_ += glideA_ * (logTarget_ - logD_);
            lfoSm_ += 0.05f * (lfoLog_ - lfoSm_);
            float r = rateOf(logD_ + lfoSm_);
            if (s_.bend) r = bendRate(r, xl, xr);
            r = std::clamp(r, minRate_, kMaxRate);
            rate_ = r;

            // the input to the lines: mono or stereo (WIDTH), driven, plus the feedback
            const float mono = 0.5f * (xl + xr);
            const float gIn = actG_;   // input to the delay (bypass + trails: the echoes keep going)
            float in[2] = { (mono + width_ * (xl - mono)) * gIn, (mono + width_ * (xr - mono)) * gIn };
            float wet[2];
            for (int c = 0; c < 2; ++c)
            {
                float x = softClip(in[c] * drive_ * 0.5f) * 2.0f * driveComp_ + fb_[c];
                // compressor (2:1, NE570-style): level the line sees is roughly sqrt of the input level
                envIn_[c] += (std::fabs(x) > envIn_[c] ? envAtk_ : envRel_) * (std::fabs(x) - envIn_[c]);
                const float gc = std::clamp(std::sqrt(kRef / std::max(envIn_[c], 1e-4f)), 0.25f, 12.0f);
                float xc = x * gc;
                if (s_.bend && s_.bStarve > 0.0f) xc = bStarve(xc);
                xc = aa_[c].lp(aaC_, xc);
                // BBD hiss is added inside the line, after the compressor: the expander pulls it down in quiet parts
                xc += noise_ * (rng_.next() + rng_.next()) * 0.5f;
                float y;
                if (s_.bend && s_.bLeak > 0.0f)
                {
                    const float keep = leakKeep_;
                    y = line_[c].run(softClip(xc), r, [keep, this](float v) { return v * keep + leakNoise_ * bRng_.next(); });
                }
                else
                    y = line_[c].run(softClip(xc), r, [](float v) { return v; });
                y = rc_[c].lp(rcC_, y);
                if (s_.bend && s_.bWhine > 0.0f) y += whine_[c];
                // expander: the inverse law, from the line's own output level
                envOut_[c] += (std::fabs(y) > envOut_[c] ? expAtk_ : expRel_) * (std::fabs(y) - envOut_[c]);
                // floor = 1 / the compressor's largest boost, so the pair stays complementary on quiet echoes too
                // (with no floor the expander kept expanding below the compressor's range: a gate inside the
                // feedback loop that killed short-delay tails within a second; found by the program sweep, 0.1.0)
                const float ge = std::clamp(envOut_[c] / kRef * expScale_, kExpFloor * expScale_, 4.0f);
                y *= ge;
                // the LPF knob: slightly resonant, on the repeats only
                y = lp_[c].lp(lpC_, y);
                y = y - hp_[c].run(y);
                wet[c] = y;
                fb_[c] = softClip(y * regen_ * 0.8f) * 1.25f;
            }
            if (s_.bend && s_.bWhine > 0.0f) bWhineTick();

            const float oL = dryG_ * xl + wetG_ * duck_ * wet[0];
            const float oR = dryG_ * xr + wetG_ * duck_ * wet[1];
            outL[i] = std::clamp(oL * level_, -1.0f, 1.0f);
            outR[i] = std::clamp(oR * level_, -1.0f, 1.0f);
            if (duck_ < 1.0f) duck_ = std::min(1.0f, duck_ + duckStep_);
        }
    }

private:
    static constexpr float kRef = 0.25f;
    static constexpr float kExpFloor = 1.0f / 12.0f;   // matches the compressor gain cap (12) above

    float rateOf(float logD) const { return (float)curN_ / (std::exp(logD) * fs_); }

    // ---- control rate -------------------------------------------------------------------------------------------
    void control()
    {
        const float dt = (float)kCtl / fs_;
        // stages (chips): switching re-reads the ring at another length, so duck the wet output briefly
        const int st = std::clamp(s_.stages, 0, 2);
        if (st != curStages_)
        {
            if (curStages_ >= 0) duck_ = 0.0f;
            curStages_ = st;
            curN_ = kStagesN[st];
            for (auto& l : line_) { l.n = curN_; if (l.idx >= curN_) l.idx = 0; }
        }
        minRate_ = (float)curN_ / (kMaxDelaySec * fs_);

        // the sequence target (or the modulation in MOD mode)
        const double base = std::clamp(s_.tapSec, 0.01, 30.0) * kStepLen[std::clamp(s_.togTap, 0, 2)];
        float ratio = 1.0f;
        lfoLog_ = 0.0f;
        if (s_.mod)
        {
            lfo(dt);
        }
        else
        {
            const float rr = cumRatio(step_);
            ratio = rr * skipRatio_;
        }
        float D = (float)(base / ratio);
        D = std::clamp(D, (float)curN_ / (kMaxRate * fs_), kMaxDelaySec);
        logTarget_ = std::log(D);
        if (!haveD_) { logD_ = logTarget_; haveD_ = true; }
        glideA_ = 1.0f - std::exp(-1.0f / (glideSec(s_.glide) * fs_));

        // filters that track the clock: the anti-alias and reconstruction filters sit at ~0.42 of the bucket rate
        const float r = rateOf(logD_ + lfoLog_);
        const float fclk = r * fs_;
        const float fa = std::min(0.42f * fclk, 12000.0f);
        aaC_ = svfLow(fa, 0.6f, fs_);
        rcC_ = svfLow(fa, 0.75f, fs_);
        lpC_ = svfLow(lpfHz(s_.lpf), 1.35f, fs_);
        for (auto& f : hp_) f.setHz(40.0f, fs_);
        regen_ = s_.hold ? 1.18f : regenGain(s_.regen);
        drive_ = driveGain(s_.drive);
        driveComp_ = 1.0f / std::max(1.0f, 0.6f * drive_);
        noise_ = noiseAmp(s_.noise) * (1.0f + 0.6f * std::clamp(1.0f - r, 0.0f, 1.0f));   // slow clock: noisier
        width_ = clamp127(s_.width) / 127.0f;
        level_ = levelGain(s_.level);
        // compander time constants (the bend can mistrack them)
        envAtk_ = 1.0f - std::exp(-1.0f / (0.004f * fs_));
        envRel_ = 1.0f - std::exp(-1.0f / (0.060f * fs_));
        expAtk_ = envAtk_; expRel_ = envRel_; expScale_ = 1.0f;
        if (s_.bend) bendControl(dt);

        // mix, bypass, trails (smoothed per block)
        const float m = clamp127(s_.mix) / 127.0f;
        const float wTarget = std::sin(m * 0.5f * kPi) * 1.12f;
        const float dTarget = std::cos(m * 0.5f * kPi);
        const float aT = s_.active ? 1.0f : 0.0f;
        const float sm = 0.35f;
        actG_ += sm * (aT - actG_);
        if (std::fabs(actG_ - aT) < 1e-3f) actG_ = aT;
        // bypassed: dry at unity; the wet keeps sounding only with TRAILS (true bypass cuts it)
        const float wetOn = s_.active ? 1.0f : (s_.trails ? 1.0f : 0.0f);
        const float dT = s_.active ? dTarget : 1.0f;
        wetG_ += sm * (wTarget * wetOn - wetG_);
        dryG_ += sm * (dT - dryG_);
        if (!s_.active && !s_.trails && wetG_ < 1e-4f && !cleared_)
        {
            for (auto& l : line_) l.reset();
            for (int c = 0; c < 2; ++c) fb_[c] = 0.0f;
            cleared_ = true;
        }
        if (s_.active) cleared_ = false;
        duckStep_ = 1.0f / (0.012f * fs_);
    }

    // cumulative pitch ratio of a step: 0 = base, 1 = INT 1, 2 = INT 1 x INT 2 (or INT 2 alone if INT 1 is off)
    float cumRatio(int k) const
    {
        const int i1 = intervalOf(s_.int1), i2 = intervalOf(s_.int2);
        if (k <= 0) return 1.0f;
        if (k == 1) return i1 != kIntOff ? kIntRatio[i1] : kIntRatio[i2];
        return kIntRatio[i1] * kIntRatio[i2];
    }

    // active steps: 0 always, 1 and 2 for the INT knobs that are not OFF
    int numSteps() const
    {
        const int i1 = intervalOf(s_.int1), i2 = intervalOf(s_.int2);
        return 1 + (i1 != kIntOff ? 1 : 0) + (i2 != kIntOff ? 1 : 0);
    }

    // the toggle that sets the length of step k (with one INT off, the remaining INT's own toggle)
    int toggleOf(int k) const
    {
        if (k <= 0) return s_.togTap;
        if (k == 1) return intervalOf(s_.int1) != kIntOff ? s_.togInt1 : s_.togInt2;
        return s_.togInt2;
    }

    double stepSec(int k) const
    {
        const double len = std::clamp(s_.tapSec, 0.01, 30.0) * kStepLen[std::clamp(toggleOf(k), 0, 2)];
        return s_.slowdown ? 2.0 * len : len;
    }

    // ---- the step sequencer (per sample: exact step timing) -----------------------------------------------------
    void tickSequencer()
    {
        if (s_.mod) { step_ = 0; skipRatio_ = 1.0f; return; }
        const int ns = numSteps();
        if (step_ >= ns) { step_ = 0; stepLeft_ = -1.0; }
        if (s_.step)
        {
            if (s_.advance) { s_.advance = false; nextStep(ns); }
            stepLeft_ = -1.0;
            return;
        }
        if (s_.cyclePos >= 0.0 && ctl_ == 1)
        {
            // locked to the MPC's transport: find the step at this position in the cycle (once per control block)
            double cyc = 0.0;
            for (int k = 0; k < ns; ++k) cyc += stepSec(k);
            const double q = s_.cyclePos * s_.quarterSec;
            double pos = std::fmod(q, cyc);
            int k = 0;
            while (k < ns - 1 && pos >= stepSec(k)) { pos -= stepSec(k); ++k; }
            if (k != step_) { step_ = k; skipRatio_ = 1.0f; }
            stepLeft_ = (stepSec(k) - pos) * fs_;
            s_.cyclePos = -1.0;
            return;
        }
        if (stepLeft_ < 0.0) stepLeft_ = stepSec(step_) * fs_;
        stepLeft_ -= 1.0;
        if (stepLeft_ <= 0.0) { nextStep(ns); stepLeft_ += stepSec(step_) * fs_; }
    }

    void nextStep(int ns)
    {
        step_ = (step_ + 1) % std::max(1, ns);
        skipRatio_ = 1.0f;
        if (s_.bend && s_.bSkip > 0.0f) bSkipStep(ns);
    }

    // ---- MODULATION mode LFO --------------------------------------------------------------------------------------
    void lfo(float dt)
    {
        lfoPh_ += lfoHz(s_.int1) * dt;
        while (lfoPh_ >= 1.0f) lfoPh_ -= 1.0f;
        const int half = lfoPh_ < 0.5f ? 0 : 1;
        if (half != lastHalf_) { lastHalf_ = half; lfoHeld_ = rng2_.next(); }
        float v;
        switch (std::clamp(s_.togInt2, 0, 2))
        {
            case kSine: v = std::sin(2.0f * kPi * lfoPh_); break;
            case kSquare: v = lfoPh_ < 0.5f ? 1.0f : -1.0f; break;
            default: v = lfoPh_ < 0.25f ? 4.0f * lfoPh_ : (lfoPh_ < 0.75f ? 2.0f - 4.0f * lfoPh_ : 4.0f * lfoPh_ - 4.0f); break;
        }
        if (half == 1)   // randomness only in the second half of the cycle
        {
            const int rnd = std::clamp(s_.togInt1, 0, 2);
            if (rnd == kTwitchy)
            {
                lfoTw_ += 0.5f * (rng2_.next() - lfoTw_);
                v += 0.6f * lfoTw_;
            }
            else if (rnd == kAbrupt)
            {
                v = 0.4f * v + 0.8f * lfoHeld_;
            }
        }
        // the clock moves in semitones: delay = base / 2^(st/12)  ->  log delay -= st * ln2/12
        lfoLog_ = -std::clamp(v, -1.5f, 1.5f) * lfoSemis(s_.int2) * 0.05776227f;
    }

    // ---- BENT ------------------------------------------------------------------------------------------------------
    void bReset()
    {
        bRng_ = Rng(0x2545F491u);
        wob_ = 0.0f; wobT_ = 0.0f; humPh_ = 0.0f; crossEnv_ = 0.0f; whPh_ = 0.0;
        whine_[0] = whine_[1] = 0.0f; leakKeep_ = 1.0f; leakNoise_ = 0.0f;
    }

    void bendControl(float dt)
    {
        // WOBBLE: a finger on the clock oscillator: a slow wander plus mains hum
        if (bRng_.uni() < dt * 3.0f) wobT_ = bRng_.next();
        wob_ += std::min(1.0f, dt * 2.0f) * (wobT_ - wob_);
        // LEAK: the buckets lose charge (more the longer the audio stays in the line)
        const float D = std::exp(logD_);
        const float lk = s_.bLeak / 127.0f;
        const float perBucket = lk * 2.5f * D / (float)curN_;
        leakKeep_ = std::exp(-perBucket);
        leakNoise_ = lk * 0.004f;
        // COMP: the compander. Mistrack: the expander is slower and its law off. Pumped: much more so.
        if (s_.bComp == kMistrack) { expRel_ = 1.0f - std::exp(-1.0f / (0.35f * fs_)); expScale_ = 1.25f; }
        else if (s_.bComp == kPumped)
        {
            expAtk_ = 1.0f - std::exp(-1.0f / (0.040f * fs_));
            expRel_ = 1.0f - std::exp(-1.0f / (0.9f * fs_));
            envRel_ = 1.0f - std::exp(-1.0f / (0.010f * fs_));
            expScale_ = 1.6f;
        }
    }

    float bendRate(float r, float xl, float xr)
    {
        float m = 1.0f;
        if (s_.bWobble > 0.0f)
        {
            humPh_ += 50.0f / fs_;
            if (humPh_ >= 1.0f) humPh_ -= 1.0f;
            const float w = s_.bWobble / 127.0f;
            m *= 1.0f + w * (0.18f * wob_ + 0.012f * std::sin(2.0f * kPi * humPh_));
        }
        if (s_.bCross > 0.0f)
        {
            const float a = std::fabs(xl) + std::fabs(xr);
            crossEnv_ += (a > crossEnv_ ? 0.01f : 0.0004f) * (a - crossEnv_);
            m *= 1.0f + (s_.bCross / 127.0f) * std::min(2.0f, crossEnv_ * 4.0f);
        }
        return r * m;
    }

    float bStarve(float x)
    {
        const float s = s_.bStarve / 127.0f;
        // starved bias: the bucket can't hold the positive swing, quiet signals fall into the dead zone
        if (x > 0.0f) x = softClip(x * (1.0f + 4.0f * s)) / (1.0f + 1.5f * s);
        else x *= 1.0f - 0.35f * s;
        const float gate = 0.02f * s;
        return std::fabs(x) < gate ? x * 0.2f : x;
    }

    void bWhineTick()
    {
        // clock bleed-through: the bucket clock leaks into the output and folds down into the audio band
        whPh_ += 0.5 * (double)rate_;
        whPh_ -= std::floor(whPh_);
        const float a = 0.03f * (s_.bWhine / 127.0f);
        whine_[0] = a * std::sin(2.0f * kPi * (float)whPh_);
        whine_[1] = a * std::sin(2.0f * kPi * (float)whPh_ + 0.4f);
    }

    void bSkipStep(int ns)
    {
        const float p = s_.bSkip / 127.0f;
        if (bRng_.uni() < 0.6f * p) step_ = (int)(bRng_.uni() * (float)ns) % std::max(1, ns);
        if (bRng_.uni() < 0.5f * p)
        {
            static constexpr float kJump[6] = { 0.5f, 2.0f, 1.5f, 0.75f, 4.0f, 0.25f };
            skipRatio_ = kJump[(int)(bRng_.uni() * 5.999f)];
        }
    }

    Settings s_;
    float fs_ = 48000.0f;
    Line line_[2];
    Svf aa_[2], rc_[2], lp_[2];
    OnePole hp_[2];
    SvfC aaC_, rcC_, lpC_;
    float fb_[2] = { 0, 0 }, envIn_[2] = { 0.01f, 0.01f }, envOut_[2] = { 0.01f, 0.01f };
    float envAtk_ = 0.01f, envRel_ = 0.001f, expAtk_ = 0.01f, expRel_ = 0.001f, expScale_ = 1.0f;
    float regen_ = 0.0f, drive_ = 1.0f, driveComp_ = 1.0f, noise_ = 0.0f, width_ = 0.5f, level_ = 1.0f;
    float wetG_ = 0.0f, dryG_ = 1.0f, actG_ = 1.0f, duck_ = 1.0f, duckStep_ = 0.001f;
    bool cleared_ = false;
    int curStages_ = -1, curN_ = kMaxStages;
    float minRate_ = 0.01f, rate_ = 1.0f;
    int ctl_ = 0;
    // sequencer
    int step_ = 0;
    double stepLeft_ = -1.0;
    float logD_ = 0.0f, logTarget_ = 0.0f, glideA_ = 0.001f, skipRatio_ = 1.0f;
    bool haveD_ = false;
    // LFO
    float lfoPh_ = 0.0f, lfoLog_ = 0.0f, lfoSm_ = 0.0f, lfoHeld_ = 0.0f, lfoTw_ = 0.0f;
    int lastHalf_ = 0;
    Rng rng_{ 0x9E3779B9u }, rng2_{ 0x51ED270Bu };
    // BENT state (own generator)
    Rng bRng_{ 0x2545F491u };
    float wob_ = 0.0f, wobT_ = 0.0f, humPh_ = 0.0f, crossEnv_ = 0.0f, whine_[2] = { 0, 0 }, leakKeep_ = 1.0f, leakNoise_ = 0.0f;
    double whPh_ = 0.0;
};

}  // namespace bath
