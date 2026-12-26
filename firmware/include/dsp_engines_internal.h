#pragma once

// ============================================================================
// Internal Factory Declarations for All 56 White-Box DSP Engines
// Shared between dsp_drive.cpp, dsp_dist_fuzz.cpp, dsp_amp_dyn_filter.cpp,
// dsp_modulation.cpp, dsp_time_pitch_util.cpp, and dsp_registry.cpp.
// ============================================================================

#include "dsp_effects.h"

namespace DspEffects {

// --- dsp_drive.cpp (EngineId 0..11: Overdrive + Boost/Preamp) ---
PedalModel* createEngine_TubeScreamer();
PedalModel* createEngine_KlonCentaur();
PedalModel* createEngine_Bluesbreaker();
PedalModel* createEngine_TimmyOd();
PedalModel* createEngine_OcdMosfet();
PedalModel* createEngine_BluesDriver();
PedalModel* createEngine_NobelsOdr();
PedalModel* createEngine_ZenDumble();
PedalModel* createEngine_TrebleBooster();
PedalModel* createEngine_Ep3Preamp();
PedalModel* createEngine_CleanBoost();
PedalModel* createEngine_TubeOverdrive();

// --- dsp_dist_fuzz.cpp (EngineId 12..23: Distortion + Fuzz) ---
PedalModel* createEngine_ProCoRat();
PedalModel* createEngine_BossDs1();
PedalModel* createEngine_MetalZone();
PedalModel* createEngine_Hm2Chainsaw();
PedalModel* createEngine_MarshallDist();
PedalModel* createEngine_ModernMetal();
PedalModel* createEngine_BigMuff();
PedalModel* createEngine_FuzzFace();
PedalModel* createEngine_ToneBender();
PedalModel* createEngine_OctaveFuzz();
PedalModel* createEngine_FuzzFactory();
PedalModel* createEngine_WoollyBassFuzz();

// --- dsp_amp_dyn_filter.cpp (EngineId 24..35: Amp+Cab, Dynamics/EQ, Filter/Wah) ---
PedalModel* createEngine_FenderAmp();
PedalModel* createEngine_VoxAmp();
PedalModel* createEngine_MarshallAmp();
PedalModel* createEngine_HighGainAmp();
PedalModel* createEngine_SansAmpBass();
PedalModel* createEngine_OtaCompressor();
PedalModel* createEngine_OpticalComp();
PedalModel* createEngine_FetLimiter();
PedalModel* createEngine_NoiseGate();
PedalModel* createEngine_GraphicParaEq();
PedalModel* createEngine_InductorWah();
PedalModel* createEngine_EnvelopeFilter();

// --- dsp_modulation.cpp (EngineId 36..43: Modulation) ---
PedalModel* createEngine_BbdChorus();
PedalModel* createEngine_DimensionChorus();
PedalModel* createEngine_AnalogFlanger();
PedalModel* createEngine_OtaPhaser();
PedalModel* createEngine_UniVibe();
PedalModel* createEngine_RotarySpeaker();
PedalModel* createEngine_Tremolo();
PedalModel* createEngine_PitchVibrato();

// --- dsp_time_pitch_util.cpp (EngineId 44..55: Delay, Reverb, Pitch/Synth, Utility) ---
PedalModel* createEngine_BbdDelay();
PedalModel* createEngine_TapeEcho();
PedalModel* createEngine_DigitalDelay();
PedalModel* createEngine_ReverseDelay();
PedalModel* createEngine_SpringReverb();
PedalModel* createEngine_PlateReverb();
PedalModel* createEngine_HallReverb();
PedalModel* createEngine_ShimmerReverb();
PedalModel* createEngine_OctavePitch();
PedalModel* createEngine_RingModCrush();
PedalModel* createEngine_ChromaticTuner();
PedalModel* createEngine_StereoLooper();

} // namespace DspEffects
