#!/usr/bin/env python3
"""
Real ESP32 Xtensa LX6 ELF FPU Instruction Audit & Disassembly Analyzer
for Scentless Apprentice V3 (all 56 white-box DSP engines + DspPrim hot paths).

Parses xtensa-esp32-elf-objdump -d -C + literal-pool (l32r -> callx8) ROM targets
so BOTH direct calls and indirect ESP32 ROM soft-float double calls are caught.
"""

import json
import os
import re
import struct
import subprocess
import sys

TOOLCHAIN = "/home/antigravity/.platformio/packages/toolchain-xtensa-esp32/bin"
OBJDUMP = os.path.join(TOOLCHAIN, "xtensa-esp32-elf-objdump")
NM = os.path.join(TOOLCHAIN, "xtensa-esp32-elf-nm")
READELF = os.path.join(TOOLCHAIN, "xtensa-esp32-elf-readelf")
DEFAULT_ELF = "/home/antigravity/theesfeld/scentless-apprentice/firmware/.pio/build/esp32-a1s/firmware.elf"

# Canonical 56 engine slugs -> C++ class names in firmware/src/dsp/*.cpp
ENGINE_CLASS_MAP = [
    (0,  "tube_screamer",    "TubeScreamerEngine"),
    (1,  "klon_centaur",     "KlonCentaurEngine"),
    (2,  "bluesbreaker",     "BluesbreakerEngine"),
    (3,  "timmy_od",         "TimmyOdEngine"),
    (4,  "ocd_mosfet",       "OcdMosfetEngine"),
    (5,  "blues_driver",     "BluesDriverEngine"),
    (6,  "nobels_odr",       "NobelsOdrEngine"),
    (7,  "zen_dumble",       "ZenDumbleEngine"),
    (8,  "treble_booster",   "TrebleBoosterEngine"),
    (9,  "ep3_preamp",       "Ep3PreampEngine"),
    (10, "clean_boost",      "CleanBoostEngine"),
    (11, "tube_overdrive",   "TubeOverdriveEngine"),
    (12, "proco_rat",        "ProCoRatEngine"),
    (13, "boss_ds1",         "BossDs1Engine"),
    (14, "metal_zone",       "MetalZoneEngine"),
    (15, "hm2_chainsaw",     "Hm2ChainsawEngine"),
    (16, "marshall_dist",    "MarshallDistEngine"),
    (17, "modern_metal",     "ModernMetalEngine"),
    (18, "big_muff",         "BigMuffEngine"),
    (19, "fuzz_face",        "FuzzFaceEngine"),
    (20, "tone_bender",      "ToneBenderEngine"),
    (21, "octave_fuzz",      "OctaveFuzzEngine"),
    (22, "fuzz_factory",     "FuzzFactoryEngine"),
    (23, "woolly_bass_fuzz", "WoollyBassFuzzEngine"),
    (24, "fender_amp",       "FenderAmpEngine"),
    (25, "vox_amp",          "VoxAmpEngine"),
    (26, "marshall_amp",     "MarshallAmpEngine"),
    (27, "high_gain_amp",    "HighGainAmpEngine"),
    (28, "sansamp_bass",     "SansAmpBassEngine"),
    (29, "ota_compressor",   "OtaCompressorEngine"),
    (30, "optical_comp",     "OpticalCompEngine"),
    (31, "fet_limiter",      "FetLimiterEngine"),
    (32, "noise_gate",       "NoiseGateEngine"),
    (33, "graphic_para_eq",  "GraphicParaEqEngine"),
    (34, "inductor_wah",     "InductorWahEngine"),
    (35, "envelope_filter",  "EnvelopeFilterEngine"),
    (36, "bbd_chorus",       "BbdChorusEngine"),
    (37, "dimension_chorus", "DimensionChorusEngine"),
    (38, "analog_flanger",   "AnalogFlangerEngine"),
    (39, "ota_phaser",       "OtaPhaserEngine"),
    (40, "uni_vibe",         "UniVibeEngine"),
    (41, "rotary_speaker",   "RotarySpeakerEngine"),
    (42, "tremolo",          "TremoloEngine"),
    (43, "pitch_vibrato",    "PitchVibratoEngine"),
    (44, "bbd_delay",        "BbdDelayEngine"),
    (45, "tape_echo",        "TapeEchoEngine"),
    (46, "digital_delay",    "DigitalDelayEngine"),
    (47, "reverse_delay",    "ReverseDelayEngine"),
    (48, "spring_reverb",    "SpringReverbEngine"),
    (49, "plate_reverb",     "PlateReverbEngine"),
    (50, "hall_reverb",      "HallReverbEngine"),
    (51, "shimmer_reverb",   "ShimmerReverbEngine"),
    (52, "octave_pitch",     "OctavePitchEngine"),
    (53, "ring_mod_crush",   "RingModCrushEngine"),
    (54, "chromatic_tuner",  "ChromaticTunerEngine"),
    (55, "stereo_looper",    "StereoLooperEngine"),
]

SOFT_DOUBLE_SYMS = {
    "__adddf3", "__subdf3", "__muldf3", "__divdf3",
    "__extendsfdf2", "__truncdfsf2",
    "__floatsidf", "__floatunsidf", "__fixdfsi", "__fixunsdfsi",
    "__gedf2", "__gtdf2", "__ledf2", "__ltdf2", "__eqdf2", "__nedf2", "__unorddf2",
    "sin", "cos", "tan", "tanh", "pow", "exp", "log", "log10", "sqrt", "atan2", "fmod",
}

FPU_ARITH_RE = re.compile(r"\b(add\.s|sub\.s|mul\.s|madd\.s|msub\.s)\b")
FPU_ALL_RE = re.compile(
    r"\b(add\.s|sub\.s|mul\.s|madd\.s|msub\.s|div0\.s|nexp01\.s|mkdadj\.s|maddn\.s|"
    r"recip0\.s|rsqrt0\.s|sqrt0\.s|const\.s|abs\.s|neg\.s|float\.s|ufloat\.s|"
    r"trunc\.s|round\.s|floor\.s|ceil\.s|olt\.s|ole\.s|oeq\.s|ult\.s|ule\.s|ueq\.s|"
    r"mov\.s|lsi|ssi|lsx|ssx|lsip|ssip|rfr|wfr)\b"
)


def audit_elf(elf_path: str = DEFAULT_ELF) -> dict:
    # 1. Symbol table
    sym_map = {}
    for line in subprocess.check_output([NM, "-C", elf_path], text=True, errors="replace").splitlines():
        parts = line.split(None, 2)
        if len(parts) == 3 and len(parts[0]) == 8:
            try:
                sym_map[int(parts[0], 16)] = parts[2]
            except ValueError:
                pass

    # 2. ELF sections for literal pool decoding
    sec_out = subprocess.check_output([READELF, "-S", "-W", elf_path], text=True)
    elf_bytes = open(elf_path, "rb").read()
    sections = []
    for line in sec_out.splitlines():
        m = re.search(r"\[\s*\d+\]\s+(\S+)\s+\S+\s+([0-9a-f]{8})\s+([0-9a-f]+)\s+([0-9a-f]+)", line)
        if m:
            vma, off, sz = int(m.group(2), 16), int(m.group(3), 16), int(m.group(4), 16)
            if vma and sz and off + sz <= len(elf_bytes):
                sections.append((vma, vma + sz, off))

    def read_u32(addr):
        for start, end, off in sections:
            if start <= addr < end - 3:
                return struct.unpack_from("<I", elf_bytes, off + (addr - start))[0]
        return None

    # 3. Disassemble
    disasm = subprocess.check_output([OBJDUMP, "-d", "-C", elf_path], text=True, errors="replace")
    func_re = re.compile(r"^([0-9a-f]{8}) <(.+)>:$", re.M)
    matches = list(func_re.finditer(disasm))

    funcs = {}
    for i, m in enumerate(matches):
        addr = m.group(1)
        name = m.group(2)
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(disasm)
        body = disasm[start:end]

        if not ("DspEffects::" in name or "DspPrim::" in name):
            continue

        insns = [l for l in body.splitlines() if re.match(r"^\s*[0-9a-f]+:\s", l)]
        fpu_arith = {}
        for inst in FPU_ARITH_RE.findall(body):
            fpu_arith[inst] = fpu_arith.get(inst, 0) + 1
        fpu_all_cnt = len(FPU_ALL_RE.findall(body))

        reg_lit = {}
        calls = []
        for l in insns:
            ml = re.search(r"\bl32r\s+(a\d+),\s+([0-9a-f]+)", l)
            if ml:
                val = read_u32(int(ml.group(2), 16))
                if val is not None:
                    reg_lit[ml.group(1)] = sym_map.get(val, f"0x{val:08x}")
            mcx = re.search(r"\bcallx(?:4|8|12|0)\s+(a\d+)", l)
            if mcx:
                calls.append(reg_lit.get(mcx.group(1), f"indirect({mcx.group(1)})"))
            mc = re.search(r"\bcall(?:4|8|12|0)\s+[0-9a-f]+\s+<([^>]+)>", l)
            if mc:
                calls.append(mc.group(1))

        soft_double = {}
        for c in calls:
            if c in SOFT_DOUBLE_SYMS:
                soft_double[c] = soft_double.get(c, 0) + 1

        funcs[name] = {
            "addr": f"0x{addr}",
            "insn_count": len(insns),
            "fpu_all_count": fpu_all_cnt,
            "fpu_arith": fpu_arith,
            "fpu_arith_total": sum(fpu_arith.values()),
            "calls": calls,
            "soft_double_calls": soft_double,
        }

    # 4. Map all 56 engines
    engines = []
    for eid, slug, cls in ENGINE_CLASS_MAP:
        full_name = f"DspEffects::(anonymous namespace)::{cls}::process(float*, float*, float*, float*, int)"
        info = funcs.get(full_name)
        if not info:
            # Fallback substring match
            for k, v in funcs.items():
                if f"{cls}::process(" in k:
                    full_name, info = k, v
                    break
        assert info is not None, f"Missing ELF symbol for {cls}::process"
        engines.append({
            "id": eid,
            "slug": slug,
            "class": cls,
            "addr": info["addr"],
            "insn_count": info["insn_count"],
            "fpu_all_count": info["fpu_all_count"],
            "fpu_arith_total": info["fpu_arith_total"],
            "fpu_arith": info["fpu_arith"],
            "direct_soft_double": info["soft_double_calls"],
            "calls_unique": sorted(set(info["calls"])),
        })

    primitives = {
        k: {
            "addr": v["addr"],
            "insn_count": v["insn_count"],
            "fpu_all_count": v["fpu_all_count"],
            "fpu_arith_total": v["fpu_arith_total"],
            "fpu_arith": v["fpu_arith"],
            "soft_double_calls": v["soft_double_calls"],
        }
        for k, v in sorted(funcs.items())
        if k.startswith("DspPrim::")
    }

    return {
        "elf_path": elf_path,
        "engine_count": len(engines),
        "total_fpu_arith_insns_in_56_engines": sum(e["fpu_arith_total"] for e in engines),
        "total_fpu_all_insns_in_56_engines": sum(e["fpu_all_count"] for e in engines),
        "engines_with_direct_soft_double": [e["slug"] for e in engines if e["direct_soft_double"]],
        "primitives_with_soft_double": [k for k, v in primitives.items() if v["soft_double_calls"]],
        "engines": engines,
        "primitives": primitives,
    }


if __name__ == "__main__":
    elf = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_ELF
    res = audit_elf(elf)
    out_path = sys.argv[2] if len(sys.argv) > 2 else None
    if out_path:
        with open(out_path, "w") as f:
            json.dump(res, f, indent=2)
    print(f"Audited {res['engine_count']} engines in {elf}")
    print(f"Total FPU arith insns (add.s/sub.s/mul.s/madd.s/msub.s): {res['total_fpu_arith_insns_in_56_engines']}")
    print(f"Total all FPU insns across 56 process() methods: {res['total_fpu_all_insns_in_56_engines']}")
    print(f"Engines with direct soft-float double: {res['engines_with_direct_soft_double']}")
    print(f"Primitives with soft-float double: {res['primitives_with_soft_double']}")
