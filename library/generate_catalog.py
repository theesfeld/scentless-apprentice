#!/usr/bin/env python3
"""
Scentless Apprentice V3.1 — Iconic Guitar & Bass Pedal Catalog & Studio Manager Generator

Generates and keeps 100% synchronized:
  1. library/catalog.json                 (master catalog + categories + 56 engines + starter pack)
  2. library/pedals/<slug>.json           (137 individual PedalRecipe JSON files)
  3. firmware/data/pedals.jsonl           (single compact NDJSON LittleFS image file, ~48.9 KB)
  4. tools/pedal-manager.html             (self-contained zero-CDN 3-tab USB-C Studio Manager UI)

Locked to:
  - firmware/include/dsp_effects.h        (12 CategoryId, 56 EngineId)
  - firmware/include/pedal_library.h      (PedalRecipe field bounds)
  - firmware/src/dsp/dsp_registry.cpp     (12 CategoryInfo RGB colors & 56 canonical engine slugs)
  - firmware/src/serial_cli.cpp           (115200 baud V3.1 JSON CLI protocol)
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
LIBRARY_DIR = REPO_ROOT / "library"
LIBRARY_PEDALS_DIR = LIBRARY_DIR / "pedals"
CATALOG_JSON_PATH = LIBRARY_DIR / "catalog.json"
FIRMWARE_DATA_DIR = REPO_ROOT / "firmware" / "data"
FIRMWARE_PEDALS_JSONL_PATH = FIRMWARE_DATA_DIR / "pedals.jsonl"
LEGACY_FIRMWARE_DATA_PEDALS_DIR = FIRMWARE_DATA_DIR / "pedals"
FIRMWARE_DSP_DIR = REPO_ROOT / "firmware" / "src" / "dsp"
PEDAL_MANAGER_HTML_PATH = REPO_ROOT / "tools" / "pedal-manager.html"

# Exact 12 categories from firmware/src/dsp/dsp_registry.cpp
CATEGORIES: List[Dict[str, Any]] = [
    {"id": 0,  "name": "Overdrive",      "short": "OD",    "color": [40, 235, 85]},
    {"id": 1,  "name": "Distortion",     "short": "DIST",  "color": [255, 115, 20]},
    {"id": 2,  "name": "Fuzz",           "short": "FUZZ",  "color": [255, 35, 95]},
    {"id": 3,  "name": "Boost & Preamp", "short": "BOOST", "color": [255, 210, 30]},
    {"id": 4,  "name": "Amp & Cab Sim",  "short": "AMP",   "color": [255, 65, 35]},
    {"id": 5,  "name": "Dynamics & EQ",  "short": "DYN",   "color": [45, 220, 255]},
    {"id": 6,  "name": "Filter & Wah",   "short": "WAH",   "color": [195, 255, 35]},
    {"id": 7,  "name": "Modulation",     "short": "MOD",   "color": [55, 130, 255]},
    {"id": 8,  "name": "Delay & Echo",   "short": "DELAY", "color": [155, 75, 255]},
    {"id": 9,  "name": "Reverb",         "short": "VERB",  "color": [30, 240, 195]},
    {"id": 10, "name": "Pitch & Synth",  "short": "PITCH", "color": [255, 50, 225]},
    {"id": 11, "name": "Utility",        "short": "UTIL",  "color": [220, 235, 255]},
]

# Exact 56 canonical engine slugs from firmware/src/dsp/dsp_registry.cpp
ENGINES: List[str] = [
    # Overdrive (0..7)
    "tube_screamer", "klon_centaur", "bluesbreaker", "timmy_od",
    "ocd_mosfet", "blues_driver", "nobels_odr", "zen_dumble",
    # Boost & Preamp (8..11)
    "treble_booster", "ep3_preamp", "clean_boost", "tube_overdrive",
    # Distortion (12..17)
    "proco_rat", "boss_ds1", "metal_zone", "hm2_chainsaw",
    "marshall_dist", "modern_metal",
    # Fuzz (18..23)
    "big_muff", "fuzz_face", "tone_bender", "octave_fuzz",
    "fuzz_factory", "woolly_bass_fuzz",
    # Amp & Cab Sim (24..28)
    "fender_amp", "vox_amp", "marshall_amp", "high_gain_amp", "sansamp_bass",
    # Dynamics & EQ (29..33)
    "ota_compressor", "optical_comp", "fet_limiter", "noise_gate", "graphic_para_eq",
    # Filter & Wah (34..35)
    "inductor_wah", "envelope_filter",
    # Modulation (36..43)
    "bbd_chorus", "dimension_chorus", "analog_flanger", "ota_phaser",
    "uni_vibe", "rotary_speaker", "tremolo", "pitch_vibrato",
    # Delay & Echo (44..47)
    "bbd_delay", "tape_echo", "digital_delay", "reverse_delay",
    # Reverb (48..51)
    "spring_reverb", "plate_reverb", "hall_reverb", "shimmer_reverb",
    # Pitch & Synth (52..53)
    "octave_pitch", "ring_mod_crush",
    # Utility (54..55)
    "chromatic_tuner", "stereo_looper",
]

# Curated 24-pedal gig-ready starter pack (2 per category)
STARTER_PACK_SLUGS: List[str] = [
    "ibanez-ts808", "klon-centaur",
    "proco-rat2", "boss-mt2",
    "ehx-big-muff-rams-head", "fuzz-face-germanium",
    "dallas-rangemaster", "xotic-ep-booster",
    "fender-65-twin", "marshall-jcm800-2203",
    "mxr-dyna-comp", "boss-ge7",
    "dunlop-crybaby-gcb95", "mutron-iii",
    "boss-ce2", "mxr-phase90-script",
    "ehx-deluxe-memory-man", "roland-re201",
    "fender-6g15-spring", "strymon-bigsky-cloud",
    "ehx-pog2", "moogerfooger-mf102",
    "tc-polytune-3", "boss-rc1",
]


def _p(
    slug: str,
    name: str,
    brand: str,
    year: int,
    category: int,
    engine: str,
    led: Tuple[int, int, int],
    circuit_tag: str,
    defaults: List[float],
    param_labels: List[str],
    trails: bool = False,
) -> Dict[str, Any]:
    d = [round(float(x), 4) for x in defaults]
    while len(d) < 12:
        d.append(0.0)
    lbl = [str(s) for s in param_labels]
    while len(lbl) < 12:
        lbl.append("")
    return {
        "slug": slug,
        "name": name,
        "brand": brand,
        "year": year,
        "category": category,
        "engine": engine,
        "trails": bool(trails),
        "led": [int(led[0]), int(led[1]), int(led[2])],
        "circuit_tag": circuit_tag,
        "defaults": d[:12],
        "param_labels": lbl[:12],
    }


def build_pedals() -> List[Dict[str, Any]]:
    pedals: List[Dict[str, Any]] = [
        # =====================================================================
        # CATEGORY 0: OVERDRIVE (18 iconic pedals)
        # =====================================================================
        _p("ibanez-ts808", "Ibanez TS808 Tube Screamer", "Ibanez", 1979, 0, "tube_screamer",
           (25, 225, 75), "ADAA Sym Si + 720Hz Mid",
           [0.52, 0.50, 0.66, 0.0, 0.62, 0.16, 0.55, 0.0],
           ["OVERDRIVE", "TONE", "LEVEL", "CLIP", "MID HUMP", "CLEAN", "BASS CUT", "VOLTAGE"]),
        _p("ibanez-ts9", "Ibanez TS9 Tube Screamer", "Ibanez", 1982, 0, "tube_screamer",
           (40, 240, 85), "Sym Si + Bright Out Buf",
           [0.56, 0.58, 0.68, 0.0, 0.66, 0.12, 0.62, 0.0],
           ["DRIVE", "TONE", "LEVEL", "CLIP", "MID HUMP", "CLEAN", "BASS CUT", "VOLTAGE"]),
        _p("boss-sd1", "Boss SD-1 Super OverDrive", "Boss", 1981, 0, "tube_screamer",
           (255, 215, 20), "Asym 3-Diode Si Clip",
           [0.58, 0.52, 0.65, 0.5, 0.56, 0.10, 0.50, 0.0],
           ["DRIVE", "TONE", "LEVEL", "ASYM CLIP", "MID HUMP", "CLEAN", "BASS CUT", "VOLTAGE"]),
        _p("maxon-od808", "Maxon OD808 Overdrive", "Maxon", 1979, 0, "tube_screamer",
           (30, 210, 95), "JRC4558 Sym Si Classic",
           [0.48, 0.52, 0.68, 0.0, 0.58, 0.20, 0.52, 0.0],
           ["OVERDRIVE", "TONE", "BALANCE", "CLIP", "MID HUMP", "CLEAN", "BASS CUT", "VOLTAGE"]),
        _p("eqd-plumes", "EarthQuaker Devices Plumes", "EarthQuaker", 2019, 0, "tube_screamer",
           (85, 245, 55), "Sym LED + 18V JFET Input",
           [0.54, 0.55, 0.64, 1.0, 0.48, 0.15, 0.36, 1.0],
           ["GAIN", "TONE", "LEVEL", "MODE", "MID HUMP", "CLEAN", "LOW END", "HEADROOM"]),
        _p("klon-centaur", "Klon Centaur (Gold)", "Klon", 1994, 0, "klon_centaur",
           (255, 195, 35), "1N34A Ge + 18V Clean Mix",
           [0.46, 0.54, 0.66, 0.0, 0.50, 0.56, 1.0],
           ["GAIN", "TREBLE", "OUTPUT", "DIODE", "BASS", "CLEAN MIX", "CHARGEPMP"]),
        _p("ehx-soul-food", "Electro-Harmonix Soul Food", "EHX", 2013, 0, "klon_centaur",
           (230, 225, 190), "Si Hard Clip + Clean Bld",
           [0.52, 0.58, 0.66, 0.5, 0.46, 0.48, 1.0],
           ["DRIVE", "TREBLE", "VOL", "DIODE", "BASS", "CLEAN MIX", "CHARGEPMP"]),
        _p("wampler-tumnus", "Wampler Tumnus", "Wampler", 2015, 0, "klon_centaur",
           (240, 175, 45), "Warm Ge Klone + Low-Mid",
           [0.50, 0.52, 0.66, 0.0, 0.64, 0.52, 1.0],
           ["GAIN", "TREBLE", "LEVEL", "DIODE", "LOWS", "CLEAN MIX", "CHARGEPMP"]),
        _p("marshall-bluesbreaker", "Marshall Bluesbreaker MkI", "Marshall", 1991, 0, "bluesbreaker",
           (55, 130, 235), "Soft Dual-Pair Si Series",
           [0.54, 0.52, 0.72, 0.0, 0.0, 0.48, 0.0],
           ["GAIN", "TONE", "VOLUME", "MODE", "BRIGHT", "PRESENCE", "HI-GAIN"]),
        _p("analogman-kot", "AnalogMan King of Tone", "AnalogMan", 2003, 0, "bluesbreaker",
           (195, 45, 185), "MA856/1S1588 Hi-Gain BB",
           [0.62, 0.55, 0.68, 0.0, 0.0, 0.58, 1.0],
           ["DRIVE", "TONE", "VOLUME", "MODE", "BRIGHT", "PRESENCE", "RED SIDE"]),
        _p("jhs-morning-glory", "JHS Morning Glory", "JHS Pedals", 2009, 0, "bluesbreaker",
           (255, 220, 95), "Transparent BB + Bright",
           [0.48, 0.56, 0.68, 0.0, 1.0, 0.54, 0.0],
           ["DRIVE", "TONE", "VOLUME", "MODE", "HI CUT", "PRESENCE", "GAIN SW"]),
        _p("cochrane-timmy", "Paul Cochrane Timmy", "Paul Cochrane", 2004, 0, "timmy_od",
           (65, 165, 255), "Cut-Only Pre-Bass/Post-T",
           [0.48, 0.50, 0.52, 0.66, 0.0, 0.35],
           ["GAIN", "BASS", "TREBLE", "VOLUME", "CLIP SW", "SAT"]),
        _p("vemuram-jan-ray", "Vemuram Jan Ray", "Vemuram", 2012, 0, "timmy_od",
           (210, 145, 65), "Blackface Asym + Sat Trim",
           [0.46, 0.56, 0.54, 0.68, 0.5, 0.60],
           ["GAIN", "BASS", "TREBLE", "LEVEL", "CLIP", "SAT TRIM"]),
        _p("fulltone-ocd-v14", "Fulltone OCD v1.4", "Fulltone", 2008, 0, "ocd_mosfet",
           (235, 240, 255), "2N7000 MOSFET + Ge HP/LP",
           [0.58, 0.52, 0.62, 1.0, 1.0, 0.72],
           ["DRIVE", "TONE", "VOLUME", "HP / LP", "9V / 18V", "MOSFET"]),
        _p("boss-bd2", "Boss BD-2 Blues Driver", "Boss", 1995, 0, "blues_driver",
           (35, 105, 255), "Cascaded Discrete JFET",
           [0.54, 0.50, 0.64, 0.0, 0.50],
           ["GAIN", "TONE", "LEVEL", "PHAT MOD", "BIAS"]),
        _p("nobels-odr1", "Nobels ODR-1 Natural Overdrive", "Nobels", 1993, 0, "nobels_odr",
           (20, 185, 85), "Nashville Spectrum Tilt",
           [0.50, 0.54, 0.66, 0.0, 0.0],
           ["DRIVE", "SPECTRUM", "LEVEL", "BASS CUT", "CLIP"]),
        _p("hermida-zendrive", "Hermida Zendrive", "Hermida Audio", 2004, 0, "zen_dumble",
           (225, 200, 145), "MOSFET+Ge Dumble Voice",
           [0.56, 0.58, 0.54, 0.66, 1.0, 0.0],
           ["GAIN", "VOICE", "TONE", "VOLUME", "JAZZ/RCK", "DEEP"]),
        _p("butler-tube-driver", "BK Butler Tube Driver", "BK Butler", 1985, 0, "tube_overdrive",
           (255, 130, 35), "Starved 12AX7 Triode OD",
           [0.58, 0.54, 0.52, 0.64, 0.52, 0.45],
           ["TUBE DRV", "LOW", "HIGH", "OUTPUT", "BIAS", "SAG"]),

        # =====================================================================
        # CATEGORY 3: BOOST & PREAMP (8 iconic pedals)
        # =====================================================================
        _p("dallas-rangemaster", "Dallas Rangemaster Treble Booster", "Dallas Musical", 1966, 3, "treble_booster",
           (255, 190, 30), "OC44 Germanium Class-A",
           [0.72, 0.0, 0.60, 0.0, 0.52],
           ["BOOST", "RANGE", "TONE", "OC44/SI", "BIAS"]),
        _p("xotic-ep-booster", "Xotic EP Booster", "Xotic", 2009, 3, "ep3_preamp",
           (255, 225, 70), "EP-3 Discrete JFET +18V",
           [0.46, 0.58, 0.54, 0.0, 1.0],
           ["BOOST", "BASS DIP", "BRIGHT", "VOICING", "9V / 18V"]),
        _p("maestro-ep3-preamp", "Maestro Echoplex EP-3 Preamp", "Maestro", 1969, 3, "ep3_preamp",
           (230, 175, 60), "TIS58 JFET Tape Preamp",
           [0.52, 0.54, 0.52, 0.0, 0.0],
           ["PREAMP", "LOWS", "HIGHS", "VOICING", "HEADROOM"]),
        _p("mxr-micro-amp", "MXR Micro Amp", "MXR", 1978, 3, "clean_boost",
           (245, 245, 235), "Op-Amp +26dB Clean Boost",
           [0.55, 0.50, 0.52, 0.0, 0.66],
           ["GAIN", "BASS", "TREBLE", "VOICE", "LEVEL"]),
        _p("tc-spark-booster", "TC Electronic Spark Booster", "TC Electronic", 2012, 3, "clean_boost",
           (255, 230, 95), "Active 2-Band Fat Boost",
           [0.48, 0.56, 0.54, 0.5, 0.68],
           ["GAIN", "BASS", "TREBLE", "FAT/MID", "LEVEL"]),
        _p("keeley-katana", "Keeley Katana Clean Boost", "Keeley", 2005, 3, "clean_boost",
           (190, 235, 255), "Dual JFET Charge-Pump",
           [0.62, 0.52, 0.55, 1.0, 0.70],
           ["BOOST", "BASS", "TREBLE", "PULL SW", "OUTPUT"]),
        _p("benson-preamp", "Benson Preamp", "Benson Amps", 2018, 3, "tube_overdrive",
           (245, 185, 90), "Chimera FET-as-Tube Pre",
           [0.44, 0.56, 0.58, 0.66, 0.48, 0.35],
           ["DRIVE", "BASS", "TREBLE", "VOLUME", "BIAS", "SAG"]),
        _p("boss-fa1-fet", "Boss FA-1 FET Amplifier", "Boss", 1984, 3, "ep3_preamp",
           (165, 225, 195), "Edge-Style JFET Pre+EQ",
           [0.58, 0.52, 0.64, 1.0, 0.0],
           ["GAIN", "BASS", "TREBLE", "LOW CUT", "VOLTAGE"]),

        # =====================================================================
        # CATEGORY 1: DISTORTION (14 iconic pedals)
        # =====================================================================
        _p("proco-rat2", "ProCo RAT 2", "ProCo", 1988, 1, "proco_rat",
           (235, 45, 45), "LM308 Slew + 1N914 Si",
           [0.64, 0.45, 0.62, 0.0, 0.68, 0.0],
           ["DIST", "FILTER", "VOLUME", "DIODES", "LM308 SLW", "RUETZ"]),
        _p("proco-turbo-rat", "ProCo Turbo RAT", "ProCo", 1989, 1, "proco_rat",
           (255, 30, 30), "LM308 Slew + Red LED Clip",
           [0.68, 0.42, 0.68, 0.5, 0.60, 0.0],
           ["DIST", "FILTER", "VOLUME", "LED CLIP", "LM308 SLW", "RUETZ"]),
        _p("proco-dirty-rat", "ProCo You Dirty RAT", "ProCo", 2004, 1, "proco_rat",
           (195, 125, 55), "LM308 Slew + Ge Clip Fuzz",
           [0.72, 0.48, 0.64, 1.0, 0.74, 0.0],
           ["DIST", "FILTER", "VOLUME", "GE CLIP", "LM308 SLW", "RUETZ"]),
        _p("proco-whiteface-rat", "ProCo Whiteface RAT", "ProCo", 1984, 1, "proco_rat",
           (235, 235, 240), "Vintage 1984 LM308N Si",
           [0.62, 0.46, 0.64, 0.0, 0.84, 0.14],
           ["DIST", "FILTER", "VOLUME", "DIODES", "LM308N", "RUETZ"]),
        _p("boss-ds1", "Boss DS-1 Distortion", "Boss", 1978, 1, "boss_ds1",
           (255, 115, 15), "Hard Si + Tilt Mid Scoop",
           [0.70, 0.42, 0.65, 0.0, 0.45],
           ["DIST", "TONE", "LEVEL", "MOD", "LOW END"]),
        _p("boss-ds1-keeley", "Boss DS-1 (Keeley Ultra)", "Boss / Keeley", 2002, 1, "boss_ds1",
           (255, 145, 25), "Asym LED Ultra + Fat Low",
           [0.74, 0.48, 0.70, 1.0, 0.68],
           ["DIST", "TONE", "LEVEL", "ULTRA SW", "LOW END"]),
        _p("boss-mt2", "Boss MT-2 Metal Zone", "Boss", 1991, 1, "metal_zone",
           (255, 80, 15), "3-Band Active Gyrator EQ",
           [0.76, 0.62, 0.58, 0.60, 0.40, 0.46, 0.0, 0.28],
           ["DIST", "LOW", "HIGH", "LEVEL", "MIDDLE", "MID FREQ", "CUSTOM", "GATE"]),
        _p("boss-hm2", "Boss HM-2 Heavy Metal", "Boss", 1983, 1, "hm2_chainsaw",
           (255, 95, 10), "Dual-Gyrator Chainsaw EQ",
           [0.90, 0.95, 0.95, 0.62, 1.0, 0.0],
           ["DIST", "COLOR L", "COLOR H", "LEVEL", "CHAINSAW", "BLEND"]),
        _p("marshall-guvnor", "Marshall Guv'nor MkI", "Marshall", 1988, 1, "marshall_dist",
           (220, 165, 45), "Red LED Clip + JCM TMB",
           [0.64, 0.58, 0.56, 0.54, 0.64, 0.50, 0.42, 0.0],
           ["GAIN", "BASS", "MIDDLE", "TREBLE", "LEVEL", "PRESENCE", "TIGHT", "CLIP"]),
        _p("mi-audio-crunch-box", "MI Audio Crunch Box", "MI Audio", 2006, 1, "marshall_dist",
           (230, 35, 35), "Hot-Rodded JCM800 Si Dist",
           [0.74, 0.52, 0.58, 0.58, 0.64, 0.60, 0.56, 0.5],
           ["GAIN", "BASS", "MID", "TONE", "VOLUME", "PRESENCE", "TIGHT", "CLIP"]),
        _p("friedman-be-od", "Friedman BE-OD", "Friedman", 2016, 1, "marshall_dist",
           (245, 175, 40), "BE-100 Cascaded + Tight",
           [0.80, 0.60, 0.52, 0.60, 0.62, 0.62, 0.68, 1.0],
           ["GAIN", "BASS", "MID", "TREBLE", "VOL", "PRES", "TIGHT", "VOICE"]),
        _p("revv-g3", "Revv G3 Distortion", "Revv Amps", 2018, 1, "modern_metal",
           (165, 55, 255), "Purple Ch Hi-Gain + Gate",
           [0.78, 0.56, 0.54, 0.60, 0.62, 0.72, 0.42, 0.5],
           ["GAIN", "BASS", "MIDDLE", "TREBLE", "VOLUME", "TIGHT", "GATE", "AGGR"]),
        _p("horizon-precision-drive", "Horizon Devices Precision Drive", "Horizon Devices", 2017, 1, "modern_metal",
           (40, 210, 255), "Djent Tight HPF + Gate",
           [0.52, 0.46, 0.62, 0.64, 0.68, 0.86, 0.58, 1.0],
           ["DRIVE", "BASS", "MID", "BRIGHT", "VOLUME", "ATTACK", "GATE", "MODE"]),
        _p("mxr-distortion-plus", "MXR Distortion+", "MXR", 1973, 1, "proco_rat",
           (255, 200, 25), "LM741 + 1N270 Ge Hard Clip",
           [0.68, 0.30, 0.66, 1.0, 0.45, 0.28],
           ["DIST", "TONE", "OUTPUT", "1N270 GE", "SLEW", "LOWS"]),

        # =====================================================================
        # CATEGORY 2: FUZZ (15 iconic pedals)
        # =====================================================================
        _p("ehx-big-muff-triangle", "EHX Big Muff Pi (Triangle)", "EHX", 1969, 2, "big_muff",
           (230, 45, 55), "4-Stage 1969 Triangle Pi",
           [0.72, 0.52, 0.62, 0.0, 0.0, 0.0],
           ["SUSTAIN", "TONE", "VOLUME", "ERA", "WICKER", "GATE"]),
        _p("ehx-big-muff-rams-head", "EHX Big Muff Pi (Ram's Head)", "EHX", 1973, 2, "big_muff",
           (185, 55, 115), "1973 Violet Ram's Head",
           [0.76, 0.54, 0.64, 0.333, 0.0, 0.0],
           ["SUSTAIN", "TONE", "VOLUME", "ERA", "WICKER", "GATE"]),
        _p("ehx-big-muff-russian", "EHX Big Muff Pi (Green Russian)", "Sovtek / EHX", 1994, 2, "big_muff",
           (65, 185, 75), "Sovtek Tall-Font Low-Mid",
           [0.74, 0.46, 0.64, 0.667, 0.0, 0.0],
           ["SUSTAIN", "TONE", "VOLUME", "ERA", "WICKER", "GATE"]),
        _p("ehx-big-muff-opamp", "EHX Big Muff Pi (Op-Amp)", "EHX", 1978, 2, "big_muff",
           (255, 105, 25), "1978 IC Op-Amp Wall Fuzz",
           [0.82, 0.56, 0.62, 1.0, 0.0, 0.0],
           ["SUSTAIN", "TONE", "VOLUME", "ERA", "TONE BYP", "GATE"]),
        _p("ehx-big-muff-civil-war", "EHX Big Muff Pi (Civil War)", "Sovtek / EHX", 1991, 2, "big_muff",
           (80, 125, 220), "1991 Sovtek Mid-Rich Pi",
           [0.70, 0.50, 0.65, 0.667, 1.0, 0.0],
           ["SUSTAIN", "TONE", "VOLUME", "ERA", "FLAT MID", "GATE"]),
        _p("fuzz-face-germanium", "Arbiter Fuzz Face (Germanium)", "Dallas Arbiter", 1966, 2, "fuzz_face",
           (230, 35, 55), "NKT275 Ge + Vol Cleanup",
           [0.82, 0.66, 0.50, 0.0, 0.72, 0.48],
           ["FUZZ", "VOLUME", "BIAS", "NKT275/SI", "CLEANUP", "TONE"]),
        _p("fuzz-face-silicon", "Dallas Arbiter Fuzz Face (Silicon)", "Dallas Arbiter", 1969, 2, "fuzz_face",
           (45, 155, 255), "BC108C Silicon High-Gain",
           [0.86, 0.64, 0.54, 1.0, 0.58, 0.58],
           ["FUZZ", "VOLUME", "BIAS", "GE/BC108", "CLEANUP", "TONE"]),
        _p("tone-bender-mk2", "Sola Sound Tone Bender MkII", "Sola Sound", 1966, 2, "tone_bender",
           (180, 185, 200), "3x OC81D Ge Cascaded",
           [0.78, 0.65, 0.54, 0.0, 0.52],
           ["ATTACK", "LEVEL", "TONE", "MKII/III", "BIAS"]),
        _p("tone-bender-mk3", "Sola Sound Tone Bender MkIII", "Sola Sound", 1968, 2, "tone_bender",
           (210, 155, 55), "3-Transistor Ge + Tone",
           [0.74, 0.65, 0.52, 1.0, 0.50],
           ["FUZZ", "LEVEL", "TREB/BASS", "MKII/III", "BIAS"]),
        _p("tycobrahe-octavia", "Tycobrahe Octavia", "Tycobrahe", 1972, 2, "octave_fuzz",
           (255, 65, 145), "Full-Wave Rectifier Oct+",
           [0.72, 0.76, 0.56, 0.65, 0.0, 0.0],
           ["BOOST", "OCTAVE", "TONE", "LEVEL", "VOICE", "SCOOP"]),
        _p("univox-superfuzz", "Univox SuperFuzz", "Univox", 1968, 2, "octave_fuzz",
           (255, 95, 35), "Shin-Ei FY-6 Oct + Scoop",
           [0.84, 0.80, 0.52, 0.64, 0.5, 1.0],
           ["EXPANDER", "OCTAVE", "TONE", "BALANCE", "VOICE", "TONE SW"]),
        _p("foxx-tone-machine", "Foxx Tone Machine", "Foxx", 1971, 2, "octave_fuzz",
           (220, 45, 165), "Flocked Octave-Up Fuzz",
           [0.80, 0.72, 0.60, 0.64, 1.0, 0.0],
           ["SUSTAIN", "OCTAVE", "FUZZ MELL", "VOLUME", "VOICE", "SCOOP"]),
        _p("zvex-fuzz-factory", "Z.Vex Fuzz Factory", "Z.Vex", 1995, 2, "fuzz_factory",
           (255, 45, 130), "5-Knob Self-Osc Ge Velcro",
           [0.72, 0.35, 0.40, 0.78, 0.58, 0.5],
           ["DRIVE", "GATE", "COMP", "STAB", "VOLUME", "SUB SW"]),
        _p("zvex-woolly-mammoth", "Z.Vex Woolly Mammoth", "Z.Vex", 1999, 2, "woolly_bass_fuzz",
           (80, 215, 95), "Sub-Heavy Gated Bass Fuzz",
           [0.74, 0.42, 0.54, 0.62, 0.12, 1.0],
           ["WOOL", "PINCH", "EQ", "OUTPUT", "DRY MIX", "SUB BST"]),
        _p("ehx-bass-big-muff", "EHX Bass Big Muff Pi", "EHX", 2008, 2, "woolly_bass_fuzz",
           (45, 195, 85), "Russian Bass Fuzz + Dry",
           [0.72, 0.18, 0.50, 0.64, 0.42, 1.0],
           ["SUSTAIN", "PINCH", "TONE", "VOLUME", "DRY BLND", "BASS BST"]),

        # =====================================================================
        # CATEGORY 4: AMP & CAB SIM (11 iconic amps & bass preamps)
        # =====================================================================
        _p("fender-65-twin", "Fender '65 Twin Reverb", "Fender", 1965, 4, "fender_amp",
           (190, 220, 255), "AB763 Blackface + 2x12 IR",
           [0.32, 0.54, 0.48, 0.62, 0.68, 1.0, 0.25, 0.667, 0.0, 0.54],
           ["GAIN", "BASS", "MIDDLE", "TREBLE", "VOLUME", "BRIGHT", "SAG", "CAB IR", "MODEL", "PRESENCE"]),
        _p("fender-59-bassman", "Fender '59 Bassman", "Fender", 1959, 4, "fender_amp",
           (235, 185, 95), "5F6-A Tweed + 4x10/12 IR",
           [0.54, 0.58, 0.56, 0.58, 0.66, 0.0, 0.56, 1.0, 0.5, 0.58],
           ["VOLUME", "BASS", "MIDDLE", "TREBLE", "MASTER", "BRIGHT", "SAG", "CAB IR", "MODEL", "PRESENCE"]),
        _p("fender-65-deluxe", "Fender '65 Deluxe Reverb", "Fender", 1965, 4, "fender_amp",
           (155, 200, 255), "AB763 6V6 Sag + 1x12 IR",
           [0.46, 0.52, 0.50, 0.58, 0.66, 1.0, 0.62, 0.333, 1.0, 0.50],
           ["VOLUME", "BASS", "MID", "TREBLE", "MASTER", "BRIGHT", "6V6 SAG", "CAB IR", "MODEL", "PRESENCE"]),
        _p("vox-ac30-top-boost", "Vox AC30 Top Boost", "Vox", 1964, 4, "vox_amp",
           (235, 115, 45), "EL84 Class-A + 2x12 Blue",
           [0.52, 0.50, 0.62, 0.38, 0.66, 1.0, 0.50, 0.333, 0.68],
           ["TOP BST", "BASS", "TREBLE", "TONE CUT", "VOLUME", "CHANNEL", "SAG", "CAB IR", "CHIME"]),
        _p("marshall-1959-plexi", "Marshall 1959 Super Lead Plexi", "Marshall", 1968, 4, "marshall_amp",
           (255, 180, 40), "EL34 Plexi + 4x12 Grnbk",
           [0.62, 0.52, 0.64, 0.60, 0.66, 0.58, 0.0, 0.333, 0.55, 1.0],
           ["LOUDNESS", "BASS", "MIDDLE", "TREBLE", "MASTER", "PRESENCE", "VOICING", "CAB IR", "SAG", "BRIGHT"]),
        _p("marshall-jcm800-2203", "Marshall JCM800 2203", "Marshall", 1981, 4, "marshall_amp",
           (255, 140, 30), "Cascaded 12AX7 + 4x12 IR",
           [0.72, 0.54, 0.62, 0.58, 0.64, 0.60, 0.5, 0.333, 0.42, 0.0],
           ["PRE-AMP", "BASS", "MIDDLE", "TREBLE", "MASTER", "PRESENCE", "VOICING", "CAB IR", "SAG", "BRIGHT"]),
        _p("mesa-dual-rectifier", "Mesa/Boogie Dual Rectifier", "Mesa/Boogie", 1992, 4, "high_gain_amp",
           (255, 45, 35), "5U4G Recto Red + 4x12 V30",
           [0.78, 0.60, 0.48, 0.62, 0.60, 0.60, 0.0, 0.333, 0.48, 0.35],
           ["GAIN", "BASS", "MID", "TREBLE", "MASTER", "PRESENCE", "AMP", "CAB IR", "TIGHT", "GATE"]),
        _p("peavey-5150", "Peavey 5150", "Peavey", 1992, 4, "high_gain_amp",
           (245, 65, 35), "5-Stage 6L6 Lead + V30 IR",
           [0.80, 0.56, 0.54, 0.60, 0.60, 0.64, 0.5, 0.333, 0.68, 0.40],
           ["PRE GAIN", "LOW", "MID", "HIGH", "POST", "PRESENCE", "AMP", "CAB IR", "TIGHT", "GATE"]),
        _p("soldano-slo-100", "Soldano SLO-100", "Soldano", 1987, 4, "high_gain_amp",
           (225, 85, 45), "Cold-Clipper 12AX7 + V30",
           [0.76, 0.54, 0.60, 0.58, 0.62, 0.58, 1.0, 0.333, 0.58, 0.32],
           ["OVERDRIVE", "BASS", "MIDDLE", "TREBLE", "MASTER", "PRESENCE", "AMP", "CAB IR", "TIGHT", "GATE"]),
        _p("tech21-sansamp-bass", "Tech 21 SansAmp Bass Driver DI", "Tech 21", 1994, 4, "sansamp_bass",
           (255, 200, 35), "SVT Tube Emul + 8x10 IR",
           [0.54, 0.62, 0.60, 0.58, 0.66, 0.52, 0.58, 0.333, 1.0, 0.5],
           ["DRIVE", "BLEND", "BASS", "TREBLE", "LEVEL", "MID", "PRESENCE", "CAB IR", "MODE", "MID FRQ"]),
        _p("darkglass-b7k", "Darkglass Microtubes B7K", "Darkglass", 2011, 4, "sansamp_bass",
           (160, 175, 195), "Modern CMOS Bass + 8x10",
           [0.68, 0.56, 0.58, 0.62, 0.66, 0.54, 0.66, 0.333, 0.5, 0.5],
           ["DRIVE", "BLEND", "BASS", "TREBLE", "LEVEL", "LO MIDS", "GRUNT", "CAB IR", "MODE", "MID FRQ"]),

        # =====================================================================
        # CATEGORY 5: DYNAMICS & EQ (11 iconic studio/pedal dynamics & EQ)
        # =====================================================================
        _p("mxr-dyna-comp", "MXR Dyna Comp", "MXR", 1974, 5, "ota_compressor",
           (235, 40, 45), "CA3080 Feedback OTA Comp",
           [0.62, 0.64, 1.0, 0.28, 0.50, 1.0, 0.45],
           ["SENSITIV", "OUTPUT", "BLEND", "ATTACK", "TONE", "WARMTH", "RELEASE"]),
        _p("ross-compressor", "Ross Compressor", "Ross", 1978, 5, "ota_compressor",
           (175, 185, 195), "Low-Noise CA3080 OTA",
           [0.58, 0.65, 1.0, 0.34, 0.52, 0.0, 0.52],
           ["SUSTAIN", "LEVEL", "BLEND", "ATTACK", "TONE", "CLIP", "RELEASE"]),
        _p("keeley-comp-plus", "Keeley Compressor Plus", "Keeley", 2017, 5, "ota_compressor",
           (45, 215, 255), "Ross OTA + Parallel Blend",
           [0.55, 0.64, 0.72, 0.38, 0.56, 0.0, 0.48],
           ["SUSTAIN", "LEVEL", "BLEND", "SINGLE/HB", "TONE", "CLIP", "RELEASE"]),
        _p("teletronix-la2a", "Teletronix LA-2A Optical", "Teletronix", 1965, 5, "optical_comp",
           (185, 215, 235), "T4B Vactrol Opto Leveler",
           [0.56, 0.62, 0.50, 1.0, 0.0, 0.42],
           ["PEAK RED", "GAIN", "EQ TILT", "BLEND", "CMP/LIM", "SPEED"]),
        _p("diamond-cpr1", "Diamond CPR-1 Compressor", "Diamond", 2005, 5, "optical_comp",
           (255, 210, 35), "VTL5C1 Opto + Tilt EQ",
           [0.50, 0.64, 0.56, 0.85, 0.0, 0.55],
           ["COMP", "VOLUME", "EQ TILT", "BLEND", "MODE", "SPEED"]),
        _p("urei-1176", "Urei 1176 Limiting Amplifier", "Urei", 1967, 5, "fet_limiter",
           (60, 165, 255), "Ultra-Fast FET 4/8/12/20",
           [0.58, 0.62, 0.25, 0.35, 0.333, 1.0, 0.22],
           ["INPUT", "OUTPUT", "ATTACK", "RELEASE", "RATIO", "BLEND", "SC HPF"]),
        _p("origin-cali76", "Origin Effects Cali76", "Origin Effects", 2012, 5, "fet_limiter",
           (195, 210, 225), "1176 FET + Dry Parallel",
           [0.55, 0.64, 0.30, 0.40, 0.0, 0.70, 0.30],
           ["IN", "OUT", "ATTACK", "RELEASE", "RATIO", "DRY BLD", "HPF"]),
        _p("isp-decimator-ii", "ISP Decimator II", "ISP Tech", 2013, 5, "noise_gate",
           (170, 225, 255), "Adaptive Hysteresis Gate",
           [0.36, 0.30, 0.20, 0.90, 0.45, 0.0],
           ["THRESH", "DECAY", "HOLD", "RANGE", "HYST", "MODE"]),
        _p("boss-ns2", "Boss NS-2 Noise Suppressor", "Boss", 1987, 5, "noise_gate",
           (240, 245, 255), "Smooth Reduction / Mute",
           [0.38, 0.42, 0.25, 0.82, 0.50, 0.0],
           ["THRESH", "DECAY", "HOLD", "REDUCT", "HYST", "RED/MUTE"]),
        _p("boss-ge7", "Boss GE-7 Equalizer", "Boss", 1981, 5, "graphic_para_eq",
           (230, 235, 245), "7-Band Active Graphic EQ",
           [0.52, 0.48, 0.56, 0.54, 0.50, 0.54, 0.50, 0.55, 0.50, 0.50, 0.40],
           ["100Hz", "400Hz", "800Hz", "3.2kHz", "200Hz", "1.6kHz", "6.4kHz", "LEVEL", "PARA FRQ", "PARA GN", "PARA Q"]),
        _p("mxr-10band-eq", "MXR 10-Band EQ", "MXR", 1979, 5, "graphic_para_eq",
           (40, 195, 255), "Studio 18V Graphic+Para",
           [0.56, 0.46, 0.54, 0.56, 0.52, 0.52, 0.54, 0.58, 0.45, 0.58, 0.52],
           ["100Hz", "400Hz", "800Hz", "3.2kHz", "200Hz", "1.6kHz", "6.4kHz", "GAIN", "MID FRQ", "MID GAIN", "MID Q"]),

        # =====================================================================
        # CATEGORY 6: FILTER & WAH (8 iconic wah & envelope filters)
        # =====================================================================
        _p("dunlop-crybaby-gcb95", "Dunlop CryBaby GCB95", "Dunlop", 1982, 6, "inductor_wah",
           (210, 255, 45), "500mH Fasel ZDF SVF Wah",
           [0.50, 0.62, 0.0, 0.0, 0.35, 0.70, 1.0, 0.64],
           ["PEDAL", "Q PEAK", "MODE", "VOICING", "RATE", "DEPTH", "MIX", "LEVEL"]),
        _p("vox-v847-wah", "Vox V847 Wah", "Vox", 1967, 6, "inductor_wah",
           (225, 235, 215), "Vocal Sweet-Mid Inductor",
           [0.52, 0.54, 0.0, 0.5, 0.35, 0.68, 1.0, 0.64],
           ["PEDAL", "Q PEAK", "MODE", "VOICING", "RATE", "DEPTH", "MIX", "LEVEL"]),
        _p("fulltone-clyde-deluxe", "Fulltone Clyde Deluxe Wah", "Fulltone", 1999, 6, "inductor_wah",
           (245, 245, 220), "60s Vocal Halo Inductor",
           [0.48, 0.68, 0.0, 1.0, 0.35, 0.75, 1.0, 0.68],
           ["PEDAL", "RESON", "MODE", "JIMI/SHFT", "RATE", "DEPTH", "MIX", "LEVEL"]),
        _p("dunlop-auto-q-wah", "Dunlop Auto-Q Wah", "Dunlop", 1996, 6, "inductor_wah",
           (165, 255, 40), "LFO/Env Swept Fasel Wah",
           [0.45, 0.66, 0.5, 0.0, 0.42, 0.78, 1.0, 0.64],
           ["RANGE", "Q PEAK", "AUTO/ENV", "VOICING", "RATE", "DEPTH", "MIX", "LEVEL"]),
        _p("mutron-iii", "Mu-Tron III Envelope Filter", "Musitronics", 1972, 6, "envelope_filter",
           (215, 255, 55), "Opto SVF Funk Env Filter",
           [0.62, 0.72, 0.5, 0.0, 0.0, 0.36, 1.0, 0.66],
           ["GAIN", "PEAK", "MODE", "UP/DOWN", "RANGE", "DECAY", "BLEND", "LEVEL"]),
        _p("ehx-qtron-plus", "EHX Q-Tron Plus", "EHX", 1998, 6, "envelope_filter",
           (180, 245, 70), "Beigel Multi-Mode Q-SVF",
           [0.64, 0.74, 0.0, 0.0, 1.0, 0.40, 0.90, 0.66],
           ["GAIN", "PEAK", "LP/BP/HP", "SWEEP", "RANGE", "DECAY", "BLEND", "BOOST"]),
        _p("boss-aw3", "Boss AW-3 Dynamic Wah", "Boss", 2000, 6, "envelope_filter",
           (165, 235, 85), "Dynamic Formant Env Wah",
           [0.60, 0.66, 0.5, 0.0, 1.0, 0.32, 0.95, 0.64],
           ["SENS", "MANUAL", "MODE", "UP/DOWN", "RANGE", "DECAY", "MIX", "LEVEL"]),
        _p("dod-fx25b", "DOD FX25B Envelope Filter", "DOD", 1998, 6, "envelope_filter",
           (110, 235, 65), "Punchy Bass-Ready LP Env",
           [0.66, 0.68, 0.0, 0.0, 0.0, 0.30, 0.80, 0.68],
           ["SENS", "RANGE", "FILTER", "DRIVE", "BASS/HI", "DECAY", "BLEND", "LEVEL"]),

        # =====================================================================
        # CATEGORY 7: MODULATION (18 iconic modulation pedals)
        # =====================================================================
        _p("boss-ce1", "Boss CE-1 Chorus Ensemble", "Boss", 1976, 7, "bbd_chorus",
           (145, 175, 210), "MN3002 BBD + Preamp Warmth",
           [0.34, 0.62, 0.56, 0.55, 0.5, 0.48, 1.0, 0.85],
           ["INTENS", "DEPTH", "LAG", "MIX", "CE-1", "TONE", "WAVE", "STEREO"]),
        _p("boss-ce2", "Boss CE-2 Chorus", "Boss", 1979, 7, "bbd_chorus",
           (55, 165, 255), "MN3007 Lush Analog BBD",
           [0.38, 0.58, 0.48, 0.50, 0.0, 0.55, 0.0, 0.80],
           ["RATE", "DEPTH", "LAG", "MIX", "CE-2", "TONE", "WAVE", "STEREO"]),
        _p("ehx-small-clone", "EHX Small Clone", "EHX", 1979, 7, "bbd_chorus",
           (45, 210, 245), "MN3007 Deep Kurt Swirl",
           [0.36, 0.78, 0.62, 0.54, 1.0, 0.52, 0.0, 0.72],
           ["RATE", "DEPTH SW", "LAG", "MIX", "CLONE", "TONE", "WAVE", "STEREO"]),
        _p("walrus-julia", "Walrus Audio Julia", "Walrus Audio", 2016, 7, "bbd_chorus",
           (75, 145, 255), "BBD Lag + Dry-Chorus-Vib",
           [0.42, 0.64, 0.68, 0.62, 0.0, 0.58, 1.0, 0.88],
           ["RATE", "DEPTH", "LAG", "D-C-V", "VOICE", "TONE", "WAVE", "STEREO"]),
        _p("boss-dc2", "Boss DC-2 Dimension C", "Boss", 1985, 7, "dimension_chorus",
           (175, 85, 255), "4-Button Static Stereo BBD",
           [0.667, 0.62, 0.90, 0.55, 0.58, 0.42],
           ["MODE I-IV", "DEPTH", "WIDTH", "MIX", "TONE", "RATE"]),
        _p("ehx-electric-mistress", "EHX Electric Mistress", "EHX", 1976, 7, "analog_flanger",
           (55, 225, 155), "SAD1024 Filter-Matrix Flg",
           [0.32, 0.64, 0.48, 0.58, 0.0, 0.52, 0.0, 0.78],
           ["RATE", "RANGE", "MANUAL", "COLOR", "MISTRESS", "MIX", "MATRIX", "WIDTH"]),
        _p("boss-bf2", "Boss BF-2 Flanger", "Boss", 1980, 7, "analog_flanger",
           (195, 55, 215), "MN3207 Jet-Sweep Flanger",
           [0.38, 0.68, 0.45, 0.64, 0.5, 0.54, 0.0, 0.75],
           ["RATE", "DEPTH", "MANUAL", "RES", "BF-2", "MIX", "MATRIX", "WIDTH"]),
        _p("mxr-m117r-flanger", "MXR M117R Flanger", "MXR", 1976, 7, "analog_flanger",
           (160, 175, 195), "18V Wide-Range Jet BBD",
           [0.28, 0.72, 0.38, 0.68, 0.5, 0.56, 0.0, 0.82],
           ["SPEED", "WIDTH", "MANUAL", "REGEN", "MODE", "MIX", "MATRIX", "STEREO"]),
        _p("strymon-deco-tzf", "Strymon Deco TZF Flanger", "Strymon", 2014, 7, "analog_flanger",
           (185, 210, 235), "Dual-Deck Through-Zero",
           [0.26, 0.66, 0.50, 0.35, 1.0, 0.52, 0.0, 0.90],
           ["SPEED", "DEPTH", "LAG TIME", "REGEN", "TZF", "BLEND", "MATRIX", "WIDE"]),
        _p("mxr-phase90-script", "MXR Phase 90 (Script)", "MXR", 1974, 7, "ota_phaser",
           (255, 125, 25), "4-Stage Warm JFET Script",
           [0.38, 0.68, 0.20, 0.0, 0.50, 0.52, 0.0, 0.65],
           ["SPEED", "DEPTH", "FEEDBACK", "STAGES", "CENTER", "MIX", "SCRIPT", "STEREO"]),
        _p("mxr-phase90-block", "MXR Phase 90 (Block)", "MXR", 1977, 7, "ota_phaser",
           (255, 100, 15), "4-Stage Chewy Block R28",
           [0.42, 0.74, 0.48, 0.0, 0.54, 0.55, 1.0, 0.65],
           ["SPEED", "DEPTH", "R28 FB", "STAGES", "CENTER", "MIX", "BLOCK", "STEREO"]),
        _p("ehx-small-stone", "EHX Small Stone", "EHX", 1974, 7, "ota_phaser",
           (235, 75, 55), "4-Stage OTA + Color Sw",
           [0.34, 0.76, 0.68, 0.0, 0.46, 0.56, 1.0, 0.72],
           ["RATE", "DEPTH", "COLOR", "STAGES", "CENTER", "MIX", "VOICING", "STEREO"]),
        _p("mutron-biphase", "Mu-Tron Bi-Phase", "Musitronics", 1974, 7, "ota_phaser",
           (190, 195, 210), "12-Stage Dual Opto Phaser",
           [0.30, 0.80, 0.56, 1.0, 0.50, 0.58, 0.0, 0.92],
           ["RATE", "DEPTH", "FEEDBACK", "12-STAGE", "CENTER", "MIX", "VOICE", "STEREO"]),
        _p("shinei-univibe", "Shin-Ei Uni-Vibe", "Shin-Ei", 1968, 7, "uni_vibe",
           (95, 145, 255), "4x Staggered Optical LDR",
           [0.44, 0.74, 0.0, 0.66, 0.68, 0.50, 0.45],
           ["SPEED", "INTENS", "CHR/VIB", "VOLUME", "THROB", "OFFSET", "PREAMP"]),
        _p("leslie-122", "Leslie 122 Rotary Speaker", "Leslie", 1963, 7, "rotary_speaker",
           (185, 120, 65), "Dual-Band Horn+Drum Doppl",
           [1.0, 0.38, 0.54, 0.45, 0.65, 0.30, 0.52, 0.0],
           ["CHOR/TREM", "DRIVE", "HORN/DRM", "MIC DIST", "FAST SPD", "SLOW SPD", "RAMP", "BRAKE"]),
        _p("fender-blackface-trem", "Fender Blackface Optical Tremolo", "Fender", 1964, 7, "tremolo",
           (90, 175, 255), "Vactrol Roach Opto Trem",
           [0.46, 0.66, 0.0, 0.40, 0.50, 0.66, 0.35],
           ["SPEED", "INTENS", "OPTO", "SHAPE", "SYM", "LEVEL", "STEREO"]),
        _p("fender-brownface-trem", "Fender Brownface Harmonic Tremolo", "Fender", 1961, 7, "tremolo",
           (195, 130, 75), "Dual-Band Split-Phase 6G",
           [0.44, 0.72, 1.0, 0.35, 0.50, 0.66, 0.65],
           ["SPEED", "INTENS", "HARMONIC", "SHAPE", "SYM", "LEVEL", "STEREO"]),
        _p("boss-vb2", "Boss VB-2 Vibrato", "Boss", 1982, 7, "pitch_vibrato",
           (55, 125, 245), "MN3007 BBD + Rise Ramp",
           [0.48, 0.56, 0.42, 1.0, 0.54, 1.0],
           ["RATE", "DEPTH", "RISE TIME", "LATCH/RS", "TONE", "MIX"]),

        # =====================================================================
        # CATEGORY 8: DELAY & ECHO (12 iconic delay & tape echo units, trails=True)
        # =====================================================================
        _p("boss-dm2", "Boss DM-2 Delay", "Boss", 1981, 8, "bbd_delay",
           (220, 50, 85), "MN3005 330ms Warm BBD",
           [0.34, 0.48, 0.42, 0.12, 0.30, 0.38, 0.42, 0.0],
           ["REP RATE", "INTENS", "ECHO", "MOD DPTH", "MOD RATE", "TONE", "BBD GRIT", "SUBDIV"],
           trails=True),
        _p("ehx-deluxe-memory-man", "EHX Deluxe Memory Man", "EHX", 1976, 8, "bbd_delay",
           (130, 195, 255), "MN3005 BBD + Lush Chorus",
           [0.46, 0.52, 0.46, 0.52, 0.36, 0.48, 0.52, 0.333],
           ["DELAY", "FEEDBACK", "BLEND", "CHOR/VIB", "MOD RATE", "TONE", "OVERLOAD", "SUBDIV"],
           trails=True),
        _p("mxr-carbon-copy", "MXR Carbon Copy", "MXR", 2008, 8, "bbd_delay",
           (45, 165, 95), "600ms Dark BBD + Mod Sw",
           [0.48, 0.50, 0.44, 0.34, 0.28, 0.32, 0.36, 0.0],
           ["DELAY", "REGEN", "MIX", "MOD", "MOD SPD", "DARKNESS", "GRIT", "SUBDIV"],
           trails=True),
        _p("roland-re201", "Roland RE-201 Space Echo", "Roland", 1974, 8, "tape_echo",
           (45, 220, 125), "3-Head Tape + Spring Tank",
           [0.44, 0.54, 0.46, 1.0, 0.42, 0.48, 0.32, 0.0],
           ["REP RATE", "INTENS", "ECHO VOL", "HEAD MODE", "WOW/FLUT", "TAPE AGE", "REVERB", "SUBDIV"],
           trails=True),
        _p("maestro-ep3-tape", "Maestro Echoplex EP-3 Tape", "Maestro", 1969, 8, "tape_echo",
           (225, 165, 65), "Sliding Head + JFET Warm",
           [0.42, 0.48, 0.44, 0.0, 0.46, 0.52, 0.0, 0.0],
           ["DELAY", "SUSTAIN", "ECHO VOL", "HEAD", "WOW/FLUT", "TAPE AGE", "SPRING", "SUBDIV"],
           trails=True),
        _p("strymon-el-capistan", "Strymon El Capistan", "Strymon", 2010, 8, "tape_echo",
           (165, 180, 195), "dTape Multi-Head + Crinkle",
           [0.48, 0.56, 0.48, 0.333, 0.56, 0.58, 0.24, 0.333],
           ["TIME", "REPEATS", "MIX", "TAPE HEAD", "WOW/FLUT", "TAPE AGE", "SPRING", "SUBDIV"],
           trails=True),
        _p("tc-2290", "TC Electronic 2290 Dynamic Delay", "TC Electronic", 1985, 8, "digital_delay",
           (95, 175, 255), "24-Bit Studio Ducking PP",
           [0.48, 0.50, 0.44, 0.5, 0.45, 0.28, 0.78, 0.333, 0.18],
           ["DELAY", "FEEDBACK", "MIX", "PINGPONG", "DUCKING", "MOD", "HI CUT", "SUBDIV", "LO CUT"],
           trails=True),
        _p("boss-dd3", "Boss DD-3 Digital Delay", "Boss", 1986, 8, "digital_delay",
           (225, 235, 255), "Crisp 12/16-Bit Digital",
           [0.40, 0.46, 0.42, 0.0, 0.0, 0.0, 0.86, 0.0, 0.12],
           ["D.TIME", "F.BACK", "E.LEVEL", "MODE", "DUCK", "MOD", "HI CUT", "SUBDIV", "LO CUT"],
           trails=True),
        _p("strymon-timeline", "Strymon TimeLine", "Strymon", 2011, 8, "digital_delay",
           (155, 95, 255), "Dual Stereo Studio Delay",
           [0.50, 0.54, 0.46, 1.0, 0.22, 0.36, 0.72, 0.333, 0.22],
           ["TIME", "REPEATS", "MIX", "DUAL", "DUCK", "MOD", "FILTER", "SUBDIV", "GRIT/LO"],
           trails=True),
        _p("danelectro-back-talk", "Danelectro Back Talk Reverse", "Danelectro", 1999, 8, "reverse_delay",
           (185, 115, 255), "Warm Backwards Tape Env",
           [0.50, 0.38, 0.65, 0.0, 0.54, 0.18, 0.0],
           ["SPEED", "REPEATS", "MIX", "MODE", "TONE", "MOD", "SUBDIV"],
           trails=True),
        _p("boss-dd7-reverse", "Boss DD-7 Reverse Delay", "Boss", 2008, 8, "reverse_delay",
           (170, 145, 255), "Hann-Window Reverse Dly",
           [0.54, 0.46, 0.72, 0.0, 0.68, 0.12, 0.0],
           ["D.TIME", "F.BACK", "E.LEVEL", "REVERSE", "TONE", "MOD", "SUBDIV"],
           trails=True),
        _p("montreal-count-to-5", "Montreal Assembly Count to 5", "Montreal Assy", 2014, 8, "reverse_delay",
           (85, 195, 255), "Octave-Up Reverse Birds",
           [0.44, 0.58, 0.58, 0.5, 0.62, 0.26, 0.333],
           ["LEN/DIR", "FEEDBACK", "MIX", "OCT-REV", "TONE", "MOD", "QUANT"],
           trails=True),

        # =====================================================================
        # CATEGORY 9: REVERB (10 iconic spring, plate, hall & shimmer reverbs)
        # =====================================================================
        _p("fender-6g15-spring", "Fender 6G15 Outboard Spring", "Fender", 1961, 9, "spring_reverb",
           (45, 235, 185), "16-AP Dispersive Surf Drip",
           [0.64, 0.48, 0.58, 0.72, 0.15, 0.42],
           ["DWELL", "MIX", "TONE", "DRIP", "PRE-DLY", "TUBE DRV"],
           trails=True),
        _p("surfybear-metal-spring", "SurfyBear Metal Spring", "Surfy Ind.", 2018, 9, "spring_reverb",
           (35, 245, 215), "FET Tank Splashy Surf",
           [0.72, 0.54, 0.64, 0.84, 0.12, 0.48],
           ["DWELL", "MIXER", "TONE", "SPLASH", "PRE-DLY", "DRIVE"],
           trails=True),
        _p("emt-140-plate", "EMT 140 Plate Reverb", "EMT", 1957, 9, "plate_reverb",
           (75, 225, 205), "Steel Sheet 8x8 Hadamard",
           [0.58, 0.42, 0.46, 0.22, 0.28, 0.20, 0.85],
           ["DECAY", "MIX", "DAMP", "PRE-DLY", "LO CUT", "MOD", "WIDTH"],
           trails=True),
        _p("ua-golden-plate", "Universal Audio Golden Plate", "Universal Audio", 2021, 9, "plate_reverb",
           (245, 205, 85), "Vintage Studio Plate 240",
           [0.64, 0.44, 0.42, 0.26, 0.24, 0.30, 0.92],
           ["DECAY", "MIX", "TREBLE", "PREDELAY", "BASS CUT", "MOD", "WIDTH"],
           trails=True),
        _p("lexicon-224-hall", "Lexicon 224 Hall", "Lexicon", 1978, 9, "hall_reverb",
           (40, 215, 235), "Modulated 8x8 Concert FDN",
           [0.66, 0.44, 0.72, 0.44, 0.28, 0.46, 0.54],
           ["DECAY", "MIX", "SIZE", "DAMP", "PRE-DLY", "MOD", "BASS"],
           trails=True),
        _p("strymon-bigsky-hall", "Strymon BigSky Hall", "Strymon", 2013, 9, "hall_reverb",
           (55, 195, 255), "Lush Studio Concert Hall",
           [0.68, 0.46, 0.78, 0.40, 0.32, 0.42, 0.52],
           ["DECAY", "MIX", "SIZE", "TONE", "PRE-DLY", "MOD", "LOW END"],
           trails=True),
        _p("boss-rv6-room", "Boss RV-6 Room", "Boss", 2015, 9, "hall_reverb",
           (95, 220, 230), "Tight Studio Ambient Room",
           [0.36, 0.38, 0.38, 0.52, 0.12, 0.16, 0.48],
           ["TIME", "E.LEVEL", "SIZE", "TONE", "PRE-DLY", "MOD", "BASS"],
           trails=True),
        _p("strymon-bigsky-cloud", "Strymon BigSky Cloud", "Strymon", 2013, 9, "shimmer_reverb",
           (90, 240, 255), "Ambient Blooming Cloud",
           [0.84, 0.54, 0.38, 0.0, 0.36, 0.88, 0.58, 0.34],
           ["DECAY", "MIX", "BLOOM", "INTERVAL", "TONE", "SIZE", "MOD", "PRE-DLY"],
           trails=True),
        _p("eventide-blackhole", "Eventide Blackhole", "Eventide", 2012, 9, "shimmer_reverb",
           (115, 75, 255), "Infinite Cosmic Gravity",
           [0.92, 0.58, 0.22, 0.5, 0.34, 0.96, 0.64, 0.42],
           ["GRAVITY", "MIX", "SHIMMER", "INTERVAL", "DAMP", "SIZE", "MOD", "PRE-DLY"],
           trails=True),
        _p("neunaber-immerse-shimmer", "Neunaber Immerse Shimmer", "Neunaber", 2016, 9, "shimmer_reverb",
           (45, 255, 210), "W3T FDN + Oct/+5th Shimmer",
           [0.78, 0.52, 0.72, 1.0, 0.40, 0.82, 0.52, 0.28],
           ["DEPTH", "MIX", "SHIMMER", "OCT+5TH", "TONE", "SIZE", "MOD", "PRE-DLY"],
           trails=True),

        # =====================================================================
        # CATEGORY 10: PITCH & SYNTH (8 iconic pitch, synth & retainer pedals)
        # =====================================================================
        _p("ehx-pog2", "EHX POG2 Polyphonic Octave", "EHX", 2009, 10, "octave_pitch",
           (255, 45, 125), "Poly -2/-1/Dry/+1/+2 Oct",
           [0.82, 0.65, 0.60, 0.0, 0.36, 0.30, 0.50, 0.72],
           ["DRY", "SUB -1", "OCT +1", "MODE", "SUB -2", "OCT +2", "DETUNE", "LP FILTER"]),
        _p("boss-oc2", "Boss OC-2 Octave", "Boss", 1982, 10, "octave_pitch",
           (175, 110, 55), "Analog Sub -1/-2 Octaver",
           [0.80, 0.76, 0.0, 0.0, 0.56, 0.0, 0.50, 0.58],
           ["DIRECT", "OCT 1", "OCT +1", "MODE", "OCT 2", "OCT +2", "SHIFT", "LPF"]),
        _p("digitech-whammy-iv", "DigiTech Whammy IV", "DigiTech", 2000, 10, "octave_pitch",
           (255, 30, 55), "Dual-Window +1 Oct Shift",
           [0.0, 0.0, 0.90, 0.5, 0.0, 0.0, 1.0, 0.85],
           ["DRY", "SUB -1", "WET LVL", "WHAMMY", "SUB -2", "OCT +2", "PITCH", "TONE"]),
        _p("eventide-micropitch", "Eventide MicroPitch Detune", "Eventide", 1988, 10, "octave_pitch",
           (225, 85, 255), "H3000 +/-9c Stereo Wide",
           [0.85, 0.0, 0.68, 1.0, 0.0, 0.0, 0.54, 0.88],
           ["DRY", "SUB -1", "WET", "DETUNE", "SUB -2", "OCT +2", "CENTS", "TONE"]),
        _p("moogerfooger-mf102", "Moogerfooger MF-102 Ring Mod", "Moog", 1998, 10, "ring_mod_crush",
           (255, 70, 210), "Carrier Ring Mod + LFO",
           [0.48, 0.58, 1.0, 1.0, 0.82, 0.25, 0.36, 0.34],
           ["FREQ", "MIX", "BITS", "SRATE", "FILTER", "RESO", "LFO RATE", "LFO AMT"]),
        _p("meris-ottobit-jr", "Meris Ottobit Jr.", "Meris", 2017, 10, "ring_mod_crush",
           (255, 165, 40), "Bit/Sample Crush + ZDF LP",
           [0.10, 0.86, 0.38, 0.42, 0.62, 0.48, 0.25, 0.15],
           ["RING FRQ", "MIX", "BITS", "SAMPLE R", "FILTER", "RESO", "LFO SPD", "LFO AMT"]),
        _p("boss-syb5", "Boss SYB-5 Synth Filter", "Boss", 2004, 10, "ring_mod_crush",
           (160, 175, 195), "Resonant Swept Synth ZDF",
           [0.24, 0.74, 0.68, 0.72, 0.48, 0.78, 0.42, 0.56],
           ["FREQ", "DIRECT", "WAVE BIT", "GRIT", "CUTOFF", "RESO", "RATE", "ENV/LFO"]),
        _p("ehx-freeze", "EHX Freeze Sound Retainer", "EHX", 2010, 10, "hall_reverb",
           (125, 230, 255), "Infinite Pad Sustain FDN",
           [0.98, 0.62, 0.90, 0.42, 0.08, 0.22, 0.50],
           ["SUSTAIN", "LEVEL", "SIZE", "TONE", "ATTACK", "MOD", "LOWS"],
           trails=True),

        # =====================================================================
        # CATEGORY 11: UTILITY (4 iconic tuners & stereo loopers)
        # =====================================================================
        _p("tc-polytune-3", "TC Electronic PolyTune 3", "TC Electronic", 2017, 11, "chromatic_tuner",
           (235, 245, 255), "YIN Sub-Cent + BonaFide",
           [1.0, 0.50, 1.0, 0.20],
           ["MUTE", "A4 REF", "BUFFER", "DIM"]),
        _p("boss-tu3", "Boss TU-3 Chromatic Tuner", "Boss", 2009, 11, "chromatic_tuner",
           (220, 240, 255), "YIN Stage Tuner + Buffer",
           [1.0, 0.50, 0.80, 0.15],
           ["MUTE", "A4 REF", "BUFFER", "BRIGHT"]),
        _p("boss-rc1", "Boss RC-1 Loop Station", "Boss", 2014, 11, "stereo_looper",
           (245, 45, 55), "10s Stereo PSRAM Looper",
           [0.78, 1.0, 0.0, 0.0, 0.92, 0.80],
           ["LOOP LVL", "DRY LVL", "REVERSE", "HALF SPD", "OVERDUB", "TONE"]),
        _p("tc-ditto-plus", "TC Electronic Ditto+ Looper", "TC Electronic", 2020, 11, "stereo_looper",
           (210, 225, 240), "24-Bit Stereo + Rev/Half",
           [0.80, 1.0, 0.0, 0.0, 0.95, 0.85],
           ["LOOP LVL", "DRY LVL", "REVERSE", "1/2 SPD", "OVERDUB", "TONE"]),
    ]
    return pedals


def _assert_ascii(text: str, ctx: str) -> None:
    for ch in text:
        assert 0x20 <= ord(ch) <= 0x7E, f"Non-ASCII char {ch!r} in {ctx}: {text!r}"


def validate_pedals(pedals: List[Dict[str, Any]]) -> Dict[str, Any]:
    assert len(pedals) >= 125, f"Expected >=125 pedals, got {len(pedals)}"
    slug_re = re.compile(r"^[a-z0-9][a-z0-9_-]{0,30}$")
    seen_slugs = set()
    used_cats = set()
    used_engines = set()
    engine_set = set(ENGINES)
    cat_counts = {c["id"]: 0 for c in CATEGORIES}

    for p in pedals:
        slug = p["slug"]
        assert slug_re.match(slug), f"Invalid slug: {slug!r}"
        assert slug not in seen_slugs, f"Duplicate slug: {slug!r}"
        seen_slugs.add(slug)

        assert 1 <= len(p["name"]) <= 35, f"Name len >35 ({len(p['name'])}): {p['name']!r}"
        assert 1 <= len(p["brand"]) <= 19, f"Brand len >19 ({len(p['brand'])}): {p['brand']!r}"
        assert 1950 <= int(p["year"]) <= 2026, f"Bad year on {slug}: {p['year']}"
        assert 0 <= int(p["category"]) < len(CATEGORIES), f"Bad category on {slug}: {p['category']}"
        assert p["engine"] in engine_set, f"Unknown engine on {slug}: {p['engine']!r}"
        assert isinstance(p["trails"], bool), f"trails not bool on {slug}"
        assert len(p["led"]) == 3 and all(0 <= int(c) <= 255 for c in p["led"]), f"Bad led on {slug}"
        assert 1 <= len(p["circuit_tag"]) <= 27, f"circuit_tag len >27 ({len(p['circuit_tag'])}): {p['circuit_tag']!r}"
        assert len(p["defaults"]) == 12 and all(0.0 <= float(v) <= 1.0 for v in p["defaults"]), f"Bad defaults on {slug}"
        assert len(p["param_labels"]) == 12 and all(len(s) <= 9 for s in p["param_labels"]), f"Bad param_labels on {slug}: {p['param_labels']}"
        _assert_ascii(p["name"], f"{slug}.name")
        _assert_ascii(p["brand"], f"{slug}.brand")
        _assert_ascii(p["circuit_tag"], f"{slug}.circuit_tag")
        for lbl in p["param_labels"]:
            _assert_ascii(lbl, f"{slug}.param_labels")

        used_cats.add(int(p["category"]))
        used_engines.add(p["engine"])
        cat_counts[int(p["category"])] += 1

    missing_cats = set(range(len(CATEGORIES))) - used_cats
    assert not missing_cats, f"Missing categories: {missing_cats}"
    missing_engines = engine_set - used_engines
    assert not missing_engines, f"Uncovered DSP engines: {sorted(missing_engines)}"
    for s in STARTER_PACK_SLUGS:
        assert s in seen_slugs, f"Starter pack slug missing: {s}"

    return {
        "total_pedals": len(pedals),
        "categories_covered": len(used_cats),
        "engines_covered": len(used_engines),
        "category_counts": cat_counts,
    }


def _split_cpp_args(arg_str: str) -> List[str]:
    args: List[str] = []
    cur: List[str] = []
    in_q = False
    for ch in arg_str:
        if ch == '"' and (not cur or cur[-1] != "\\"):
            in_q = not in_q
            cur.append(ch)
        elif ch == "," and not in_q:
            args.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if cur:
        args.append("".join(cur).strip())
    return args


def _clean_cpp_str(s: str) -> str:
    s = s.strip()
    if s.startswith('"') and s.endswith('"'):
        return s[1:-1]
    return s


def _clean_cpp_num(s: str) -> float:
    return float(s.strip().rstrip("fF"))


def extract_engine_param_defs() -> Dict[str, List[Dict[str, Any]]]:
    """Parse canonical ParamDef metadata for all 56 DSP engines from firmware/src/dsp/dsp_*.cpp."""
    engines: Dict[str, List[Dict[str, Any]]] = {}
    if FIRMWARE_DSP_DIR.is_dir():
        for cpp_path in sorted(FIRMWARE_DSP_DIR.glob("dsp_*.cpp")):
            txt = cpp_path.read_text(encoding="utf-8")
            blocks = re.split(r"class\s+\w+\s+(?:final\s*)?:\s*public\s+PedalModel", txt)
            for block in blocks[1:]:
                m = re.search(r'PedalModel\s*\(\s*EngineId::\w+\s*,\s*"([^"]+)"', block)
                if not m:
                    continue
                slug = m.group(1)
                params: List[Dict[str, Any]] = []
                for dm in re.finditer(r"define(Continuous|Toggle|Enum3|Enum4)\s*\(([^;]+)\);", block):
                    kind_raw = dm.group(1)
                    args = _split_cpp_args(dm.group(2))
                    idx = int(args[0])
                    name = _clean_cpp_str(args[1])
                    if kind_raw == "Continuous":
                        unit = _clean_cpp_str(args[2])
                        dmin = _clean_cpp_num(args[4])
                        dmax = _clean_cpp_num(args[5])
                        params.append({
                            "idx": idx,
                            "name": name,
                            "unit": unit,
                            "kind": "continuous",
                            "min": dmin,
                            "max": dmax,
                        })
                    elif kind_raw == "Toggle":
                        l0 = _clean_cpp_str(args[3]) if len(args) > 3 else "OFF"
                        l1 = _clean_cpp_str(args[4]) if len(args) > 4 else "ON"
                        params.append({
                            "idx": idx,
                            "name": name,
                            "unit": "",
                            "kind": "toggle",
                            "min": 0,
                            "max": 1,
                            "labels": [l0, l1],
                        })
                    elif kind_raw == "Enum3":
                        labels = [_clean_cpp_str(args[3]), _clean_cpp_str(args[4]), _clean_cpp_str(args[5])]
                        params.append({
                            "idx": idx,
                            "name": name,
                            "unit": "",
                            "kind": "enum3",
                            "min": 0,
                            "max": 2,
                            "labels": labels,
                        })
                    elif kind_raw == "Enum4":
                        labels = [
                            _clean_cpp_str(args[3]),
                            _clean_cpp_str(args[4]),
                            _clean_cpp_str(args[5]),
                            _clean_cpp_str(args[6]),
                        ]
                        params.append({
                            "idx": idx,
                            "name": name,
                            "unit": "",
                            "kind": "enum4",
                            "min": 0,
                            "max": 3,
                            "labels": labels,
                        })
                params.sort(key=lambda x: x["idx"])
                engines[slug] = params
    return engines


PEDAL_MANAGER_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Scentless Apprentice V3.1 Studio Manager</title>
<style>
  :root {
    --bg: #090c11;
    --bg-elev: #111620;
    --bg-card: #161c28;
    --bg-card-hover: #1c2434;
    --bg-inset: #0b0f17;
    --border: #232d40;
    --border-hi: #34435f;
    --text: #eef3fb;
    --text-dim: #9aa8c0;
    --text-muted: #697791;
    --cyan: #00e5ff;
    --amber: #ffb000;
    --magenta: #ff28c8;
    --emerald: #28eb6e;
    --violet: #9b4bff;
    --danger: #ff4757;
    --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, system-ui, sans-serif;
    --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
    --radius: 10px;
  }
  * { box-sizing: border-box; }
  html, body {
    margin: 0;
    padding: 0;
    background:
      radial-gradient(ellipse 75% 45% at 15% -12%, rgba(0, 229, 255, 0.11) 0%, transparent 60%),
      radial-gradient(ellipse 65% 40% at 88% -15%, rgba(155, 75, 255, 0.10) 0%, transparent 58%),
      var(--bg);
    color: var(--text);
    font-family: var(--font-sans);
    min-height: 100vh;
    -webkit-font-smoothing: antialiased;
  }
  button, input, select { font-family: inherit; }

  /* Sticky Top Header */
  .topbar {
    position: sticky;
    top: 0;
    z-index: 50;
    background: rgba(9, 12, 17, 0.94);
    backdrop-filter: blur(12px);
    border-bottom: 1px solid var(--border);
    padding: 12px 20px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }
  .brand { display: flex; align-items: center; gap: 12px; }
  .brand-led {
    width: 14px;
    height: 14px;
    border-radius: 50%;
    background: #394457;
    box-shadow: 0 0 0 2px #1c2434;
    transition: all 0.25s ease;
    flex-shrink: 0;
  }
  .brand-led.connected {
    background: var(--emerald);
    box-shadow: 0 0 14px var(--emerald), 0 0 0 2px rgba(40, 235, 110, 0.28);
  }
  .brand-led.demo {
    background: var(--amber);
    box-shadow: 0 0 14px var(--amber), 0 0 0 2px rgba(255, 176, 0, 0.28);
  }
  .brand-title { display: flex; flex-direction: column; }
  .brand-title h1 {
    margin: 0;
    font-size: 16px;
    letter-spacing: 0.10em;
    text-transform: uppercase;
    font-weight: 800;
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .ver-badge {
    font-family: var(--font-mono);
    font-size: 10.5px;
    padding: 2px 7px;
    border-radius: 999px;
    background: rgba(0, 229, 255, 0.14);
    border: 1px solid rgba(0, 229, 255, 0.42);
    color: var(--cyan);
    letter-spacing: 0.04em;
  }
  .brand-sub { font-size: 11px; color: var(--text-dim); letter-spacing: 0.03em; margin-top: 2px; }
  .header-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 9px; }
  .status-pill {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    padding: 6px 11px;
    border-radius: 999px;
    font-size: 11px;
    font-family: var(--font-mono);
    background: var(--bg-elev);
    border: 1px solid var(--border);
    color: var(--text-dim);
  }
  .status-pill.connected {
    border-color: rgba(40, 235, 110, 0.45);
    color: #93f9b8;
    background: rgba(40, 235, 110, 0.08);
  }
  .status-pill.demo {
    border-color: rgba(255, 176, 0, 0.45);
    color: #ffd780;
    background: rgba(255, 176, 0, 0.08);
  }

  /* Buttons */
  .btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 7px;
    padding: 8px 14px;
    border-radius: 8px;
    border: 1px solid var(--border-hi);
    background: var(--bg-card);
    color: var(--text);
    font-size: 12.5px;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.15s ease;
    white-space: nowrap;
  }
  .btn:hover:not(:disabled) { background: #222c3f; border-color: #4f6388; }
  .btn:disabled { opacity: 0.42; cursor: not-allowed; }
  .btn-primary {
    background: linear-gradient(135deg, #00b8d4, #00e5ff);
    color: #041016;
    border-color: #45f1ff;
    font-weight: 700;
    box-shadow: 0 0 18px rgba(0, 229, 255, 0.22);
  }
  .btn-primary:hover:not(:disabled) {
    background: linear-gradient(135deg, #16cef0, #62f3ff);
    border-color: #8cf6ff;
  }
  .btn-amber {
    background: rgba(255, 176, 0, 0.14);
    border-color: rgba(255, 176, 0, 0.5);
    color: #ffd475;
  }
  .btn-amber:hover:not(:disabled) { background: rgba(255, 176, 0, 0.25); }
  .btn-danger {
    background: rgba(255, 71, 87, 0.12);
    border-color: rgba(255, 71, 87, 0.45);
    color: #ff8c96;
  }
  .btn-danger:hover:not(:disabled) { background: rgba(255, 71, 87, 0.25); color: #fff; }
  .btn-emerald {
    background: rgba(40, 235, 110, 0.14);
    border-color: rgba(40, 235, 110, 0.45);
    color: #8bf7b1;
  }
  .btn-emerald:hover:not(:disabled) { background: rgba(40, 235, 110, 0.23); }
  .btn-sm { padding: 5px 10px; font-size: 11.5px; border-radius: 6px; }
  .btn-xs { padding: 3px 8px; font-size: 10.5px; border-radius: 5px; }

  /* Storage Telemetry & Active Device Strip */
  .telemetry-strip {
    background: var(--bg-elev);
    border-bottom: 1px solid var(--border);
    padding: 10px 20px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
  }
  .gauge-group { display: flex; flex-wrap: wrap; align-items: center; gap: 18px; flex: 1 1 500px; }
  .gauge { display: flex; flex-direction: column; gap: 5px; min-width: 210px; flex: 1 1 230px; }
  .gauge-head {
    display: flex;
    justify-content: space-between;
    font-size: 11px;
    font-family: var(--font-mono);
    color: var(--text-dim);
  }
  .gauge-head strong { color: var(--text); }
  .bar-track {
    height: 7px;
    background: #080b11;
    border: 1px solid var(--border);
    border-radius: 999px;
    overflow: hidden;
  }
  .bar-fill {
    height: 100%;
    width: 0%;
    border-radius: 999px;
    background: linear-gradient(90deg, var(--cyan), var(--emerald));
    transition: width 0.25s ease;
  }
  .bar-fill.fs { background: linear-gradient(90deg, #3782ff, var(--cyan)); }
  .bar-fill.warn { background: linear-gradient(90deg, var(--amber), var(--danger)); }
  .active-chip {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 7px 12px;
    background: var(--bg-inset);
    border: 1px solid var(--border);
    border-radius: 8px;
    font-size: 11.5px;
    font-family: var(--font-mono);
    color: var(--text-dim);
  }
  .active-chip strong { color: var(--text); }

  /* 3-Tab Studio Navigation Bar */
  .tabbar {
    background: #0d111a;
    border-bottom: 1px solid var(--border);
    padding: 0 20px;
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .tab-btn {
    position: relative;
    display: inline-flex;
    align-items: center;
    gap: 9px;
    padding: 13px 18px;
    background: transparent;
    border: none;
    border-bottom: 2px solid transparent;
    color: var(--text-dim);
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.02em;
    cursor: pointer;
    transition: all 0.15s ease;
  }
  .tab-btn:hover { color: var(--text); background: rgba(255, 255, 255, 0.025); }
  .tab-btn.active {
    color: var(--cyan);
    border-bottom-color: var(--cyan);
    background: rgba(0, 229, 255, 0.05);
  }
  .tab-num {
    font-family: var(--font-mono);
    font-size: 10.5px;
    padding: 2px 6px;
    border-radius: 4px;
    background: #1b2333;
    color: var(--text-dim);
    border: 1px solid var(--border);
  }
  .tab-btn.active .tab-num {
    background: rgba(0, 229, 255, 0.16);
    border-color: rgba(0, 229, 255, 0.45);
    color: var(--cyan);
  }
  .dirty-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--amber);
    box-shadow: 0 0 8px var(--amber);
    display: none;
  }
  .dirty-dot.show { display: inline-block; }

  .tab-view { display: none; }
  .tab-view.active { display: block; }

  /* Banners & Batch Progress */
  .banner {
    margin: 12px 20px 0;
    padding: 10px 14px;
    border-radius: 8px;
    font-size: 12.5px;
    display: none;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }
  .banner.show { display: flex; }
  .banner.warn {
    background: rgba(255, 176, 0, 0.11);
    border: 1px solid rgba(255, 176, 0, 0.35);
    color: #ffe09e;
  }
  .batch-progress {
    display: none;
    margin: 12px 20px 0;
    padding: 10px 14px;
    border-radius: 8px;
    background: rgba(0, 229, 255, 0.08);
    border: 1px solid rgba(0, 229, 255, 0.3);
    gap: 10px;
    align-items: center;
    justify-content: space-between;
  }
  .batch-progress.show { display: flex; }
  .batch-progress-text { font-family: var(--font-mono); font-size: 12px; color: #aef4ff; }
  .batch-bar { flex: 1; max-width: 340px; height: 8px; background: #091018; border-radius: 999px; overflow: hidden; }
  .batch-bar-fill { height: 100%; width: 0%; background: var(--cyan); transition: width 0.12s linear; }

  /* Shared Panels & Grids */
  .workspace {
    display: grid;
    grid-template-columns: minmax(0, 1.55fr) minmax(350px, 1fr);
    gap: 16px;
    padding: 16px 20px 18px;
    align-items: start;
  }
  .studio-workspace {
    display: grid;
    grid-template-columns: minmax(290px, 340px) minmax(0, 1fr);
    gap: 16px;
    padding: 16px 20px 18px;
    align-items: start;
  }
  .settings-workspace {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
    padding: 16px 20px 18px;
    align-items: start;
  }
  @media (max-width: 1080px) {
    .workspace, .studio-workspace, .settings-workspace { grid-template-columns: 1fr; }
  }
  .panel {
    background: var(--bg-elev);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    overflow: hidden;
    display: flex;
    flex-direction: column;
  }
  .panel-header {
    padding: 13px 16px;
    border-bottom: 1px solid var(--border);
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    background: rgba(255, 255, 255, 0.015);
  }
  .panel-header h2 {
    margin: 0;
    font-size: 13.5px;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .count-badge {
    font-family: var(--font-mono);
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 999px;
    background: #212a3b;
    color: var(--cyan);
    border: 1px solid var(--border-hi);
  }
  .dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }
  .empty-state {
    padding: 28px 18px;
    text-align: center;
    color: var(--text-muted);
    font-size: 12.5px;
    line-height: 1.55;
  }

  /* Tab 1: Library Controls & Cards */
  .controls-box {
    padding: 12px 16px;
    border-bottom: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .search-row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .search-input {
    flex: 1 1 200px;
    background: var(--bg-inset);
    border: 1px solid var(--border-hi);
    border-radius: 8px;
    color: var(--text);
    padding: 8px 12px;
    font-size: 13px;
    outline: none;
  }
  .search-input:focus { border-color: var(--cyan); box-shadow: 0 0 0 2px rgba(0, 229, 255, 0.16); }
  .cat-pills { display: flex; flex-wrap: wrap; gap: 6px; }
  .cat-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 5px 10px;
    border-radius: 999px;
    font-size: 11.5px;
    font-weight: 600;
    background: #141925;
    border: 1px solid var(--border);
    color: var(--text-dim);
    cursor: pointer;
    transition: all 0.14s ease;
  }
  .cat-pill:hover { border-color: var(--border-hi); color: var(--text); }
  .cat-pill.active {
    background: #212a3d;
    color: #fff;
    border-color: var(--pill-color, var(--cyan));
    box-shadow: 0 0 10px rgba(0, 229, 255, 0.12);
  }
  .batch-buttons { display: flex; flex-wrap: wrap; gap: 6px; }
  .library-grid {
    padding: 14px 16px;
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(255px, 1fr));
    gap: 10px;
    max-height: 68vh;
    overflow-y: auto;
  }
  .pedal-card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 9px;
    padding: 11px 12px;
    display: flex;
    flex-direction: column;
    gap: 8px;
    transition: border-color 0.15s ease, background 0.15s ease;
  }
  .pedal-card:hover { background: var(--bg-card-hover); border-color: var(--border-hi); }
  .pedal-card.installed { border-color: rgba(40, 235, 110, 0.36); }
  .card-top { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; }
  .pedal-title-wrap { display: flex; align-items: flex-start; gap: 8px; min-width: 0; }
  .pedal-led { width: 10px; height: 10px; border-radius: 50%; margin-top: 4px; flex-shrink: 0; }
  .pedal-name { font-size: 13.5px; font-weight: 700; line-height: 1.25; color: var(--text); }
  .pedal-meta { font-size: 11px; color: var(--text-dim); margin-top: 2px; }
  .badges-row { display: flex; flex-wrap: wrap; gap: 5px; align-items: center; }
  .cat-tag {
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    padding: 2px 7px;
    border-radius: 4px;
    border: 1px solid transparent;
  }
  .circuit-badge {
    font-family: var(--font-mono);
    font-size: 10px;
    padding: 2px 6px;
    border-radius: 4px;
    background: #0e131d;
    border: 1px solid #273145;
    color: #b7c5dc;
  }
  .trails-badge {
    font-family: var(--font-mono);
    font-size: 9.5px;
    padding: 2px 5px;
    border-radius: 4px;
    background: rgba(155, 75, 255, 0.16);
    border: 1px solid rgba(155, 75, 255, 0.4);
    color: #d6b6ff;
  }
  .card-footer {
    margin-top: auto;
    padding-top: 4px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
  }
  .inspect-link {
    background: none;
    border: none;
    color: var(--text-muted);
    font-size: 11px;
    cursor: pointer;
    padding: 3px 4px;
  }
  .inspect-link:hover { color: var(--cyan); text-decoration: underline; }

  /* Installed List Panel */
  .installed-actions {
    padding: 10px 14px;
    border-bottom: 1px solid var(--border);
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    justify-content: space-between;
  }
  .dropzone {
    margin: 10px 14px 4px;
    padding: 9px 12px;
    border: 1px dashed var(--border-hi);
    border-radius: 8px;
    text-align: center;
    font-size: 11.5px;
    color: var(--text-muted);
    background: rgba(0, 229, 255, 0.02);
    transition: all 0.15s ease;
  }
  .dropzone.dragover { border-color: var(--cyan); background: rgba(0, 229, 255, 0.10); color: var(--text); }
  .installed-list {
    padding: 10px 14px 14px;
    max-height: 60vh;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .cat-group {
    border: 1px solid var(--border);
    border-radius: 8px;
    overflow: hidden;
    background: #131823;
  }
  .cat-group-head {
    padding: 7px 10px;
    background: #181f2d;
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 11.5px;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    cursor: pointer;
    user-select: none;
  }
  .cat-group-head-left { display: flex; align-items: center; gap: 7px; }
  .installed-row {
    padding: 7px 10px;
    border-top: 1px solid rgba(37, 46, 64, 0.7);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }
  .installed-row:hover { background: rgba(255, 255, 255, 0.025); }
  .installed-row-main { display: flex; align-items: center; gap: 8px; min-width: 0; }
  .slot-num { font-family: var(--font-mono); font-size: 10.5px; color: var(--text-muted); min-width: 26px; }
  .installed-row-text { min-width: 0; }
  .installed-row-name { font-size: 12.5px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .installed-row-sub { font-size: 10.5px; color: var(--text-muted); font-family: var(--font-mono); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .row-btns { display: flex; gap: 4px; flex-shrink: 0; }

  /* Tab 2: Studio Inspector (Per-Pedal Defaults, Last Settings & Custom LED) */
  .studio-list {
    max-height: 74vh;
    overflow-y: auto;
    padding: 8px 10px 12px;
    display: flex;
    flex-direction: column;
    gap: 5px;
  }
  .studio-item {
    width: 100%;
    text-align: left;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding: 9px 10px;
    border-radius: 8px;
    border: 1px solid transparent;
    background: #141a26;
    color: var(--text);
    cursor: pointer;
    transition: all 0.14s ease;
  }
  .studio-item:hover { background: #1b2333; border-color: var(--border-hi); }
  .studio-item.selected {
    background: rgba(0, 229, 255, 0.10);
    border-color: rgba(0, 229, 255, 0.55);
    box-shadow: inset 3px 0 0 var(--cyan);
  }
  .studio-item-left { display: flex; align-items: center; gap: 9px; min-width: 0; }
  .studio-item-name { font-size: 12.5px; font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .studio-item-meta { font-size: 10.5px; color: var(--text-dim); font-family: var(--font-mono); margin-top: 2px; }

  .inspector-body { padding: 16px; display: flex; flex-direction: column; gap: 16px; }
  .inspector-hero {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-start;
    justify-content: space-between;
    gap: 14px;
    padding-bottom: 14px;
    border-bottom: 1px solid var(--border);
  }
  .inspector-title { margin: 0; font-size: 20px; font-weight: 800; letter-spacing: 0.01em; }
  .inspector-sub { font-size: 12px; color: var(--text-dim); margin-top: 4px; }
  .action-bar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }

  /* Custom LED Color Studio Card */
  .led-studio-card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 16px;
    display: grid;
    grid-template-columns: auto 1fr;
    gap: 16px;
    align-items: center;
  }
  @media (max-width: 720px) { .led-studio-card { grid-template-columns: 1fr; } }
  .led-bezel {
    width: 68px;
    height: 68px;
    border-radius: 50%;
    background: radial-gradient(circle at 30% 30%, #3a4559, #151a24 72%);
    border: 2px solid #3c4a64;
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: inset 0 2px 6px rgba(0, 0, 0, 0.7);
  }
  .led-orb { width: 40px; height: 40px; border-radius: 50%; transition: all 0.18s ease; }
  .led-controls { display: flex; flex-direction: column; gap: 10px; }
  .led-picker-row { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
  .color-input {
    width: 44px;
    height: 34px;
    padding: 2px;
    border-radius: 7px;
    border: 1px solid var(--border-hi);
    background: var(--bg-inset);
    cursor: pointer;
  }
  .rgb-fields { display: flex; align-items: center; gap: 6px; }
  .rgb-field {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    background: var(--bg-inset);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 4px 7px;
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--text-dim);
  }
  .rgb-field input {
    width: 42px;
    background: transparent;
    border: none;
    color: var(--text);
    font-family: var(--font-mono);
    font-size: 11.5px;
    text-align: right;
    outline: none;
  }
  .hex-readout {
    font-family: var(--font-mono);
    font-size: 12px;
    color: var(--cyan);
    padding: 5px 9px;
    background: var(--bg-inset);
    border: 1px solid var(--border);
    border-radius: 6px;
  }
  .swatch-row { display: flex; flex-wrap: wrap; align-items: center; gap: 7px; }
  .swatch-btn {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 9px;
    border-radius: 999px;
    border: 1px solid var(--border-hi);
    background: var(--bg-inset);
    color: var(--text-dim);
    font-size: 11px;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.14s ease;
  }
  .swatch-btn:hover { border-color: #6a80aa; color: var(--text); transform: translateY(-1px); }

  /* Bank 1 / 2 / 3 Parameter Editor */
  .bank-section {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-left: 3px solid var(--bank-accent, var(--cyan));
    border-radius: 9px;
    overflow: hidden;
  }
  .bank-head {
    padding: 9px 14px;
    background: rgba(255, 255, 255, 0.02);
    border-bottom: 1px solid var(--border);
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-family: var(--font-mono);
    font-size: 11.5px;
    font-weight: 700;
    letter-spacing: 0.05em;
    color: var(--bank-accent, var(--cyan));
  }
  .param-list { display: flex; flex-direction: column; }
  .param-row {
    padding: 11px 14px;
    border-top: 1px solid rgba(35, 45, 64, 0.7);
    display: grid;
    grid-template-columns: 165px minmax(200px, 1.3fr) minmax(175px, 0.95fr);
    gap: 14px;
    align-items: center;
  }
  .param-row:first-child { border-top: none; }
  @media (max-width: 900px) { .param-row { grid-template-columns: 1fr; gap: 8px; } }
  .param-id { display: flex; align-items: center; gap: 8px; }
  .knob-pill {
    font-family: var(--font-mono);
    font-size: 10.5px;
    font-weight: 800;
    padding: 3px 7px;
    border-radius: 5px;
    background: rgba(0, 229, 255, 0.12);
    color: var(--bank-accent, var(--cyan));
    border: 1px solid rgba(255, 255, 255, 0.12);
    min-width: 30px;
    text-align: center;
  }
  .param-label-input {
    width: 110px;
    background: var(--bg-inset);
    border: 1px solid var(--border);
    border-radius: 5px;
    color: var(--text);
    font-size: 12px;
    font-weight: 700;
    padding: 4px 7px;
    outline: none;
  }
  .param-label-input:focus { border-color: var(--cyan); }
  .param-kind-sub { font-family: var(--font-mono); font-size: 10px; color: var(--text-muted); margin-top: 3px; }

  .default-ctrl { display: flex; flex-direction: column; gap: 6px; }
  .ctrl-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 11px;
    font-family: var(--font-mono);
    color: var(--text-dim);
  }
  .ctrl-val { color: var(--text); font-weight: 700; font-size: 12px; }
  input[type="range"].studio-slider {
    -webkit-appearance: none;
    appearance: none;
    width: 100%;
    height: 6px;
    border-radius: 999px;
    background: #0b0f18;
    border: 1px solid var(--border-hi);
    outline: none;
  }
  input[type="range"].studio-slider::-webkit-slider-thumb {
    -webkit-appearance: none;
    appearance: none;
    width: 16px;
    height: 16px;
    border-radius: 50%;
    background: var(--bank-accent, var(--cyan));
    border: 2px solid #081018;
    box-shadow: 0 0 8px rgba(0, 229, 255, 0.45);
    cursor: pointer;
  }
  input[type="range"].studio-slider::-moz-range-thumb {
    width: 16px;
    height: 16px;
    border-radius: 50%;
    background: var(--bank-accent, var(--cyan));
    border: 2px solid #081018;
    cursor: pointer;
  }

  .seg-group {
    display: inline-flex;
    flex-wrap: wrap;
    background: var(--bg-inset);
    border: 1px solid var(--border-hi);
    border-radius: 7px;
    padding: 2px;
    gap: 2px;
  }
  .seg-btn {
    flex: 1 1 auto;
    padding: 5px 9px;
    border: none;
    border-radius: 5px;
    background: transparent;
    color: var(--text-dim);
    font-size: 11px;
    font-weight: 700;
    font-family: var(--font-mono);
    cursor: pointer;
    transition: all 0.14s ease;
    white-space: nowrap;
  }
  .seg-btn:hover:not(:disabled) { color: var(--text); background: rgba(255, 255, 255, 0.05); }
  .seg-btn.active {
    background: var(--cyan);
    color: #041016;
    box-shadow: 0 0 10px rgba(0, 229, 255, 0.25);
  }

  .last-box {
    background: var(--bg-inset);
    border: 1px solid var(--border);
    border-radius: 7px;
    padding: 7px 10px;
    display: flex;
    flex-direction: column;
    gap: 5px;
  }
  .last-box.diff { border-color: rgba(255, 176, 0, 0.48); background: rgba(255, 176, 0, 0.05); }
  .last-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    font-family: var(--font-mono);
    font-size: 10px;
    color: var(--text-muted);
  }
  .diff-pill { padding: 1px 6px; border-radius: 999px; font-size: 9.5px; font-weight: 700; }
  .diff-pill.changed { background: rgba(255, 176, 0, 0.18); color: #ffd475; border: 1px solid rgba(255, 176, 0, 0.45); }
  .diff-pill.synced { background: rgba(40, 235, 110, 0.12); color: #8bf7b1; border: 1px solid rgba(40, 235, 110, 0.3); }
  .last-val-row { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .last-val-text { font-family: var(--font-mono); font-size: 12px; font-weight: 700; color: var(--text); }
  .mini-meter { height: 4px; background: #141a26; border-radius: 999px; overflow: hidden; }
  .mini-meter-fill { height: 100%; background: var(--amber); border-radius: 999px; transition: width 0.15s ease; }
  .last-box:not(.diff) .mini-meter-fill { background: var(--emerald); }

  /* Tab 3: Global Settings & Firmware Cards */
  .settings-body { padding: 14px 16px; display: flex; flex-direction: column; gap: 14px; }
  .setting-row {
    display: flex;
    flex-direction: column;
    gap: 7px;
    padding-bottom: 12px;
    border-bottom: 1px solid rgba(35, 45, 64, 0.7);
  }
  .setting-row:last-child { border-bottom: none; padding-bottom: 0; }
  .setting-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
  .setting-label { font-size: 13px; font-weight: 700; color: var(--text); }
  .setting-val { font-family: var(--font-mono); font-size: 12px; color: var(--cyan); font-weight: 700; }
  .setting-desc { font-size: 11.5px; color: var(--text-dim); line-height: 1.4; }
  .callout-note {
    padding: 8px 11px;
    border-radius: 7px;
    font-size: 11.5px;
    line-height: 1.4;
    background: rgba(0, 229, 255, 0.06);
    border: 1px solid rgba(0, 229, 255, 0.24);
    color: #b7ecff;
  }
  .callout-note.amber {
    background: rgba(255, 176, 0, 0.07);
    border-color: rgba(255, 176, 0, 0.28);
    color: #ffe0a3;
  }
  .studio-select {
    width: 100%;
    background: var(--bg-inset);
    border: 1px solid var(--border-hi);
    border-radius: 8px;
    color: var(--text);
    padding: 8px 11px;
    font-size: 12.5px;
    font-weight: 600;
    outline: none;
    cursor: pointer;
  }
  .studio-select:focus { border-color: var(--cyan); }
  .preset-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; }
  @media (max-width: 600px) { .preset-grid { grid-template-columns: repeat(2, 1fr); } }
  .preset-btn {
    display: flex;
    align-items: center;
    gap: 7px;
    padding: 7px 9px;
    border-radius: 7px;
    border: 1px solid var(--border);
    background: var(--bg-inset);
    color: var(--text-dim);
    font-size: 11.5px;
    font-weight: 700;
    cursor: pointer;
    transition: all 0.14s ease;
  }
  .preset-btn:hover { border-color: var(--border-hi); color: var(--text); }
  .preset-btn.active { border-color: var(--cyan); background: rgba(0, 229, 255, 0.12); color: #fff; }

  /* Firmware & Flash Guide */
  .offset-table { width: 100%; border-collapse: collapse; font-family: var(--font-mono); font-size: 11.5px; }
  .offset-table th, .offset-table td {
    text-align: left;
    padding: 6px 8px;
    border-bottom: 1px solid rgba(35, 45, 64, 0.75);
  }
  .offset-table th { color: var(--text-muted); font-size: 10.5px; text-transform: uppercase; }
  .offset-table td:first-child { color: var(--cyan); font-weight: 700; }
  .cmd-box {
    background: var(--bg-inset);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 9px 11px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }
  .cmd-code { font-family: var(--font-mono); font-size: 11.5px; color: #b8f2ff; overflow-x: auto; white-space: nowrap; }
  .cmd-label { font-size: 11px; font-weight: 700; color: var(--text-dim); margin-bottom: 4px; }
  .span-2 { grid-column: 1 / -1; }

  /* Activity Console Drawer */
  .log-panel {
    margin: 0 20px 20px;
    background: #0c1017;
    border: 1px solid var(--border);
    border-radius: var(--radius);
    overflow: hidden;
  }
  .log-head {
    padding: 8px 14px;
    background: var(--bg-elev);
    border-bottom: 1px solid var(--border);
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 11.5px;
    font-family: var(--font-mono);
    color: var(--text-dim);
  }
  .log-body {
    padding: 8px 14px;
    max-height: 128px;
    overflow-y: auto;
    font-family: var(--font-mono);
    font-size: 11px;
    line-height: 1.45;
    color: #9bb0cf;
  }
  .log-line.ok { color: #7ef2a6; }
  .log-line.err { color: #ff8c96; }
  .log-line.info { color: #8adfff; }

  /* Recipe Inspection Modal */
  .modal-backdrop {
    position: fixed;
    inset: 0;
    background: rgba(5, 7, 11, 0.78);
    backdrop-filter: blur(4px);
    display: none;
    align-items: center;
    justify-content: center;
    z-index: 100;
    padding: 16px;
  }
  .modal-backdrop.open { display: flex; }
  .modal {
    width: 100%;
    max-width: 640px;
    background: var(--bg-elev);
    border: 1px solid var(--border-hi);
    border-radius: 12px;
    overflow: hidden;
    box-shadow: 0 24px 60px rgba(0, 0, 0, 0.65);
  }
  .modal-head {
    padding: 14px 18px;
    border-bottom: 1px solid var(--border);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }
  .modal-head h3 { margin: 0; font-size: 16px; }
  .modal-body {
    padding: 16px 18px;
    display: flex;
    flex-direction: column;
    gap: 14px;
    max-height: 75vh;
    overflow-y: auto;
  }
  .bank-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; }
  .knob-cell {
    background: #10141e;
    border: 1px solid var(--border);
    border-radius: 7px;
    padding: 8px;
    text-align: center;
  }
  .knob-cell-bank { font-size: 9.5px; font-family: var(--font-mono); text-transform: uppercase; margin-bottom: 3px; }
  .knob-cell-lbl { font-size: 11px; font-weight: 700; color: var(--text); }
  .knob-cell-val { font-size: 11px; font-family: var(--font-mono); color: var(--text-dim); margin-top: 3px; }
  .modal-foot {
    padding: 12px 18px;
    border-top: 1px solid var(--border);
    display: flex;
    justify-content: flex-end;
    gap: 8px;
  }
</style>
</head>
<body>

<header class="topbar">
  <div class="brand">
    <div id="brandLed" class="brand-led"></div>
    <div class="brand-title">
      <h1>Scentless Apprentice <span class="ver-badge">V3.1 STUDIO MANAGER</span></h1>
      <div class="brand-sub">Offline USB-C Hardware Pedal Library, Custom LED Colors, Defaults &amp; Global Config</div>
    </div>
  </div>
  <div class="header-actions">
    <span id="statusPill" class="status-pill">DISCONNECTED</span>
    <button id="btnConnect" class="btn btn-primary" type="button">Connect Pedal (USB-C Web-Serial)</button>
    <button id="btnDemo" class="btn btn-amber" type="button">Offline Demo Mode</button>
    <button id="btnRefresh" class="btn" type="button" disabled>Refresh</button>
  </div>
</header>

<section class="telemetry-strip">
  <div class="gauge-group">
    <div class="gauge">
      <div class="gauge-head">
        <span>ON-PEDAL MODELS</span>
        <strong id="modelsStat">0 / 160</strong>
      </div>
      <div class="bar-track"><div id="modelsBar" class="bar-fill"></div></div>
    </div>
    <div class="gauge">
      <div class="gauge-head">
        <span>LITTLEFS STORAGE</span>
        <strong id="fsStat">0.0 / 1,536 KB</strong>
      </div>
      <div class="bar-track"><div id="fsBar" class="bar-fill fs"></div></div>
    </div>
  </div>
  <div class="active-chip">
    <span id="activeLedDot" class="dot" style="background:#394457"></span>
    <span>ACTIVE: <strong id="activePedalLabel">—</strong></span>
    <span id="bypassStateBadge" class="circuit-badge">OFFLINE</span>
  </div>
</section>

<nav class="tabbar" role="tablist" aria-label="Studio Manager Sections">
  <button id="tabBtn1" class="tab-btn active" type="button" role="tab" aria-selected="true" data-tab="library">
    <span class="tab-num">01</span>
    <span>Pedal Library (Upload / Remove)</span>
  </button>
  <button id="tabBtn2" class="tab-btn" type="button" role="tab" aria-selected="false" data-tab="studio">
    <span class="tab-num">02</span>
    <span>Pedal Defaults, Last Settings &amp; Custom Colors</span>
    <span id="dirtyDotStudio" class="dirty-dot" title="Unsaved pedal edits"></span>
  </button>
  <button id="tabBtn3" class="tab-btn" type="button" role="tab" aria-selected="false" data-tab="settings">
    <span class="tab-num">03</span>
    <span>Global Device Settings &amp; Firmware</span>
    <span id="dirtyDotSettings" class="dirty-dot" title="Unapplied global settings"></span>
  </button>
</nav>

<div id="webSerialWarn" class="banner warn">
  <div>
    <strong>Web Serial API not detected in this browser.</strong>
    Use Google Chrome, Microsoft Edge, or Brave on desktop for direct USB-C hardware management, or click
    <strong>Offline Demo Mode</strong> above to explore every V3.1 Studio Manager tab interactively.
  </div>
  <button id="btnDismissWarn" class="btn btn-sm" type="button">Dismiss</button>
</div>

<div id="batchProgress" class="batch-progress">
  <div id="batchText" class="batch-progress-text">Uploading...</div>
  <div class="batch-bar"><div id="batchBarFill" class="batch-bar-fill"></div></div>
  <button id="btnCancelBatch" class="btn btn-sm btn-danger" type="button">Cancel</button>
</div>

<!-- ====================================================================== -->
<!-- TAB 1: PEDAL LIBRARY (UPLOAD / REMOVE)                                 -->
<!-- ====================================================================== -->
<section id="tabViewLibrary" class="tab-view active">
  <main class="workspace">
    <section class="panel">
      <div class="panel-header">
        <h2>Iconic Pedal Catalog <span id="libCountBadge" class="count-badge">137 / 137</span></h2>
        <div class="batch-buttons">
          <button id="btnUploadStarter" class="btn btn-sm btn-amber" type="button" disabled>Upload Starter Pack (24)</button>
          <button id="btnUploadCategory" class="btn btn-sm" type="button" disabled>Upload Category</button>
          <button id="btnUploadAll" class="btn btn-sm btn-primary" type="button" disabled>Upload All 137</button>
        </div>
      </div>

      <div class="controls-box">
        <div class="search-row">
          <input id="searchInput" class="search-input" type="search" placeholder="Search 137 iconic pedals by name, brand, year, engine, or circuit (e.g. Klon, BBD, LM308, Spring)..." />
          <button id="btnClearSearch" class="btn btn-sm" type="button">Clear</button>
        </div>
        <div id="catPills" class="cat-pills"></div>
      </div>

      <div id="libraryGrid" class="library-grid"></div>
    </section>

    <section class="panel">
      <div class="panel-header">
        <h2>Installed on Pedal <span id="instCountBadge" class="count-badge">0 / 160</span></h2>
        <div class="batch-buttons">
          <button id="btnImportJson" class="btn btn-sm" type="button" disabled>Import .json</button>
          <button id="btnFactoryReset" class="btn btn-sm btn-danger" type="button" disabled>Factory Reset</button>
        </div>
        <input id="fileImportInput" type="file" accept=".json,application/json" multiple style="display:none" />
      </div>

      <div class="installed-actions">
        <input id="installedSearch" class="search-input" type="search" placeholder="Filter installed pedals..." style="padding:6px 10px;font-size:12px;" />
      </div>

      <div id="dropzone" class="dropzone">
        Drag &amp; drop custom <code>.json</code> pedal recipes here to upload directly to LittleFS
      </div>

      <div id="installedList" class="installed-list"></div>
    </section>
  </main>
</section>

<!-- ====================================================================== -->
<!-- TAB 2: PEDAL DEFAULTS, LAST SETTINGS & CUSTOM COLORS                   -->
<!-- ====================================================================== -->
<section id="tabViewStudio" class="tab-view">
  <main class="studio-workspace">
    <section class="panel">
      <div class="panel-header">
        <h2>On-Device Pedals <span id="studioCountBadge" class="count-badge">0</span></h2>
      </div>
      <div class="installed-actions">
        <input id="studioSearch" class="search-input" type="search" placeholder="Filter installed pedals..." style="padding:6px 10px;font-size:12px;" />
      </div>
      <div id="studioPedalList" class="studio-list"></div>
    </section>

    <section class="panel">
      <div class="panel-header">
        <h2>Pedal Studio Inspector <span id="studioStatusBadge" class="count-badge">SELECT A PEDAL</span></h2>
        <div class="batch-buttons">
          <button id="btnSimKnobTweak" class="btn btn-sm btn-amber" type="button" style="display:none" title="Simulate turning knobs live on the pedal in Offline Demo Mode">Simulate On-Pedal Tweak (Demo)</button>
        </div>
      </div>
      <div id="studioInspector" class="inspector-body"></div>
    </section>
  </main>
</section>

<!-- ====================================================================== -->
<!-- TAB 3: GLOBAL DEVICE SETTINGS & FIRMWARE                               -->
<!-- ====================================================================== -->
<section id="tabViewSettings" class="tab-view">
  <main class="settings-workspace">
    <section class="panel">
      <div class="panel-header">
        <h2>Footswitch &amp; Quick Chromatic Tuner</h2>
        <span class="count-badge">LIVE SYNC</span>
      </div>
      <div class="settings-body">
        <div class="setting-row">
          <div class="setting-head">
            <span class="setting-label">Quick Tuner Trigger</span>
            <span id="cfgValTunerTrigger" class="setting-val">HOLD</span>
          </div>
          <div class="seg-group" id="segTunerTrigger">
            <button type="button" class="seg-btn" data-tuner-trigger="hold">Hold Footswitch</button>
            <button type="button" class="seg-btn" data-tuner-trigger="double_tap">Quick Double-Tap (2xTAP)</button>
            <button type="button" class="seg-btn" data-tuner-trigger="off">Off</button>
          </div>
          <div class="callout-note">
            Built-in YIN sub-cent Chromatic Tuner is always available regardless of installed models.
            <strong>Single-tap the footswitch anytime</strong> to exit immediately back to your active pedal;
            output is cleanly muted during tuning when <em>Muted (Silent Tuning)</em> is selected.
          </div>
        </div>

        <div class="setting-row">
          <div class="setting-head">
            <span class="setting-label">Hold Trigger Time</span>
            <span id="cfgValHoldMs" class="setting-val">650 ms</span>
          </div>
          <div class="seg-group" id="segHoldMs">
            <button type="button" class="seg-btn" data-hold-ms="500">500 ms</button>
            <button type="button" class="seg-btn" data-hold-ms="650">650 ms</button>
            <button type="button" class="seg-btn" data-hold-ms="850">850 ms</button>
          </div>
        </div>

        <div class="setting-row">
          <div class="setting-head">
            <span class="setting-label">Double-Tap Window</span>
            <span id="cfgValDoubleTapMs" class="setting-val">400 ms</span>
          </div>
          <div class="seg-group" id="segDoubleTapMs">
            <button type="button" class="seg-btn" data-dtap-ms="300">300 ms</button>
            <button type="button" class="seg-btn" data-dtap-ms="400">400 ms</button>
            <button type="button" class="seg-btn" data-dtap-ms="500">500 ms</button>
          </div>
        </div>

        <div class="setting-row">
          <div class="setting-head">
            <span class="setting-label">Tuner Output Mode</span>
            <span id="cfgValTunerMute" class="setting-val">MUTED</span>
          </div>
          <div class="seg-group" id="segTunerMute">
            <button type="button" class="seg-btn" data-tuner-mute="true">Muted (Silent Tuning)</button>
            <button type="button" class="seg-btn" data-tuner-mute="false">Thru (Audible Bypass)</button>
          </div>
        </div>

        <div class="setting-row">
          <div class="setting-head">
            <span class="setting-label">Tuner Concert Pitch A4</span>
            <div style="display:flex;align-items:center;gap:8px;">
              <span id="cfgValTunerRef" class="setting-val">440 Hz</span>
              <button id="btnResetA4" type="button" class="btn btn-xs">440 Hz</button>
            </div>
          </div>
          <input id="rngTunerRef" class="studio-slider" type="range" min="432" max="448" step="1" value="440" />
          <div class="setting-desc">Calibration range 432 Hz – 448 Hz (default 440 Hz concert pitch).</div>
        </div>

        <div class="setting-row">
          <div class="setting-head">
            <span class="setting-label">Delay / Modulation Tap Tempo</span>
            <span id="cfgValTapTempo" class="setting-val">ON</span>
          </div>
          <div class="seg-group" id="segTapTempo">
            <button type="button" class="seg-btn" data-tap-tempo="true">ON</button>
            <button type="button" class="seg-btn" data-tap-tempo="false">OFF</button>
          </div>
          <div class="setting-desc">Allows rhythmic footswitch tap tempo on Delay &amp; Modulation engines.</div>
        </div>
      </div>
    </section>

    <section class="panel">
      <div class="panel-header">
        <h2>Audio, Persistence &amp; Display / Optics</h2>
        <span class="count-badge">ES8388 · ILI9341 · WS2812B</span>
      </div>
      <div class="settings-body">
        <div class="setting-row">
          <div class="setting-head">
            <span class="setting-label">ES8388 Input Headroom Pad</span>
            <span id="cfgValInputPad" class="setting-val">1: Humbucker</span>
          </div>
          <select id="selInputPad" class="studio-select">
            <option value="0">0: Active / Hot Pickups (Maximum Headroom)</option>
            <option value="1">1: Humbucker (Balanced Standard)</option>
            <option value="2">2: Single-Coil (Strat / Tele)</option>
            <option value="3">3: Vintage Low Output</option>
            <option value="4">4: Ultra Boost (+Max Input Gain)</option>
          </select>
        </div>

        <div class="setting-row">
          <div class="setting-head">
            <span class="setting-label">Delay / Reverb Trails</span>
            <span id="cfgValTrails" class="setting-val">ON</span>
          </div>
          <div class="seg-group" id="segTrails">
            <button type="button" class="seg-btn" data-trails="true">ON (Spillover Tails)</button>
            <button type="button" class="seg-btn" data-trails="false">OFF (Hard Bypass Cut)</button>
          </div>
        </div>

        <div class="setting-row">
          <div class="setting-head">
            <span class="setting-label">Remember Last Settings per Pedal</span>
            <span id="cfgValRememberLast" class="setting-val">ON</span>
          </div>
          <div class="seg-group" id="segRememberLast">
            <button type="button" class="seg-btn" data-remember-last="true">ON (Auto-Save Knobs)</button>
            <button type="button" class="seg-btn" data-remember-last="false">OFF (Always Load Defaults)</button>
          </div>
          <div class="setting-desc">
            Automatically stores every pedal's last knob positions in non-volatile memory across pedal swaps &amp; power cycles.
          </div>
        </div>

        <div class="setting-row">
          <div class="setting-head">
            <span class="setting-label">LCD Backlight Brightness (2 kHz PWM)</span>
            <span id="cfgValLcdBright" class="setting-val">86%</span>
          </div>
          <input id="rngLcdBright" class="studio-slider" type="range" min="20" max="100" step="1" value="86" />
        </div>

        <div class="setting-row">
          <div class="setting-head">
            <span class="setting-label">Global RGB LED Brightness</span>
            <span id="cfgValLedBright" class="setting-val">100%</span>
          </div>
          <input id="rngLedBright" class="studio-slider" type="range" min="20" max="100" step="1" value="100" />
          <div class="callout-note amber">
            <strong>SLA Collar Thermal Protection:</strong> Firmware automatically enforces a
            <strong>&le;68% (174/255)</strong> brightness cap on all 20 knob halo collar LEDs
            (keeps SLA resin &lt;34&deg;C and bus current &lt;250 mA), while the footswitch Activated LED reaches full stage output.
          </div>
        </div>

        <div class="setting-row">
          <div class="setting-head">
            <span class="setting-label">Global Activated LED Mode</span>
            <span id="cfgValLedPreset" class="setting-val">Auto (Per-Pedal Color)</span>
          </div>
          <div id="ledPresetGrid" class="preset-grid"></div>
        </div>
      </div>
    </section>

    <section class="panel span-2">
      <div class="panel-header">
        <h2>Apply Settings &amp; Full Config Backup / Restore</h2>
        <span id="cfgDirtyBadge" class="count-badge">SYNCED</span>
      </div>
      <div class="settings-body" style="flex-direction:row;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px;">
        <div class="action-bar">
          <button id="btnApplyConfig" class="btn btn-primary" type="button" disabled>Apply Global Settings to Pedal</button>
          <button id="btnReloadConfig" class="btn" type="button" disabled>Reload From Pedal</button>
        </div>
        <div class="action-bar">
          <button id="btnExportConfig" class="btn btn-emerald" type="button">Export Full Config Backup (.json)</button>
          <button id="btnImportConfig" class="btn" type="button">Import Config Backup (.json)</button>
          <input id="fileImportConfig" type="file" accept=".json,application/json" style="display:none" />
        </div>
      </div>
    </section>

    <section class="panel span-2">
      <div class="panel-header">
        <h2>Firmware &amp; LittleFS Flashing Guide <span id="fwDetectedBadge" class="count-badge">DETECTED FW: —</span></h2>
        <span class="circuit-badge">ESP32-A1S v2.3 · 4 MB Flash · 8 MB PSRAM · CH340C Auto-Reset</span>
      </div>
      <div class="settings-body" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:18px;">
        <div>
          <div class="cmd-label">Exact Verified 4 MB Flash Partition Offsets</div>
          <table class="offset-table">
            <thead>
              <tr><th>Offset</th><th>Binary</th><th>Role</th></tr>
            </thead>
            <tbody>
              <tr><td>0x1000</td><td>bootloader.bin</td><td>ESP32 2nd-Stage Bootloader (DIO 80 MHz)</td></tr>
              <tr><td>0x8000</td><td>partitions.bin</td><td>Partition Table (2.4 MB App + 1.5 MB LittleFS)</td></tr>
              <tr><td>0xe000</td><td>boot_app0.bin</td><td>OTA Boot Data Initializer</td></tr>
              <tr><td>0x10000</td><td>firmware.bin</td><td>Scentless Apprentice V3.1 DSP &amp; UI Firmware</td></tr>
              <tr><td>0x280000</td><td>littlefs.bin</td><td>1,536 KB LittleFS Image (<code>/pedals.jsonl</code>, 137 models)</td></tr>
            </tbody>
          </table>
        </div>

        <div style="display:flex;flex-direction:column;gap:10px;">
          <div>
            <div class="cmd-label">macOS / Linux — Full Factory Flash (Firmware + 137-Pedal LittleFS)</div>
            <div class="cmd-box">
              <code class="cmd-code" id="cmdFlashUnixFull">cd PACKAGES/06_FIRMWARE &amp;&amp; ./flash.sh</code>
              <button type="button" class="btn btn-xs" data-copy="cmdFlashUnixFull">Copy</button>
            </div>
          </div>
          <div>
            <div class="cmd-label">macOS / Linux — Firmware-Only Update (Preserves Custom Pedals &amp; Colors)</div>
            <div class="cmd-box">
              <code class="cmd-code" id="cmdFlashUnixFw">cd PACKAGES/06_FIRMWARE &amp;&amp; ./flash.sh --firmware-only</code>
              <button type="button" class="btn btn-xs" data-copy="cmdFlashUnixFw">Copy</button>
            </div>
          </div>
          <div>
            <div class="cmd-label">Windows — One-Command Flash (Full Factory or Firmware-Only)</div>
            <div class="cmd-box">
              <code class="cmd-code" id="cmdFlashWin">cd PACKAGES\06_FIRMWARE &amp;&amp; flash.bat</code>
              <button type="button" class="btn btn-xs" data-copy="cmdFlashWin">Copy</button>
            </div>
          </div>
          <div>
            <div class="cmd-label">Direct esptool Command (Exact Offsets)</div>
            <div class="cmd-box">
              <code class="cmd-code" id="cmdEsptool">python3 -m esptool --chip esp32 --baud 921600 write_flash -z --flash_mode dio --flash_freq 80m --flash_size 4MB 0x1000 bootloader.bin 0x8000 partitions.bin 0xe000 boot_app0.bin 0x10000 firmware.bin 0x280000 littlefs.bin</code>
              <button type="button" class="btn btn-xs" data-copy="cmdEsptool">Copy</button>
            </div>
          </div>
        </div>
      </div>
    </section>
  </main>
</section>

<!-- Activity Console -->
<section class="log-panel">
  <div class="log-head">
    <span>USB-C SERIAL &amp; STUDIO ACTIVITY LOG (115200 BAUD JSON CLI)</span>
    <button id="btnClearLog" class="btn btn-xs" type="button">Clear</button>
  </div>
  <div id="logBody" class="log-body"></div>
</section>

<!-- Recipe Inspection Modal (Tab 1) -->
<div id="recipeModal" class="modal-backdrop" role="dialog" aria-modal="true">
  <div class="modal">
    <div class="modal-head">
      <div>
        <h3 id="modalTitle">Pedal Recipe</h3>
        <div id="modalSubtitle" style="font-size:11.5px;color:var(--text-dim);margin-top:2px;"></div>
      </div>
      <button id="btnCloseModal" class="btn btn-sm" type="button">Close</button>
    </div>
    <div id="modalBody" class="modal-body"></div>
    <div class="modal-foot">
      <button id="btnModalDownload" class="btn btn-sm" type="button">Download .json</button>
      <button id="btnModalStudio" class="btn btn-sm btn-amber" type="button" style="display:none">Open in Studio Editor</button>
      <button id="btnModalAction" class="btn btn-sm btn-primary" type="button">Upload to Pedal</button>
    </div>
  </div>
</div>

<script>
(() => {
  "use strict";

  const EMBEDDED_CATALOG = __EMBEDDED_CATALOG_JSON__;
  const ENGINE_PARAMS = __EMBEDDED_ENGINE_PARAMS_JSON__;

  const CATEGORIES = EMBEDDED_CATALOG.categories;
  const CAT_BY_ID = new Map(CATEGORIES.map((c) => [c.id, c]));
  const CATALOG_PEDALS = EMBEDDED_CATALOG.pedals;
  const CATALOG_BY_SLUG = new Map(CATALOG_PEDALS.map((p) => [p.slug, p]));
  const STARTER_SLUGS = new Set(EMBEDDED_CATALOG.starter_pack_slugs);

  const STAGE_SWATCHES = [
    { name: "Stage Cyan",   rgb: [0, 229, 255] },
    { name: "Tube Green",   rgb: [40, 235, 85] },
    { name: "Amp Red",      rgb: [255, 38, 52] },
    { name: "Vintage Gold", rgb: [255, 176, 0] },
    { name: "Fuzz Pink",    rgb: [255, 40, 200] },
    { name: "Space Violet", rgb: [155, 75, 255] },
    { name: "Cobalt Blue",  rgb: [55, 130, 255] },
    { name: "Pure White",   rgb: [245, 248, 255] },
  ];

  const GLOBAL_LED_PRESETS = [
    { id: 0, name: "Auto (Per-Pedal)", rgb: [140, 165, 190], auto: true },
    { id: 1, name: "Cyan",             rgb: [0, 229, 255] },
    { id: 2, name: "Red",              rgb: [255, 28, 28] },
    { id: 3, name: "Emerald",          rgb: [30, 255, 100] },
    { id: 4, name: "Amber",            rgb: [255, 170, 0] },
    { id: 5, name: "Magenta",          rgb: [255, 0, 200] },
    { id: 6, name: "Violet",           rgb: [150, 50, 255] },
    { id: 7, name: "White",            rgb: [255, 255, 255] },
  ];

  const INPUT_PAD_LABELS = [
    "0: Active / Hot",
    "1: Humbucker",
    "2: Single-Coil",
    "3: Vintage Low",
    "4: Ultra Boost",
  ];

  const DEFAULT_CONFIG = {
    input_pad: 1,
    trails: true,
    tuner_trigger: "hold",
    hold_ms: 650,
    double_tap_ms: 400,
    tuner_mute: true,
    tuner_ref_hz: 440,
    tap_tempo: true,
    remember_last: true,
    lcd_brightness: 220,
    led_brightness: 255,
    led_preset: 0,
    active_slug: "",
    bypass: false,
  };

  const state = {
    activeTab: "library",
    mode: "disconnected",
    port: null,
    reader: null,
    writer: null,
    rxBuffer: "",
    pendingResolve: null,
    pendingReject: null,
    pendingTimer: null,
    cmdQueue: Promise.resolve(),

    fw: "3.1.0",
    maxCapacity: 160,
    fsUsedBytes: 0,
    fsTotalBytes: 1536 * 1024,
    activeSlot: 0,
    activeSlug: "",
    installed: [],

    selectedCategory: -1,
    searchQuery: "",
    installedFilter: "",
    collapsedGroups: new Set(),
    batchRunning: false,
    batchAbort: false,
    modalPedal: null,

    studioFilter: "",
    studioSlug: "",
    studioState: null,
    studioDraftLed: [0, 229, 255],
    studioDraftDefaults: new Array(12).fill(0),
    studioDraftLabels: new Array(12).fill(""),
    studioDirty: false,

    configRemote: { ...DEFAULT_CONFIG },
    configDraft: { ...DEFAULT_CONFIG },
    configDirty: false,

    demoMap: new Map(),
    demoLastMap: new Map(),
    demoConfig: { ...DEFAULT_CONFIG },
  };

  const el = {
    brandLed: document.getElementById("brandLed"),
    statusPill: document.getElementById("statusPill"),
    btnConnect: document.getElementById("btnConnect"),
    btnDemo: document.getElementById("btnDemo"),
    btnRefresh: document.getElementById("btnRefresh"),
    modelsStat: document.getElementById("modelsStat"),
    modelsBar: document.getElementById("modelsBar"),
    fsStat: document.getElementById("fsStat"),
    fsBar: document.getElementById("fsBar"),
    activeLedDot: document.getElementById("activeLedDot"),
    activePedalLabel: document.getElementById("activePedalLabel"),
    bypassStateBadge: document.getElementById("bypassStateBadge"),

    tabBtns: Array.from(document.querySelectorAll(".tab-btn")),
    tabViewLibrary: document.getElementById("tabViewLibrary"),
    tabViewStudio: document.getElementById("tabViewStudio"),
    tabViewSettings: document.getElementById("tabViewSettings"),
    dirtyDotStudio: document.getElementById("dirtyDotStudio"),
    dirtyDotSettings: document.getElementById("dirtyDotSettings"),

    webSerialWarn: document.getElementById("webSerialWarn"),
    btnDismissWarn: document.getElementById("btnDismissWarn"),
    batchProgress: document.getElementById("batchProgress"),
    batchText: document.getElementById("batchText"),
    batchBarFill: document.getElementById("batchBarFill"),
    btnCancelBatch: document.getElementById("btnCancelBatch"),

    libCountBadge: document.getElementById("libCountBadge"),
    instCountBadge: document.getElementById("instCountBadge"),
    searchInput: document.getElementById("searchInput"),
    btnClearSearch: document.getElementById("btnClearSearch"),
    catPills: document.getElementById("catPills"),
    libraryGrid: document.getElementById("libraryGrid"),
    btnUploadStarter: document.getElementById("btnUploadStarter"),
    btnUploadCategory: document.getElementById("btnUploadCategory"),
    btnUploadAll: document.getElementById("btnUploadAll"),
    btnImportJson: document.getElementById("btnImportJson"),
    fileImportInput: document.getElementById("fileImportInput"),
    btnFactoryReset: document.getElementById("btnFactoryReset"),
    installedSearch: document.getElementById("installedSearch"),
    dropzone: document.getElementById("dropzone"),
    installedList: document.getElementById("installedList"),

    studioCountBadge: document.getElementById("studioCountBadge"),
    studioSearch: document.getElementById("studioSearch"),
    studioPedalList: document.getElementById("studioPedalList"),
    studioStatusBadge: document.getElementById("studioStatusBadge"),
    studioInspector: document.getElementById("studioInspector"),
    btnSimKnobTweak: document.getElementById("btnSimKnobTweak"),

    cfgValTunerTrigger: document.getElementById("cfgValTunerTrigger"),
    segTunerTrigger: document.getElementById("segTunerTrigger"),
    cfgValHoldMs: document.getElementById("cfgValHoldMs"),
    segHoldMs: document.getElementById("segHoldMs"),
    cfgValDoubleTapMs: document.getElementById("cfgValDoubleTapMs"),
    segDoubleTapMs: document.getElementById("segDoubleTapMs"),
    cfgValTunerMute: document.getElementById("cfgValTunerMute"),
    segTunerMute: document.getElementById("segTunerMute"),
    cfgValTunerRef: document.getElementById("cfgValTunerRef"),
    rngTunerRef: document.getElementById("rngTunerRef"),
    btnResetA4: document.getElementById("btnResetA4"),
    cfgValTapTempo: document.getElementById("cfgValTapTempo"),
    segTapTempo: document.getElementById("segTapTempo"),
    cfgValInputPad: document.getElementById("cfgValInputPad"),
    selInputPad: document.getElementById("selInputPad"),
    cfgValTrails: document.getElementById("cfgValTrails"),
    segTrails: document.getElementById("segTrails"),
    cfgValRememberLast: document.getElementById("cfgValRememberLast"),
    segRememberLast: document.getElementById("segRememberLast"),
    cfgValLcdBright: document.getElementById("cfgValLcdBright"),
    rngLcdBright: document.getElementById("rngLcdBright"),
    cfgValLedBright: document.getElementById("cfgValLedBright"),
    rngLedBright: document.getElementById("rngLedBright"),
    cfgValLedPreset: document.getElementById("cfgValLedPreset"),
    ledPresetGrid: document.getElementById("ledPresetGrid"),
    cfgDirtyBadge: document.getElementById("cfgDirtyBadge"),
    btnApplyConfig: document.getElementById("btnApplyConfig"),
    btnReloadConfig: document.getElementById("btnReloadConfig"),
    btnExportConfig: document.getElementById("btnExportConfig"),
    btnImportConfig: document.getElementById("btnImportConfig"),
    fileImportConfig: document.getElementById("fileImportConfig"),
    fwDetectedBadge: document.getElementById("fwDetectedBadge"),

    logBody: document.getElementById("logBody"),
    btnClearLog: document.getElementById("btnClearLog"),
    recipeModal: document.getElementById("recipeModal"),
    modalTitle: document.getElementById("modalTitle"),
    modalSubtitle: document.getElementById("modalSubtitle"),
    modalBody: document.getElementById("modalBody"),
    btnCloseModal: document.getElementById("btnCloseModal"),
    btnModalDownload: document.getElementById("btnModalDownload"),
    btnModalStudio: document.getElementById("btnModalStudio"),
    btnModalAction: document.getElementById("btnModalAction"),
  };

  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
  function rgbCss(rgb, alpha) {
    if (!Array.isArray(rgb) || rgb.length < 3) return "rgb(0,229,255)";
    const r = clamp(Math.round(Number(rgb[0]) || 0), 0, 255);
    const g = clamp(Math.round(Number(rgb[1]) || 0), 0, 255);
    const b = clamp(Math.round(Number(rgb[2]) || 0), 0, 255);
    return alpha === undefined ? `rgb(${r},${g},${b})` : `rgba(${r},${g},${b},${alpha})`;
  }
  function rgbToHex(rgb) {
    const r = clamp(Math.round(Number(rgb[0]) || 0), 0, 255).toString(16).padStart(2, "0");
    const g = clamp(Math.round(Number(rgb[1]) || 0), 0, 255).toString(16).padStart(2, "0");
    const b = clamp(Math.round(Number(rgb[2]) || 0), 0, 255).toString(16).padStart(2, "0");
    return `#${r}${g}${b}`.toUpperCase();
  }
  function hexToRgb(hex) {
    const h = String(hex || "").replace("#", "").trim();
    if (h.length !== 6) return [0, 229, 255];
    return [parseInt(h.slice(0, 2), 16) || 0, parseInt(h.slice(2, 4), 16) || 0, parseInt(h.slice(4, 6), 16) || 0];
  }
  function escapeHtml(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
  function log(msg, level) {
    const ts = new Date().toLocaleTimeString([], { hour12: false });
    const div = document.createElement("div");
    div.className = "log-line " + (level || "");
    div.textContent = `[${ts}] ${msg}`;
    el.logBody.appendChild(div);
    el.logBody.scrollTop = el.logBody.scrollHeight;
  }

  function getDiscreteIndex(pdef, norm) {
    const k = String(pdef.kind || "continuous").toLowerCase();
    if (k === "toggle") return norm >= 0.5 ? 1 : 0;
    if (k === "enum3") return norm < 0.25 ? 0 : norm < 0.75 ? 1 : 2;
    if (k === "enum4") return norm < 0.167 ? 0 : norm < 0.500 ? 1 : norm < 0.833 ? 2 : 3;
    return Math.round(norm);
  }
  function discreteIndexToNorm(kind, idx) {
    const k = String(kind || "continuous").toLowerCase();
    if (k === "toggle") return idx ? 1.0 : 0.0;
    if (k === "enum3") return clamp(idx, 0, 2) * 0.5;
    if (k === "enum4") return Number((clamp(idx, 0, 3) / 3.0).toFixed(4));
    return 0.0;
  }
  function formatParamValue(pdef, norm) {
    const vNorm = clamp(Number(norm) || 0, 0, 1);
    const kind = String(pdef.kind || "continuous").toLowerCase();
    const labels = Array.isArray(pdef.labels) ? pdef.labels : [];
    if (kind === "toggle" || kind === "enum3" || kind === "enum4") {
      const idx = getDiscreteIndex(pdef, vNorm);
      return labels[idx] != null ? String(labels[idx]) : String(idx);
    }
    const dmin = Number(pdef.min != null ? pdef.min : 0);
    const dmax = Number(pdef.max != null ? pdef.max : 100);
    const unit = String(pdef.unit || "");
    const val = dmin + vNorm * (dmax - dmin);
    if (unit === "%") return `${Math.round(val)}%`;
    if (unit === "dB") {
      if (dmin < 0 && dmax > 0) return `${val >= 0 ? "+" : ""}${val.toFixed(1)}dB`;
      return `${Math.round(val)}dB`;
    }
    if (unit === "st") return `${val >= 0 ? "+" : ""}${Math.round(val)}st`;
    if (unit === "Hz") {
      if (val >= 1000) return `${(val * 0.001).toFixed(1)}kHz`;
      if (dmax <= 20) return `${val.toFixed(2)}Hz`;
      return `${Math.round(val)}Hz`;
    }
    if (unit === "kHz") return `${val.toFixed(1)}kHz`;
    if (unit === "ms") {
      if (dmax <= 5) return `${val.toFixed(2)}ms`;
      if (val < 10) return `${val.toFixed(1)}ms`;
      return `${Math.round(val)}ms`;
    }
    if (unit === "bit") return `${Math.round(val)}b`;
    const span = Math.abs(dmax - dmin);
    return span <= 20 ? `${val.toFixed(1)}${unit}` : `${Math.round(val)}${unit}`;
  }

  function buildParamsForRecipe(rec) {
    const base = ENGINE_PARAMS[rec.engine] || [];
    const customLabels = Array.isArray(rec.param_labels) ? rec.param_labels : [];
    if (base.length > 0) {
      return base.map((p) => ({
        idx: p.idx,
        name: (customLabels[p.idx] && customLabels[p.idx].trim()) ? customLabels[p.idx].trim() : p.name,
        unit: p.unit || "",
        kind: p.kind || "continuous",
        min: p.min != null ? p.min : 0,
        max: p.max != null ? p.max : 100,
        labels: Array.isArray(p.labels) ? [...p.labels] : [],
      }));
    }
    const fallback = [];
    for (let i = 0; i < 12; i++) {
      if (customLabels[i]) {
        fallback.push({ idx: i, name: customLabels[i], unit: "%", kind: "continuous", min: 0, max: 100, labels: [] });
      }
    }
    return fallback;
  }

  function recipeToWireJson(r) {
    const defaults = Array.isArray(r.defaults) ? r.defaults.slice(0, 12).map((v) => Number(Number(v || 0).toFixed(4))) : [];
    while (defaults.length < 12) defaults.push(0.0);
    const param_labels = Array.isArray(r.param_labels) ? r.param_labels.slice(0, 12).map((s) => String(s || "").slice(0, 9)) : [];
    while (param_labels.length < 12) param_labels.push("");
    const led = Array.isArray(r.led) ? r.led.slice(0, 3).map((c) => clamp(Math.round(Number(c) || 0), 0, 255)) : [0, 0, 0];
    while (led.length < 3) led.push(0);
    return JSON.stringify({
      slug: String(r.slug || "").slice(0, 31),
      name: String(r.name || "").slice(0, 35),
      brand: String(r.brand || "").slice(0, 19),
      year: Number(r.year || 0),
      category: Number(r.category || 0),
      engine: String(r.engine || "tube_screamer"),
      trails: Boolean(r.trails),
      led,
      circuit_tag: String(r.circuit_tag || "").slice(0, 27),
      defaults,
      param_labels,
    });
  }

  function downloadJsonFile(filename, obj) {
    const blob = new Blob([JSON.stringify(obj, null, 2) + "\n"], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function copyTextToClipboard(text, btn) {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
      } else {
        const ta = document.createElement("textarea");
        ta.value = text;
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        ta.remove();
      }
      if (btn) {
        const old = btn.textContent;
        btn.textContent = "Copied!";
        setTimeout(() => { btn.textContent = old; }, 1200);
      }
      log("Copied flash command to clipboard.", "ok");
    } catch (err) {
      log("Clipboard copy failed: " + err.message, "err");
    }
  }

  // =========================================================================
  // Offline Demo Mode Simulator (100% V3.1 Protocol Parity)
  // =========================================================================
  function initDemoPedal() {
    state.demoMap.clear();
    state.demoLastMap.clear();
    for (const p of CATALOG_PEDALS) {
      if (STARTER_SLUGS.has(p.slug)) {
        const clone = JSON.parse(JSON.stringify(p));
        state.demoMap.set(p.slug, clone);
        state.demoLastMap.set(p.slug, [...clone.defaults]);
      }
    }
    const demoTweaks = {
      "ibanez-ts808":           { 0: 0.68, 1: 0.62, 2: 0.74, 7: 1.0 },
      "klon-centaur":           { 0: 0.34, 1: 0.62, 2: 0.78 },
      "proco-rat2":             { 0: 0.76, 1: 0.38, 2: 0.68 },
      "ehx-deluxe-memory-man":  { 0: 0.58, 1: 0.64, 2: 0.52, 3: 0.68 },
      "fender-65-twin":         { 0: 0.42, 1: 0.58, 3: 0.70, 6: 0.40 },
      "strymon-bigsky-cloud":   { 0: 0.90, 1: 0.62, 2: 0.52 },
    };
    for (const [slug, edits] of Object.entries(demoTweaks)) {
      if (state.demoLastMap.has(slug)) {
        const arr = [...state.demoLastMap.get(slug)];
        for (const [idxStr, val] of Object.entries(edits)) {
          arr[Number(idxStr)] = val;
        }
        state.demoLastMap.set(slug, arr);
      }
    }
    state.activeSlot = 0;
    const firstSlug = Array.from(state.demoMap.keys())[0] || "ibanez-ts808";
    state.demoConfig = { ...DEFAULT_CONFIG, active_slug: firstSlug, bypass: false };
    state.fw = "3.1.0";
  }

  function demoFsUsedBytes() {
    let bytes = 4096;
    for (const rec of state.demoMap.values()) {
      bytes += recipeToWireJson(rec).length + 1;
    }
    return bytes;
  }

  function handleDemoCommand(cmdLine) {
    const trimmed = cmdLine.trim();
    if (trimmed === "HELP") {
      return {
        ok: true,
        commands: [
          "HELP", "INFO", "LIST", "INSTALL <json>", "UNINSTALL <slug>",
          "EXPORT <slug>", "FACTORY-RESET", "GET-CONFIG", "SET-CONFIG <json>",
          "GET-PEDAL-STATE <slug>", "SET-PEDAL-CUSTOM <json>",
        ],
      };
    }
    if (trimmed === "INFO") {
      const pedals = Array.from(state.demoMap.values());
      const activeRec = pedals[state.activeSlot] || pedals[0] || null;
      const cats = CATEGORIES.map((c) => ({
        id: c.id,
        name: c.name,
        short: c.short,
        color: c.color,
        installed: pedals.filter((p) => p.category === c.id).length,
      }));
      return {
        ok: true,
        fw: "3.1.0",
        name: "Scentless Apprentice",
        installed: pedals.length,
        max_capacity: 160,
        fs_used_bytes: demoFsUsedBytes(),
        fs_total_bytes: 1536 * 1024,
        active_slot: state.activeSlot,
        active_slug: activeRec ? activeRec.slug : "",
        categories: cats,
        engines: EMBEDDED_CATALOG.engines,
      };
    }
    if (trimmed === "LIST") {
      const pedals = Array.from(state.demoMap.values()).map((r, idx) => {
        const cat = CAT_BY_ID.get(r.category) || CATEGORIES[0];
        return {
          slot: idx,
          slug: r.slug,
          name: r.name,
          brand: r.brand,
          year: r.year,
          category: r.category,
          category_name: cat.name,
          engine: r.engine,
          trails: Boolean(r.trails),
          led: r.led,
          circuit_tag: r.circuit_tag,
        };
      });
      return { ok: true, count: pedals.length, max: 160, active_slot: state.activeSlot, pedals };
    }
    if (trimmed.startsWith("INSTALL ")) {
      const rec = JSON.parse(trimmed.slice(8));
      if (!rec.slug || !rec.name) return { ok: false, err: "Missing slug or name" };
      const existed = state.demoMap.has(rec.slug);
      if (!existed && state.demoMap.size >= 160) return { ok: false, err: "Library full (160 models max)" };
      state.demoMap.set(rec.slug, rec);
      if (!state.demoLastMap.has(rec.slug)) {
        state.demoLastMap.set(rec.slug, [...(rec.defaults || new Array(12).fill(0))]);
      }
      const slot = Array.from(state.demoMap.keys()).indexOf(rec.slug);
      return { ok: true, slot, slug: rec.slug, name: rec.name, updated: existed, installed: state.demoMap.size };
    }
    if (trimmed.startsWith("UNINSTALL ")) {
      const slug = trimmed.slice(10).trim();
      if (state.demoMap.size <= 1) return { ok: false, err: "Cannot remove the last remaining pedal" };
      if (!state.demoMap.has(slug)) return { ok: false, err: "Pedal not found: " + slug };
      state.demoMap.delete(slug);
      state.demoLastMap.delete(slug);
      if (state.activeSlot >= state.demoMap.size) state.activeSlot = 0;
      const keys = Array.from(state.demoMap.keys());
      state.demoConfig.active_slug = keys[state.activeSlot] || "";
      return { ok: true, slug, installed: state.demoMap.size, active_slot: state.activeSlot };
    }
    if (trimmed.startsWith("EXPORT ")) {
      const slug = trimmed.slice(7).trim();
      const rec = state.demoMap.get(slug);
      if (!rec) return { ok: false, err: "Pedal not found: " + slug };
      return { ok: true, recipe: rec };
    }
    if (trimmed === "FACTORY-RESET") {
      initDemoPedal();
      return { ok: true, installed: state.demoMap.size, active_slot: 0 };
    }
    if (trimmed === "GET-CONFIG") {
      return { ok: true, ...state.demoConfig };
    }
    if (trimmed.startsWith("SET-CONFIG ")) {
      const patch = JSON.parse(trimmed.slice(11));
      const allowed = [
        "input_pad", "trails", "tuner_trigger", "hold_ms", "double_tap_ms",
        "tuner_mute", "tuner_ref_hz", "tap_tempo", "remember_last",
        "lcd_brightness", "led_brightness", "led_preset",
      ];
      for (const k of allowed) {
        if (patch[k] !== undefined) state.demoConfig[k] = patch[k];
      }
      return { ok: true, ...state.demoConfig };
    }
    if (trimmed.startsWith("GET-PEDAL-STATE ")) {
      const slug = trimmed.slice(16).trim();
      const rec = state.demoMap.get(slug);
      if (!rec) return { ok: false, err: "Pedal not found: " + slug };
      const last = state.demoLastMap.get(slug) || [...rec.defaults];
      return {
        ok: true,
        slug: rec.slug,
        name: rec.name,
        brand: rec.brand,
        year: rec.year,
        category: rec.category,
        engine: rec.engine,
        trails: Boolean(rec.trails),
        circuit_tag: rec.circuit_tag,
        led: [...rec.led],
        defaults: [...rec.defaults],
        last_params: [...last],
        params: buildParamsForRecipe(rec),
      };
    }
    if (trimmed.startsWith("SET-PEDAL-CUSTOM ")) {
      const p = JSON.parse(trimmed.slice(17));
      const rec = state.demoMap.get(p.slug);
      if (!rec) return { ok: false, err: "Pedal not found: " + p.slug };
      if (Array.isArray(p.led) && p.led.length === 3) {
        rec.led = p.led.map((c) => clamp(Math.round(Number(c) || 0), 0, 255));
      }
      if (Array.isArray(p.defaults) && p.defaults.length === 12) {
        rec.defaults = p.defaults.map((v) => Number(clamp(Number(v) || 0, 0, 1).toFixed(4)));
      }
      if (Array.isArray(p.param_labels) && p.param_labels.length === 12) {
        rec.param_labels = p.param_labels.map((s) => String(s || "").slice(0, 9));
      }
      if (Array.isArray(p.last_params) && p.last_params.length === 12) {
        state.demoLastMap.set(p.slug, p.last_params.map((v) => Number(clamp(Number(v) || 0, 0, 1).toFixed(4))));
      }
      if (p.save_last_as_default) {
        const curLast = state.demoLastMap.get(p.slug) || [...rec.defaults];
        rec.defaults = [...curLast];
      }
      if (p.reset_last) {
        state.demoLastMap.set(p.slug, [...rec.defaults]);
      }
      return { ok: true, slug: rec.slug };
    }
    return { ok: false, err: "Unknown command" };
  }

  // =========================================================================
  // Web Serial Transport (115200 baud, newline JSON)
  // =========================================================================
  async function startReadLoop() {
    const decoder = new TextDecoder();
    while (state.port && state.port.readable && state.mode === "serial") {
      try {
        state.reader = state.port.readable.getReader();
        while (true) {
          const { value, done } = await state.reader.read();
          if (done) break;
          if (value) {
            state.rxBuffer += decoder.decode(value, { stream: true });
            let nl;
            while ((nl = state.rxBuffer.indexOf("\n")) >= 0) {
              const line = state.rxBuffer.slice(0, nl).trim();
              state.rxBuffer = state.rxBuffer.slice(nl + 1);
              if (!line) continue;
              if (line.startsWith("{") && line.endsWith("}")) {
                try {
                  const obj = JSON.parse(line);
                  if (state.pendingResolve) {
                    const res = state.pendingResolve;
                    clearTimeout(state.pendingTimer);
                    state.pendingResolve = null;
                    state.pendingReject = null;
                    res(obj);
                  }
                } catch (_e) {
                  // ignore malformed lines
                }
              }
            }
          }
        }
      } catch (err) {
        if (state.mode === "serial") {
          log("USB-C read stream closed: " + err.message, "err");
        }
        break;
      } finally {
        if (state.reader) {
          try { state.reader.releaseLock(); } catch (_e) {}
          state.reader = null;
        }
      }
    }
  }

  function sendSerialCommand(cmdLine, timeoutMs) {
    const run = async () => {
      if (state.mode === "demo") {
        await new Promise((r) => setTimeout(r, 14));
        return handleDemoCommand(cmdLine);
      }
      if (state.mode !== "serial" || !state.writer) {
        throw new Error("Pedal not connected");
      }
      const enc = new TextEncoder();
      const wire = enc.encode(cmdLine.trim() + "\n");
      return await new Promise((resolve, reject) => {
        state.pendingResolve = resolve;
        state.pendingReject = reject;
        state.pendingTimer = setTimeout(() => {
          state.pendingResolve = null;
          state.pendingReject = null;
          reject(new Error(`Timeout waiting for ${cmdLine.split(" ")[0]} response`));
        }, timeoutMs || 4500);
        state.writer.write(wire).catch((err) => {
          clearTimeout(state.pendingTimer);
          state.pendingResolve = null;
          state.pendingReject = null;
          reject(err);
        });
      });
    };
    const next = state.cmdQueue.then(run, run);
    state.cmdQueue = next.catch(() => {});
    return next;
  }

  async function connectSerial() {
    if (!("serial" in navigator)) {
      el.webSerialWarn.classList.add("show");
      log("Web Serial API unavailable in this browser.", "err");
      return;
    }
    try {
      if (state.mode === "serial") {
        await disconnectAll();
        return;
      }
      const port = await navigator.serial.requestPort();
      await port.open({ baudRate: 115200 });
      state.port = port;
      state.writer = port.writable.getWriter();
      state.mode = "serial";
      startReadLoop();
      log("Connected to Scentless Apprentice V3.1 over USB-C (115200 baud).", "ok");
      await refreshFromPedal();
    } catch (err) {
      if (err && err.name === "NotFoundError") return;
      log("USB-C connect failed: " + err.message, "err");
      await disconnectAll();
    }
  }

  async function toggleDemoMode() {
    if (state.mode === "demo") {
      await disconnectAll();
      return;
    }
    if (state.mode === "serial") {
      await disconnectAll();
    }
    initDemoPedal();
    state.mode = "demo";
    log("Offline Demo Mode active — simulated V3.1 hardware loaded with 24-pedal starter pack & live config.", "info");
    await refreshFromPedal();
  }

  async function disconnectAll() {
    state.batchAbort = true;
    const prev = state.mode;
    state.mode = "disconnected";
    if (state.reader) {
      try { await state.reader.cancel(); } catch (_e) {}
      try { state.reader.releaseLock(); } catch (_e) {}
      state.reader = null;
    }
    if (state.writer) {
      try { state.writer.releaseLock(); } catch (_e) {}
      state.writer = null;
    }
    if (state.port) {
      try { await state.port.close(); } catch (_e) {}
      state.port = null;
    }
    state.installed = [];
    state.fsUsedBytes = 0;
    state.activeSlug = "";
    state.studioSlug = "";
    state.studioState = null;
    state.studioDirty = false;
    state.configDirty = false;
    if (prev !== "disconnected") log("Disconnected.", "info");
    renderAll();
  }

  async function refreshFromPedal() {
    if (state.mode === "disconnected") return;
    try {
      const info = await sendSerialCommand("INFO", 4500);
      if (info.ok) {
        state.fw = info.fw || "3.1.0";
        state.maxCapacity = info.max_capacity || 160;
        state.fsUsedBytes = info.fs_used_bytes || 0;
        state.fsTotalBytes = info.fs_total_bytes || (1536 * 1024);
        state.activeSlot = info.active_slot || 0;
        state.activeSlug = info.active_slug || "";
      }
      const list = await sendSerialCommand("LIST", 6000);
      if (list.ok) {
        state.installed = Array.isArray(list.pedals) ? list.pedals : [];
      }
      await loadGlobalConfig(true);

      if (state.installed.length > 0) {
        const stillExists = state.installed.some((p) => p.slug === state.studioSlug);
        const targetSlug = stillExists ? state.studioSlug : (state.activeSlug || state.installed[0].slug);
        await loadStudioPedalState(targetSlug, true);
      } else {
        state.studioSlug = "";
        state.studioState = null;
        state.studioDirty = false;
      }
      renderAll();
    } catch (err) {
      log("Refresh error: " + err.message, "err");
    }
  }

  // =========================================================================
  // Tab 1 Operations: Upload, Remove, Batch, Export, Import, Reset
  // =========================================================================
  async function uploadSingle(recipe, silentRefresh) {
    if (state.mode === "disconnected") {
      log("Connect your pedal or enable Offline Demo Mode first.", "err");
      return false;
    }
    try {
      const wire = recipeToWireJson(recipe);
      const res = await sendSerialCommand("INSTALL " + wire, 5000);
      if (!res.ok) {
        log(`Upload failed (${recipe.slug}): ${res.err || res.error || "error"}`, "err");
        return false;
      }
      log(`${res.updated ? "Updated" : "Uploaded"} ${recipe.name} -> slot #${res.slot}`, "ok");
      if (!silentRefresh) await refreshFromPedal();
      return true;
    } catch (err) {
      log(`Upload error (${recipe.slug}): ${err.message}`, "err");
      return false;
    }
  }

  async function removeSingle(slug, name) {
    if (state.mode === "disconnected") return;
    if (state.installed.length <= 1) {
      log("Cannot remove the last remaining pedal on Scentless Apprentice.", "err");
      return;
    }
    try {
      const res = await sendSerialCommand("UNINSTALL " + slug, 4000);
      if (!res.ok) {
        log(`Remove failed (${slug}): ${res.err || res.error || "error"}`, "err");
        return;
      }
      log(`Removed ${name || slug} from pedal memory.`, "info");
      await refreshFromPedal();
    } catch (err) {
      log(`Remove error (${slug}): ${err.message}`, "err");
    }
  }

  async function uploadBatch(recipes, label) {
    if (state.mode === "disconnected" || state.batchRunning || recipes.length === 0) return;
    state.batchRunning = true;
    state.batchAbort = false;
    el.batchProgress.classList.add("show");
    let ok = 0;
    let fail = 0;
    for (let i = 0; i < recipes.length; i++) {
      if (state.batchAbort || state.mode === "disconnected") {
        log(`Batch cancelled after ${ok}/${recipes.length} models.`, "info");
        break;
      }
      const r = recipes[i];
      const pct = Math.round(((i + 1) / recipes.length) * 100);
      el.batchText.textContent = `${label}: [${i + 1}/${recipes.length}] ${r.name}`;
      el.batchBarFill.style.width = pct + "%";
      const success = await uploadSingle(r, true);
      if (success) ok++;
      else fail++;
    }
    state.batchRunning = false;
    el.batchProgress.classList.remove("show");
    log(`Batch "${label}" complete: ${ok} uploaded, ${fail} failed.`, fail ? "err" : "ok");
    await refreshFromPedal();
  }

  async function exportInstalledSlug(slug) {
    if (state.mode === "disconnected") return;
    try {
      const res = await sendSerialCommand("EXPORT " + slug, 4000);
      if (!res.ok || !res.recipe) {
        log(`Export failed (${slug}): ${res.err || res.error || "unknown"}`, "err");
        return;
      }
      downloadJsonFile(slug + ".json", res.recipe);
      log(`Exported ${slug}.json from pedal memory.`, "ok");
    } catch (err) {
      log(`Export error (${slug}): ${err.message}`, "err");
    }
  }

  async function importJsonFiles(files) {
    if (!files || files.length === 0) return;
    if (state.mode === "disconnected") {
      log("Connect your pedal or enable Offline Demo Mode before importing .json files.", "err");
      return;
    }
    const toInstall = [];
    for (const file of files) {
      try {
        const text = await file.text();
        const parsed = JSON.parse(text);
        if (Array.isArray(parsed)) {
          for (const item of parsed) toInstall.push(item);
        } else if (parsed && Array.isArray(parsed.pedals)) {
          for (const item of parsed.pedals) toInstall.push(item);
        } else if (parsed && parsed.recipe) {
          toInstall.push(parsed.recipe);
        } else if (parsed && parsed.slug && parsed.name) {
          toInstall.push(parsed);
        } else {
          log(`Invalid pedal JSON in ${file.name} (missing slug/name).`, "err");
        }
      } catch (err) {
        log(`Failed reading ${file.name}: ${err.message}`, "err");
      }
    }
    if (toInstall.length === 1) await uploadSingle(toInstall[0], false);
    else if (toInstall.length > 1) await uploadBatch(toInstall, "Custom JSON Import");
  }

  async function factoryResetPedal() {
    if (state.mode === "disconnected") return;
    if (!window.confirm("Factory reset Scentless Apprentice on-board library? Custom models and overrides will be replaced with the factory library.")) {
      return;
    }
    try {
      const res = await sendSerialCommand("FACTORY-RESET", 15000);
      if (!res.ok) {
        log("Factory reset failed: " + (res.err || res.error || "error"), "err");
        return;
      }
      log(`Factory reset complete (${res.installed} factory models ready).`, "ok");
      await refreshFromPedal();
    } catch (err) {
      log("Factory reset error: " + err.message, "err");
    }
  }

  // =========================================================================
  // Tab 2 Operations: GET-PEDAL-STATE & SET-PEDAL-CUSTOM
  // =========================================================================
  async function loadStudioPedalState(slug, silentRender) {
    if (state.mode === "disconnected" || !slug) return;
    try {
      const res = await sendSerialCommand("GET-PEDAL-STATE " + slug, 5000);
      if (!res.ok) {
        log(`GET-PEDAL-STATE failed (${slug}): ${res.err || res.error || "error"}`, "err");
        return;
      }
      if (!Array.isArray(res.params) || res.params.length === 0) {
        res.params = buildParamsForRecipe(res);
      }
      state.studioSlug = slug;
      state.studioState = res;
      state.studioDraftLed = Array.isArray(res.led) && res.led.length === 3 ? [...res.led] : [0, 229, 255];
      state.studioDraftDefaults = Array.isArray(res.defaults) ? [...res.defaults.slice(0, 12)] : new Array(12).fill(0);
      while (state.studioDraftDefaults.length < 12) state.studioDraftDefaults.push(0);
      state.studioDraftLabels = new Array(12).fill("");
      const catRec = CATALOG_BY_SLUG.get(slug);
      if (catRec && Array.isArray(catRec.param_labels)) {
        for (let i = 0; i < 12; i++) state.studioDraftLabels[i] = catRec.param_labels[i] || "";
      }
      for (const p of res.params) {
        if (p.idx >= 0 && p.idx < 12 && p.name) {
          state.studioDraftLabels[p.idx] = String(p.name).slice(0, 9);
        }
      }
      state.studioDirty = false;
      if (!silentRender) renderStudioTab();
    } catch (err) {
      log(`GET-PEDAL-STATE error (${slug}): ${err.message}`, "err");
    }
  }

  async function saveStudioChanges() {
    if (state.mode === "disconnected" || !state.studioState) return;
    const slug = state.studioState.slug;
    const payload = {
      slug,
      led: state.studioDraftLed.map((c) => clamp(Math.round(Number(c) || 0), 0, 255)),
      defaults: state.studioDraftDefaults.map((v) => Number(clamp(Number(v) || 0, 0, 1).toFixed(4))),
      param_labels: state.studioDraftLabels.map((s) => String(s || "").slice(0, 9)),
      reset_last: false,
      save_last_as_default: false,
    };
    try {
      const res = await sendSerialCommand("SET-PEDAL-CUSTOM " + JSON.stringify(payload), 5000);
      if (!res.ok) {
        log(`Save failed (${slug}): ${res.err || res.error || "error"}`, "err");
        return;
      }
      log(`Saved custom LED & defaults for ${state.studioState.name}.`, "ok");
      state.studioDirty = false;
      await refreshFromPedal();
    } catch (err) {
      log(`Save error (${slug}): ${err.message}`, "err");
    }
  }

  async function saveLastAsNewDefault() {
    if (state.mode === "disconnected" || !state.studioState) return;
    const slug = state.studioState.slug;
    try {
      const res = await sendSerialCommand(
        "SET-PEDAL-CUSTOM " + JSON.stringify({ slug, save_last_as_default: true }),
        5000
      );
      if (!res.ok) {
        log(`Save Last->Default failed (${slug}): ${res.err || res.error || "error"}`, "err");
        return;
      }
      log(`Promoted Saved Last Settings -> New Defaults for ${state.studioState.name}.`, "ok");
      await loadStudioPedalState(slug, false);
    } catch (err) {
      log(`Save Last->Default error: ${err.message}`, "err");
    }
  }

  async function resetLastToDefault() {
    if (state.mode === "disconnected" || !state.studioState) return;
    const slug = state.studioState.slug;
    try {
      const res = await sendSerialCommand(
        "SET-PEDAL-CUSTOM " + JSON.stringify({ slug, reset_last: true }),
        5000
      );
      if (!res.ok) {
        log(`Reset Last Settings failed (${slug}): ${res.err || res.error || "error"}`, "err");
        return;
      }
      log(`Reset Saved Last Settings back to Defaults for ${state.studioState.name}.`, "ok");
      await loadStudioPedalState(slug, false);
    } catch (err) {
      log(`Reset Last Settings error: ${err.message}`, "err");
    }
  }

  async function restoreCatalogFactoryDefaults() {
    if (state.mode === "disconnected" || !state.studioState) return;
    const slug = state.studioState.slug;
    const catRec = CATALOG_BY_SLUG.get(slug);
    if (!catRec) {
      log(`No catalog factory preset found for custom pedal "${slug}".`, "err");
      return;
    }
    const payload = {
      slug,
      led: [...catRec.led],
      defaults: [...catRec.defaults],
      param_labels: [...catRec.param_labels],
      reset_last: true,
      save_last_as_default: false,
    };
    try {
      const res = await sendSerialCommand("SET-PEDAL-CUSTOM " + JSON.stringify(payload), 5000);
      if (!res.ok) {
        log(`Restore factory defaults failed (${slug}): ${res.err || res.error || "error"}`, "err");
        return;
      }
      log(`Restored catalog factory color, defaults & last settings for ${catRec.name}.`, "ok");
      await refreshFromPedal();
    } catch (err) {
      log(`Restore factory defaults error: ${err.message}`, "err");
    }
  }

  async function simulateDemoKnobTweak() {
    if (state.mode !== "demo" || !state.studioState) return;
    const slug = state.studioState.slug;
    const params = state.studioState.params || [];
    const curLast = [...(state.demoLastMap.get(slug) || state.studioState.defaults)];
    for (let i = 0; i < Math.min(3, params.length); i++) {
      const p = params[i];
      if (p.kind === "continuous") {
        curLast[p.idx] = Number(clamp((curLast[p.idx] || 0.5) + (i % 2 === 0 ? 0.16 : -0.14), 0.08, 0.94).toFixed(4));
      } else if (p.kind === "toggle") {
        curLast[p.idx] = curLast[p.idx] >= 0.5 ? 0.0 : 1.0;
      }
    }
    state.demoLastMap.set(slug, curLast);
    log(`[Demo] Simulated live on-pedal knob tweaks on ${state.studioState.name}.`, "info");
    await loadStudioPedalState(slug, false);
  }

  // =========================================================================
  // Tab 3 Operations: GET-CONFIG, SET-CONFIG, Export/Import Config Backup
  // =========================================================================
  async function loadGlobalConfig(silentRender) {
    if (state.mode === "disconnected") return;
    try {
      const res = await sendSerialCommand("GET-CONFIG", 4500);
      if (!res.ok) {
        log(`GET-CONFIG failed: ${res.err || res.error || "error"}`, "err");
        return;
      }
      const merged = { ...DEFAULT_CONFIG };
      for (const k of Object.keys(DEFAULT_CONFIG)) {
        if (res[k] !== undefined) merged[k] = res[k];
      }
      state.configRemote = { ...merged };
      state.configDraft = { ...merged };
      state.configDirty = false;
      if (merged.active_slug) state.activeSlug = merged.active_slug;
      if (!silentRender) renderAll();
    } catch (err) {
      log("GET-CONFIG error: " + err.message, "err");
    }
  }

  async function applyGlobalConfig() {
    if (state.mode === "disconnected") return;
    const payload = {
      input_pad: Number(state.configDraft.input_pad),
      trails: Boolean(state.configDraft.trails),
      tuner_trigger: String(state.configDraft.tuner_trigger),
      hold_ms: Number(state.configDraft.hold_ms),
      double_tap_ms: Number(state.configDraft.double_tap_ms),
      tuner_mute: Boolean(state.configDraft.tuner_mute),
      tuner_ref_hz: clamp(Math.round(Number(state.configDraft.tuner_ref_hz) || 440), 432, 448),
      tap_tempo: Boolean(state.configDraft.tap_tempo),
      remember_last: Boolean(state.configDraft.remember_last),
      lcd_brightness: clamp(Math.round(Number(state.configDraft.lcd_brightness) || 220), 51, 255),
      led_brightness: clamp(Math.round(Number(state.configDraft.led_brightness) || 255), 51, 255),
      led_preset: clamp(Number(state.configDraft.led_preset) || 0, 0, 7),
    };
    try {
      const res = await sendSerialCommand("SET-CONFIG " + JSON.stringify(payload), 4500);
      if (!res.ok) {
        log(`SET-CONFIG failed: ${res.err || res.error || "error"}`, "err");
        return;
      }
      const merged = { ...state.configDraft };
      for (const k of Object.keys(DEFAULT_CONFIG)) {
        if (res[k] !== undefined) merged[k] = res[k];
      }
      state.configRemote = { ...merged };
      state.configDraft = { ...merged };
      state.configDirty = false;
      log("Applied Global Device Settings to Scentless Apprentice (saved to NVS).", "ok");
      renderAll();
    } catch (err) {
      log("SET-CONFIG error: " + err.message, "err");
    }
  }

  function exportConfigBackup() {
    const backup = {
      format: "scentless-apprentice-v3.1-config",
      exported_at: new Date().toISOString(),
      fw: state.fw,
      config: {
        input_pad: state.configDraft.input_pad,
        trails: state.configDraft.trails,
        tuner_trigger: state.configDraft.tuner_trigger,
        hold_ms: state.configDraft.hold_ms,
        double_tap_ms: state.configDraft.double_tap_ms,
        tuner_mute: state.configDraft.tuner_mute,
        tuner_ref_hz: state.configDraft.tuner_ref_hz,
        tap_tempo: state.configDraft.tap_tempo,
        remember_last: state.configDraft.remember_last,
        lcd_brightness: state.configDraft.lcd_brightness,
        led_brightness: state.configDraft.led_brightness,
        led_preset: state.configDraft.led_preset,
      },
    };
    downloadJsonFile("scentless-apprentice-config-backup.json", backup);
    log("Exported full global config backup JSON.", "ok");
  }

  async function importConfigBackupFile(file) {
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      const src = (parsed && typeof parsed.config === "object") ? parsed.config : parsed;
      const allowed = [
        "input_pad", "trails", "tuner_trigger", "hold_ms", "double_tap_ms",
        "tuner_mute", "tuner_ref_hz", "tap_tempo", "remember_last",
        "lcd_brightness", "led_brightness", "led_preset",
      ];
      let found = 0;
      for (const k of allowed) {
        if (src && src[k] !== undefined) {
          state.configDraft[k] = src[k];
          found++;
        }
      }
      if (found === 0) {
        log(`No valid Scentless Apprentice config keys found in ${file.name}.`, "err");
        return;
      }
      state.configDirty = true;
      renderSettingsTab();
      renderHeaderAndGauges();
      log(`Loaded ${found} global settings from ${file.name}. Click "Apply Global Settings to Pedal" to write to device.`, "ok");
    } catch (err) {
      log(`Failed importing config backup: ${err.message}`, "err");
    }
  }

  // =========================================================================
  // Navigation & Rendering
  // =========================================================================
  function switchTab(tabName) {
    state.activeTab = tabName;
    for (const btn of el.tabBtns) {
      const isAct = btn.getAttribute("data-tab") === tabName;
      btn.classList.toggle("active", isAct);
      btn.setAttribute("aria-selected", isAct ? "true" : "false");
    }
    el.tabViewLibrary.classList.toggle("active", tabName === "library");
    el.tabViewStudio.classList.toggle("active", tabName === "studio");
    el.tabViewSettings.classList.toggle("active", tabName === "settings");

    if (tabName === "studio" && state.mode !== "disconnected" && !state.studioState && state.installed.length > 0) {
      loadStudioPedalState(state.activeSlug || state.installed[0].slug, false);
    }
  }

  function openPedalInStudio(slug) {
    switchTab("studio");
    loadStudioPedalState(slug, false);
  }

  function getFilteredCatalog() {
    const q = state.searchQuery.trim().toLowerCase();
    return CATALOG_PEDALS.filter((p) => {
      if (state.selectedCategory >= 0 && p.category !== state.selectedCategory) return false;
      if (!q) return true;
      const cat = CAT_BY_ID.get(p.category);
      return (
        p.name.toLowerCase().includes(q) ||
        p.brand.toLowerCase().includes(q) ||
        p.slug.toLowerCase().includes(q) ||
        String(p.year).includes(q) ||
        p.engine.toLowerCase().includes(q) ||
        p.circuit_tag.toLowerCase().includes(q) ||
        (cat && cat.name.toLowerCase().includes(q))
      );
    });
  }

  function renderHeaderAndGauges() {
    const connected = state.mode !== "disconnected";
    el.brandLed.className = "brand-led" + (state.mode === "serial" ? " connected" : state.mode === "demo" ? " demo" : "");
    el.statusPill.className = "status-pill" + (state.mode === "serial" ? " connected" : state.mode === "demo" ? " demo" : "");

    if (state.mode === "serial") {
      el.statusPill.textContent = `CONNECTED · USB-C 115200 · FW ${state.fw}`;
      el.btnConnect.textContent = "Disconnect USB-C";
      el.btnDemo.textContent = "Offline Demo Mode";
    } else if (state.mode === "demo") {
      el.statusPill.textContent = `DEMO MODE · SIMULATED V3.1`;
      el.btnConnect.textContent = "Connect Pedal (USB-C Web-Serial)";
      el.btnDemo.textContent = "Exit Demo Mode";
    } else {
      el.statusPill.textContent = "DISCONNECTED";
      el.btnConnect.textContent = "Connect Pedal (USB-C Web-Serial)";
      el.btnDemo.textContent = "Offline Demo Mode";
    }

    el.btnRefresh.disabled = !connected || state.batchRunning;
    el.btnUploadStarter.disabled = !connected || state.batchRunning;
    el.btnUploadCategory.disabled = !connected || state.batchRunning;
    el.btnUploadAll.disabled = !connected || state.batchRunning;
    el.btnImportJson.disabled = !connected || state.batchRunning;
    el.btnFactoryReset.disabled = !connected || state.batchRunning;

    const instCount = state.installed.length;
    const maxCap = state.maxCapacity || 160;
    const modelPct = Math.min(100, (instCount / maxCap) * 100);
    el.modelsStat.textContent = `${instCount} / ${maxCap}`;
    el.modelsBar.style.width = modelPct.toFixed(1) + "%";
    el.modelsBar.className = "bar-fill" + (modelPct > 88 ? " warn" : "");

    const usedKb = state.fsUsedBytes / 1024;
    const totalKb = Math.max(1, state.fsTotalBytes / 1024);
    const fsPct = Math.min(100, (usedKb / totalKb) * 100);
    el.fsStat.textContent = `${usedKb.toFixed(1)} / ${Math.round(totalKb).toLocaleString()} KB (${fsPct.toFixed(1)}%)`;
    el.fsBar.style.width = fsPct.toFixed(1) + "%";
    el.fsBar.className = "bar-fill fs" + (fsPct > 85 ? " warn" : "");
    el.instCountBadge.textContent = `${instCount} / ${maxCap}`;

    const activeRec = state.installed.find((p) => p.slug === state.activeSlug) || state.installed[state.activeSlot] || null;
    if (connected && activeRec) {
      const bypassed = Boolean(state.configRemote.bypass);
      const ledCol = bypassed ? "#222938" : rgbCss(activeRec.led);
      el.activeLedDot.style.background = ledCol;
      el.activeLedDot.style.boxShadow = bypassed ? "none" : `0 0 8px ${ledCol}`;
      el.activePedalLabel.textContent = activeRec.name;
      el.bypassStateBadge.textContent = bypassed ? "BYPASSED" : "ENGAGED";
      el.bypassStateBadge.style.color = bypassed ? "#9aa8c0" : "#7ef2a6";
    } else {
      el.activeLedDot.style.background = "#394457";
      el.activeLedDot.style.boxShadow = "none";
      el.activePedalLabel.textContent = "—";
      el.bypassStateBadge.textContent = "OFFLINE";
      el.bypassStateBadge.style.color = "#9aa8c0";
    }

    el.dirtyDotStudio.classList.toggle("show", state.studioDirty);
    el.dirtyDotSettings.classList.toggle("show", state.configDirty);
    el.fwDetectedBadge.textContent = connected ? `DETECTED FW: v${state.fw}` : "DETECTED FW: CONNECT PEDAL";
  }

  function renderCategoryPills() {
    const counts = new Map();
    for (const p of CATALOG_PEDALS) counts.set(p.category, (counts.get(p.category) || 0) + 1);
    const frag = document.createDocumentFragment();

    const allBtn = document.createElement("button");
    allBtn.type = "button";
    allBtn.className = "cat-pill" + (state.selectedCategory === -1 ? " active" : "");
    allBtn.style.setProperty("--pill-color", "#00e5ff");
    allBtn.innerHTML = `<span class="dot" style="background:#00e5ff"></span>All (${CATALOG_PEDALS.length})`;
    allBtn.addEventListener("click", () => {
      state.selectedCategory = -1;
      renderCategoryPills();
      renderLibraryGrid();
    });
    frag.appendChild(allBtn);

    for (const c of CATEGORIES) {
      const btn = document.createElement("button");
      btn.type = "button";
      const col = rgbCss(c.color);
      btn.className = "cat-pill" + (state.selectedCategory === c.id ? " active" : "");
      btn.style.setProperty("--pill-color", col);
      btn.innerHTML = `<span class="dot" style="background:${col};box-shadow:0 0 6px ${col}"></span>${escapeHtml(c.name)} (${counts.get(c.id) || 0})`;
      btn.addEventListener("click", () => {
        state.selectedCategory = c.id;
        renderCategoryPills();
        renderLibraryGrid();
      });
      frag.appendChild(btn);
    }
    el.catPills.innerHTML = "";
    el.catPills.appendChild(frag);
  }

  function renderLibraryGrid() {
    const filtered = getFilteredCatalog();
    const installedBySlug = new Map(state.installed.map((p) => [p.slug, p]));
    const connected = state.mode !== "disconnected";

    el.libCountBadge.textContent = `${filtered.length} / ${CATALOG_PEDALS.length}`;
    if (state.selectedCategory >= 0) {
      const c = CAT_BY_ID.get(state.selectedCategory);
      el.btnUploadCategory.textContent = `Upload ${c ? c.short : "Cat"} (${filtered.length})`;
    } else if (state.searchQuery.trim()) {
      el.btnUploadCategory.textContent = `Upload Filtered (${filtered.length})`;
    } else {
      el.btnUploadCategory.textContent = `Upload Visible (${filtered.length})`;
    }

    if (filtered.length === 0) {
      el.libraryGrid.innerHTML = `<div class="empty-state" style="grid-column:1/-1">No iconic pedals match "${escapeHtml(state.searchQuery)}".</div>`;
      return;
    }

    const frag = document.createDocumentFragment();
    for (const p of filtered) {
      const instRec = installedBySlug.get(p.slug);
      const isInst = Boolean(instRec);
      const cat = CAT_BY_ID.get(p.category) || CATEGORIES[0];
      const catCol = rgbCss(cat.color);
      const ledCol = rgbCss(isInst && instRec.led ? instRec.led : p.led);

      const card = document.createElement("article");
      card.className = "pedal-card" + (isInst ? " installed" : "");
      card.innerHTML = `
        <div class="card-top">
          <div class="pedal-title-wrap">
            <span class="pedal-led" style="background:${ledCol};box-shadow:0 0 8px ${ledCol}"></span>
            <div>
              <div class="pedal-name">${escapeHtml(p.name)}</div>
              <div class="pedal-meta">${escapeHtml(p.brand)} · ${p.year}</div>
            </div>
          </div>
        </div>
        <div class="badges-row">
          <span class="cat-tag" style="color:${catCol};background:${rgbCss(cat.color, 0.12)};border-color:${rgbCss(cat.color, 0.32)}">${escapeHtml(cat.short)}</span>
          <span class="circuit-badge">${escapeHtml(p.circuit_tag)}</span>
          ${p.trails ? '<span class="trails-badge">TRAILS</span>' : ''}
        </div>
        <div class="card-footer">
          <div>
            <button type="button" class="inspect-link" data-inspect="${escapeHtml(p.slug)}">Recipe</button>
            ${isInst ? `<button type="button" class="inspect-link" data-studio="${escapeHtml(p.slug)}" style="color:var(--cyan)">Studio &rarr;</button>` : ""}
          </div>
          ${
            isInst
              ? `<button type="button" class="btn btn-sm btn-emerald" data-remove="${escapeHtml(p.slug)}" ${!connected || state.installed.length <= 1 ? "disabled" : ""} title="Click to remove from pedal">Installed &#10003; · Remove</button>`
              : `<button type="button" class="btn btn-sm btn-primary" data-upload="${escapeHtml(p.slug)}" ${!connected ? "disabled" : ""}>+ Upload</button>`
          }
        </div>
      `;
      frag.appendChild(card);
    }
    el.libraryGrid.innerHTML = "";
    el.libraryGrid.appendChild(frag);
  }

  function renderInstalledPanel() {
    if (state.mode === "disconnected") {
      el.installedList.innerHTML = `
        <div class="empty-state">
          Connect your <strong>Scentless Apprentice V3.1</strong> via USB-C to manage installed pedals, custom LED colors, per-pedal defaults &amp; global settings.<br/><br/>
          No hardware handy? Click <strong>Offline Demo Mode</strong> in the header to test all 3 Studio Manager tabs right now.
        </div>`;
      return;
    }
    const q = state.installedFilter.trim().toLowerCase();
    const list = state.installed.filter((p) => {
      if (!q) return true;
      return (
        (p.name || "").toLowerCase().includes(q) ||
        (p.slug || "").toLowerCase().includes(q) ||
        (p.brand || "").toLowerCase().includes(q) ||
        (p.circuit_tag || "").toLowerCase().includes(q)
      );
    });

    if (list.length === 0) {
      el.installedList.innerHTML = `<div class="empty-state">No installed models match your filter.</div>`;
      return;
    }

    const groups = new Map();
    for (const p of list) {
      const cid = Number(p.category || 0);
      if (!groups.has(cid)) groups.set(cid, []);
      groups.get(cid).push(p);
    }

    const frag = document.createDocumentFragment();
    for (const cat of CATEGORIES) {
      const rows = groups.get(cat.id);
      if (!rows || rows.length === 0) continue;
      const collapsed = state.collapsedGroups.has(cat.id);
      const col = rgbCss(cat.color);

      const box = document.createElement("div");
      box.className = "cat-group";

      const head = document.createElement("div");
      head.className = "cat-group-head";
      head.innerHTML = `
        <span class="cat-group-head-left">
          <span class="dot" style="background:${col};box-shadow:0 0 6px ${col}"></span>
          <span>${escapeHtml(cat.name)}</span>
        </span>
        <span style="font-family:var(--font-mono);color:var(--text-dim)">${rows.length} ${collapsed ? "&#9656;" : "&#9662;"}</span>
      `;
      head.addEventListener("click", () => {
        if (state.collapsedGroups.has(cat.id)) state.collapsedGroups.delete(cat.id);
        else state.collapsedGroups.add(cat.id);
        renderInstalledPanel();
      });
      box.appendChild(head);

      if (!collapsed) {
        for (const p of rows) {
          const ledCol = rgbCss(p.led && (p.led[0] || p.led[1] || p.led[2]) ? p.led : cat.color);
          const row = document.createElement("div");
          row.className = "installed-row";
          row.innerHTML = `
            <div class="installed-row-main">
              <span class="slot-num">#${String(p.slot != null ? p.slot : 0).padStart(2, "0")}</span>
              <span class="dot" style="background:${ledCol};box-shadow:0 0 6px ${ledCol}"></span>
              <div class="installed-row-text">
                <div class="installed-row-name" title="${escapeHtml(p.name)}">${escapeHtml(p.name)}</div>
                <div class="installed-row-sub">${escapeHtml(p.circuit_tag || p.engine || "")}</div>
              </div>
            </div>
            <div class="row-btns">
              <button type="button" class="btn btn-xs btn-amber" data-studio="${escapeHtml(p.slug)}" title="Edit Defaults, Last Settings & LED Color">Edit</button>
              <button type="button" class="btn btn-xs" data-export="${escapeHtml(p.slug)}" title="Export recipe JSON">JSON</button>
              <button type="button" class="btn btn-xs btn-danger" data-remove="${escapeHtml(p.slug)}" data-name="${escapeHtml(p.name)}" ${state.installed.length <= 1 ? "disabled" : ""} title="Remove from pedal memory">&#10005;</button>
            </div>
          `;
          box.appendChild(row);
        }
      }
      frag.appendChild(box);
    }

    el.installedList.innerHTML = "";
    el.installedList.appendChild(frag);
  }

  // =========================================================================
  // Tab 2 Rendering: Pedal Defaults, Last Settings & Custom Colors
  // =========================================================================
  function renderStudioTab() {
    el.studioCountBadge.textContent = String(state.installed.length);
    el.btnSimKnobTweak.style.display = (state.mode === "demo" && state.studioState) ? "inline-flex" : "none";

    if (state.mode === "disconnected") {
      el.studioPedalList.innerHTML = `<div class="empty-state">Connect your pedal or enable <strong>Offline Demo Mode</strong> to edit installed pedals.</div>`;
      el.studioStatusBadge.textContent = "OFFLINE";
      el.studioInspector.innerHTML = `
        <div class="empty-state">
          Connect via USB-C or click <strong>Offline Demo Mode</strong> to customize any installed pedal's
          <strong>Activated LED Color</strong>, inspect its <strong>Saved Last Settings</strong>, and tune
          <strong>Bank 1 (Cyan) / Bank 2 (Amber) / Bank 3 (Magenta)</strong> default knob positions.
        </div>`;
      return;
    }

    const q = state.studioFilter.trim().toLowerCase();
    const list = state.installed.filter((p) => {
      if (!q) return true;
      return (
        (p.name || "").toLowerCase().includes(q) ||
        (p.slug || "").toLowerCase().includes(q) ||
        (p.brand || "").toLowerCase().includes(q) ||
        (p.category_name || "").toLowerCase().includes(q)
      );
    });

    const listFrag = document.createDocumentFragment();
    for (const p of list) {
      const cat = CAT_BY_ID.get(p.category) || CATEGORIES[0];
      const catCol = rgbCss(cat.color);
      const liveLed = (p.slug === state.studioSlug && state.studioState)
        ? state.studioDraftLed
        : (p.led && (p.led[0] || p.led[1] || p.led[2]) ? p.led : cat.color);
      const ledCol = rgbCss(liveLed);
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "studio-item" + (p.slug === state.studioSlug ? " selected" : "");
      btn.setAttribute("data-select-studio", p.slug);
      btn.innerHTML = `
        <div class="studio-item-left">
          <span class="pedal-led" style="margin-top:0;background:${ledCol};box-shadow:0 0 8px ${ledCol}"></span>
          <div style="min-width:0">
            <div class="studio-item-name">${escapeHtml(p.name)}</div>
            <div class="studio-item-meta">#${String(p.slot != null ? p.slot : 0).padStart(2, "0")} · ${escapeHtml(p.brand || "")}</div>
          </div>
        </div>
        <span class="cat-tag" style="color:${catCol};background:${rgbCss(cat.color, 0.12)};border-color:${rgbCss(cat.color, 0.30)}">${escapeHtml(cat.short)}</span>
      `;
      listFrag.appendChild(btn);
    }
    el.studioPedalList.innerHTML = "";
    if (list.length === 0) {
      el.studioPedalList.innerHTML = `<div class="empty-state">No installed pedals match filter.</div>`;
    } else {
      el.studioPedalList.appendChild(listFrag);
    }

    const st = state.studioState;
    if (!st) {
      el.studioStatusBadge.textContent = "SELECT A PEDAL";
      el.studioInspector.innerHTML = `<div class="empty-state">Click any installed pedal on the left to inspect &amp; edit its custom LED color, defaults, and saved last settings.</div>`;
      return;
    }

    el.studioStatusBadge.textContent = state.studioDirty ? "UNSAVED CHANGES" : "SYNCED WITH PEDAL";
    el.studioStatusBadge.style.color = state.studioDirty ? "#ffd475" : "#7ef2a6";

    const cat = CAT_BY_ID.get(st.category) || CATEGORIES[0];
    const catCol = rgbCss(cat.color);
    const ledRgb = state.studioDraftLed;
    const ledCss = rgbCss(ledRgb);
    const ledHex = rgbToHex(ledRgb);
    const hasFactory = CATALOG_BY_SLUG.has(st.slug);
    const lastArr = Array.isArray(st.last_params) ? st.last_params : st.defaults;

    const swatchesHtml = STAGE_SWATCHES.map((sw, i) => {
      const c = rgbCss(sw.rgb);
      return `<button type="button" class="swatch-btn" data-led-swatch="${i}"><span class="dot" style="background:${c};box-shadow:0 0 6px ${c}"></span>${escapeHtml(sw.name)}</button>`;
    }).join("");

    const bankDefs = [
      { bank: 0, title: "BANK 1 — PRIMARY CONTROLS (CYAN)", accent: "#00e5ff" },
      { bank: 1, title: "BANK 2 — SECONDARY SHAPING (AMBER)", accent: "#ffb000" },
      { bank: 2, title: "BANK 3 — DEEP / UTILITY (MAGENTA)", accent: "#ff28c8" },
    ];
    let banksHtml = "";
    for (const bd of bankDefs) {
      const bankParams = (st.params || []).filter((p) => p.idx >= bd.bank * 4 && p.idx < (bd.bank + 1) * 4);
      if (bankParams.length === 0) continue;

      let rowsHtml = "";
      for (const p of bankParams) {
        const idx = p.idx;
        const knobNum = (idx % 4) + 1;
        const defNorm = clamp(Number(state.studioDraftDefaults[idx] || 0), 0, 1);
        const lastNorm = clamp(Number(lastArr[idx] != null ? lastArr[idx] : defNorm), 0, 1);
        const defFmt = formatParamValue(p, defNorm);
        const lastFmt = formatParamValue(p, lastNorm);
        const isDiff = Math.abs(defNorm - lastNorm) > 0.015;
        const lblVal = state.studioDraftLabels[idx] || p.name || "";

        let controlHtml = "";
        const kind = String(p.kind || "continuous").toLowerCase();
        if (kind === "toggle" || kind === "enum3" || kind === "enum4") {
          const count = kind === "toggle" ? 2 : kind === "enum3" ? 3 : 4;
          const activeDiscrete = getDiscreteIndex(p, defNorm);
          let btns = "";
          for (let d = 0; d < count; d++) {
            const dLbl = (p.labels && p.labels[d]) ? p.labels[d] : String(d);
            btns += `<button type="button" class="seg-btn ${d === activeDiscrete ? "active" : ""}" data-param-enum="${idx}" data-enum-kind="${kind}" data-enum-val="${d}">${escapeHtml(dLbl)}</button>`;
          }
          controlHtml = `
            <div class="default-ctrl">
              <div class="ctrl-top">
                <span>DEFAULT (${kind.toUpperCase()})</span>
                <span class="ctrl-val" id="defReadout_${idx}">${escapeHtml(defFmt)}</span>
              </div>
              <div class="seg-group">${btns}</div>
            </div>`;
        } else {
          const sliderInt = Math.round(defNorm * 1000);
          controlHtml = `
            <div class="default-ctrl">
              <div class="ctrl-top">
                <span>DEFAULT${p.unit ? " (" + escapeHtml(p.unit) + ")" : ""}</span>
                <span class="ctrl-val" id="defReadout_${idx}">${escapeHtml(defFmt)}</span>
              </div>
              <input type="range" class="studio-slider" min="0" max="1000" step="1" value="${sliderInt}" data-param-slider="${idx}" />
            </div>`;
        }

        rowsHtml += `
          <div class="param-row">
            <div class="param-id">
              <span class="knob-pill">P${knobNum}</span>
              <div>
                <input type="text" class="param-label-input" maxlength="9" value="${escapeHtml(lblVal)}" data-param-label="${idx}" title="Custom LCD knob label (max 9 chars)" />
                <div class="param-kind-sub">idx ${idx} · ${escapeHtml(p.unit || kind)}</div>
              </div>
            </div>
            ${controlHtml}
            <div class="last-box ${isDiff ? "diff" : ""}">
              <div class="last-head">
                <span>SAVED LAST</span>
                <span class="diff-pill ${isDiff ? "changed" : "synced"}">${isDiff ? "CHANGED" : "SYNCED"}</span>
              </div>
              <div class="last-val-row">
                <span class="last-val-text">${escapeHtml(lastFmt)}</span>
                ${isDiff ? `<button type="button" class="btn btn-xs btn-amber" data-copy-last="${idx}" title="Copy Saved Last value into Default">&larr; Use Last</button>` : `<span style="font-size:10px;color:var(--text-muted);font-family:var(--font-mono)">matches</span>`}
              </div>
              <div class="mini-meter"><div class="mini-meter-fill" style="width:${Math.round(lastNorm * 100)}%"></div></div>
            </div>
          </div>
        `;
      }

      banksHtml += `
        <div class="bank-section" style="--bank-accent:${bd.accent}">
          <div class="bank-head">
            <span>${bd.title}</span>
            <span>${bankParams.length} ACTIVE KNOB${bankParams.length === 1 ? "" : "S"}</span>
          </div>
          <div class="param-list">${rowsHtml}</div>
        </div>
      `;
    }

    el.studioInspector.innerHTML = `
      <div class="inspector-hero">
        <div>
          <h3 class="inspector-title">${escapeHtml(st.name)}</h3>
          <div class="inspector-sub">${escapeHtml(st.brand || "")} (${st.year || ""}) · DSP Engine: <code>${escapeHtml(st.engine)}</code> · ${escapeHtml(st.circuit_tag || "")}</div>
          <div class="badges-row" style="margin-top:8px;">
            <span class="cat-tag" style="color:${catCol};background:${rgbCss(cat.color, 0.12)};border-color:${rgbCss(cat.color, 0.32)}">${escapeHtml(cat.name)}</span>
            <span class="circuit-badge">slug: ${escapeHtml(st.slug)}</span>
            ${st.trails ? '<span class="trails-badge">TRAILS READY</span>' : ""}
          </div>
        </div>
        <div class="action-bar">
          <button id="btnStudioSave" type="button" class="btn btn-primary">Save Changes to Pedal</button>
          <button id="btnStudioPromoteLast" type="button" class="btn btn-amber">Save Last Settings as New Default</button>
          <button id="btnStudioResetLast" type="button" class="btn">Reset Last Settings to Default</button>
          <button id="btnStudioFactory" type="button" class="btn btn-danger" ${hasFactory ? "" : "disabled"}>Restore Catalog Factory Defaults</button>
        </div>
      </div>

      <div class="led-studio-card">
        <div class="led-bezel">
          <div id="ledPreviewOrb" class="led-orb" style="background:${ledCss};box-shadow:0 0 22px ${ledCss}, inset 0 0 8px rgba(255,255,255,0.45)"></div>
        </div>
        <div class="led-controls">
          <div class="led-picker-row">
            <strong style="font-size:12.5px;letter-spacing:0.04em;text-transform:uppercase;">Custom Activated LED Color</strong>
            <input id="ledColorPicker" class="color-input" type="color" value="${ledHex.toLowerCase()}" />
            <div class="rgb-fields">
              <label class="rgb-field">R<input id="ledR" type="number" min="0" max="255" value="${ledRgb[0]}" /></label>
              <label class="rgb-field">G<input id="ledG" type="number" min="0" max="255" value="${ledRgb[1]}" /></label>
              <label class="rgb-field">B<input id="ledB" type="number" min="0" max="255" value="${ledRgb[2]}" /></label>
            </div>
            <span id="ledHexReadout" class="hex-readout">${ledHex} · rgb(${ledRgb.join(", ")})</span>
            <button id="btnLedFactory" type="button" class="btn btn-sm" ${hasFactory ? "" : "disabled"}>Reset to Factory Color</button>
          </div>
          <div class="swatch-row">${swatchesHtml}</div>
        </div>
      </div>

      ${banksHtml || '<div class="empty-state">No active parameters exposed for this engine.</div>'}
    `;

    document.getElementById("btnStudioSave").addEventListener("click", saveStudioChanges);
    document.getElementById("btnStudioPromoteLast").addEventListener("click", saveLastAsNewDefault);
    document.getElementById("btnStudioResetLast").addEventListener("click", resetLastToDefault);
    document.getElementById("btnStudioFactory").addEventListener("click", restoreCatalogFactoryDefaults);

    const updateLedUi = (rgb) => {
      state.studioDraftLed = rgb.map((c) => clamp(Math.round(Number(c) || 0), 0, 255));
      state.studioDirty = true;
      const css = rgbCss(state.studioDraftLed);
      const hx = rgbToHex(state.studioDraftLed);
      const orb = document.getElementById("ledPreviewOrb");
      if (orb) {
        orb.style.background = css;
        orb.style.boxShadow = `0 0 22px ${css}, inset 0 0 8px rgba(255,255,255,0.45)`;
      }
      const pkr = document.getElementById("ledColorPicker");
      if (pkr) pkr.value = hx.toLowerCase();
      document.getElementById("ledR").value = state.studioDraftLed[0];
      document.getElementById("ledG").value = state.studioDraftLed[1];
      document.getElementById("ledB").value = state.studioDraftLed[2];
      document.getElementById("ledHexReadout").textContent = `${hx} · rgb(${state.studioDraftLed.join(", ")})`;
      el.studioStatusBadge.textContent = "UNSAVED CHANGES";
      el.studioStatusBadge.style.color = "#ffd475";
      el.dirtyDotStudio.classList.add("show");
    };

    document.getElementById("ledColorPicker").addEventListener("input", (ev) => {
      updateLedUi(hexToRgb(ev.target.value));
    });
    for (const [id, ch] of [["ledR", 0], ["ledG", 1], ["ledB", 2]]) {
      document.getElementById(id).addEventListener("input", (ev) => {
        const next = [...state.studioDraftLed];
        next[ch] = clamp(parseInt(ev.target.value, 10) || 0, 0, 255);
        updateLedUi(next);
      });
    }
    document.getElementById("btnLedFactory").addEventListener("click", () => {
      const catRec = CATALOG_BY_SLUG.get(st.slug);
      if (catRec) updateLedUi([...catRec.led]);
    });
    el.studioInspector.querySelectorAll("[data-led-swatch]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sw = STAGE_SWATCHES[Number(btn.getAttribute("data-led-swatch"))];
        if (sw) updateLedUi([...sw.rgb]);
      });
    });

    const pByIdx = new Map((st.params || []).map((p) => [p.idx, p]));
    el.studioInspector.querySelectorAll("[data-param-slider]").forEach((inp) => {
      inp.addEventListener("input", () => {
        const idx = Number(inp.getAttribute("data-param-slider"));
        const norm = Number((Number(inp.value) / 1000).toFixed(4));
        state.studioDraftDefaults[idx] = norm;
        state.studioDirty = true;
        const pdef = pByIdx.get(idx);
        const ro = document.getElementById("defReadout_" + idx);
        if (ro && pdef) ro.textContent = formatParamValue(pdef, norm);
        el.studioStatusBadge.textContent = "UNSAVED CHANGES";
        el.studioStatusBadge.style.color = "#ffd475";
        el.dirtyDotStudio.classList.add("show");
      });
    });
    el.studioInspector.querySelectorAll("[data-param-enum]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = Number(btn.getAttribute("data-param-enum"));
        const kind = btn.getAttribute("data-enum-kind");
        const val = Number(btn.getAttribute("data-enum-val"));
        state.studioDraftDefaults[idx] = discreteIndexToNorm(kind, val);
        state.studioDirty = true;
        renderStudioTab();
        el.dirtyDotStudio.classList.add("show");
      });
    });
    el.studioInspector.querySelectorAll("[data-param-label]").forEach((inp) => {
      inp.addEventListener("input", () => {
        const idx = Number(inp.getAttribute("data-param-label"));
        state.studioDraftLabels[idx] = inp.value.slice(0, 9);
        state.studioDirty = true;
        el.studioStatusBadge.textContent = "UNSAVED CHANGES";
        el.studioStatusBadge.style.color = "#ffd475";
        el.dirtyDotStudio.classList.add("show");
      });
    });
    el.studioInspector.querySelectorAll("[data-copy-last]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = Number(btn.getAttribute("data-copy-last"));
        state.studioDraftDefaults[idx] = clamp(Number(lastArr[idx] || 0), 0, 1);
        state.studioDirty = true;
        renderStudioTab();
        el.dirtyDotStudio.classList.add("show");
      });
    });
  }

  // =========================================================================
  // Tab 3 Rendering: Global Device Settings & Firmware
  // =========================================================================
  function renderSettingsTab() {
    const cfg = state.configDraft;
    const connected = state.mode !== "disconnected";

    const trigMap = { hold: "HOLD FOOTSWITCH", double_tap: "QUICK DOUBLE-TAP (2xTAP)", off: "OFF" };
    el.cfgValTunerTrigger.textContent = trigMap[cfg.tuner_trigger] || String(cfg.tuner_trigger).toUpperCase();
    el.segTunerTrigger.querySelectorAll("[data-tuner-trigger]").forEach((b) => {
      b.classList.toggle("active", b.getAttribute("data-tuner-trigger") === cfg.tuner_trigger);
    });

    el.cfgValHoldMs.textContent = `${cfg.hold_ms} ms`;
    el.segHoldMs.querySelectorAll("[data-hold-ms]").forEach((b) => {
      b.classList.toggle("active", Number(b.getAttribute("data-hold-ms")) === Number(cfg.hold_ms));
    });

    el.cfgValDoubleTapMs.textContent = `${cfg.double_tap_ms} ms`;
    el.segDoubleTapMs.querySelectorAll("[data-dtap-ms]").forEach((b) => {
      b.classList.toggle("active", Number(b.getAttribute("data-dtap-ms")) === Number(cfg.double_tap_ms));
    });

    el.cfgValTunerMute.textContent = cfg.tuner_mute ? "MUTED (SILENT)" : "THRU";
    el.segTunerMute.querySelectorAll("[data-tuner-mute]").forEach((b) => {
      b.classList.toggle("active", (b.getAttribute("data-tuner-mute") === "true") === Boolean(cfg.tuner_mute));
    });

    el.rngTunerRef.value = String(clamp(Number(cfg.tuner_ref_hz) || 440, 432, 448));
    el.cfgValTunerRef.textContent = `${el.rngTunerRef.value} Hz`;

    el.cfgValTapTempo.textContent = cfg.tap_tempo ? "ON" : "OFF";
    el.segTapTempo.querySelectorAll("[data-tap-tempo]").forEach((b) => {
      b.classList.toggle("active", (b.getAttribute("data-tap-tempo") === "true") === Boolean(cfg.tap_tempo));
    });

    const padIdx = clamp(Number(cfg.input_pad) || 0, 0, 4);
    el.selInputPad.value = String(padIdx);
    el.cfgValInputPad.textContent = INPUT_PAD_LABELS[padIdx];

    el.cfgValTrails.textContent = cfg.trails ? "ON" : "OFF";
    el.segTrails.querySelectorAll("[data-trails]").forEach((b) => {
      b.classList.toggle("active", (b.getAttribute("data-trails") === "true") === Boolean(cfg.trails));
    });

    el.cfgValRememberLast.textContent = cfg.remember_last ? "ON" : "OFF";
    el.segRememberLast.querySelectorAll("[data-remember-last]").forEach((b) => {
      b.classList.toggle("active", (b.getAttribute("data-remember-last") === "true") === Boolean(cfg.remember_last));
    });

    const lcdPct = clamp(Math.round((Number(cfg.lcd_brightness || 220) / 255) * 100), 20, 100);
    el.rngLcdBright.value = String(lcdPct);
    el.cfgValLcdBright.textContent = `${lcdPct}% (${Math.round(lcdPct * 2.55)}/255)`;

    const ledPct = clamp(Math.round((Number(cfg.led_brightness || 255) / 255) * 100), 20, 100);
    el.rngLedBright.value = String(ledPct);
    el.cfgValLedBright.textContent = `${ledPct}% (${Math.round(ledPct * 2.55)}/255)`;

    const activePreset = GLOBAL_LED_PRESETS.find((x) => x.id === Number(cfg.led_preset)) || GLOBAL_LED_PRESETS[0];
    el.cfgValLedPreset.textContent = activePreset.name;

    const pFrag = document.createDocumentFragment();
    for (const pr of GLOBAL_LED_PRESETS) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "preset-btn" + (pr.id === activePreset.id ? " active" : "");
      const col = rgbCss(pr.rgb);
      const dotStyle = pr.auto
        ? "background:conic-gradient(#00e5ff,#28eb6e,#ffb000,#ff28c8,#00e5ff)"
        : `background:${col};box-shadow:0 0 6px ${col}`;
      btn.innerHTML = `<span class="dot" style="${dotStyle}"></span><span>${escapeHtml(pr.name)}</span>`;
      btn.addEventListener("click", () => {
        state.configDraft.led_preset = pr.id;
        state.configDirty = true;
        renderSettingsTab();
        renderHeaderAndGauges();
      });
      pFrag.appendChild(btn);
    }
    el.ledPresetGrid.innerHTML = "";
    el.ledPresetGrid.appendChild(pFrag);

    el.btnApplyConfig.disabled = !connected;
    el.btnReloadConfig.disabled = !connected;
    if (!connected) {
      el.cfgDirtyBadge.textContent = "OFFLINE — CONNECT OR ENABLE DEMO";
      el.cfgDirtyBadge.style.color = "#9aa8c0";
    } else if (state.configDirty) {
      el.cfgDirtyBadge.textContent = "UNAPPLIED CHANGES";
      el.cfgDirtyBadge.style.color = "#ffd475";
    } else {
      el.cfgDirtyBadge.textContent = "SYNCED WITH PEDAL";
      el.cfgDirtyBadge.style.color = "#7ef2a6";
    }
  }

  // =========================================================================
  // Recipe Inspection Modal (Tab 1)
  // =========================================================================
  function openRecipeModal(slug) {
    const p = CATALOG_BY_SLUG.get(slug);
    if (!p) return;
    state.modalPedal = p;
    const cat = CAT_BY_ID.get(p.category) || CATEGORIES[0];
    const isInst = state.installed.some((x) => x.slug === p.slug);
    const paramDefs = buildParamsForRecipe(p);
    const pByIdx = new Map(paramDefs.map((d) => [d.idx, d]));

    el.modalTitle.textContent = p.name;
    el.modalSubtitle.textContent = `${p.brand} (${p.year}) · ${cat.name} · DSP Engine: ${p.engine} · ${p.circuit_tag}`;

    const bankMeta = [
      { name: "Bank 1 · Cyan", color: "#00e5ff" },
      { name: "Bank 2 · Amber", color: "#ffb000" },
      { name: "Bank 3 · Magenta", color: "#ff28c8" },
    ];
    let banksHtml = "";
    for (let b = 0; b < 3; b++) {
      let cells = "";
      let anyUsed = false;
      for (let k = 0; k < 4; k++) {
        const idx = b * 4 + k;
        const pdef = pByIdx.get(idx);
        const lbl = p.param_labels[idx] || (pdef ? pdef.name : "");
        const val = p.defaults[idx];
        if (lbl) anyUsed = true;
        const formatted = pdef ? formatParamValue(pdef, val) : `${Math.round(val * 100)}%`;
        cells += `
          <div class="knob-cell" style="opacity:${lbl ? 1 : 0.35}">
            <div class="knob-cell-bank" style="color:${bankMeta[b].color}">P${k + 1}</div>
            <div class="knob-cell-lbl">${escapeHtml(lbl || "—")}</div>
            <div class="knob-cell-val">${lbl ? escapeHtml(formatted) : "unused"}</div>
          </div>
        `;
      }
      if (anyUsed) {
        banksHtml += `
          <div>
            <div style="font-size:11px;font-family:var(--font-mono);color:${bankMeta[b].color};margin-bottom:6px;">${bankMeta[b].name}</div>
            <div class="bank-grid">${cells}</div>
          </div>
        `;
      }
    }

    el.modalBody.innerHTML = `
      <div class="badges-row">
        <span class="circuit-badge">slug: ${escapeHtml(p.slug)}</span>
        <span class="circuit-badge">engine: ${escapeHtml(p.engine)}</span>
        <span class="circuit-badge">LED RGB: [${p.led.join(", ")}]</span>
        <span class="circuit-badge">trails: ${p.trails ? "ON" : "OFF"}</span>
      </div>
      <div style="font-size:12px;color:var(--text-dim);">Calibrated factory knob defaults loaded onto P1–P4 (3 virtual banks):</div>
      ${banksHtml}
    `;

    el.btnModalStudio.style.display = (isInst && state.mode !== "disconnected") ? "inline-flex" : "none";
    el.btnModalAction.disabled = state.mode === "disconnected" || (isInst && state.installed.length <= 1);
    el.btnModalAction.textContent = isInst ? "Remove from Pedal" : "Upload to Pedal";
    el.btnModalAction.className = "btn btn-sm " + (isInst ? "btn-danger" : "btn-primary");
    el.recipeModal.classList.add("open");
  }

  function closeRecipeModal() {
    el.recipeModal.classList.remove("open");
    state.modalPedal = null;
  }

  function renderAll() {
    renderHeaderAndGauges();
    renderCategoryPills();
    renderLibraryGrid();
    renderInstalledPanel();
    renderStudioTab();
    renderSettingsTab();
  }

  // =========================================================================
  // Event Listeners
  // =========================================================================
  el.btnConnect.addEventListener("click", connectSerial);
  el.btnDemo.addEventListener("click", toggleDemoMode);
  el.btnRefresh.addEventListener("click", refreshFromPedal);
  el.btnDismissWarn.addEventListener("click", () => el.webSerialWarn.classList.remove("show"));
  el.btnCancelBatch.addEventListener("click", () => { state.batchAbort = true; });
  el.btnClearLog.addEventListener("click", () => { el.logBody.innerHTML = ""; });

  el.tabBtns.forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.getAttribute("data-tab")));
  });

  el.searchInput.addEventListener("input", () => {
    state.searchQuery = el.searchInput.value;
    renderLibraryGrid();
  });
  el.btnClearSearch.addEventListener("click", () => {
    state.searchQuery = "";
    state.selectedCategory = -1;
    el.searchInput.value = "";
    renderCategoryPills();
    renderLibraryGrid();
  });
  el.installedSearch.addEventListener("input", () => {
    state.installedFilter = el.installedSearch.value;
    renderInstalledPanel();
  });
  el.btnUploadStarter.addEventListener("click", () => {
    uploadBatch(CATALOG_PEDALS.filter((p) => STARTER_SLUGS.has(p.slug)), "Curated Starter Pack");
  });
  el.btnUploadCategory.addEventListener("click", () => {
    const list = getFilteredCatalog();
    const label = state.selectedCategory >= 0 ? (CAT_BY_ID.get(state.selectedCategory) || { name: "Category" }).name : "Filtered Models";
    uploadBatch(list, label);
  });
  el.btnUploadAll.addEventListener("click", () => {
    if (window.confirm(`Upload all ${CATALOG_PEDALS.length} iconic pedal models to Scentless Apprentice LittleFS memory?`)) {
      uploadBatch(CATALOG_PEDALS, "Full Factory Library");
    }
  });
  el.btnImportJson.addEventListener("click", () => el.fileImportInput.click());
  el.fileImportInput.addEventListener("change", (ev) => {
    importJsonFiles(ev.target.files);
    ev.target.value = "";
  });
  el.btnFactoryReset.addEventListener("click", factoryResetPedal);

  el.dropzone.addEventListener("dragover", (ev) => {
    ev.preventDefault();
    el.dropzone.classList.add("dragover");
  });
  el.dropzone.addEventListener("dragleave", () => el.dropzone.classList.remove("dragover"));
  el.dropzone.addEventListener("drop", (ev) => {
    ev.preventDefault();
    el.dropzone.classList.remove("dragover");
    importJsonFiles(ev.dataTransfer.files);
  });

  el.libraryGrid.addEventListener("click", (ev) => {
    const upBtn = ev.target.closest("[data-upload]");
    if (upBtn) {
      const p = CATALOG_BY_SLUG.get(upBtn.getAttribute("data-upload"));
      if (p) uploadSingle(p, false);
      return;
    }
    const rmBtn = ev.target.closest("[data-remove]");
    if (rmBtn) {
      const slug = rmBtn.getAttribute("data-remove");
      const p = CATALOG_BY_SLUG.get(slug);
      removeSingle(slug, p ? p.name : slug);
      return;
    }
    const stBtn = ev.target.closest("[data-studio]");
    if (stBtn) {
      openPedalInStudio(stBtn.getAttribute("data-studio"));
      return;
    }
    const insBtn = ev.target.closest("[data-inspect]");
    if (insBtn) openRecipeModal(insBtn.getAttribute("data-inspect"));
  });

  el.installedList.addEventListener("click", (ev) => {
    const stBtn = ev.target.closest("[data-studio]");
    if (stBtn) {
      openPedalInStudio(stBtn.getAttribute("data-studio"));
      return;
    }
    const expBtn = ev.target.closest("[data-export]");
    if (expBtn) {
      exportInstalledSlug(expBtn.getAttribute("data-export"));
      return;
    }
    const rmBtn = ev.target.closest("[data-remove]");
    if (rmBtn) {
      removeSingle(rmBtn.getAttribute("data-remove"), rmBtn.getAttribute("data-name"));
    }
  });

  el.studioSearch.addEventListener("input", () => {
    state.studioFilter = el.studioSearch.value;
    renderStudioTab();
  });
  el.studioPedalList.addEventListener("click", (ev) => {
    const item = ev.target.closest("[data-select-studio]");
    if (item) loadStudioPedalState(item.getAttribute("data-select-studio"), false);
  });
  el.btnSimKnobTweak.addEventListener("click", simulateDemoKnobTweak);

  function markConfigDirty() {
    state.configDirty = true;
    renderSettingsTab();
    renderHeaderAndGauges();
  }
  el.segTunerTrigger.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-tuner-trigger]");
    if (!b) return;
    state.configDraft.tuner_trigger = b.getAttribute("data-tuner-trigger");
    markConfigDirty();
  });
  el.segHoldMs.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-hold-ms]");
    if (!b) return;
    state.configDraft.hold_ms = Number(b.getAttribute("data-hold-ms"));
    markConfigDirty();
  });
  el.segDoubleTapMs.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-dtap-ms]");
    if (!b) return;
    state.configDraft.double_tap_ms = Number(b.getAttribute("data-dtap-ms"));
    markConfigDirty();
  });
  el.segTunerMute.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-tuner-mute]");
    if (!b) return;
    state.configDraft.tuner_mute = b.getAttribute("data-tuner-mute") === "true";
    markConfigDirty();
  });
  el.rngTunerRef.addEventListener("input", () => {
    state.configDraft.tuner_ref_hz = Number(el.rngTunerRef.value);
    markConfigDirty();
  });
  el.btnResetA4.addEventListener("click", () => {
    state.configDraft.tuner_ref_hz = 440;
    markConfigDirty();
  });
  el.segTapTempo.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-tap-tempo]");
    if (!b) return;
    state.configDraft.tap_tempo = b.getAttribute("data-tap-tempo") === "true";
    markConfigDirty();
  });
  el.selInputPad.addEventListener("change", () => {
    state.configDraft.input_pad = Number(el.selInputPad.value);
    markConfigDirty();
  });
  el.segTrails.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-trails]");
    if (!b) return;
    state.configDraft.trails = b.getAttribute("data-trails") === "true";
    markConfigDirty();
  });
  el.segRememberLast.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-remember-last]");
    if (!b) return;
    state.configDraft.remember_last = b.getAttribute("data-remember-last") === "true";
    markConfigDirty();
  });
  el.rngLcdBright.addEventListener("input", () => {
    const pct = clamp(Number(el.rngLcdBright.value), 20, 100);
    state.configDraft.lcd_brightness = clamp(Math.round((pct / 100) * 255), 51, 255);
    markConfigDirty();
  });
  el.rngLedBright.addEventListener("input", () => {
    const pct = clamp(Number(el.rngLedBright.value), 20, 100);
    state.configDraft.led_brightness = clamp(Math.round((pct / 100) * 255), 51, 255);
    markConfigDirty();
  });

  el.btnApplyConfig.addEventListener("click", applyGlobalConfig);
  el.btnReloadConfig.addEventListener("click", () => loadGlobalConfig(false));
  el.btnExportConfig.addEventListener("click", exportConfigBackup);
  el.btnImportConfig.addEventListener("click", () => el.fileImportConfig.click());
  el.fileImportConfig.addEventListener("change", (ev) => {
    if (ev.target.files && ev.target.files[0]) importConfigBackupFile(ev.target.files[0]);
    ev.target.value = "";
  });

  document.querySelectorAll("[data-copy]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = document.getElementById(btn.getAttribute("data-copy"));
      if (target) copyTextToClipboard(target.textContent, btn);
    });
  });

  el.btnCloseModal.addEventListener("click", closeRecipeModal);
  el.recipeModal.addEventListener("click", (ev) => {
    if (ev.target === el.recipeModal) closeRecipeModal();
  });
  el.btnModalDownload.addEventListener("click", () => {
    if (state.modalPedal) downloadJsonFile(state.modalPedal.slug + ".json", state.modalPedal);
  });
  el.btnModalStudio.addEventListener("click", () => {
    if (!state.modalPedal) return;
    const slug = state.modalPedal.slug;
    closeRecipeModal();
    openPedalInStudio(slug);
  });
  el.btnModalAction.addEventListener("click", async () => {
    if (!state.modalPedal) return;
    const p = state.modalPedal;
    const isInst = state.installed.some((x) => x.slug === p.slug);
    closeRecipeModal();
    if (isInst) await removeSingle(p.slug, p.name);
    else await uploadSingle(p, false);
  });

  if (!("serial" in navigator)) {
    el.webSerialWarn.classList.add("show");
  }
  log(`Scentless Apprentice V3.1 Studio Manager ready — ${CATALOG_PEDALS.length} iconic pedals across ${CATEGORIES.length} categories & ${EMBEDDED_CATALOG.engines.length} DSP engines.`, "info");
  renderAll();
})();
</script>
</body>
</html>
"""


def render_pedal_manager_html(
    catalog_obj: Dict[str, Any],
    engine_params: Dict[str, List[Dict[str, Any]]],
) -> str:
    embedded_catalog = json.dumps(catalog_obj, separators=(",", ":"), ensure_ascii=True).replace("</", "<\\/")
    embedded_params = json.dumps(engine_params, separators=(",", ":"), ensure_ascii=True).replace("</", "<\\/")
    html = PEDAL_MANAGER_HTML_TEMPLATE.replace("__EMBEDDED_CATALOG_JSON__", embedded_catalog)
    html = html.replace("__EMBEDDED_ENGINE_PARAMS_JSON__", embedded_params)
    return html


def main() -> int:
    pedals = build_pedals()
    stats = validate_pedals(pedals)
    engine_params = extract_engine_param_defs()

    # Ensure output directories exist and remove stale files / legacy firmware/data/pedals/ subfolder
    LIBRARY_PEDALS_DIR.mkdir(parents=True, exist_ok=True)
    FIRMWARE_DATA_DIR.mkdir(parents=True, exist_ok=True)
    PEDAL_MANAGER_HTML_PATH.parent.mkdir(parents=True, exist_ok=True)

    for old in LIBRARY_PEDALS_DIR.glob("*.json"):
        old.unlink()
    if LEGACY_FIRMWARE_DATA_PEDALS_DIR.exists():
        shutil.rmtree(LEGACY_FIRMWARE_DATA_PEDALS_DIR)

    # Write pretty JSON in library/pedals/ for human inspection
    for p in pedals:
        pretty_json = json.dumps(p, indent=2, ensure_ascii=True) + "\n"
        (LIBRARY_PEDALS_DIR / f"{p['slug']}.json").write_text(pretty_json, encoding="utf-8")

    # Write single compact NDJSON file firmware/data/pedals.jsonl (sorted by slug, ~48.9 KB)
    jsonl_lines = [
        json.dumps(p, separators=(",", ":"), ensure_ascii=True)
        for p in sorted(pedals, key=lambda x: x["slug"])
    ]
    jsonl_payload = "\n".join(jsonl_lines) + "\n"
    FIRMWARE_PEDALS_JSONL_PATH.write_text(jsonl_payload, encoding="utf-8")
    total_fs_bytes = len(jsonl_payload.encode("utf-8"))

    assert total_fs_bytes < 900 * 1024, f"LittleFS JSONL payload too large: {total_fs_bytes} bytes"

    catalog_obj: Dict[str, Any] = {
        "name": "Scentless Apprentice V3.1 Iconic Pedal Catalog",
        "version": "3.1.0",
        "total_pedals": stats["total_pedals"],
        "total_compact_bytes": total_fs_bytes,
        "categories": CATEGORIES,
        "engines": ENGINES,
        "starter_pack_slugs": STARTER_PACK_SLUGS,
        "pedals": pedals,
    }

    CATALOG_JSON_PATH.write_text(json.dumps(catalog_obj, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    html_out = render_pedal_manager_html(catalog_obj, engine_params)
    PEDAL_MANAGER_HTML_PATH.write_text(html_out, encoding="utf-8")

    print(f"Generated {stats['total_pedals']} iconic pedal models across {stats['categories_covered']}/12 categories and {stats['engines_covered']}/56 DSP engines.")
    print(f"Parsed real DSP ParamDef metadata for {len(engine_params)}/56 engines.")
    print(f"LittleFS NDJSON payload: {total_fs_bytes:,} bytes ({total_fs_bytes / 1024.0:.1f} KB) — single file {FIRMWARE_PEDALS_JSONL_PATH.name}.")
    for c in CATEGORIES:
        print(f"  [{c['id']:2d}] {c['name']:<16} : {stats['category_counts'][c['id']]:2d} models")
    print(f"Wrote: {CATALOG_JSON_PATH}")
    print(f"Wrote: {LIBRARY_PEDALS_DIR}/*.json ({len(pedals)} files)")
    print(f"Wrote: {FIRMWARE_PEDALS_JSONL_PATH} ({len(jsonl_lines)} lines, {total_fs_bytes:,} bytes)")
    print(f"Wrote: {PEDAL_MANAGER_HTML_PATH} ({PEDAL_MANAGER_HTML_PATH.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
