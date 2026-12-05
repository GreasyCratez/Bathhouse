// End-to-end check of the REAL plugin library, driven through the VST2 interface the way the MPC drives it.
//
//   * the plugin never calls the host (no audioMasterAutomate, no MIDI out) and starts no threads of its own,
//   * the preset toggle holds a saved slot without moving any control, a touched control takes over, LIVE releases,
//     and that state survives the project chunk; a loaded toggle position recalls nothing by itself,
//   * stress: audio on one thread while another thread suspends/resumes, writes parameters and saves/loads state
//     (the overlaps the MPC host contract allows); output must stay finite.
//   * every factory program (at 90 BPM, the MPC always reports a tempo): finite, below full scale, not silent, and an
//     echo tail after the input stops (this caught an expander gate in the feedback loop and two runaway programs).
//   g++ -std=c++17 -O2 -I<sdk>/framework -Icommon tests/plugin_e2e.cpp -ldl -lpthread -o plugin_e2e && ./plugin_e2e <bathhouse.so>
#include "mpc_vst2_abi.h"
#include "bath_params.h"
#include <dirent.h>
#include <dlfcn.h>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <random>
#include <string>
#include <thread>
#include <vector>

using namespace bathp;

static std::atomic<int> hostAutomate{ 0 }, hostMidiOut{ 0 };
static bool hostTempo = false;   // the program sweep: report a 90 BPM stopped transport, as the MPC always does
static VstTimeInfo timeInfo{};
static VstIntPtr host(AEffect*, VstInt32 op, VstInt32, VstIntPtr, void*, float)
{
    if (op == audioMasterGetTime && hostTempo)
    {
        timeInfo.sampleRate = 44100.0; timeInfo.tempo = 90.0; timeInfo.timeSigNumerator = 4; timeInfo.timeSigDenominator = 4;
        timeInfo.flags = kVstTempoValid;
        return (VstIntPtr)&timeInfo;
    }
    if (op == audioMasterAutomate) ++hostAutomate;
    if (op == audioMasterProcessEvents) ++hostMidiOut;
    return op == 1 ? 2400 : 0;
}

static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

static int threadCount()
{
    int n = 0;
    if (DIR* d = opendir("/proc/self/task")) { while (dirent* e = readdir(d)) if (e->d_name[0] != '.') ++n; closedir(d); }
    return n;
}

struct Inst
{
    AEffect* e = nullptr;
    std::vector<float> L = std::vector<float>(128), R = std::vector<float>(128);
    explicit Inst(void* h)
    {
        e = ((AEffect * (*)(audioMasterCallback)) dlsym(h, "VSTPluginMain"))(host);
        e->dispatcher(e, effOpen, 0, 0, nullptr, 0);
        e->dispatcher(e, effSetSampleRate, 0, 0, nullptr, 44100.0f);
        e->dispatcher(e, effSetBlockSize, 0, 128, nullptr, 0);
        e->dispatcher(e, effMainsChanged, 0, 1, nullptr, 0);
        e->dispatcher(e, effStartProcess, 0, 0, nullptr, 0);
    }
    ~Inst()
    {
        e->dispatcher(e, effStopProcess, 0, 0, nullptr, 0);
        e->dispatcher(e, effMainsChanged, 0, 0, nullptr, 0);
        e->dispatcher(e, effClose, 0, 0, nullptr, 0);
    }
    bool block(int n = 1)
    {
        bool finite = true;
        for (int b = 0; b < n; ++b)
        {
            for (int i = 0; i < 128; ++i) { L[i] = 0.3f * std::sin(0.031f * (float)i); R[i] = L[i]; }
            float* io[2] = { L.data(), R.data() };
            e->processReplacing(e, io, io, 128);
            for (int i = 0; i < 128; ++i) finite = finite && std::isfinite(L[i]) && std::isfinite(R[i]) && std::fabs(L[i]) <= 1.0001f;
        }
        return finite;
    }
    void set(int i, float norm) { e->setParameter(e, i, norm); }
    float get(int i) { return e->getParameter(e, i); }
    std::vector<char> chunk()
    {
        void* data = nullptr;
        const VstIntPtr n = e->dispatcher(e, effGetChunk, 0, 0, &data, 0);
        return std::vector<char>((char*)data, (char*)data + n);
    }
    bool load(std::vector<char>& c) { return e->dispatcher(e, effSetChunk, 0, (VstIntPtr)c.size(), c.data(), 0) == 1; }
    std::string display(int i)
    {
        char buf[256] = {};
        e->dispatcher(e, effGetParamDisplay, i, 0, buf, 0);
        return buf;
    }
};

// The plugin's extra state (after the framework's parameter list): "BTH1" | n | 2 slots | held[n] | heldV[n].
struct Extra { bool ok = false; bool slotValid[2] = {}; float slot[2][kNumParams] = {}; bool held[kNumParams] = {}; float heldV[kNumParams] = {}; };
static Extra parseExtra(const std::vector<char>& c)
{
    Extra x;
    size_t pos = 0;
    auto u32 = [&](uint32_t& v) { if (pos + 4 > c.size()) return false; std::memcpy(&v, c.data() + pos, 4); pos += 4; return true; };
    uint32_t magic, ver, np;
    if (!u32(magic) || !u32(ver) || !u32(np)) return x;
    for (uint32_t i = 0; i < np; ++i) { if (pos >= c.size()) return x; pos += 1 + (unsigned char)c[pos]; pos += ver >= 2 ? 8 : 4; }
    uint32_t extraLen;
    if (!u32(extraLen) || pos + extraLen > c.size()) return x;
    const char* d = c.data() + pos;
    uint32_t m2, n2;
    std::memcpy(&m2, d, 4); std::memcpy(&n2, d + 4, 4);
    if (m2 != 0x31485442 || n2 != (uint32_t)kNumParams) return x;
    size_t p = 8;
    for (int k = 0; k < 2; ++k) { x.slotValid[k] = d[p] != 0; p += 1; std::memcpy(x.slot[k], d + p, 4 * kNumParams); p += 4 * kNumParams; }
    for (int i = 0; i < kNumParams; ++i) x.held[i] = d[p + i] != 0;
    p += kNumParams;
    std::memcpy(x.heldV, d + p, 4 * kNumParams);
    x.ok = true;
    return x;
}
static float knob(float v) { return v / 127.0f; }
static long asKnob(float norm) { return std::lround(norm * 127.0f); }

int main(int argc, char** argv)
{
    if (argc < 2) { std::printf("usage: plugin_e2e <bathhouse.so>\n"); return 2; }
    void* h = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!h) { std::printf("dlopen: %s\n", dlerror()); return 2; }

    const int threadsBefore = threadCount();
    {
        Inst a(h);
        CHECK(a.e->numParams == kNumParams, "numParams %d", a.e->numParams);
        CHECK(threadCount() == threadsBefore, "the plugin started %d thread(s)", threadCount() - threadsBefore);
        CHECK(a.e->dispatcher(a.e, effCanDo, 0, 0, (void*)"receiveVstMidiEvent", 0) != 1, "still asks for MIDI");
        CHECK(a.block(20), "non-finite output");

        // --- screen values ---
        a.set(kInt1, knob(102)); CHECK(a.display(kInt1) == "+Oct", "int1 display '%s'", a.display(kInt1).c_str());
        a.set(kInt1, knob(64)); CHECK(a.display(kInt1) == "Off", "int1 display '%s'", a.display(kInt1).c_str());
        a.set(kInt2, knob(0)); CHECK(a.display(kInt2) == "-2 Oct", "int2 display '%s'", a.display(kInt2).c_str());
        a.set(kLevel, knob(100)); CHECK(a.display(kLevel) == "+0.0 dB", "level display '%s'", a.display(kLevel).c_str());
        a.set(kDipMod, 1.0f);
        CHECK(a.display(kInt2) == "0.0 st", "mod depth display '%s'", a.display(kInt2).c_str());
        a.set(kDipMod, 0.0f);
        a.set(kClock, 1.0f); a.set(kTime, knob(64)); CHECK(a.display(kTime) == "1/4", "synced time display '%s'", a.display(kTime).c_str());

        // --- preset toggle, the pedal's way ---
        a.set(kRegen, knob(20)); a.set(kLpf, knob(90)); a.set(kDipTrails, 0.0f); a.block(2);
        a.set(kSaveL, 1.0f - a.get(kSaveL)); a.block(2);                   // one touch of SAVE L
        a.set(kRegen, knob(110)); a.set(kLpf, knob(5)); a.set(kDipTrails, 1.0f); a.block(2);
        a.set(kPreset, 0.0f); a.block(2);                                  // toggle to L
        Extra x = parseExtra(a.chunk());
        CHECK(x.ok && x.slotValid[0] && !x.slotValid[1], "slots after SAVE L: ok %d L %d R %d", x.ok, x.slotValid[0], x.slotValid[1]);
        CHECK(x.ok && asKnob(x.slot[0][kRegen]) == 20 && asKnob(x.slot[0][kLpf]) == 90, "slot L holds regen %ld lpf %ld",
              asKnob(x.slot[0][kRegen]), asKnob(x.slot[0][kLpf]));
        CHECK(x.ok && x.held[kRegen] && asKnob(x.heldV[kRegen]) == 20 && x.held[kDipTrails], "recall L does not hold the slot");
        CHECK(asKnob(a.get(kRegen)) == 110 && asKnob(a.get(kLpf)) == 5, "recall moved the controls (regen %ld)", asKnob(a.get(kRegen)));
        CHECK(x.ok && !x.held[kEngage] && !x.held[kHold] && !x.held[kTap] && !x.held[kPreset], "footswitches / the toggle must not be held");
        a.set(kLpf, knob(40)); a.block(2);                                 // touching LPF takes it over
        x = parseExtra(a.chunk());
        CHECK(x.ok && !x.held[kLpf] && x.held[kRegen], "touched LPF still held (%d), or REGEN released (%d)", x.held[kLpf], x.held[kRegen]);

        std::vector<char> saved = a.chunk();
        {
            Inst b(h);
            CHECK(b.load(saved), "chunk not accepted");
            b.block(2);
            Extra y = parseExtra(b.chunk());
            CHECK(y.ok && y.held[kRegen] && asKnob(y.heldV[kRegen]) == 20 && !y.held[kLpf], "hold lost in the chunk");
            CHECK(asKnob(b.get(kRegen)) == 110, "loading moved REGEN to %ld", asKnob(b.get(kRegen)));
            b.set(kPreset, 0.5f); b.block(2);                              // LIVE releases everything
            y = parseExtra(b.chunk());
            bool any = false; for (bool hb : y.held) any = any || hb;
            CHECK(y.ok && !any, "LIVE left values held");
        }
        a.set(kPreset, 1.0f); a.block(2);                                  // R: empty slot, releases L's hold
        x = parseExtra(a.chunk());
        CHECK(x.ok && !x.held[kRegen], "empty R slot kept L's hold");
        a.set(kPreset, 0.5f); a.block(2);

        // every mode: sequencer / step / modulation, hold, every stage count, ramping on everything, taps: finite
        bool finite = true;
        for (int md = 0; md < 3; ++md)
            for (int st = 0; st < 3; ++st)
            {
                a.set(kDipStep, md == 1 ? 1.0f : 0.0f); a.set(kDipMod, md == 2 ? 1.0f : 0.0f); a.set(kStages, st * 0.5f);
                a.set(kInt1, knob(115)); a.set(kInt2, knob(25)); a.set(kHold, 1.0f); a.set(kRegen, 1.0f);
                a.set(kDipLpf, 1.0f); a.set(kDipRegen, 1.0f); a.set(kDipGlide, 1.0f); a.set(kDipInt1, 1.0f); a.set(kDipInt2, 1.0f);
                a.set(kDipBounce, 1.0f); a.set(kRampSpeed, 1.0f); a.set(kNoise, 1.0f); a.set(kBend, (float)(st % 2));
                a.set(kBLeak, 1.0f); a.set(kBWobble, 1.0f); a.set(kBSkip, 1.0f); a.set(kBComp, 1.0f);
                for (int t = 0; t < 4; ++t) { a.set(kTap, 1.0f - a.get(kTap)); finite = a.block(30) && finite; }
                a.set(kHold, 0.0f);
                finite = a.block(60) && finite;
            }
        CHECK(finite, "non-finite output across modes");
        a.set(kExpActive, 1.0f); a.set(kExpression, 0.3f); finite = a.block(20) && finite;
        a.set(kEngage, 0.0f); finite = a.block(20) && finite;
        a.set(kDipMoToByp, 1.0f); finite = a.block(20) && finite;
        CHECK(finite, "non-finite output with expression / bypass");
    }

    // --- stress: the overlaps the MPC allows (UI thread vs audio thread) ---
    {
        Inst a(h);
        a.set(kRegen, 1.0f); a.set(kInt1, 1.0f); a.set(kDipInt2, 1.0f); a.set(kDipBounce, 1.0f);
        std::atomic<bool> stop{ false }, bad{ false };
        std::thread audio([&] {
            while (!stop.load()) if (!a.block()) bad.store(true);
        });
        std::mt19937 rng(7);
        std::vector<char> c = a.chunk();
        auto t0 = std::chrono::steady_clock::now();
        int ops = 0;
        while (std::chrono::steady_clock::now() - t0 < std::chrono::seconds(4))
        {
            const int op = (int)(rng() % 6);
            if (op == 0) { a.e->dispatcher(a.e, effMainsChanged, 0, 0, nullptr, 0); a.e->dispatcher(a.e, effMainsChanged, 0, 1, nullptr, 0); }
            else if (op == 1) a.e->dispatcher(a.e, effSetSampleRate, 0, 0, nullptr, (rng() % 2) ? 48000.0f : 44100.0f);
            else if (op == 2) c = a.chunk();
            else if (op == 3) a.load(c);
            else if (op == 4) a.set((int)(rng() % kNumParams), (float)(rng() % 1000) / 999.0f);
            else a.set(kPreset, (float)(rng() % 3) * 0.5f);
            ++ops;
        }
        stop.store(true);
        audio.join();
        CHECK(!bad.load(), "non-finite output under the stress test");
        std::printf("  stress: %d UI-thread operations against a running audio thread, output finite\n", ops);
    }

    // --- every factory program at 90 BPM: plucks in, 10 s out; finite, bounded, and the echo tail is really there ---
    {
        hostTempo = true;
        Inst a(h);
        const int np = a.e->numPrograms;
        CHECK(np >= 20, "only %d programs", np);
        std::printf("  programs (10 s of plucks; peak / tail rms after the input stops):\n");
        for (int p = 0; p < np; ++p)
        {
            a.e->dispatcher(a.e, effSetProgram, 0, p, nullptr, 0);
            a.e->dispatcher(a.e, effMainsChanged, 0, 0, nullptr, 0);
            a.e->dispatcher(a.e, effMainsChanged, 0, 1, nullptr, 0);
            char name[64] = {};
            a.e->dispatcher(a.e, effGetProgramName, 0, 0, name, 0);
            float peak = 0.0f; double tail = 0.0; long tailN = 0; bool fin = true;
            const long total = 44100L * 10, pluckEnd = 44100L * 2;
            for (long s0 = 0; s0 < total; s0 += 128)
            {
                for (int i = 0; i < 128; ++i)
                {
                    const long s = s0 + i;
                    const long ph = s % 22050;   // a pluck every half second for 2 s, then silence
                    const float env = s < pluckEnd ? std::exp(-(float)ph / 2200.0f) : 0.0f;
                    a.L[(size_t)i] = 0.4f * env * std::sin(2.0f * 3.14159265f * 330.0f * (float)s / 44100.0f);
                    a.R[(size_t)i] = a.L[(size_t)i];
                }
                float* io[2] = { a.L.data(), a.R.data() };
                a.e->processReplacing(a.e, io, io, 128);
                for (int i = 0; i < 128; ++i)
                {
                    const float v = std::max(std::fabs(a.L[(size_t)i]), std::fabs(a.R[(size_t)i]));
                    fin = fin && std::isfinite(v);
                    peak = std::max(peak, v);
                    if (s0 + i >= pluckEnd + 44100L / 2) { tail += (double)v * v; ++tailN; }
                }
            }
            const double tailDb = 10.0 * std::log10(tail / std::max(1L, tailN) + 1e-20);
            std::printf("    %2d %-22s peak %6.1f dBFS   tail %6.1f dB\n", p, name, 20.0 * std::log10(peak + 1e-9), tailDb);
            CHECK(fin, "program %d (%s): non-finite output", p, name);
            CHECK(peak <= 1.0001f, "program %d (%s): peak %.3f above full scale", p, name, peak);
            CHECK(peak > 0.05f, "program %d (%s): nearly silent (peak %.3f)", p, name, peak);
            CHECK(tailDb > -60.0, "program %d (%s): no echo tail (%.1f dB)", p, name, tailDb);
        }
        hostTempo = false;
    }

    CHECK(hostAutomate.load() == 0, "the plugin called audioMasterAutomate %d times", hostAutomate.load());
    CHECK(hostMidiOut.load() == 0, "the plugin sent MIDI %d times", hostMidiOut.load());
    if (fails) { std::printf("plugin_e2e: %d FAILED\n", fails); return 1; }
    std::printf("plugin_e2e: all passed (no host calls, no threads, pedal-style preset hold, stress)\n");
    return 0;
}
