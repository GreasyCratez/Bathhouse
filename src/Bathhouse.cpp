// Bathhouse.cpp - Bathhouse: an analog-style delay that pitch-shifts its repeats in steps, for standalone MPCs,
// modelled on the Chase Bliss Thermae, with every pedal control on the pedal's own MIDI CC values.
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/bath_engine.h, the parameter list and CC map in src/bath_params.h (both shared with the tests).
// This file feeds the engine, decides the base time (TIME knob, tap tempo or the MPC's tempo), runs ramping /
// expression on the knobs the dips pick, handles the two preset slots of the preset toggle, and formats the values.
//
// Threads: built the MoodRing 0.1.3 / GenLoss way. Bathhouse never calls the host (the exception: a short report after a preset pick, see gc_preset_report.h), never writes its own parameters and
// starts no threads:
//   * LEDs are drawn by the skin straight from the footswitch parameters.
//   * TAP, SAVE L and SAVE R act on any change of their parameter (each touch flips it), so nothing has to reset them.
//   * The preset toggle works like the pedal's: recalling a slot changes the sound, not the knobs. Each stored value
//     plays until its control is moved, then the control takes over (updatePresetHold, audio thread only).
//   * prepare()/reset() can arrive on the UI thread while process() runs (host contract), so they only raise a flag
//     and the engine is reset at the start of the next block, on the audio thread.
//
// MIDI: the MPC gives effects no MIDI and drops plugin MIDI output (SDK host contract), so there is no MIDI code. The
// parameter values are the pedal's CC values; docs/CC-MAP.md shows how to drive the real pedal from an MPC MIDI track.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "bath_engine.h"
#include "bath_params.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>
#include <thread>   // std::this_thread::yield only: Bathhouse starts no threads
#include <vector>

using namespace bathp;

class Bathhouse : public mpc::Plugin
{
public:
    Bathhouse() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto knob = [&](const char* id, const char* name, float def) { addParam(floatParam(id, name, 0.0f, 127.0f, def, "", 0)); };
        auto tri = [&](const char* id, const char* name, std::vector<std::string> c, int def) { addParam(choiceParam(id, name, std::move(c), def)); };
        const float off = bath::intervalCC(bath::kIntOff);   // 64: noon, the step is skipped
        knob("level", "Level", 100);
        // pedal face
        knob("mix", "Mix", 56);
        knob("glide", "Glide", 18);
        tri("togtap", "Tap Div", { "Quarter", "Dot 8th", "Eighth" }, 0);
        addParam(boolParam("hold", "Hold", false));
        knob("lpf", "LPF", 88);
        knob("int1", "Int 1", bath::intervalCC(8));   // +Oct
        tri("togint1", "Int 1 Div", { "Quarter", "Dot 8th", "Eighth" }, 0);
        tri("preset", "Preset", { "Left", "Live", "Right" }, 1);
        knob("regen", "Regen", 46);
        knob("int2", "Int 2", off);
        tri("togint2", "Int 2 Div", { "Quarter", "Dot 8th", "Eighth" }, 0);
        addParam(boolParam("engage", "Engage", true));
        { Param p = boolParam("tap", "Tap", false); p.automatable = false; addParam(p); }
        // hidden options
        knob("rampspeed", "Ramp Speed", 64);
        knob("time", "Time", 64);
        tri("clock", "Clock", { "Free", "MPC" }, 1);
        addParam(boolParam("slowdown", "Slowdown", false));
        knob("drive", "Drive", 42);
        knob("noise", "BBD Noise", 40);
        tri("stages", "Stages", { "4K", "8K", "16K" }, 2);
        knob("width", "Width", 64);
        // dip switches: left bank
        addParam(boolParam("dip_lpf", "Ramp LPF", false));
        addParam(boolParam("dip_regen", "Ramp Regen", false));
        addParam(boolParam("dip_glide", "Ramp Glide", false));
        addParam(boolParam("dip_int1", "Ramp Int 1", false));
        addParam(boolParam("dip_int2", "Ramp Int 2", false));
        addParam(boolParam("dip_bounce", "Bounce", false));
        addParam(boolParam("dip_trails", "Trails", true));
        addParam(boolParam("dip_motobyp", "Mo To Byp", false));
        // dip switches: right bank
        tri("pol_lpf", "Pol LPF", { "Rise", "Fall" }, 0);
        tri("pol_regen", "Pol Regen", { "Rise", "Fall" }, 0);
        tri("pol_glide", "Pol Glide", { "Rise", "Fall" }, 0);
        tri("pol_int1", "Pol Int 1", { "Rise", "Fall" }, 0);
        tri("pol_int2", "Pol Int 2", { "Rise", "Fall" }, 0);
        addParam(boolParam("dip_step", "Step", false));
        addParam(boolParam("dip_mod", "Modulation", false));
        tri("dip_sweep", "Sweep", { "Bottom", "Top" }, 0);
        // MIDI / misc
        tri("ramping", "Ramping", { "Stop", "Run" }, 1);
        knob("expr", "Expression", 0);
        addParam(boolParam("expactive", "Exp Active", false));
        addParam(intParam("midich", "MIDI Ch", 1, 16, 2));
        { Param p = boolParam("savel", "Save Left", false); p.automatable = false; addParam(p); }
        { Param p = boolParam("saver", "Save Right", false); p.automatable = false; addParam(p); }
        // BENT page: circuit bends on the bucket-brigade board. Plugin-only (no pedal CC); every one is inert while Bend
        // is down (the stock pedal, bit for bit).
        knob("b_wobble", "Wobble", 0);   // finger on the clock oscillator: the pitch wanders, mains hum on the clock
        knob("b_leak", "Leak", 0);       // leaky buckets: long echoes fade and fizz
        knob("b_whine", "Whine", 0);     // clock bleed-through, folded into the audio band: it steps with the pitch
        knob("b_cross", "Cross", 0);     // the input envelope speeds the clock: loud notes bend the repeats up
        knob("b_starve", "Starve", 0);   // starved bias: one-sided clipping, quiet tails drop into a dead zone
        knob("b_skip", "Skip", 0);       // the sequencer misses steps and lands on random intervals
        tri("b_comp", "Comp", { "Matched", "Mistrack", "Pumped" }, 0);   // the NE570 compander, mistracking
        addParam(boolParam("b_bend", "Bend", false));                    // the master toggle: down = stock
        if (numParams() != kNumParams) mpc::log("Bathhouse: parameter count mismatch");

        addPrograms();
        for (int i = 0; i < kNumParams; ++i) { eff_[i].store(getNormalised(i)); held_[i].store(false); }
        for (auto& sl : slots_) { sl.valid.store(false); for (auto& v : sl.v) v.store(0.0f); }
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { fs_ = newFs; engine_.prepare((float)fs_); resetPending_.store(true); }
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) audioReset();
        int ready = kStageReady;
        if (stage_.compare_exchange_strong(ready, kStageReading, std::memory_order_acq_rel))
        {
            applyStaged();
            stage_.store(kStageIdle, std::memory_order_release);
        }
        updatePresetHold();

        const int n = ctx.numFrames;
        const double dt = (double)n / fs_;
        bath::Settings s;
        s.togTap = effInt(kTogTap); s.togInt1 = effInt(kTogInt1); s.togInt2 = effInt(kTogInt2);
        s.hold = getBool(kHold);
        const bool engage = getBool(kEngage);
        // MoToByp: the BYPASS footswitch is momentary (its skin springs back to the default, Engage = on), so the
        // effect sounds only while it is held down (Engage off).
        s.active = effBool(kDipMoToByp) ? !engage : engage;
        s.trails = effBool(kDipTrails);
        s.step = effBool(kDipStep); s.mod = effBool(kDipMod); s.slowdown = effBool(kSlowdown);
        s.level = eff(kLevel); s.drive = eff(kDrive); s.noise = eff(kNoise); s.width = eff(kWidth);
        s.stages = effInt(kStages);
        s.bend = effBool(kBend);
        s.bWobble = eff(kBWobble); s.bLeak = eff(kBLeak); s.bWhine = eff(kBWhine); s.bCross = eff(kBCross);
        s.bStarve = eff(kBStarve); s.bSkip = eff(kBSkip); s.bComp = effInt(kBComp);

        // --- ramping / expression on the knobs whose left-bank dips are on (MIX is the ramp speed on the pedal) ---
        float lpf = eff(kLpf), regen = eff(kRegen), glide = eff(kGlide), int1 = eff(kInt1), int2 = eff(kInt2);
        float mix = eff(kMix);
        const bool bounce = effBool(kDipBounce);
        if (s.active && !prevActive_ && !bounce) ramper_.trigger();   // RAMP: one movement when the pedal is engaged
        prevActive_ = s.active;
        const bool targets = effBool(kDipLpf) || effBool(kDipRegen) || effBool(kDipGlide) || effBool(kDipInt1) || effBool(kDipInt2);
        const bool top = effInt(kDipSweep) == 1;
        if (effBool(kExpActive))
        {
            const float w = eff(kExpression) / 127.0f;
            if (targets) applyTargets(w, top, lpf, regen, glide, int1, int2);
            else mix = bath::Ramper::apply(mix, w, true, false);   // no dips on: expression is a mix pedal
        }
        else if (targets)
        {
            const float w = ramper_.advance(dt, eff(kRampSpeed), bounce, effInt(kRamping) == 1);
            applyTargets(w, top, lpf, regen, glide, int1, int2);
        }
        s.mix = mix; s.lpf = lpf; s.regen = regen; s.glide = glide; s.int1 = int1; s.int2 = int2;

        // --- the base time: TIME knob, tap tempo (each touch of TAP flips the parameter) or the MPC's tempo ---
        const mpc::Transport& tr = ctx.transport;
        const bool follow = effInt(kClock) == 1 && tr.valid && tr.tempoValid && tr.bpm > 20.0 && tr.bpm < 1000.0;
        const double quarter = follow ? 60.0 / tr.bpm : 0.5;
        const float tapN = getNormalised(kTap);
        if (tapN != lastTapN_)
        {
            lastTapN_ = tapN;
            if (s.step) s.advance = true;   // STEP dip: TAP moves the sequence on
            else
            {
                if (lastTapSample_ >= 0)
                {
                    const double sec = (double)(sampleCount_ - lastTapSample_) / fs_;
                    if (sec > 0.03 && sec < 20.0) { tapSec_ = sec; tapTime_ = eff(kTime); }
                }
                lastTapSample_ = sampleCount_;
            }
        }
        if (tapSec_ > 0.0 && std::fabs(eff(kTime) - tapTime_) > 2.0f) tapSec_ = 0.0;   // moving TIME leaves tap tempo
        if (tapSec_ > 0.0) s.tapSec = tapSec_;
        else if (follow)
        {
            s.tapSec = bath::kDivQ[bath::divOf(eff(kTime))] * quarter;
            if (tr.playing && tr.ppqValid)   // lock the sequence to the song position
            {
                s.cyclePos = std::max(0.0, tr.ppqPos);
                s.quarterSec = quarter;
            }
        }
        else s.tapSec = bath::timeSec(eff(kTime));
        sampleCount_ += n;

        engine_.set(s);
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_.process(inL, inR, outL, outR, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[32];
        const int iv = (int)std::lround(v);
        const bool mod = getBool(kDipMod);
        auto secs = [&](double t) {
            if (t < 1.0) std::snprintf(buf, sizeof buf, "%.0f ms", t * 1000.0);
            else std::snprintf(buf, sizeof buf, "%.2f s", t);
            return std::string(buf);
        };
        switch (index)
        {
            case kLevel:
            {
                const float g = bath::levelGain(v);
                if (g <= 0.0f) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%+.1f dB", 20.0 * std::log10((double)g));
                out = buf; return true;
            }
            case kMix:
                if (iv <= 0) out = "Dry";
                else if (iv >= 127) out = "Wet";
                else { std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(v / 127.0f * 100.0f)); out = buf; }
                return true;
            case kLpf:
            {
                const float f = bath::lpfHz(v);
                if (f < 1000.0f) std::snprintf(buf, sizeof buf, "%.0f Hz", (double)f);
                else std::snprintf(buf, sizeof buf, "%.1f kHz", (double)f * 0.001);
                out = buf; return true;
            }
            case kRegen:
                if (iv >= 107) out = "Runaway";
                else { std::snprintf(buf, sizeof buf, "%d", iv); out = buf; }
                return true;
            case kGlide: out = secs(bath::glideSec(v)); return true;
            case kInt1:
                if (mod) { std::snprintf(buf, sizeof buf, "%.2f Hz", (double)bath::lfoHz(v)); out = buf; return true; }
                out = bath::kIntName[bath::intervalOf(v)]; return true;
            case kInt2:
                if (mod) { std::snprintf(buf, sizeof buf, "%.1f st", (double)bath::lfoSemis(v)); out = buf; return true; }
                out = bath::kIntName[bath::intervalOf(v)]; return true;
            case kTime:
                if (getInt(kClock) == 1) { out = bath::kDivName[bath::divOf(v)]; return true; }
                out = secs(bath::timeSec(v)); return true;
            case kRampSpeed:
            {
                const double p = bath::Ramper::periodSec(v);
                std::snprintf(buf, sizeof buf, p < 1.0 ? "%.2f s" : "%.1f s", p);
                out = buf; return true;
            }
            case kDrive:
                std::snprintf(buf, sizeof buf, "%+.1f dB", 20.0 * std::log10((double)bath::driveGain(v)));
                out = buf; return true;
            case kNoise: case kWidth:
            case kBWobble: case kBLeak: case kBWhine: case kBCross: case kBStarve: case kBSkip:
                if (iv <= 0 && index != kWidth) { out = "Off"; return true; }
                if (index == kWidth && iv <= 0) { out = "Mono"; return true; }
                std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(v / 127.0f * 100.0f));
                out = buf; return true;
            case kTap: case kSaveL: case kSaveR: out = ""; return true;
            default: break;
        }
        if (index < kNumParams && param(index).kind == mpc::Param::Kind::Float)
        {
            std::snprintf(buf, sizeof buf, "%d", iv);
            out = buf; return true;
        }
        return false;
    }

    // ----- preset slots: saved with the project ---------------------------------------------------------------
    // "BTH1" | u32 nParams | slot L {u8 valid, f32 x n} | slot R {...} | held {u8 x n} | held values {f32 x n}
    void saveExtraState(std::vector<uint8_t>& out) override
    {
        out.clear();
        auto put = [&](const void* p, size_t n) { const uint8_t* b = (const uint8_t*)p; out.insert(out.end(), b, b + n); };
        const uint32_t magic = kMagic, np = kNumParams;
        put(&magic, 4); put(&np, 4);
        for (const SlotA& sl : slots_)
        {
            const uint8_t valid = sl.valid.load() ? 1 : 0;
            put(&valid, 1);
            for (const auto& v : sl.v) { const float f = v.load(); put(&f, 4); }
        }
        for (const auto& h : held_) { const uint8_t b = h.load() ? 1 : 0; put(&b, 1); }
        for (const auto& e : eff_) { const float f = e.load(); put(&f, 4); }
    }

    void loadExtraState(const uint8_t* data, size_t size) override
    {
        uint32_t magic = 0, np = 0;
        if (data == nullptr || size < 8) return;
        std::memcpy(&magic, data, 4); std::memcpy(&np, data + 4, 4);
        // A state from an older version holds fewer parameters (appended later): the rest keep their current values.
        if (magic != kMagic || np == 0 || np > (uint32_t)kNumParams) return;
        const size_t slotBytes = 1 + sizeof(float) * np;
        if (size < 8 + 2 * slotBytes + np * (1 + sizeof(float))) return;
        // Take the staging buffer: wait (UI thread, microseconds) while the audio thread is reading a previous one.
        for (;;)
        {
            int st = stage_.load(std::memory_order_acquire);
            if (st != kStageReading && stage_.compare_exchange_weak(st, kStageWriting, std::memory_order_acq_rel)) break;
            std::this_thread::yield();
        }
        size_t pos = 8;
        for (int k = 0; k < 2; ++k)
        {
            staged_.valid[k] = data[pos] != 0; pos += 1;
            for (int i = (int)np; i < kNumParams; ++i) staged_.v[k][i] = getNormalised(i);
            std::memcpy(staged_.v[k], data + pos, sizeof(float) * np); pos += sizeof(float) * np;
        }
        for (int i = 0; i < kNumParams; ++i) staged_.held[i] = i < (int)np && data[pos + i] != 0;
        pos += np;
        for (int i = (int)np; i < kNumParams; ++i) staged_.heldV[i] = getNormalised(i);
        std::memcpy(staged_.heldV, data + pos, sizeof(float) * np);
        stage_.store(kStageReady, std::memory_order_release);   // taken over by the audio thread (applyStaged)
    }

private:
    static constexpr uint32_t kMagic = 0x31485442;   // "BTH1"
    struct SlotA { std::atomic<bool> valid; std::atomic<float> v[kNumParams]; };
    struct Staged { bool valid[2]; float v[2][kNumParams]; bool held[kNumParams]; float heldV[kNumParams]; };

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Bathhouse";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('B', 't', 'h', 's');   // == "uid" in plugin.json
        i.version = 1030;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;   // the MPC drops plugin MIDI output and gives effects no MIDI (host contract)
        i.wantsMidi = false;
        i.tailSamples = 0;
        return i;
    }

    void applyTargets(float w, bool top, float& lpf, float& regen, float& glide, float& int1, float& int2)
    {
        if (effBool(kDipLpf)) lpf = bath::Ramper::apply(lpf, w, top, effInt(kPolLpf) == 1);
        if (effBool(kDipRegen)) regen = bath::Ramper::apply(regen, w, top, effInt(kPolRegen) == 1);
        if (effBool(kDipGlide)) glide = bath::Ramper::apply(glide, w, top, effInt(kPolGlide) == 1);
        if (effBool(kDipInt1)) int1 = bath::Ramper::apply(int1, w, top, effInt(kPolInt1) == 1);
        if (effBool(kDipInt2)) int2 = bath::Ramper::apply(int2, w, top, effInt(kPolInt2) == 1);
    }

    // Parameters that a preset slot stores: everything that shapes the sound, not the footswitches (TAP, HOLD,
    // BYPASS), the toggle itself, the save buttons or the MIDI channel.
    static bool inPreset(int i)
    {
        return i != kEngage && i != kHold && i != kTap && i != kPreset && i != kMidiCh && i != kSaveL && i != kSaveR;
    }

    // ----- effective values: the parameters, except where a recalled preset slot still holds them -------------
    float eff(int i) const { return param(i).toPlain(eff_[i].load(std::memory_order_relaxed)); }
    int effInt(int i) const { return (int)std::lround(eff(i)); }
    bool effBool(int i) const { return eff(i) >= 0.5f; }

    // Audio thread only. The preset toggle, the pedal's way: moving it to L or R plays that slot's values without
    // moving any control; each held value is released as soon as its own control is touched. LIVE releases them all.
    void updatePresetHold()
    {
        for (int k = 0; k < 2; ++k)
        {
            const int p = k == 0 ? kSaveL : kSaveR;
            const float sv = getNormalised(p);
            if (sv == lastSave_[k]) continue;
            lastSave_[k] = sv;
            for (int i = 0; i < kNumParams; ++i) slots_[k].v[i].store(inPreset(i) ? eff_[i].load() : 0.0f);
            slots_[k].valid.store(true);
        }
        const int pr = getInt(kPreset);
        if (pr != lastPreset_)
        {
            lastPreset_ = pr;
            const bool recall = pr != 1 && slots_[pr == 0 ? 0 : 1].valid.load();
            for (int i = 0; i < kNumParams; ++i)
            {
                const bool hold = recall && inPreset(i);
                held_[i].store(hold);
                if (hold) { eff_[i].store(slots_[pr == 0 ? 0 : 1].v[i].load()); heldAt_[i] = getNormalised(i); }
            }
        }
        for (int i = 0; i < kNumParams; ++i)
        {
            const float cur = getNormalised(i);
            if (held_[i].load(std::memory_order_relaxed))
            {
                if (cur == heldAt_[i]) continue;          // control untouched: the slot keeps playing
                held_[i].store(false, std::memory_order_relaxed);
            }
            eff_[i].store(cur, std::memory_order_relaxed);
        }
    }

    void audioReset()
    {
        engine_.reset();
        ramper_.reset();
        prevActive_ = getBool(kEngage) != getBool(kDipMoToByp);
        lastSave_[0] = getNormalised(kSaveL); lastSave_[1] = getNormalised(kSaveR);
        lastPreset_ = getInt(kPreset);           // a loaded or restored toggle position recalls nothing by itself
        tapSec_ = 0.0; lastTapSample_ = -1; lastTapN_ = getNormalised(kTap);
        for (int i = 0; i < kNumParams; ++i) { held_[i].store(false); eff_[i].store(getNormalised(i)); }
    }

    void applyStaged()
    {
        for (int k = 0; k < 2; ++k)
        {
            for (int i = 0; i < kNumParams; ++i) slots_[k].v[i].store(staged_.v[k][i]);
            slots_[k].valid.store(staged_.valid[k]);
        }
        for (int i = 0; i < kNumParams; ++i)
        {
            const bool hold = staged_.held[i] && inPreset(i);
            held_[i].store(hold);
            if (hold) { eff_[i].store(staged_.heldV[i]); heldAt_[i] = getNormalised(i); }
        }
    }

    // ----- factory programs ------------------------------------------------------------------------------------
    void addPrograms()
    {
        std::vector<float> def((size_t)numParams());
        for (int i = 0; i < numParams(); ++i) def[(size_t)i] = param(i).def;
        struct KV { int p; float v; };
        auto prog = [&](const char* name, std::initializer_list<KV> kv) {
            std::vector<float> v = def;
            for (const KV& x : kv) v[(size_t)x.p] = x.v;
            addProgram(name, v);
        };
        const float OFF = bath::intervalCC(bath::kIntOff);
        auto I = [](int k) { return bath::intervalCC(k); };   // 0 -2oct, 1 -oct-5th, 2 -oct, 3 -5th, 4 -4th, 5 off,
                                                              // 6 +4th, 7 +5th, 8 +oct, 9 +oct+5th, 10 +2oct
        prog("Init", {});
        prog("Plain Echo", { { kInt1, OFF }, { kInt2, OFF }, { kRegen, 50 }, { kMix, 50 }, { kGlide, 0 } });
        prog("Octave Stairs", { { kInt1, I(8) }, { kInt2, I(8) }, { kRegen, 50 }, { kMix, 60 } });
        prog("Fifth Ladder", { { kInt1, I(7) }, { kInt2, I(7) }, { kRegen, 62 }, { kLpf, 76 }, { kGlide, 10 } });
        prog("Deep Dive", { { kInt1, I(2) }, { kInt2, I(3) }, { kRegen, 54 }, { kLpf, 70 }, { kTogInt1, 2 } });
        prog("Swing Harmony", { { kInt1, I(7) }, { kInt2, I(4) }, { kTogTap, 1 }, { kTogInt1, 2 }, { kTogInt2, 1 }, { kRegen, 70 } });
        prog("Slide Whistle", { { kInt1, I(10) }, { kInt2, I(0) }, { kGlide, 96 }, { kRegen, 40 }, { kMix, 64 } });
        prog("Bendy Soup", { { kInt1, I(9) }, { kInt2, I(3) }, { kGlide, 118 }, { kRegen, 74 }, { kLpf, 64 } });
        prog("Warble Tape", { { kDipMod, 1 }, { kInt1, 46 }, { kInt2, 34 }, { kTogInt1, 1 }, { kTogInt2, 1 }, { kRegen, 44 } });
        prog("Seasick", { { kDipMod, 1 }, { kInt1, 30 }, { kInt2, 64 }, { kTogInt1, 2 }, { kTogInt2, 0 }, { kRegen, 60 }, { kMix, 70 } });
        prog("Steam Sweep", { { kDipLpf, 1 }, { kDipBounce, 1 }, { kRampSpeed, 40 }, { kLpf, 110 }, { kRegen, 80 } });
        prog("Long Soak", { { kInt1, I(2) }, { kInt2, OFF }, { kTime, 112 }, { kClock, 0 }, { kRegen, 74 }, { kLpf, 60 }, { kMix, 72 } });
        prog("Runaway", { { kInt1, I(7) }, { kRegen, 112 }, { kLpf, 70 } });
        // Programs built around one part of the pedal each
        auto D = [](int k) { return (float)k * 12.7f; };       // TIME as a note value (CLOCK = MPC): 0 1/16 .. 5 1/4 .. 10 2 Bars
        // 1/8 steps: root, up an octave, then down a fifth from there (a fourth above the root): a bubbling arpeggio
        // locked to the song (an up-and-back pair keeps short repeats from climbing out of hearing)
        prog("Bubble Arp", { { kTime, D(2) }, { kInt1, I(8) }, { kInt2, I(3) }, { kRegen, 80 }, { kGlide, 0 }, { kLpf, 100 }, { kMix, 58 } });
        // half-note steps, fifth then fourth (an octave in total), long glide and wide: a slow choir in the steam
        prog("Sauna Choir", { { kTime, D(8) }, { kInt1, I(7) }, { kInt2, I(6) }, { kGlide, 40 }, { kRegen, 88 }, { kLpf, 72 }, { kWidth, 110 }, { kMix, 66 } });
        // two octaves down, half-speed sequencer, dark and pushed
        prog("Cold Plunge", { { kInt1, I(2) }, { kInt2, I(2) }, { kSlowdown, 1 }, { kLpf, 52 }, { kRegen, 60 }, { kDrive, 70 }, { kMix, 60 } });
        // three different step lengths (eighth / dotted eighth / quarter): an uneven drip: up an octave, then back down to the root
        prog("Drip Drop", { { kTime, D(2) }, { kTogTap, 2 }, { kTogInt1, 1 }, { kTogInt2, 0 }, { kInt1, I(8) }, { kInt2, I(2) }, { kRegen, 84 }, { kGlide, 4 }, { kLpf, 108 }, { kMix, 50 } });
        // the ramp sweeps INT 1 up and back (Bounce) while GLIDE smooths it: the interval itself rises and falls like a tide
        prog("Tide Pool", { { kDipInt1, 1 }, { kDipBounce, 1 }, { kRampSpeed, 30 }, { kInt1, I(10) }, { kInt2, OFF }, { kGlide, 70 }, { kRegen, 66 }, { kLpf, 84 } });
        // MOD mode: slow steady sine on the clock, warm noise and drive: a lazy lo-fi chorus
        prog("Hot Spring", { { kDipMod, 1 }, { kInt1, 20 }, { kInt2, 22 }, { kTogInt1, 0 }, { kTogInt2, 1 }, { kLpf, 70 }, { kRegen, 36 }, { kMix, 46 }, { kNoise, 60 }, { kDrive, 60 } });
        // one short chip, hot drive and hiss, two octaves up then a fourth down: whistling radiator pipes
        prog("Steam Pipes", { { kStages, 0 }, { kDrive, 96 }, { kNoise, 90 }, { kInt1, I(10) }, { kInt2, I(4) }, { kRegen, 76 }, { kLpf, 96 } });
        // the BENT page
        prog("Bent: Wet Fingers", { { kBend, 1 }, { kBWobble, 70 }, { kBCross, 40 }, { kInt1, I(8) }, { kRegen, 60 } });
        prog("Bent: Leaky Tub", { { kBend, 1 }, { kBLeak, 90 }, { kBStarve, 30 }, { kBComp, 0 }, { kInt1, I(3) }, { kRegen, 56 } });
        prog("Bent: Clock Ghosts", { { kBend, 1 }, { kBWhine, 80 }, { kBSkip, 70 }, { kInt1, I(9) }, { kInt2, I(2) }, { kRegen, 56 } });
        prog("Bent: Drain Pump", { { kBend, 1 }, { kBComp, 2 }, { kBStarve, 0 }, { kBSkip, 30 }, { kInt1, I(2) }, { kRegen, 28 }, { kLevel, 74 } });
    }

    bath::Engine engine_;
    bath::Ramper ramper_;
    double fs_ = 48000.0;
    bool prevActive_ = true;
    // tap tempo (audio thread)
    int64_t sampleCount_ = 0, lastTapSample_ = -1;
    double tapSec_ = 0.0;
    float tapTime_ = 0.0f, lastTapN_ = 0.0f;
    // deferred prepare / reset (set from any thread, done on the audio thread)
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
    // preset slots: written by the audio thread, read by saveExtraState (UI thread)
    SlotA slots_[2];
    std::atomic<float> eff_[kNumParams];
    std::atomic<bool> held_[kNumParams];
    float heldAt_[kNumParams] = {};
    float lastSave_[2] = { 0.0f, 0.0f };
    int lastPreset_ = 1;
    // a loaded state, handed from loadExtraState (UI thread) to the audio thread
    enum { kStageIdle, kStageWriting, kStageReady, kStageReading };
    Staged staged_{};
    std::atomic<int> stage_{ kStageIdle };
};

GC_PLUGIN_ENTRY(Bathhouse)
