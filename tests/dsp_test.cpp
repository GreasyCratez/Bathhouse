// DSP tests for src/bath_engine.h (no plugin framework). Build: python tools/run_tests.py (or tools/build_all.py).
//
// The pitch tests measure what the pedal is about: audio already in the bucket line comes out an octave up (or down)
// when the sequencer steps the clock, while the base step keeps it at its own pitch.
#include "bath_engine.h"
#include "bath_params.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <functional>
#include <memory>
#include <vector>

using namespace bath;
static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

static float FS = 48000.0f;
static const int B = 128;

// Wet only, no regen, no noise, no glide: the plain line.
static Settings plain(double sec)
{
    Settings s;
    s.mix = 127; s.regen = 0; s.noise = 0; s.glide = 0; s.lpf = 127; s.drive = 42;
    s.int1 = intervalCC(kIntOff); s.int2 = intervalCC(kIntOff);
    s.tapSec = sec; s.width = 127; s.level = 100;
    return s;
}

struct Run
{
    std::unique_ptr<Engine> e{ new Engine() };   // fresh engine per render (the lines are 128 KB)
    std::vector<float> L, R;
    std::vector<int> steps;
    explicit Run(const Settings& s) { e->prepare(FS); e->set(s); }
    void feed(int n, const std::function<float(int)>& f, const std::function<Settings(int)>& sf, int block = B)
    {
        L.assign((size_t)n, 0.0f); R.assign((size_t)n, 0.0f); steps.assign((size_t)n, 0);
        std::vector<float> a((size_t)block), b((size_t)block);
        for (int i = 0; i < n; i += block)
        {
            const int m = std::min(block, n - i);
            for (int k = 0; k < m; ++k) { a[(size_t)k] = f(i + k); b[(size_t)k] = a[(size_t)k]; }
            e->set(sf(i));
            e->process(a.data(), b.data(), a.data(), b.data(), m);
            for (int k = 0; k < m; ++k) { L[(size_t)(i + k)] = a[(size_t)k]; R[(size_t)(i + k)] = b[(size_t)k]; steps[(size_t)(i + k)] = e->step(); }
        }
    }
    float rms(int from, int to) const
    {
        double s = 0; int c = 0;
        for (int i = from; i < to; ++i) { s += (double)L[(size_t)i] * L[(size_t)i] + (double)R[(size_t)i] * R[(size_t)i]; c += 2; }
        return (float)std::sqrt(s / std::max(1, c));
    }
    // frequency from rising zero crossings (interpolated)
    float freq(int from, int to) const
    {
        double first = -1, last = -1; int count = 0;
        for (int i = from + 1; i < to; ++i)
        {
            const float a = L[(size_t)i - 1], b = L[(size_t)i];
            if (a < 0.0f && b >= 0.0f)
            {
                const double t = (i - 1) + (double)(-a) / (double)(b - a);
                if (first < 0) first = t; else ++count;
                last = t;
            }
        }
        return count > 0 ? (float)(count / ((last - first) / FS)) : 0.0f;
    }
    bool finite() const
    {
        for (size_t i = 0; i < L.size(); ++i) if (!std::isfinite(L[i]) || !std::isfinite(R[i]) || std::fabs(L[i]) > 1.0001f || std::fabs(R[i]) > 1.0001f) return false;
        return true;
    }
};

static float sine(int i, float hz, float amp = 0.3f) { return amp * std::sin(2.0f * kPi * hz * (float)i / FS); }

static void testTiming()
{
    // an impulse comes back after the tap time (no INTs = a plain analog delay)
    for (double sec : { 0.1, 0.25, 0.8, 2.0 })
    {
        Settings s = plain(sec);
        Run r(s);
        const int n = (int)(FS * (sec + 0.3));
        r.feed(n, [](int i) { return i < 48 ? 0.5f : 0.0f; }, [&](int) { return s; });
        int peak = 0; float pv = 0.0f;
        for (int i = 0; i < n; ++i) if (std::fabs(r.L[(size_t)i]) > pv) { pv = std::fabs(r.L[(size_t)i]); peak = i; }
        const double got = peak / (double)FS;
        CHECK(std::fabs(got - sec) < 0.004 + sec * 0.01, "echo at %.4f s, wanted %.4f s", got, sec);
        CHECK(pv > 0.05f, "echo too quiet (%.3f) at %.2f s", (double)pv, sec);
    }
    // the base toggle: dotted eighth = 3/4 of the tap, eighth = 1/2
    for (int tog = 1; tog <= 2; ++tog)
    {
        Settings s = plain(0.4); s.togTap = tog;
        Run r(s);
        const int n = (int)(FS * 0.7);
        r.feed(n, [](int i) { return i < 48 ? 0.5f : 0.0f; }, [&](int) { return s; });
        int peak = 0; float pv = 0.0f;
        for (int i = 0; i < n; ++i) if (std::fabs(r.L[(size_t)i]) > pv) { pv = std::fabs(r.L[(size_t)i]); peak = i; }
        const double want = 0.4 * kStepLen[tog];
        CHECK(std::fabs(peak / (double)FS - want) < 0.006, "toggle %d: echo at %.4f s, wanted %.4f", tog, peak / (double)FS, want);
    }
}

static void testRegenDecay()
{
    // the compander must stay complementary on quiet echoes: every repeat loses about the same few dB, whatever its
    // level (an expander with no floor used to act as a gate in the loop and killed short-delay tails in a second)
    Settings s = plain(0.125); s.regen = 56;
    Run r(s);
    const int n = (int)(FS * 2.6);
    r.feed(n, [](int i) { return i < 480 ? 0.4f * std::sin(0.06f * (float)i) : 0.0f; }, [&](int) { return s; });
    auto peakAt = [&](int k) {   // the k-th echo
        float pv = 0.0f;
        const int c = (int)(FS * 0.125 * k), w = (int)(FS * 0.03);
        for (int i = c - w; i < c + w && i < n; ++i) pv = std::max(pv, std::fabs(r.L[(size_t)i]));
        return 20.0f * std::log10(pv + 1e-9f);
    };
    const float early = peakAt(2) - peakAt(6), late = peakAt(14) - peakAt(18);   // dB lost over 4 repeats
    if (fails) std::printf("regen decay: echo 2 %.1f, 6 %.1f, 14 %.1f, 18 %.1f dB\n", (double)peakAt(2), (double)peakAt(6), (double)peakAt(14), (double)peakAt(18));
    CHECK(peakAt(18) > -90.0f, "the 18th echo at 2.25 s is gone (%.1f dB)", (double)peakAt(18));
    CHECK(late < early + 10.0f, "quiet echoes decay faster than loud ones: %.1f dB vs %.1f dB per 4 repeats", (double)late, (double)early);
}

static void testPitch()
{
    // Base 0.5 s, INT 1 = +Oct: for the first half second the line fills with 440 Hz; at 0.5 s the clock doubles and
    // the line plays out at 880 Hz. INT 1 = -Oct: it plays out at 220 Hz.
    struct Case { int interval; float want; } cases[] = { { 8, 880.0f }, { 2, 220.0f }, { 7, 660.0f }, { 3, 293.33f } };
    for (const Case& c : cases)
    {
        Settings s = plain(0.5);
        s.int1 = intervalCC(c.interval);
        Run r(s);
        const int n = (int)(FS * 1.0);
        r.feed(n, [](int i) { return i < (int)(0.5f * FS) ? sine(i, 440.0f) : 0.0f; }, [&](int) { return s; });
        const float f = r.freq((int)(0.56f * FS), (int)(0.72f * FS));
        CHECK(std::fabs(f / c.want - 1.0f) < 0.01f, "interval %s: %.1f Hz after the step, wanted %.1f", kIntName[c.interval], (double)f, (double)c.want);
        // the step really changed at 0.5 s
        CHECK(r.steps[(size_t)(0.45f * FS)] == 0 && r.steps[(size_t)(0.55f * FS)] == 1, "step change not at 0.5 s");
    }
    // Base step only: what goes in comes out at its own pitch
    {
        Settings s = plain(0.3);
        Run r(s);
        r.feed((int)(FS * 1.0), [](int i) { return sine(i, 440.0f); }, [&](int) { return s; });
        const float f = r.freq((int)(0.5f * FS), (int)(0.9f * FS));
        CHECK(std::fabs(f / 440.0f - 1.0f) < 0.005f, "plain delay changes pitch: %.1f Hz", (double)f);
    }
}

static void testSequence()
{
    // INT 1 and INT 2 on: three steps, base -> 1 -> 2 -> base, each as long as its toggle says
    Settings s = plain(0.4);
    s.int1 = intervalCC(8); s.int2 = intervalCC(7);
    s.togTap = 0; s.togInt1 = 1; s.togInt2 = 2;   // 0.4, 0.3, 0.2 s
    Run r(s);
    const int n = (int)(FS * 2.0);
    r.feed(n, [](int) { return 0.0f; }, [&](int) { return s; }, 64);
    auto at = [&](double t) { return r.steps[(size_t)(t * FS)]; };
    CHECK(at(0.2) == 0 && at(0.5) == 1 && at(0.8) == 2 && at(1.0) == 0 && at(1.3) == 1, "sequence %d %d %d %d %d",
          at(0.2), at(0.5), at(0.8), at(1.0), at(1.3));
    // INT 2 stacks on INT 1: step 2's delay = base / (2 x 1.5)
    Engine e; e.prepare(FS);
    Settings t = s; t.glide = 0;
    e.set(t);
    std::vector<float> z(64, 0.0f);
    for (int i = 0; i < (int)(0.85 * FS) / 64; ++i) e.process(z.data(), z.data(), z.data(), z.data(), 64);
    CHECK(e.step() == 2 && std::fabs(e.delaySec() - 0.4f / 3.0f) < 0.002f, "stacked delay %.4f s at step %d", (double)e.delaySec(), e.step());
    // SLOWDOWN: the sequencer runs at half speed
    {
        Settings u = s; u.slowdown = true;
        Run q(u);
        q.feed((int)(FS * 1.0), [](int) { return 0.0f; }, [&](int) { return u; }, 64);
        CHECK(q.steps[(size_t)(0.7 * FS)] == 0 && q.steps[(size_t)(0.9 * FS)] == 1, "slowdown did not halve the step rate");
    }
    // STEP dip: the sequence holds until a tap advances it
    {
        Settings u = s; u.step = true;
        Run q(u);
        int calls = 0;
        q.feed((int)(FS * 1.0), [](int) { return 0.0f; }, [&](int i) { Settings v = u; v.advance = (i == 24000 / 128 * 128); ++calls; return v; });
        CHECK(q.steps[(size_t)(0.4 * FS)] == 0 && q.steps[(size_t)(0.9 * FS)] == 1, "step mode: %d / %d", q.steps[(size_t)(0.4 * FS)], q.steps[(size_t)(0.9 * FS)]);
    }
}

static void testBypassTrails()
{
    // TRAILS on: the echo of a burst played before bypass still sounds after it; dry passes at unity
    for (int trails = 0; trails < 2; ++trails)
    {
        Settings s = plain(0.3); s.mix = 64; s.regen = 60; s.trails = trails == 1;
        Run r(s);
        const int n = (int)(FS * 1.2);
        r.feed(n, [](int i) { return i < 4800 ? sine(i, 300.0f) : 0.0f; },
               [&](int i) { Settings v = s; v.active = i < (int)(0.2f * FS); return v; });
        const float tail = r.rms((int)(0.3f * FS), (int)(0.45f * FS));
        if (trails) CHECK(tail > 0.01f, "trails: no echo after bypass (%.4f)", (double)tail);
        else CHECK(tail < 1e-4f, "true bypass: echo still sounds (%.5f)", (double)tail);
    }
    {
        Settings s = plain(0.3); s.active = false; s.trails = false;
        Run r(s);
        r.feed(9600, [](int i) { return sine(i, 500.0f); }, [&](int) { return s; });
        float err = 0.0f;
        for (int i = 4800; i < 9600; ++i) err = std::max(err, std::fabs(r.L[(size_t)i] - sine(i, 500.0f)));
        CHECK(err < 1e-5f, "bypassed output is not the input (err %.6f)", (double)err);
    }
}

static void testStability()
{
    // the nastiest corners: hold (runaway), every interval, every stage count, short and very long times, MOD, bends
    for (float fs : { 44100.0f, 48000.0f, 96000.0f })
    {
        FS = fs;
        for (int st = 0; st < 3; ++st)
            for (int i1 : { 0, 3, 8, 10 })
            {
                Settings s = plain(i1 == 10 ? 0.012 : 3.0);
                s.regen = 127; s.hold = (i1 % 2) == 0; s.stages = st; s.int1 = intervalCC(i1); s.int2 = intervalCC(10 - i1);
                s.noise = 127; s.drive = 127; s.glide = 64; s.mod = i1 == 3; s.int2 = s.mod ? 127 : s.int2;
                s.bend = i1 == 8; s.bWobble = 127; s.bLeak = 127; s.bWhine = 127; s.bCross = 127; s.bStarve = 127; s.bSkip = 127; s.bComp = kPumped;
                Run r(s);
                r.feed((int)(fs * 1.5), [&](int i) { return i < (int)(fs * 0.3f) ? sine(i, 220.0f, 0.9f) : 0.0f; }, [&](int) { return s; }, 32 + (st * 97) % 480);
                CHECK(r.finite(), "not finite / clipped: fs %.0f stages %d int %d", (double)fs, st, i1);
            }
    }
    FS = 48000.0f;
}

static void testBendOff()
{
    // BEND down: every bend knob is inert, bit for bit
    Settings a = plain(0.35); a.mix = 80; a.regen = 70; a.noise = 60; a.int1 = intervalCC(8); a.int2 = intervalCC(3); a.glide = 30;
    Settings b = a;
    b.bWobble = 127; b.bLeak = 90; b.bWhine = 64; b.bCross = 100; b.bStarve = 77; b.bSkip = 127; b.bComp = kPumped;
    Run ra(a), rb(b);
    auto in = [](int i) { return sine(i, 330.0f) * (i % 24000 < 12000 ? 1.0f : 0.0f); };
    ra.feed(96000, in, [&](int) { return a; });
    rb.feed(96000, in, [&](int) { return b; });
    bool same = true;
    for (size_t i = 0; i < ra.L.size(); ++i) if (ra.L[i] != rb.L[i] || ra.R[i] != rb.R[i]) { same = false; break; }
    CHECK(same, "bend knobs change the output while Bend is down");
    // and BEND up does change it
    Settings c = b; c.bend = true;
    Run rc(c);
    rc.feed(96000, in, [&](int) { return c; });
    double diff = 0.0;
    for (size_t i = 0; i < ra.L.size(); ++i) diff += std::fabs(ra.L[i] - rc.L[i]);
    CHECK(diff > 1.0, "Bend up changes nothing (%.3f)", diff);
}

static void testMod()
{
    // MODULATION dip: the LFO moves the delay; the sequencer stays on the base step
    Settings s = plain(0.3); s.mod = true; s.int1 = 90; s.int2 = 90; s.togInt2 = kSine;
    Engine e; e.prepare(FS); e.set(s);
    std::vector<float> z(64, 0.0f);
    float lo = 1e9f, hi = 0.0f;
    for (int i = 0; i < (int)FS * 2 / 64; ++i)
    {
        e.process(z.data(), z.data(), z.data(), z.data(), 64);
        const float r = e.bucketsPerSample();
        lo = std::min(lo, r); hi = std::max(hi, r);
        if (e.step() != 0) { CHECK(false, "MOD mode stepped"); break; }
    }
    CHECK(hi / lo > 1.5f, "LFO barely moves the clock (%.3f .. %.3f)", (double)lo, (double)hi);
}

static void testCpu()
{
    // worst case: 16K stages at the shortest delay (32 buckets per sample) and a slow clock, two lines
    for (double sec : { 0.011, 0.5 })
    {
        Settings s = plain(sec); s.regen = 90; s.noise = 60; s.int1 = intervalCC(8);
        Engine e; e.prepare(48000.0f); e.set(s);
        std::vector<float> a(128), b(128);
        const int blocks = 48000 * 10 / 128;
        const auto t0 = std::chrono::steady_clock::now();
        for (int k = 0; k < blocks; ++k)
        {
            for (int i = 0; i < 128; ++i) a[(size_t)i] = b[(size_t)i] = sine(k * 128 + i, 200.0f);
            e.process(a.data(), b.data(), a.data(), b.data(), 128);
        }
        const double secs = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        std::printf("cpu: 10 s of audio at %.3f s delay in %.3f s (%.0fx real time)\n", sec, secs, 10.0 / secs);
    }
}

int main()
{
    testTiming();
    testRegenDecay();
    testPitch();
    testSequence();
    testBypassTrails();
    testBendOff();
    testMod();
    testStability();
    testCpu();
    if (fails) { std::printf("%d FAILED\n", fails); return 1; }
    std::printf("all DSP tests passed\n");
    return 0;
}
