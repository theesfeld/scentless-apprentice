#!/usr/bin/env python3
"""
Scentless Apprentice V3 — Iconic Guitar & Bass Pedal Catalog & Web-Serial Manager Generator

Generates and keeps 100% synchronized:
  1. library/catalog.json                 (master catalog + categories + 56 engines + starter pack)
  2. library/pedals/<slug>.json           (137 individual PedalRecipe JSON files)
  3. firmware/data/pedals/<slug>.json     (LittleFS factory image contents for `pio run -t buildfs`)
  4. tools/pedal-manager.html             (self-contained zero-CDN USB-C Web-Serial Pedal Uploader UI)

Locked to:
  - firmware/include/dsp_effects.h        (12 CategoryId, 56 EngineId)
  - firmware/include/pedal_library.h      (PedalRecipe field bounds)
  - firmware/src/dsp/dsp_registry.cpp     (12 CategoryInfo RGB colors & 56 canonical engine slugs)
  - firmware/src/serial_cli.cpp           (115200 baud JSON CLI protocol)
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
LIBRARY_DIR = REPO_ROOT / "library"
LIBRARY_PEDALS_DIR = LIBRARY_DIR / "pedals"
CATALOG_JSON_PATH = LIBRARY_DIR / "catalog.json"
FIRMWARE_DATA_PEDALS_DIR = REPO_ROOT / "firmware" / "data" / "pedals"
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


def render_pedal_manager_html(catalog_obj: Dict[str, Any]) -> str:
    embedded_json = json.dumps(catalog_obj, separators=(",", ":"), ensure_ascii=True)
    # Escape </script> safely if it ever appeared
    embedded_json = embedded_json.replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Scentless Apprentice V3 — USB-C Pedal Library Manager</title>
<style>
  :root {{
    --bg: #0b0d12;
    --bg-elev: #12161f;
    --bg-card: #171c27;
    --bg-card-hover: #1d2433;
    --border: #252e40;
    --border-hi: #34415b;
    --text: #eef2fa;
    --text-dim: #9aa7bd;
    --text-muted: #68758d;
    --cyan: #00e5ff;
    --amber: #ffb000;
    --magenta: #ff28c8;
    --emerald: #28eb6e;
    --danger: #ff4757;
    --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, system-ui, sans-serif;
    --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
    --radius: 10px;
  }}
  * {{ box-sizing: border-box; }}
  html, body {{
    margin: 0;
    padding: 0;
    background: radial-gradient(circle at 20% -10%, #172133 0%, var(--bg) 52%);
    color: var(--text);
    font-family: var(--font-sans);
    min-height: 100vh;
    -webkit-font-smoothing: antialiased;
  }}
  button, input {{
    font-family: inherit;
  }}
  /* Header */
  .topbar {{
    position: sticky;
    top: 0;
    z-index: 40;
    background: rgba(11, 13, 18, 0.92);
    backdrop-filter: blur(10px);
    border-bottom: 1px solid var(--border);
    padding: 12px 20px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }}
  .brand {{
    display: flex;
    align-items: center;
    gap: 12px;
  }}
  .brand-led {{
    width: 14px;
    height: 14px;
    border-radius: 50%;
    background: #394457;
    box-shadow: 0 0 0 2px #1c2434;
    transition: all 0.25s ease;
  }}
  .brand-led.connected {{
    background: var(--emerald);
    box-shadow: 0 0 12px var(--emerald), 0 0 0 2px rgba(40, 235, 110, 0.25);
  }}
  .brand-led.demo {{
    background: var(--amber);
    box-shadow: 0 0 12px var(--amber), 0 0 0 2px rgba(255, 176, 0, 0.25);
  }}
  .brand-title {{
    display: flex;
    flex-direction: column;
  }}
  .brand-title h1 {{
    margin: 0;
    font-size: 16px;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    font-weight: 800;
  }}
  .brand-sub {{
    font-size: 11px;
    color: var(--text-dim);
    letter-spacing: 0.04em;
  }}
  .header-actions {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
  }}
  .status-pill {{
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
  }}
  .status-pill.connected {{
    border-color: rgba(40, 235, 110, 0.45);
    color: #93f9b8;
    background: rgba(40, 235, 110, 0.08);
  }}
  .status-pill.demo {{
    border-color: rgba(255, 176, 0, 0.45);
    color: #ffd780;
    background: rgba(255, 176, 0, 0.08);
  }}
  .btn {{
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
  }}
  .btn:hover:not(:disabled) {{
    background: #222b3d;
    border-color: #4b5d80;
  }}
  .btn:disabled {{
    opacity: 0.45;
    cursor: not-allowed;
  }}
  .btn-primary {{
    background: linear-gradient(135deg, #00b8d4, #00e5ff);
    color: #051117;
    border-color: #3df0ff;
    font-weight: 700;
    box-shadow: 0 0 18px rgba(0, 229, 255, 0.22);
  }}
  .btn-primary:hover:not(:disabled) {{
    background: linear-gradient(135deg, #16cef0, #59f1ff);
    border-color: #82f5ff;
  }}
  .btn-amber {{
    background: rgba(255, 176, 0, 0.14);
    border-color: rgba(255, 176, 0, 0.5);
    color: #ffd475;
  }}
  .btn-amber:hover:not(:disabled) {{
    background: rgba(255, 176, 0, 0.24);
  }}
  .btn-danger {{
    background: rgba(255, 71, 87, 0.12);
    border-color: rgba(255, 71, 87, 0.45);
    color: #ff8c96;
  }}
  .btn-danger:hover:not(:disabled) {{
    background: rgba(255, 71, 87, 0.24);
    color: #fff;
  }}
  .btn-sm {{
    padding: 5px 10px;
    font-size: 11.5px;
    border-radius: 6px;
  }}
  .btn-emerald {{
    background: rgba(40, 235, 110, 0.14);
    border-color: rgba(40, 235, 110, 0.45);
    color: #8bf7b1;
  }}
  .btn-emerald:hover:not(:disabled) {{
    background: rgba(40, 235, 110, 0.22);
  }}

  /* Storage Telemetry Strip */
  .telemetry-strip {{
    background: var(--bg-elev);
    border-bottom: 1px solid var(--border);
    padding: 10px 20px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
  }}
  .gauge-group {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 20px;
    flex: 1 1 520px;
  }}
  .gauge {{
    display: flex;
    flex-direction: column;
    gap: 5px;
    min-width: 220px;
    flex: 1 1 240px;
  }}
  .gauge-head {{
    display: flex;
    justify-content: space-between;
    font-size: 11.5px;
    font-family: var(--font-mono);
    color: var(--text-dim);
  }}
  .gauge-head strong {{
    color: var(--text);
  }}
  .bar-track {{
    height: 8px;
    background: #0a0d14;
    border: 1px solid var(--border);
    border-radius: 999px;
    overflow: hidden;
  }}
  .bar-fill {{
    height: 100%;
    width: 0%;
    border-radius: 999px;
    background: linear-gradient(90deg, var(--cyan), var(--emerald));
    transition: width 0.25s ease;
  }}
  .bar-fill.fs {{
    background: linear-gradient(90deg, #3782ff, var(--cyan));
  }}
  .bar-fill.warn {{
    background: linear-gradient(90deg, var(--amber), var(--danger));
  }}
  .standalone-note {{
    font-size: 11.5px;
    color: var(--text-muted);
    max-width: 420px;
    line-height: 1.35;
  }}

  /* Browser Support Banner */
  .banner {{
    margin: 12px 20px 0;
    padding: 10px 14px;
    border-radius: 8px;
    font-size: 12.5px;
    display: none;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }}
  .banner.show {{ display: flex; }}
  .banner.warn {{
    background: rgba(255, 176, 0, 0.11);
    border: 1px solid rgba(255, 176, 0, 0.35);
    color: #ffe09e;
  }}

  /* Progress Bar for Batch Operations */
  .batch-progress {{
    display: none;
    margin: 12px 20px 0;
    padding: 10px 14px;
    border-radius: 8px;
    background: rgba(0, 229, 255, 0.08);
    border: 1px solid rgba(0, 229, 255, 0.3);
    gap: 10px;
    align-items: center;
    justify-content: space-between;
  }}
  .batch-progress.show {{ display: flex; }}
  .batch-progress-text {{
    font-family: var(--font-mono);
    font-size: 12px;
    color: #aef4ff;
  }}
  .batch-bar {{
    flex: 1;
    max-width: 340px;
    height: 8px;
    background: #091018;
    border-radius: 999px;
    overflow: hidden;
  }}
  .batch-bar-fill {{
    height: 100%;
    width: 0%;
    background: var(--cyan);
    transition: width 0.12s linear;
  }}

  /* Main Two-Panel Workspace */
  .workspace {{
    display: grid;
    grid-template-columns: minmax(0, 1.55fr) minmax(340px, 1fr);
    gap: 16px;
    padding: 16px 20px 20px;
    align-items: start;
  }}
  @media (max-width: 1080px) {{
    .workspace {{
      grid-template-columns: 1fr;
    }}
  }}
  .panel {{
    background: var(--bg-elev);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    overflow: hidden;
    display: flex;
    flex-direction: column;
  }}
  .panel-header {{
    padding: 14px 16px;
    border-bottom: 1px solid var(--border);
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    background: rgba(255, 255, 255, 0.015);
  }}
  .panel-header h2 {{
    margin: 0;
    font-size: 14px;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    display: flex;
    align-items: center;
    gap: 8px;
  }}
  .count-badge {{
    font-family: var(--font-mono);
    font-size: 11px;
    padding: 2px 7px;
    border-radius: 999px;
    background: #232c3d;
    color: var(--cyan);
    border: 1px solid var(--border-hi);
  }}

  /* Search & Filter Controls */
  .controls-box {{
    padding: 12px 16px;
    border-bottom: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    gap: 10px;
  }}
  .search-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
  }}
  .search-input {{
    flex: 1 1 240px;
    background: #0c1018;
    border: 1px solid var(--border-hi);
    border-radius: 8px;
    color: var(--text);
    padding: 8px 12px;
    font-size: 13px;
    outline: none;
  }}
  .search-input:focus {{
    border-color: var(--cyan);
    box-shadow: 0 0 0 2px rgba(0, 229, 255, 0.16);
  }}
  .cat-pills {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }}
  .cat-pill {{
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
  }}
  .cat-pill:hover {{
    border-color: var(--border-hi);
    color: var(--text);
  }}
  .cat-pill.active {{
    background: #212a3d;
    color: #fff;
    border-color: var(--pill-color, var(--cyan));
    box-shadow: 0 0 10px rgba(0, 229, 255, 0.12);
  }}
  .dot {{
    width: 8px;
    height: 8px;
    border-radius: 50%;
    flex-shrink: 0;
  }}
  .batch-toolbar {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    justify-content: space-between;
    padding-top: 2px;
  }}
  .batch-buttons {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }}

  /* Library Card Grid */
  .library-grid {{
    padding: 14px 16px;
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(255px, 1fr));
    gap: 10px;
    max-height: 70vh;
    overflow-y: auto;
  }}
  .pedal-card {{
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 9px;
    padding: 11px 12px;
    display: flex;
    flex-direction: column;
    gap: 8px;
    transition: border-color 0.15s ease, background 0.15s ease;
    position: relative;
  }}
  .pedal-card:hover {{
    background: var(--bg-card-hover);
    border-color: var(--border-hi);
  }}
  .pedal-card.installed {{
    border-color: rgba(40, 235, 110, 0.35);
  }}
  .card-top {{
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 8px;
  }}
  .pedal-title-wrap {{
    display: flex;
    align-items: flex-start;
    gap: 8px;
    min-width: 0;
  }}
  .pedal-led {{
    width: 10px;
    height: 10px;
    border-radius: 50%;
    margin-top: 4px;
    flex-shrink: 0;
  }}
  .pedal-name {{
    font-size: 13.5px;
    font-weight: 700;
    line-height: 1.25;
    color: var(--text);
  }}
  .pedal-meta {{
    font-size: 11px;
    color: var(--text-dim);
    margin-top: 2px;
  }}
  .badges-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
    align-items: center;
  }}
  .cat-tag {{
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    padding: 2px 7px;
    border-radius: 4px;
    border: 1px solid transparent;
  }}
  .circuit-badge {{
    font-family: var(--font-mono);
    font-size: 10px;
    padding: 2px 6px;
    border-radius: 4px;
    background: #0f131c;
    border: 1px solid #273145;
    color: #b7c5dc;
  }}
  .trails-badge {{
    font-family: var(--font-mono);
    font-size: 9.5px;
    padding: 2px 5px;
    border-radius: 4px;
    background: rgba(155, 75, 255, 0.16);
    border: 1px solid rgba(155, 75, 255, 0.4);
    color: #d6b6ff;
  }}
  .card-footer {{
    margin-top: auto;
    padding-top: 4px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
  }}
  .inspect-link {{
    background: none;
    border: none;
    color: var(--text-muted);
    font-size: 11px;
    cursor: pointer;
    padding: 3px 4px;
  }}
  .inspect-link:hover {{
    color: var(--cyan);
    text-decoration: underline;
  }}

  /* Right Panel: Installed on Pedal */
  .installed-actions {{
    padding: 10px 14px;
    border-bottom: 1px solid var(--border);
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    justify-content: space-between;
  }}
  .dropzone {{
    margin: 10px 14px 4px;
    padding: 9px 12px;
    border: 1px dashed var(--border-hi);
    border-radius: 8px;
    text-align: center;
    font-size: 11.5px;
    color: var(--text-muted);
    background: rgba(0, 229, 255, 0.02);
    transition: all 0.15s ease;
  }}
  .dropzone.dragover {{
    border-color: var(--cyan);
    background: rgba(0, 229, 255, 0.1);
    color: var(--text);
  }}
  .installed-list {{
    padding: 10px 14px 14px;
    max-height: 62vh;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }}
  .cat-group {{
    border: 1px solid var(--border);
    border-radius: 8px;
    overflow: hidden;
    background: #131823;
  }}
  .cat-group-head {{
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
  }}
  .cat-group-head-left {{
    display: flex;
    align-items: center;
    gap: 7px;
  }}
  .installed-row {{
    padding: 7px 10px;
    border-top: 1px solid rgba(37, 46, 64, 0.7);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }}
  .installed-row:hover {{
    background: rgba(255, 255, 255, 0.025);
  }}
  .installed-row-main {{
    display: flex;
    align-items: center;
    gap: 8px;
    min-width: 0;
  }}
  .slot-num {{
    font-family: var(--font-mono);
    font-size: 10.5px;
    color: var(--text-muted);
    min-width: 26px;
  }}
  .installed-row-text {{
    min-width: 0;
  }}
  .installed-row-name {{
    font-size: 12.5px;
    font-weight: 600;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}
  .installed-row-sub {{
    font-size: 10.5px;
    color: var(--text-muted);
    font-family: var(--font-mono);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}
  .row-btns {{
    display: flex;
    gap: 4px;
    flex-shrink: 0;
  }}
  .empty-state {{
    padding: 28px 16px;
    text-align: center;
    color: var(--text-muted);
    font-size: 12.5px;
    line-height: 1.5;
  }}

  /* Activity Console Drawer */
  .log-panel {{
    margin: 0 20px 20px;
    background: #0d1017;
    border: 1px solid var(--border);
    border-radius: var(--radius);
    overflow: hidden;
  }}
  .log-head {{
    padding: 8px 14px;
    background: var(--bg-elev);
    border-bottom: 1px solid var(--border);
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 11.5px;
    font-family: var(--font-mono);
    color: var(--text-dim);
  }}
  .log-body {{
    padding: 8px 14px;
    max-height: 130px;
    overflow-y: auto;
    font-family: var(--font-mono);
    font-size: 11px;
    line-height: 1.45;
    color: #9bb0cf;
  }}
  .log-line.ok {{ color: #7ef2a6; }}
  .log-line.err {{ color: #ff8c96; }}
  .log-line.info {{ color: #8adfff; }}

  /* Recipe Inspection Modal */
  .modal-backdrop {{
    position: fixed;
    inset: 0;
    background: rgba(5, 7, 11, 0.78);
    backdrop-filter: blur(4px);
    display: none;
    align-items: center;
    justify-content: center;
    z-index: 100;
    padding: 16px;
  }}
  .modal-backdrop.open {{ display: flex; }}
  .modal {{
    width: 100%;
    max-width: 620px;
    background: var(--bg-elev);
    border: 1px solid var(--border-hi);
    border-radius: 12px;
    overflow: hidden;
    box-shadow: 0 24px 60px rgba(0, 0, 0, 0.65);
  }}
  .modal-head {{
    padding: 14px 18px;
    border-bottom: 1px solid var(--border);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }}
  .modal-head h3 {{
    margin: 0;
    font-size: 16px;
  }}
  .modal-body {{
    padding: 16px 18px;
    display: flex;
    flex-direction: column;
    gap: 14px;
    max-height: 75vh;
    overflow-y: auto;
  }}
  .bank-grid {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 8px;
  }}
  .knob-cell {{
    background: #10141e;
    border: 1px solid var(--border);
    border-radius: 7px;
    padding: 8px;
    text-align: center;
  }}
  .knob-cell-bank {{
    font-size: 9.5px;
    font-family: var(--font-mono);
    text-transform: uppercase;
    margin-bottom: 3px;
  }}
  .knob-cell-lbl {{
    font-size: 11px;
    font-weight: 700;
    color: var(--text);
  }}
  .knob-cell-val {{
    font-size: 11px;
    font-family: var(--font-mono);
    color: var(--text-dim);
    margin-top: 3px;
  }}
  .modal-foot {{
    padding: 12px 18px;
    border-top: 1px solid var(--border);
    display: flex;
    justify-content: flex-end;
    gap: 8px;
  }}
</style>
</head>
<body>

<header class="topbar">
  <div class="brand">
    <div id="brandLed" class="brand-led"></div>
    <div class="brand-title">
      <h1>Scentless Apprentice V3</h1>
      <div class="brand-sub">USB-C Pedal Model Library Uploader &amp; Memory Manager</div>
    </div>
  </div>
  <div class="header-actions">
    <span id="statusPill" class="status-pill">DISCONNECTED</span>
    <button id="btnConnect" class="btn btn-primary" type="button">Connect Pedal (USB-C)</button>
    <button id="btnDemo" class="btn btn-amber" type="button">Offline Demo Mode</button>
    <button id="btnRefresh" class="btn" type="button" disabled>Refresh</button>
  </div>
</header>

<section class="telemetry-strip">
  <div class="gauge-group">
    <div class="gauge">
      <div class="gauge-head">
        <span>ON-PEDAL MODELS</span>
        <strong id="modelsStat">0 / 160 models</strong>
      </div>
      <div class="bar-track"><div id="modelsBar" class="bar-fill"></div></div>
    </div>
    <div class="gauge">
      <div class="gauge-head">
        <span>LITTLEFS STORAGE</span>
        <strong id="fsStat">0.0 KB / 1,536 KB</strong>
      </div>
      <div class="bar-track"><div id="fsBar" class="bar-fill fs"></div></div>
    </div>
  </div>
  <div class="standalone-note">
    All playing, MAIN library browsing, P1–P4 shaping &amp; settings run 100% standalone on the pedal.
    USB-C is strictly for uploading &amp; removing pedal models in on-board LittleFS memory.
  </div>
</section>

<div id="webSerialWarn" class="banner warn">
  <span>Web Serial API requires Chrome, Edge, or Opera over HTTPS or local file. You can use <strong>Offline Demo Mode</strong> right now or <code>python3 tools/sa_cli.py</code>.</span>
  <button id="btnDismissWarn" class="btn btn-sm" type="button">Dismiss</button>
</div>

<div id="batchProgress" class="batch-progress">
  <span id="batchText" class="batch-progress-text">Uploading...</span>
  <div class="batch-bar"><div id="batchBarFill" class="batch-bar-fill"></div></div>
  <button id="btnCancelBatch" class="btn btn-sm btn-danger" type="button">Cancel</button>
</div>

<main class="workspace">
  <!-- LEFT PANEL: COMPLETE ICONIC PEDAL LIBRARY -->
  <section class="panel">
    <div class="panel-header">
      <h2>Iconic Pedal Library <span id="libCountBadge" class="count-badge">0</span></h2>
      <div class="batch-buttons">
        <button id="btnUploadStarter" class="btn btn-sm btn-emerald" type="button" disabled>Upload Starter Pack (24)</button>
        <button id="btnUploadCategory" class="btn btn-sm" type="button" disabled>Upload Filtered</button>
        <button id="btnUploadAll" class="btn btn-sm" type="button" disabled>Upload All</button>
      </div>
    </div>
    <div class="controls-box">
      <div class="search-row">
        <input id="searchInput" class="search-input" type="search" placeholder="Search 137 iconic pedals by name, brand, year, engine, or circuit (e.g. TS808, RAT, Big Muff, Plexi, Space Echo)..." />
        <button id="btnClearSearch" class="btn btn-sm" type="button">Clear</button>
      </div>
      <div id="catPills" class="cat-pills"></div>
    </div>
    <div id="libraryGrid" class="library-grid"></div>
  </section>

  <!-- RIGHT PANEL: INSTALLED ON SCENTLESS APPRENTICE MEMORY -->
  <section class="panel">
    <div class="panel-header">
      <h2>Installed on Pedal <span id="instCountBadge" class="count-badge">0 / 160</span></h2>
      <div class="batch-buttons">
        <button id="btnImportJson" class="btn btn-sm" type="button" disabled>Import .json</button>
        <input id="fileImportInput" type="file" accept=".json,application/json" style="display:none" />
        <button id="btnFactoryReset" class="btn btn-sm btn-danger" type="button" disabled>Factory Reset</button>
      </div>
    </div>
    <div class="installed-actions">
      <input id="installedSearch" class="search-input" type="search" placeholder="Filter installed models..." style="padding:6px 10px;font-size:12px;" />
    </div>
    <div id="dropzone" class="dropzone">
      Drop a custom <code>.json</code> pedal recipe file here to upload it straight to Scentless Apprentice
    </div>
    <div id="installedList" class="installed-list"></div>
  </section>
</main>

<section class="log-panel">
  <div class="log-head">
    <span>USB-C SERIAL TRANSFER LOG (115200 BAUD JSON)</span>
    <button id="btnClearLog" class="btn btn-sm" type="button" style="padding:2px 8px;font-size:10.5px;">Clear Log</button>
  </div>
  <div id="logBody" class="log-body"></div>
</section>

<!-- RECIPE INSPECTION MODAL (READ-ONLY CIRCUIT & FACTORY KNOB CALIBRATION) -->
<div id="recipeModal" class="modal-backdrop">
  <div class="modal" role="dialog" aria-modal="true">
    <div class="modal-head">
      <div>
        <h3 id="modalTitle">Pedal Name</h3>
        <div id="modalSubtitle" class="brand-sub"></div>
      </div>
      <button id="btnCloseModal" class="btn btn-sm" type="button">Close</button>
    </div>
    <div id="modalBody" class="modal-body"></div>
    <div class="modal-foot">
      <button id="btnModalDownload" class="btn btn-sm" type="button">Download .json</button>
      <button id="btnModalAction" class="btn btn-sm btn-primary" type="button">Upload to Pedal</button>
    </div>
  </div>
</div>

<script>
const EMBEDDED_CATALOG = {embedded_json};

(function () {{
  "use strict";

  const CATEGORIES = EMBEDDED_CATALOG.categories;
  const CATALOG_PEDALS = EMBEDDED_CATALOG.pedals;
  const STARTER_SLUGS = new Set(EMBEDDED_CATALOG.starter_pack_slugs || []);
  const CATALOG_BY_SLUG = new Map(CATALOG_PEDALS.map((p) => [p.slug, p]));
  const CAT_BY_ID = new Map(CATEGORIES.map((c) => [c.id, c]));

  const state = {{
    mode: "disconnected", // "disconnected" | "serial" | "demo"
    port: null,
    reader: null,
    writer: null,
    readBuffer: "",
    lineQueue: [],
    lineWaiters: [],
    serialBusy: false,
    batchAbort: false,
    batchRunning: false,

    fw: "3.0.0",
    maxCapacity: 160,
    fsUsedBytes: 0,
    fsTotalBytes: 1536 * 1024,
    activeSlot: 0,
    installed: [], // Array of installed summaries/recipes

    selectedCategory: -1, // -1 = All
    searchQuery: "",
    installedFilter: "",
    collapsedGroups: new Set(),
    modalPedal: null,

    // Demo simulated LittleFS map (slug -> full recipe)
    demoMap: new Map(),
  }};

  // DOM helpers
  const $ = (id) => document.getElementById(id);
  const el = {{
    brandLed: $("brandLed"),
    statusPill: $("statusPill"),
    btnConnect: $("btnConnect"),
    btnDemo: $("btnDemo"),
    btnRefresh: $("btnRefresh"),
    modelsStat: $("modelsStat"),
    modelsBar: $("modelsBar"),
    fsStat: $("fsStat"),
    fsBar: $("fsBar"),
    webSerialWarn: $("webSerialWarn"),
    btnDismissWarn: $("btnDismissWarn"),
    batchProgress: $("batchProgress"),
    batchText: $("batchText"),
    batchBarFill: $("batchBarFill"),
    btnCancelBatch: $("btnCancelBatch"),
    libCountBadge: $("libCountBadge"),
    btnUploadStarter: $("btnUploadStarter"),
    btnUploadCategory: $("btnUploadCategory"),
    btnUploadAll: $("btnUploadAll"),
    searchInput: $("searchInput"),
    btnClearSearch: $("btnClearSearch"),
    catPills: $("catPills"),
    libraryGrid: $("libraryGrid"),
    instCountBadge: $("instCountBadge"),
    btnImportJson: $("btnImportJson"),
    fileImportInput: $("fileImportInput"),
    btnFactoryReset: $("btnFactoryReset"),
    installedSearch: $("installedSearch"),
    dropzone: $("dropzone"),
    installedList: $("installedList"),
    logBody: $("logBody"),
    btnClearLog: $("btnClearLog"),
    recipeModal: $("recipeModal"),
    modalTitle: $("modalTitle"),
    modalSubtitle: $("modalSubtitle"),
    modalBody: $("modalBody"),
    btnCloseModal: $("btnCloseModal"),
    btnModalDownload: $("btnModalDownload"),
    btnModalAction: $("btnModalAction"),
  }};

  function rgbCss(rgb, alpha) {{
    const r = rgb && rgb[0] != null ? rgb[0] : 0;
    const g = rgb && rgb[1] != null ? rgb[1] : 229;
    const b = rgb && rgb[2] != null ? rgb[2] : 255;
    return alpha == null ? `rgb(${{r}}, ${{g}}, ${{b}})` : `rgba(${{r}}, ${{g}}, ${{b}}, ${{alpha}})`;
  }}

  function escapeHtml(str) {{
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }}

  function log(msg, cls) {{
    const div = document.createElement("div");
    div.className = "log-line" + (cls ? " " + cls : "");
    const ts = new Date().toLocaleTimeString([], {{ hour12: false }});
    div.textContent = `[${{ts}}] ${{msg}}`;
    el.logBody.appendChild(div);
    el.logBody.scrollTop = el.logBody.scrollHeight;
  }}

  function recipeToWireJson(r) {{
    const led = Array.isArray(r.led) ? r.led.slice(0, 3).map((v) => Math.max(0, Math.min(255, Number(v) | 0))) : [0, 0, 0];
    while (led.length < 3) led.push(0);
    const defaults = Array.isArray(r.defaults) ? r.defaults.slice(0, 12).map((v) => Number(Number(v || 0).toFixed(4))) : [];
    while (defaults.length < 12) defaults.push(0.0);
    const labels = Array.isArray(r.param_labels || r.paramLabels)
      ? (r.param_labels || r.paramLabels).slice(0, 12).map((s) => String(s || "").slice(0, 9))
      : [];
    while (labels.length < 12) labels.push("");
    const payload = {{
      slug: String(r.slug || "").slice(0, 31),
      name: String(r.name || "").slice(0, 35),
      brand: String(r.brand || "").slice(0, 19),
      year: Number(r.year || 0) | 0,
      category: Number(r.category || 0) | 0,
      engine: r.engine,
      trails: Boolean(r.trails),
      led,
      circuit_tag: String(r.circuit_tag || r.circuitTag || r.circuit || "").slice(0, 27),
      defaults,
      param_labels: labels,
    }};
    return JSON.stringify(payload);
  }}

  // =========================================================================
  // Transport Layer: Web-Serial (115200 baud) + Offline Demo Simulator
  // =========================================================================
  async function startReadLoop() {{
    const decoder = new TextDecoderStream();
    const readableClosed = state.port.readable.pipeTo(decoder.writable);
    state.reader = decoder.readable.getReader();
    state.readBuffer = "";
    try {{
      while (true) {{
        const {{ value, done }} = await state.reader.read();
        if (done) break;
        state.readBuffer += value;
        let nlIdx;
        while ((nlIdx = state.readBuffer.indexOf("\\n")) >= 0) {{
          const line = state.readBuffer.slice(0, nlIdx).replace(/\\r$/, "").trim();
          state.readBuffer = state.readBuffer.slice(nlIdx + 1);
          if (!line) continue;
          if (state.lineWaiters.length > 0) {{
            const waiter = state.lineWaiters.shift();
            waiter(line);
          }} else {{
            state.lineQueue.push(line);
          }}
        }}
      }}
    }} catch (err) {{
      if (state.mode === "serial") {{
        log("Serial read ended: " + err.message, "err");
      }}
    }} finally {{
      try {{ await readableClosed; }} catch (_e) {{}}
    }}
  }}

  function nextLine(timeoutMs) {{
    if (state.lineQueue.length > 0) {{
      return Promise.resolve(state.lineQueue.shift());
    }}
    return new Promise((resolve, reject) => {{
      const timer = setTimeout(() => {{
        const idx = state.lineWaiters.indexOf(onLine);
        if (idx >= 0) state.lineWaiters.splice(idx, 1);
        reject(new Error("Serial response timeout (" + timeoutMs + " ms)"));
      }}, timeoutMs);
      function onLine(line) {{
        clearTimeout(timer);
        resolve(line);
      }}
      state.lineWaiters.push(onLine);
    }});
  }}

  async function sendSerialCommand(cmd, timeoutMs = 4000) {{
    if (state.mode === "demo") {{
      return handleDemoCommand(cmd);
    }}
    if (state.mode !== "serial" || !state.writer) {{
      throw new Error("Not connected to pedal");
    }}
    // Serialize access so concurrent clicks never interleave lines
    while (state.serialBusy) {{
      await new Promise((r) => setTimeout(r, 15));
    }}
    state.serialBusy = true;
    try {{
      state.lineQueue.length = 0;
      const bytes = new TextEncoder().encode(cmd.trim() + "\\n");
      await state.writer.write(bytes);
      const deadline = Date.now() + timeoutMs;
      while (Date.now() < deadline) {{
        const rem = Math.max(100, deadline - Date.now());
        const line = await nextLine(rem);
        if (line.startsWith("{{") && line.endsWith("}}")) {{
          try {{
            return JSON.parse(line);
          }} catch (_parseErr) {{
            // Ignore malformed debug noise
          }}
        }}
      }}
      throw new Error("No JSON response for " + cmd.split(" ")[0]);
    }} finally {{
      state.serialBusy = false;
    }}
  }}

  // Simulated Scentless Apprentice V3 LittleFS pedal for Offline Demo Mode
  function initDemoPedal() {{
    state.demoMap.clear();
    for (const p of CATALOG_PEDALS) {{
      if (STARTER_SLUGS.has(p.slug)) {{
        state.demoMap.set(p.slug, JSON.parse(JSON.stringify(p)));
      }}
    }}
    state.activeSlot = 0;
  }}

  function demoFsUsedBytes() {{
    let bytes = 8192; // LittleFS metadata superblock overhead
    for (const r of state.demoMap.values()) {{
      bytes += recipeToWireJson(r).length + 64;
    }}
    return bytes;
  }}

  async function handleDemoCommand(cmd) {{
    await new Promise((r) => setTimeout(r, 12));
    const trimmed = cmd.trim();
    if (trimmed === "INFO") {{
      const list = Array.from(state.demoMap.values());
      const catCounts = new Map(CATEGORIES.map((c) => [c.id, 0]));
      for (const p of list) catCounts.set(p.category, (catCounts.get(p.category) || 0) + 1);
      return {{
        ok: true,
        fw: "3.0.0-demo",
        name: "Scentless Apprentice",
        installed: list.length,
        max_capacity: 160,
        fs_used_bytes: demoFsUsedBytes(),
        fs_total_bytes: 1536 * 1024,
        active_slot: state.activeSlot,
        active_slug: list[state.activeSlot] ? list[state.activeSlot].slug : "",
        categories: CATEGORIES.map((c) => ({{ ...c, installed: catCounts.get(c.id) || 0 }})),
        engines: EMBEDDED_CATALOG.engines,
      }};
    }}
    if (trimmed === "LIST") {{
      const list = Array.from(state.demoMap.values());
      return {{
        ok: true,
        count: list.length,
        max: 160,
        active_slot: state.activeSlot,
        pedals: list.map((p, idx) => ({{
          slot: idx,
          slug: p.slug,
          name: p.name,
          brand: p.brand,
          year: p.year,
          category: p.category,
          category_name: (CAT_BY_ID.get(p.category) || {{ name: "Other" }}).name,
          engine: p.engine,
          trails: p.trails,
          led: p.led,
          circuit_tag: p.circuit_tag,
        }})),
      }};
    }}
    if (trimmed.startsWith("INSTALL ")) {{
      const obj = JSON.parse(trimmed.slice(8));
      if (!obj.slug || !obj.name) return {{ ok: false, err: "Missing slug or name" }};
      const existed = state.demoMap.has(obj.slug);
      if (!existed && state.demoMap.size >= 160) {{
        return {{ ok: false, err: "Library full (160/160)" }};
      }}
      state.demoMap.set(obj.slug, obj);
      const slugs = Array.from(state.demoMap.keys());
      return {{
        ok: true,
        slot: slugs.indexOf(obj.slug),
        slug: obj.slug,
        name: obj.name,
        updated: existed,
        installed: state.demoMap.size,
      }};
    }}
    if (trimmed.startsWith("UNINSTALL ")) {{
      const slug = trimmed.slice(10).trim();
      if (state.demoMap.size <= 1) {{
        return {{ ok: false, err: "Cannot remove the last remaining pedal" }};
      }}
      if (!state.demoMap.has(slug)) {{
        return {{ ok: false, err: "Pedal not found: " + slug }};
      }}
      state.demoMap.delete(slug);
      if (state.activeSlot >= state.demoMap.size) state.activeSlot = 0;
      return {{
        ok: true,
        slug,
        installed: state.demoMap.size,
        active_slot: state.activeSlot,
      }};
    }}
    if (trimmed.startsWith("EXPORT ")) {{
      const slug = trimmed.slice(7).trim();
      const rec = state.demoMap.get(slug);
      if (!rec) return {{ ok: false, err: "Pedal not found: " + slug }};
      return {{ ok: true, recipe: rec }};
    }}
    if (trimmed === "FACTORY-RESET") {{
      initDemoPedal();
      return {{ ok: true, installed: state.demoMap.size, active_slot: 0 }};
    }}
    return {{ ok: false, err: "Unknown command" }};
  }}

  async function connectSerial() {{
    if (!("serial" in navigator)) {{
      el.webSerialWarn.classList.add("show");
      log("Web Serial API unavailable in this browser.", "err");
      return;
    }}
    try {{
      if (state.mode === "serial") {{
        await disconnectAll();
        return;
      }}
      const port = await navigator.serial.requestPort();
      await port.open({{ baudRate: 115200 }});
      state.port = port;
      state.writer = port.writable.getWriter();
      state.mode = "serial";
      startReadLoop();
      log("Connected to Scentless Apprentice over USB-C (115200 baud).", "ok");
      await refreshFromPedal();
    }} catch (err) {{
      if (err && err.name === "NotFoundError") return; // user cancelled picker
      log("USB-C connect failed: " + err.message, "err");
      await disconnectAll();
    }}
  }}

  async function toggleDemoMode() {{
    if (state.mode === "demo") {{
      await disconnectAll();
      return;
    }}
    if (state.mode === "serial") {{
      await disconnectAll();
    }}
    initDemoPedal();
    state.mode = "demo";
    log("Offline Demo Mode active — simulated 1,536 KB LittleFS loaded with 24-pedal starter pack.", "info");
    await refreshFromPedal();
  }}

  async function disconnectAll() {{
    state.batchAbort = true;
    const prev = state.mode;
    state.mode = "disconnected";
    if (state.reader) {{
      try {{ await state.reader.cancel(); }} catch (_e) {{}}
      try {{ state.reader.releaseLock(); }} catch (_e) {{}}
      state.reader = null;
    }}
    if (state.writer) {{
      try {{ state.writer.releaseLock(); }} catch (_e) {{}}
      state.writer = null;
    }}
    if (state.port) {{
      try {{ await state.port.close(); }} catch (_e) {{}}
      state.port = null;
    }}
    state.installed = [];
    state.fsUsedBytes = 0;
    if (prev !== "disconnected") log("Disconnected.", "info");
    renderAll();
  }}

  async function refreshFromPedal() {{
    if (state.mode === "disconnected") return;
    try {{
      const info = await sendSerialCommand("INFO", 4000);
      if (info.ok) {{
        state.fw = info.fw || "3.0.0";
        state.maxCapacity = info.max_capacity || 160;
        state.fsUsedBytes = info.fs_used_bytes || 0;
        state.fsTotalBytes = info.fs_total_bytes || (1536 * 1024);
        state.activeSlot = info.active_slot || 0;
      }}
      const list = await sendSerialCommand("LIST", 6000);
      if (list.ok) {{
        state.installed = Array.isArray(list.pedals) ? list.pedals : [];
      }}
      renderAll();
    }} catch (err) {{
      log("Refresh error: " + err.message, "err");
    }}
  }}

  // =========================================================================
  // Model Operations: Upload, Remove, Batch Upload, Export, Import, Reset
  // =========================================================================
  async function uploadSingle(recipe, silentRefresh) {{
    if (state.mode === "disconnected") {{
      log("Connect your pedal or enable Offline Demo Mode first.", "err");
      return false;
    }}
    try {{
      const wire = recipeToWireJson(recipe);
      const res = await sendSerialCommand("INSTALL " + wire, 5000);
      if (!res.ok) {{
        log(`Upload failed (${{recipe.slug}}): ${{res.err || res.error || "error"}}`, "err");
        return false;
      }}
      log(`${{res.updated ? "Updated" : "Uploaded"}} ${{recipe.name}} -> slot #${{res.slot}}`, "ok");
      if (!silentRefresh) await refreshFromPedal();
      return true;
    }} catch (err) {{
      log(`Upload error (${{recipe.slug}}): ${{err.message}}`, "err");
      return false;
    }}
  }}

  async function removeSingle(slug, name) {{
    if (state.mode === "disconnected") return;
    if (state.installed.length <= 1) {{
      log("Cannot remove the last remaining pedal on Scentless Apprentice.", "err");
      return;
    }}
    try {{
      const res = await sendSerialCommand("UNINSTALL " + slug, 4000);
      if (!res.ok) {{
        log(`Remove failed (${{slug}}): ${{res.err || res.error || "error"}}`, "err");
        return;
      }}
      log(`Removed ${{name || slug}} from pedal memory.`, "info");
      await refreshFromPedal();
    }} catch (err) {{
      log(`Remove error (${{slug}}): ${{err.message}}`, "err");
    }}
  }}

  async function uploadBatch(recipes, label) {{
    if (state.mode === "disconnected" || state.batchRunning || recipes.length === 0) return;
    state.batchRunning = true;
    state.batchAbort = false;
    el.batchProgress.classList.add("show");
    let ok = 0;
    let fail = 0;
    for (let i = 0; i < recipes.length; i++) {{
      if (state.batchAbort || state.mode === "disconnected") {{
        log(`Batch cancelled after ${{ok}}/${{recipes.length}} models.`, "info");
        break;
      }}
      const r = recipes[i];
      const pct = Math.round(((i + 1) / recipes.length) * 100);
      el.batchText.textContent = `${{label}}: [${{i + 1}}/${{recipes.length}}] ${{r.name}}`;
      el.batchBarFill.style.width = pct + "%";
      const success = await uploadSingle(r, true);
      if (success) ok++;
      else fail++;
    }}
    state.batchRunning = false;
    el.batchProgress.classList.remove("show");
    log(`Batch "${{label}}" complete: ${{ok}} uploaded, ${{fail}} failed.`, fail ? "err" : "ok");
    await refreshFromPedal();
  }}

  async function exportInstalledSlug(slug) {{
    if (state.mode === "disconnected") return;
    try {{
      const res = await sendSerialCommand("EXPORT " + slug, 4000);
      if (!res.ok || !res.recipe) {{
        log(`Export failed (${{slug}}): ${{res.err || res.error || "unknown"}}`, "err");
        return;
      }}
      downloadJsonFile(slug + ".json", res.recipe);
      log(`Exported ${{slug}}.json from pedal memory.`, "ok");
    }} catch (err) {{
      log(`Export error (${{slug}}): ${{err.message}}`, "err");
    }}
  }}

  function downloadJsonFile(filename, obj) {{
    const blob = new Blob([JSON.stringify(obj, null, 2) + "\\n"], {{ type: "application/json" }});
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }}

  async function importJsonFiles(files) {{
    if (!files || files.length === 0) return;
    if (state.mode === "disconnected") {{
      log("Connect your pedal or enable Offline Demo Mode before importing .json files.", "err");
      return;
    }}
    const toInstall = [];
    for (const file of files) {{
      try {{
        const text = await file.text();
        const parsed = JSON.parse(text);
        if (Array.isArray(parsed)) {{
          for (const item of parsed) toInstall.push(item);
        }} else if (parsed && Array.isArray(parsed.pedals)) {{
          for (const item of parsed.pedals) toInstall.push(item);
        }} else if (parsed && parsed.recipe) {{
          toInstall.push(parsed.recipe);
        }} else if (parsed && parsed.slug && parsed.name) {{
          toInstall.push(parsed);
        }} else {{
          log(`Invalid pedal JSON in ${{file.name}} (missing slug/name).`, "err");
        }}
      }} catch (err) {{
        log(`Failed reading ${{file.name}}: ${{err.message}}`, "err");
      }}
    }}
    if (toInstall.length === 1) {{
      await uploadSingle(toInstall[0], false);
    }} else if (toInstall.length > 1) {{
      await uploadBatch(toInstall, "Custom JSON Import");
    }}
  }}

  async function factoryResetPedal() {{
    if (state.mode === "disconnected") return;
    if (!window.confirm("Factory reset Scentless Apprentice on-board library? Custom models will be replaced with the factory library.")) {{
      return;
    }}
    try {{
      const res = await sendSerialCommand("FACTORY-RESET", 15000);
      if (!res.ok) {{
        log("Factory reset failed: " + (res.err || res.error || "error"), "err");
        return;
      }}
      log(`Factory reset complete (${{res.installed}} factory models ready).`, "ok");
      await refreshFromPedal();
    }} catch (err) {{
      log("Factory reset error: " + err.message, "err");
    }}
  }}

  // =========================================================================
  // Filtering & Rendering
  // =========================================================================
  function getFilteredCatalog() {{
    const q = state.searchQuery.trim().toLowerCase();
    return CATALOG_PEDALS.filter((p) => {{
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
    }});
  }}

  function renderHeaderAndGauges() {{
    const connected = state.mode !== "disconnected";
    el.brandLed.className = "brand-led" + (state.mode === "serial" ? " connected" : state.mode === "demo" ? " demo" : "");
    el.statusPill.className = "status-pill" + (state.mode === "serial" ? " connected" : state.mode === "demo" ? " demo" : "");
    if (state.mode === "serial") {{
      el.statusPill.textContent = `CONNECTED · USB-C 115200 · FW ${{state.fw}}`;
      el.btnConnect.textContent = "Disconnect USB-C";
      el.btnDemo.textContent = "Offline Demo Mode";
    }} else if (state.mode === "demo") {{
      el.statusPill.textContent = `DEMO MODE · SIMULATED PEDAL`;
      el.btnConnect.textContent = "Connect Pedal (USB-C)";
      el.btnDemo.textContent = "Exit Demo Mode";
    }} else {{
      el.statusPill.textContent = "DISCONNECTED";
      el.btnConnect.textContent = "Connect Pedal (USB-C)";
      el.btnDemo.textContent = "Offline Demo Mode";
    }}

    el.btnRefresh.disabled = !connected || state.batchRunning;
    el.btnUploadStarter.disabled = !connected || state.batchRunning;
    el.btnUploadCategory.disabled = !connected || state.batchRunning;
    el.btnUploadAll.disabled = !connected || state.batchRunning;
    el.btnImportJson.disabled = !connected || state.batchRunning;
    el.btnFactoryReset.disabled = !connected || state.batchRunning;

    const instCount = state.installed.length;
    const maxCap = state.maxCapacity || 160;
    const modelPct = Math.min(100, (instCount / maxCap) * 100);
    el.modelsStat.textContent = `${{instCount}} / ${{maxCap}} models`;
    el.modelsBar.style.width = modelPct.toFixed(1) + "%";
    el.modelsBar.className = "bar-fill" + (modelPct > 88 ? " warn" : "");

    const usedKb = state.fsUsedBytes / 1024;
    const totalKb = Math.max(1, state.fsTotalBytes / 1024);
    const fsPct = Math.min(100, (usedKb / totalKb) * 100);
    el.fsStat.textContent = `${{usedKb.toFixed(1)}} KB / ${{Math.round(totalKb).toLocaleString()}} KB (${{fsPct.toFixed(1)}}%)`;
    el.fsBar.style.width = fsPct.toFixed(1) + "%";
    el.fsBar.className = "bar-fill fs" + (fsPct > 85 ? " warn" : "");
    el.instCountBadge.textContent = `${{instCount}} / ${{maxCap}}`;
  }}

  function renderCategoryPills() {{
    const counts = new Map();
    for (const p of CATALOG_PEDALS) {{
      counts.set(p.category, (counts.get(p.category) || 0) + 1);
    }}
    const frag = document.createDocumentFragment();

    const allBtn = document.createElement("button");
    allBtn.type = "button";
    allBtn.className = "cat-pill" + (state.selectedCategory === -1 ? " active" : "");
    allBtn.style.setProperty("--pill-color", "#00e5ff");
    allBtn.innerHTML = `<span class="dot" style="background:#00e5ff"></span>All (${{CATALOG_PEDALS.length}})`;
    allBtn.addEventListener("click", () => {{
      state.selectedCategory = -1;
      renderCategoryPills();
      renderLibraryGrid();
    }});
    frag.appendChild(allBtn);

    for (const c of CATEGORIES) {{
      const btn = document.createElement("button");
      btn.type = "button";
      const col = rgbCss(c.color);
      btn.className = "cat-pill" + (state.selectedCategory === c.id ? " active" : "");
      btn.style.setProperty("--pill-color", col);
      btn.innerHTML = `<span class="dot" style="background:${{col}};box-shadow:0 0 6px ${{col}}"></span>${{escapeHtml(c.name)}} (${{counts.get(c.id) || 0}})`;
      btn.addEventListener("click", () => {{
        state.selectedCategory = c.id;
        renderCategoryPills();
        renderLibraryGrid();
      }});
      frag.appendChild(btn);
    }}
    el.catPills.innerHTML = "";
    el.catPills.appendChild(frag);
  }}

  function renderLibraryGrid() {{
    const filtered = getFilteredCatalog();
    const installedSlugs = new Set(state.installed.map((p) => p.slug));
    const connected = state.mode !== "disconnected";

    el.libCountBadge.textContent = `${{filtered.length}} / ${{CATALOG_PEDALS.length}}`;
    if (state.selectedCategory >= 0) {{
      const c = CAT_BY_ID.get(state.selectedCategory);
      el.btnUploadCategory.textContent = `Upload ${{c ? c.short : "Cat"}} (${{filtered.length}})`;
    }} else if (state.searchQuery.trim()) {{
      el.btnUploadCategory.textContent = `Upload Filtered (${{filtered.length}})`;
    }} else {{
      el.btnUploadCategory.textContent = `Upload Visible (${{filtered.length}})`;
    }}

    if (filtered.length === 0) {{
      el.libraryGrid.innerHTML = `<div class="empty-state" style="grid-column:1/-1">No iconic pedals match "${{escapeHtml(state.searchQuery)}}".</div>`;
      return;
    }}

    const frag = document.createDocumentFragment();
    for (const p of filtered) {{
      const isInst = installedSlugs.has(p.slug);
      const cat = CAT_BY_ID.get(p.category) || CATEGORIES[0];
      const catCol = rgbCss(cat.color);
      const ledCol = rgbCss(p.led);

      const card = document.createElement("article");
      card.className = "pedal-card" + (isInst ? " installed" : "");
      card.innerHTML = `
        <div class="card-top">
          <div class="pedal-title-wrap">
            <span class="pedal-led" style="background:${{ledCol}};box-shadow:0 0 8px ${{ledCol}}"></span>
            <div>
              <div class="pedal-name">${{escapeHtml(p.name)}}</div>
              <div class="pedal-meta">${{escapeHtml(p.brand)}} · ${{p.year}}</div>
            </div>
          </div>
        </div>
        <div class="badges-row">
          <span class="cat-tag" style="color:${{catCol}};background:${{rgbCss(cat.color, 0.12)}};border-color:${{rgbCss(cat.color, 0.32)}}">${{escapeHtml(cat.short)}}</span>
          <span class="circuit-badge">${{escapeHtml(p.circuit_tag)}}</span>
          ${{p.trails ? '<span class="trails-badge">TRAILS</span>' : ''}}
        </div>
        <div class="card-footer">
          <button type="button" class="inspect-link" data-inspect="${{escapeHtml(p.slug)}}">Recipe &amp; Knobs</button>
          ${{
            isInst
              ? `<button type="button" class="btn btn-sm btn-emerald" data-remove="${{escapeHtml(p.slug)}}" ${{!connected || state.installed.length <= 1 ? "disabled" : ""}} title="Click to remove from pedal">Installed ✓ · Remove</button>`
              : `<button type="button" class="btn btn-sm btn-primary" data-upload="${{escapeHtml(p.slug)}}" ${{!connected ? "disabled" : ""}}>+ Upload to Pedal</button>`
          }}
        </div>
      `;
      frag.appendChild(card);
    }}
    el.libraryGrid.innerHTML = "";
    el.libraryGrid.appendChild(frag);
  }}

  function renderInstalledPanel() {{
    if (state.mode === "disconnected") {{
      el.installedList.innerHTML = `
        <div class="empty-state">
          Connect your <strong>Scentless Apprentice V3</strong> via USB-C to view, upload, or remove pedal models from on-board LittleFS memory.<br/><br/>
          No hardware handy? Click <strong>Offline Demo Mode</strong> in the header to test the complete graphical uploader right now.
        </div>`;
      return;
    }}
    const q = state.installedFilter.trim().toLowerCase();
    const list = state.installed.filter((p) => {{
      if (!q) return true;
      return (
        (p.name || "").toLowerCase().includes(q) ||
        (p.slug || "").toLowerCase().includes(q) ||
        (p.brand || "").toLowerCase().includes(q) ||
        (p.circuit_tag || "").toLowerCase().includes(q)
      );
    }});

    if (list.length === 0) {{
      el.installedList.innerHTML = `<div class="empty-state">No installed models match your filter.</div>`;
      return;
    }}

    // Group installed pedals by CategoryId 0..11
    const groups = new Map();
    for (const p of list) {{
      const cid = Number(p.category || 0);
      if (!groups.has(cid)) groups.set(cid, []);
      groups.get(cid).push(p);
    }}

    const frag = document.createDocumentFragment();
    for (const cat of CATEGORIES) {{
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
          <span class="dot" style="background:${{col}};box-shadow:0 0 6px ${{col}}"></span>
          <span>${{escapeHtml(cat.name)}}</span>
        </span>
        <span style="font-family:var(--font-mono);color:var(--text-dim)">${{rows.length}} ${{collapsed ? "▸" : "▾"}}</span>
      `;
      head.addEventListener("click", () => {{
        if (state.collapsedGroups.has(cat.id)) state.collapsedGroups.delete(cat.id);
        else state.collapsedGroups.add(cat.id);
        renderInstalledPanel();
      }});
      box.appendChild(head);

      if (!collapsed) {{
        for (const p of rows) {{
          const ledCol = rgbCss(p.led && (p.led[0] || p.led[1] || p.led[2]) ? p.led : cat.color);
          const row = document.createElement("div");
          row.className = "installed-row";
          row.innerHTML = `
            <div class="installed-row-main">
              <span class="slot-num">#${{String(p.slot != null ? p.slot : 0).padStart(2, "0")}}</span>
              <span class="dot" style="background:${{ledCol}};box-shadow:0 0 6px ${{ledCol}}"></span>
              <div class="installed-row-text">
                <div class="installed-row-name" title="${{escapeHtml(p.name)}}">${{escapeHtml(p.name)}}</div>
                <div class="installed-row-sub">${{escapeHtml(p.circuit_tag || p.engine || "")}}</div>
              </div>
            </div>
            <div class="row-btns">
              <button type="button" class="btn btn-sm" data-export="${{escapeHtml(p.slug)}}" title="Export recipe JSON">JSON</button>
              <button type="button" class="btn btn-sm btn-danger" data-remove="${{escapeHtml(p.slug)}}" data-name="${{escapeHtml(p.name)}}" ${{state.installed.length <= 1 ? "disabled" : ""}} title="Remove from pedal memory">✕</button>
            </div>
          `;
          box.appendChild(row);
        }}
      }}
      frag.appendChild(box);
    }}

    el.installedList.innerHTML = "";
    el.installedList.appendChild(frag);
  }}

  function openRecipeModal(slug) {{
    const p = CATALOG_BY_SLUG.get(slug);
    if (!p) return;
    state.modalPedal = p;
    const cat = CAT_BY_ID.get(p.category) || CATEGORIES[0];
    const installedSlugs = new Set(state.installed.map((x) => x.slug));
    const isInst = installedSlugs.has(p.slug);

    el.modalTitle.textContent = p.name;
    el.modalSubtitle.textContent = `${{p.brand}} (${{p.year}}) · ${{cat.name}} · DSP Engine: ${{p.engine}} · ${{p.circuit_tag}}`;

    const bankMeta = [
      {{ name: "Bank 1 · Cyan", color: "#00e5ff" }},
      {{ name: "Bank 2 · Amber", color: "#ffb000" }},
      {{ name: "Bank 3 · Magenta", color: "#ff28c8" }},
    ];
    let banksHtml = "";
    for (let b = 0; b < 3; b++) {{
      let cells = "";
      let anyUsed = false;
      for (let k = 0; k < 4; k++) {{
        const idx = b * 4 + k;
        const lbl = p.param_labels[idx] || "";
        const val = p.defaults[idx];
        if (lbl) anyUsed = true;
        cells += `
          <div class="knob-cell" style="opacity:${{lbl ? 1 : 0.35}}">
            <div class="knob-cell-bank" style="color:${{bankMeta[b].color}}">P${{k + 1}}</div>
            <div class="knob-cell-lbl">${{escapeHtml(lbl || "—")}}</div>
            <div class="knob-cell-val">${{lbl ? Math.round(val * 100) + "%" : "unused"}}</div>
          </div>
        `;
      }}
      if (anyUsed) {{
        banksHtml += `
          <div>
            <div style="font-size:11px;font-family:var(--font-mono);color:${{bankMeta[b].color}};margin-bottom:6px;">${{bankMeta[b].name}}</div>
            <div class="bank-grid">${{cells}}</div>
          </div>
        `;
      }}
    }}

    el.modalBody.innerHTML = `
      <div class="badges-row">
        <span class="circuit-badge">slug: ${{escapeHtml(p.slug)}}</span>
        <span class="circuit-badge">engine: ${{escapeHtml(p.engine)}}</span>
        <span class="circuit-badge">LED RGB: [${{p.led.join(", ")}}]</span>
        <span class="circuit-badge">trails: ${{p.trails ? "ON" : "OFF"}}</span>
      </div>
      <div style="font-size:12px;color:var(--text-dim);">Calibrated factory knob defaults loaded onto P1–P4 (3 virtual banks):</div>
      ${{banksHtml}}
    `;

    el.btnModalAction.disabled = state.mode === "disconnected" || (isInst && state.installed.length <= 1);
    el.btnModalAction.textContent = isInst ? "Remove from Pedal" : "Upload to Pedal";
    el.btnModalAction.className = "btn btn-sm " + (isInst ? "btn-danger" : "btn-primary");
    el.recipeModal.classList.add("open");
  }}

  function closeRecipeModal() {{
    el.recipeModal.classList.remove("open");
    state.modalPedal = null;
  }}

  function renderAll() {{
    renderHeaderAndGauges();
    renderCategoryPills();
    renderLibraryGrid();
    renderInstalledPanel();
  }}

  // =========================================================================
  // Event Listeners
  // =========================================================================
  el.btnConnect.addEventListener("click", connectSerial);
  el.btnDemo.addEventListener("click", toggleDemoMode);
  el.btnRefresh.addEventListener("click", refreshFromPedal);
  el.btnDismissWarn.addEventListener("click", () => el.webSerialWarn.classList.remove("show"));
  el.btnCancelBatch.addEventListener("click", () => {{ state.batchAbort = true; }});
  el.btnClearLog.addEventListener("click", () => {{ el.logBody.innerHTML = ""; }});

  el.searchInput.addEventListener("input", () => {{
    state.searchQuery = el.searchInput.value;
    renderLibraryGrid();
  }});
  el.btnClearSearch.addEventListener("click", () => {{
    state.searchQuery = "";
    state.selectedCategory = -1;
    el.searchInput.value = "";
    renderCategoryPills();
    renderLibraryGrid();
  }});
  el.installedSearch.addEventListener("input", () => {{
    state.installedFilter = el.installedSearch.value;
    renderInstalledPanel();
  }});

  el.btnUploadStarter.addEventListener("click", () => {{
    const list = CATALOG_PEDALS.filter((p) => STARTER_SLUGS.has(p.slug));
    uploadBatch(list, "Curated Starter Pack");
  }});
  el.btnUploadCategory.addEventListener("click", () => {{
    const list = getFilteredCatalog();
    const label = state.selectedCategory >= 0
      ? (CAT_BY_ID.get(state.selectedCategory) || {{ name: "Category" }}).name
      : "Filtered Models";
    uploadBatch(list, label);
  }});
  el.btnUploadAll.addEventListener("click", () => {{
    if (window.confirm(`Upload all ${{CATALOG_PEDALS.length}} iconic pedal models to Scentless Apprentice LittleFS memory?`)) {{
      uploadBatch(CATALOG_PEDALS, "Full Factory Library");
    }}
  }});

  el.btnImportJson.addEventListener("click", () => el.fileImportInput.click());
  el.fileImportInput.addEventListener("change", (ev) => {{
    importJsonFiles(ev.target.files);
    ev.target.value = "";
  }});
  el.btnFactoryReset.addEventListener("click", factoryResetPedal);

  // Drag & drop custom .json recipes
  el.dropzone.addEventListener("dragover", (ev) => {{
    ev.preventDefault();
    el.dropzone.classList.add("dragover");
  }});
  el.dropzone.addEventListener("dragleave", () => el.dropzone.classList.remove("dragover"));
  el.dropzone.addEventListener("drop", (ev) => {{
    ev.preventDefault();
    el.dropzone.classList.remove("dragover");
    importJsonFiles(ev.dataTransfer.files);
  }});

  // Delegated clicks inside Library Grid
  el.libraryGrid.addEventListener("click", (ev) => {{
    const upBtn = ev.target.closest("[data-upload]");
    if (upBtn) {{
      const p = CATALOG_BY_SLUG.get(upBtn.getAttribute("data-upload"));
      if (p) uploadSingle(p, false);
      return;
    }}
    const rmBtn = ev.target.closest("[data-remove]");
    if (rmBtn) {{
      const slug = rmBtn.getAttribute("data-remove");
      const p = CATALOG_BY_SLUG.get(slug);
      removeSingle(slug, p ? p.name : slug);
      return;
    }}
    const insBtn = ev.target.closest("[data-inspect]");
    if (insBtn) {{
      openRecipeModal(insBtn.getAttribute("data-inspect"));
    }}
  }});

  // Delegated clicks inside Installed Panel
  el.installedList.addEventListener("click", (ev) => {{
    const expBtn = ev.target.closest("[data-export]");
    if (expBtn) {{
      exportInstalledSlug(expBtn.getAttribute("data-export"));
      return;
    }}
    const rmBtn = ev.target.closest("[data-remove]");
    if (rmBtn) {{
      removeSingle(rmBtn.getAttribute("data-remove"), rmBtn.getAttribute("data-name"));
    }}
  }});

  // Modal controls
  el.btnCloseModal.addEventListener("click", closeRecipeModal);
  el.recipeModal.addEventListener("click", (ev) => {{
    if (ev.target === el.recipeModal) closeRecipeModal();
  }});
  el.btnModalDownload.addEventListener("click", () => {{
    if (state.modalPedal) downloadJsonFile(state.modalPedal.slug + ".json", state.modalPedal);
  }});
  el.btnModalAction.addEventListener("click", async () => {{
    if (!state.modalPedal) return;
    const p = state.modalPedal;
    const isInst = state.installed.some((x) => x.slug === p.slug);
    closeRecipeModal();
    if (isInst) await removeSingle(p.slug, p.name);
    else await uploadSingle(p, false);
  }});

  // Boot UI
  if (!("serial" in navigator)) {{
    el.webSerialWarn.classList.add("show");
  }}
  log(`Loaded ${{CATALOG_PEDALS.length}} iconic pedal models across ${{CATEGORIES.length}} categories (${{EMBEDDED_CATALOG.engines.length}} white-box DSP engines).`, "info");
  renderAll();
}})();
</script>
</body>
</html>
"""


def main() -> int:
    pedals = build_pedals()
    stats = validate_pedals(pedals)

    # Ensure output directories exist and remove stale .json files
    LIBRARY_PEDALS_DIR.mkdir(parents=True, exist_ok=True)
    FIRMWARE_DATA_PEDALS_DIR.mkdir(parents=True, exist_ok=True)
    PEDAL_MANAGER_HTML_PATH.parent.mkdir(parents=True, exist_ok=True)

    for old in LIBRARY_PEDALS_DIR.glob("*.json"):
        old.unlink()
    for old in FIRMWARE_DATA_PEDALS_DIR.glob("*.json"):
        old.unlink()

    total_fs_bytes = 0
    for p in pedals:
        compact_json = json.dumps(p, separators=(",", ":"), ensure_ascii=True)
        total_fs_bytes += len(compact_json.encode("utf-8"))

        # Pretty JSON in library/pedals/ for human inspection; compact single-line JSON in firmware/data/pedals/
        pretty_json = json.dumps(p, indent=2, ensure_ascii=True) + "\n"
        (LIBRARY_PEDALS_DIR / f"{p['slug']}.json").write_text(pretty_json, encoding="utf-8")
        (FIRMWARE_DATA_PEDALS_DIR / f"{p['slug']}.json").write_text(compact_json + "\n", encoding="utf-8")

    assert total_fs_bytes < 900 * 1024, f"LittleFS JSON payload too large: {total_fs_bytes} bytes"

    catalog_obj: Dict[str, Any] = {
        "name": "Scentless Apprentice V3 Iconic Pedal Catalog",
        "version": "3.0.0",
        "total_pedals": stats["total_pedals"],
        "total_compact_bytes": total_fs_bytes,
        "categories": CATEGORIES,
        "engines": ENGINES,
        "starter_pack_slugs": STARTER_PACK_SLUGS,
        "pedals": pedals,
    }

    CATALOG_JSON_PATH.write_text(json.dumps(catalog_obj, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    PEDAL_MANAGER_HTML_PATH.write_text(render_pedal_manager_html(catalog_obj), encoding="utf-8")

    print(f"Generated {stats['total_pedals']} iconic pedal models across {stats['categories_covered']}/12 categories and {stats['engines_covered']}/56 DSP engines.")
    print(f"LittleFS compact JSON payload: {total_fs_bytes:,} bytes ({total_fs_bytes / 1024.0:.1f} KB) — well under 1.0 MB.")
    for c in CATEGORIES:
        print(f"  [{c['id']:2d}] {c['name']:<16} : {stats['category_counts'][c['id']]:2d} models")
    print(f"Wrote: {CATALOG_JSON_PATH}")
    print(f"Wrote: {LIBRARY_PEDALS_DIR}/*.json ({len(pedals)} files)")
    print(f"Wrote: {FIRMWARE_DATA_PEDALS_DIR}/*.json ({len(pedals)} files)")
    print(f"Wrote: {PEDAL_MANAGER_HTML_PATH} ({PEDAL_MANAGER_HTML_PATH.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
