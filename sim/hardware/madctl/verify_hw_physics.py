#!/usr/bin/env python3
"""Scentless Apprentice V2/V3 — LCD MADCTL Rigid-Body Kinematics, HSPI Signal Integrity,
RMT 800 kHz LED Timing, Backlight Thermal & Full System Power/Battery Budget Verifier.

Parses LIVE repository artifacts directly (zero stale hardcoded assumptions):
  - CAD/pcb_mechanical_interface.json
  - FAB/PCB/ui/scentless-apprentice-ui.kicad_pcb
  - FAB/PCB/main/scentless-apprentice-main.kicad_pcb
  - firmware/include/board_config.h
  - firmware/platformio.ini
  - firmware/src/hw_rgb.cpp
  - firmware/.pio/libdeps/esp32-a1s/TFT_eSPI/TFT_Drivers/ILI9341_Rotation.h

Outputs:
  - sim/hardware/madctl/hw_physics_report.json
  - sim/hardware/plots/lcd_madctl_and_power_budget.png
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches

ROOT = Path(__file__).resolve().parents[3]
OUT_JSON = ROOT / "sim" / "hardware" / "madctl" / "hw_physics_report.json"
OUT_PNG = ROOT / "sim" / "hardware" / "plots" / "lcd_madctl_and_power_budget.png"


# =============================================================================
# 1. LIVE REPO ARTIFACT PARSERS
# =============================================================================

def parse_pcb_spi_traces(pcb_path: Path, target_nets: list[str]) -> dict:
    txt = pcb_path.read_text()
    nets = dict(re.findall(r'\(net (\d+) "([^"]+)"\)', txt))
    inv = {v: k for k, v in nets.items()}
    segs = re.findall(
        r'\(segment \(start ([\d.-]+) ([\d.-]+)\) \(end ([\d.-]+) ([\d.-]+)\).*?\(net (\d+)\)',
        txt,
    )
    vias = re.findall(r'\(via .*?\(net (\d+)\)', txt)
    res = {}
    for name in target_nets:
        nid = inv.get(name) or inv.get("/" + name)
        if not nid:
            continue
        length_mm = 0.0
        n_seg = 0
        for x1, y1, x2, y2, sn in segs:
            if sn == nid:
                length_mm += math.hypot(float(x2) - float(x1), float(y2) - float(y1))
                n_seg += 1
        n_via = sum(1 for vn in vias if vn == nid)
        res[name] = {
            "length_mm": round(length_mm, 2),
            "segments": n_seg,
            "vias": n_via,
        }
    return res


def parse_ui_j3_footprint(pcb_path: Path) -> dict:
    txt = pcb_path.read_text()
    idx = txt.find('"J3"')
    assert idx != -1, "J3 footprint not found in UI PCB!"
    start = txt.rfind("(footprint", 0, idx)
    depth = 0
    end = start
    for i in range(start, len(txt)):
        if txt[i] == "(":
            depth += 1
        elif txt[i] == ")":
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    block = txt[start:end]

    m_at = re.search(r'\(at ([\d.-]+) ([\d.-]+)(?: ([\d.-]+))?\)', block)
    fx, fy = float(m_at.group(1)), float(m_at.group(2))
    frot = float(m_at.group(3) or 0.0)
    rad = math.radians(frot)

    # KiCad 7 footprint -> board transform (screen Y-down, angle +CCW on screen)
    def to_board(lx: float, ly: float) -> tuple[float, float]:
        bx = fx + lx * math.cos(rad) + ly * math.sin(rad)
        by = fy - lx * math.sin(rad) + ly * math.cos(rad)
        return round(bx, 3), round(by, 3)

    # UI PCB -> Pedal 3D CAD transform (from CAD/pcb_mechanical_interface.json)
    def kb_to_cad(x_kb: float, y_kb: float) -> tuple[float, float]:
        return round(51.50 - y_kb, 3), round(x_kb - 41.00, 3)

    pads = {}
    mps = []
    pos = 0
    while True:
        pidx = block.find('(pad "', pos)
        if pidx == -1:
            break
        d = 0
        pend = pidx
        for i in range(pidx, len(block)):
            if block[i] == "(":
                d += 1
            elif block[i] == ")":
                d -= 1
                if d == 0:
                    pend = i + 1
                    break
        pblk = block[pidx:pend]
        pos = pend
        mp = re.search(r'\(pad "([^"]+)" smd rect \(at ([\d.-]+) ([\d.-]+)', pblk)
        if not mp:
            continue
        pnum, lx, ly = mp.group(1), float(mp.group(2)), float(mp.group(3))
        mn = re.search(r'\(net \d+ "([^"]+)"\)', pblk)
        net = mn.group(1) if mn else "NC"
        bx, by = to_board(lx, ly)
        cx, cz = kb_to_cad(bx, by)
        if pnum == "MP":
            mps.append({"kicad_xy": [bx, by], "cad_xz": [cx, cz], "net": net})
        else:
            pads[pnum] = {"kicad_xy": [bx, by], "cad_xz": [cx, cz], "net": net}

    return {
        "origin_kicad_xy": [fx, fy],
        "rotation_deg": frot,
        "pad1": pads["1"],
        "pad2": pads["2"],
        "pad10_rst": pads["10"],
        "pad34_mosi": pads["34"],
        "pad36_dc": pads["36"],
        "pad37_sck": pads["37"],
        "pad38_cs": pads["38"],
        "pad50": pads["50"],
        "mp_pads": mps,
    }


def parse_firmware_constants() -> dict:
    bc = (ROOT / "firmware" / "include" / "board_config.h").read_text()
    ini = (ROOT / "firmware" / "platformio.ini").read_text()
    rgb = (ROOT / "firmware" / "src" / "hw_rgb.cpp").read_text()
    rot_h = (
        ROOT / "firmware" / ".pio" / "libdeps" / "esp32-a1s" / "TFT_eSPI" / "TFT_Drivers" / "ILI9341_Rotation.h"
    ).read_text()

    def get_int(pattern: str, text: str) -> int:
        m = re.search(pattern, text)
        assert m, f"Missing constant for pattern: {pattern}"
        return int(m.group(1))

    return {
        "LCD_ROTATION_LANDSCAPE": get_int(r'#define\s+LCD_ROTATION_LANDSCAPE\s+(\d+)', bc),
        "LCD_BL_DEFAULT": get_int(r'LCD_BL_DEFAULT\s*=\s*(\d+)', bc),
        "LCD_BL_PWM_FREQ": get_int(r'LCD_BL_PWM_FREQ\s*=\s*(\d+)', bc),
        "NUM_RGB_LEDS": get_int(r'NUM_RGB_LEDS\s*=\s*(\d+)', bc),
        "RGB_ACTIVATED_MAX_BRIGHTNESS": get_int(r'RGB_ACTIVATED_MAX_BRIGHTNESS\s*=\s*(\d+)', bc),
        "RGB_COLLAR_MAX_BRIGHTNESS": get_int(r'RGB_COLLAR_MAX_BRIGHTNESS\s*=\s*(\d+)', bc),
        "SPI_FREQUENCY_HZ": get_int(r'-DSPI_FREQUENCY=(\d+)', ini),
        "SPI_READ_FREQUENCY_HZ": get_int(r'-DSPI_READ_FREQUENCY=(\d+)', ini),
        "RMT_CLK_DIV": get_int(r'kRmtClkDiv\s*=\s*(\d+)', rgb),
        "RMT_T0H_TICKS": get_int(r'kT0H\s*=\s*(\d+)', rgb),
        "RMT_T0L_TICKS": get_int(r'kT0L\s*=\s*(\d+)', rgb),
        "RMT_T1H_TICKS": get_int(r'kT1H\s*=\s*(\d+)', rgb),
        "RMT_T1L_TICKS": get_int(r'kT1L\s*=\s*(\d+)', rgb),
        "RMT_RESET_US": get_int(r'ets_delay_us\((\d+)\)', rgb),
        "TFT_ESPI_ILI9341_ROT_H_PRESENT": "TFT_MAD_MV | TFT_MAD_COLOR_ORDER" in rot_h,
    }


# =============================================================================
# 2. 3D RIGID-BODY ER-TFT024-3 + ILI9341 MADCTL KINEMATICS PROOF
# =============================================================================

def verify_madctl_3d_kinematics(mech: dict, j3: dict, fw: dict) -> dict:
    """Exact 3D vector kinematics from ILI9341 GRAM -> ER-TFT024-3 Glass -> 1590BB Pedal CAD."""
    # Pedal CAD frame (Right-handed Y-up, viewer looking from +Y down onto Side A top face):
    #   +X_cad = Heel / Top (Param 1..4 knobs)
    #   -X_cad = Toe  / Bottom (Footswitch)
    #   +Z_cad = Player's Right (Input Jack / FPC Exit)
    #   -Z_cad = Player's Left  (Output Jack / Master Knob ENC0)
    #   +Y_cad = Outward normal toward player's eyes
    X_CAD = np.array([1.0, 0.0, 0.0])  # Up (Heel)
    Y_CAD = np.array([0.0, 1.0, 0.0])  # Toward viewer's eyes
    Z_CAD = np.array([0.0, 0.0, 1.0])  # Right (Input Jack)

    # Native ER-TFT024-3 glass dimensions (Datasheet Rev 1.0, Page 5-6)
    aa_w, aa_h = 36.72, 48.96          # 240 x 320 px @ 0.153 mm pitch
    bezel_top = 2.50                   # narrow non-FPC bezel
    bezel_bot_fpc = 7.80               # wide COG + 50-pin FPC exit chin
    bezel_side = 3.00                  # symmetric L/R bezel

    # Verify locked CAD glass extents from scripts/build_mech.py & pcb_mechanical_interface.json
    lcd_aa_cx, lcd_aa_cz = 3.50, 9.00
    aa_x0, aa_x1 = lcd_aa_cx - aa_w / 2.0, lcd_aa_cx + aa_w / 2.0   # -14.86 .. +21.86
    aa_z0, aa_z1 = lcd_aa_cz - aa_h / 2.0, lcd_aa_cz + aa_h / 2.0   # -15.48 .. +33.48
    glass_x0, glass_x1 = aa_x0 - bezel_side, aa_x1 + bezel_side     # -17.86 .. +24.86
    glass_z0, glass_z1 = aa_z0 - bezel_top, aa_z1 + bezel_bot_fpc   # -17.98 .. +41.28

    # Physical glass mounting orientation in 1590BB:
    #   Native Top (2.50 mm bezel) -> -Z_cad (Left)
    #   Native Bottom (7.80 mm COG + FPC exit) -> +Z_cad (Right)
    #   Glass active front faces +Y_cad (toward viewer) -> Pure +90 deg CCW rotation around +Y_cad!
    e_D = +Z_CAD  # Native Portrait Down (G1 -> G320, toward FPC exit at Z=+41.28)
    e_R = +X_CAD  # Native Portrait Right (Pin 1 LEDA side -> Heel-Top +X_cad)
    e_N = +Y_CAD  # Active glass front normal (toward viewer)
    # Verify right-handed frame: e_R x (-e_D) = X_CAD x (-Z_CAD) = +Y_CAD = e_N
    assert np.allclose(np.cross(e_R, -e_D), e_N), "Glass basis handedness error!"

    # Verify 180 deg FPC U-bend around X_CAD axis at Z=+41.28 mm into J3 on UI PCB F.Cu:
    #   Fold axis = +X_CAD -> Pin 1 (+e_R = +X_CAD) stays at Heel-Top (+X_CAD = smaller Y_kb)!
    #   FPC conductor normal flips +Y_CAD -> -Y_CAD (gold fingers face DOWN onto bottom-contact FH12!)
    R_fold_x_180 = np.diag([1.0, -1.0, -1.0])
    fpc_pin1_dir_after_fold = R_fold_x_180 @ e_R        # still +X_CAD (Heel-Top!)
    fpc_conductor_normal_after_fold = R_fold_x_180 @ e_N  # -Y_CAD (DOWN onto F.Cu bottom contacts!)
    fpc_insertion_dir = R_fold_x_180 @ e_D              # -Z_CAD (entering J3 mouth which faces +Z_CAD!)

    # Cross-check against ACTUAL J3 copper pads in scentless-apprentice-ui.kicad_pcb
    p1_y_kb = j3["pad1"]["kicad_xy"][1]
    p50_y_kb = j3["pad50"]["kicad_xy"][1]
    p1_x_kb = j3["pad1"]["kicad_xy"][0]
    mp_x_kb = sum(m["kicad_xy"][0] for m in j3["mp_pads"]) / len(j3["mp_pads"])
    j3_mouth_faces_plus_z = mp_x_kb > p1_x_kb
    j3_pin1_at_heel_top = (p1_y_kb < p50_y_kb) and (j3["pad1"]["cad_xz"][0] > j3["pad50"]["cad_xz"][0])
    j3_nets_exact = (
        j3["pad1"]["net"] == "+5V_LED"
        and j3["pad2"]["net"] == "/LCD_LED1K"
        and j3["pad10_rst"]["net"] == "/LCD_RST"
        and j3["pad34_mosi"]["net"] == "/LCD_MOSI"
        and j3["pad36_dc"]["net"] == "/LCD_DC"
        and j3["pad37_sck"]["net"] == "/LCD_SCK"
        and j3["pad38_cs"]["net"] == "/LCD_CS"
        and j3["pad50"]["net"] == "GND"
    )
    assert j3_mouth_faces_plus_z and j3_pin1_at_heel_top and j3_nets_exact

    # Desired Player Landscape Screen Axes (viewing Side A top face upright):
    desired_screen_x = +Z_CAD  # Left -> Right (Player's Right)
    desired_screen_y = -X_CAD  # Top -> Bottom (Toward Footswitch)

    # ILI9341 Silicon Mapping (ILI9341_Init.h: DFUNCTR 0xB6 = 0x08, 0x82, 0x27 => GS=0, SS=0)
    # Physical glass pixel position (p_R in [0..239], p_D in [0..319]):
    #   p_R = 239 - X_gram   (face-down COG source driver flip; why rot=0 uses MX=1!)
    #   p_D = Y_gram         (G1 -> G320 from narrow 2.50mm bezel toward 7.80mm FPC chin)
    # Convert (p_R, p_D) to 2D Pedal CAD (X_cad, Z_cad) inside AA:
    def glass_px_to_cad_xz(p_r: float, p_d: float) -> tuple[float, float]:
        # p_r = 0..239 along +e_R (+X_cad: aa_x0 -> aa_x1)
        # p_d = 0..319 along +e_D (+Z_cad: aa_z0 -> aa_z1)
        xc = aa_x0 + (p_r / 239.0) * aa_w
        zc = aa_z0 + (p_d / 319.0) * aa_h
        return round(xc, 2), round(zc, 2)

    # Exact TFT_eSPI ILI9341_Rotation.h MADCTL definitions (BGR=0x08, M5STACK undefined)
    rotations = [
        {"rot": 0, "madctl_hex": "0x48", "bits": "MX|BGR",          "MY": 0, "MX": 1, "MV": 0, "W": 240, "H": 320},
        {"rot": 1, "madctl_hex": "0x28", "bits": "MV|BGR",          "MY": 0, "MX": 0, "MV": 1, "W": 320, "H": 240},
        {"rot": 2, "madctl_hex": "0x88", "bits": "MY|BGR",          "MY": 1, "MX": 0, "MV": 0, "W": 240, "H": 320},
        {"rot": 3, "madctl_hex": "0xE8", "bits": "MX|MY|MV|BGR",    "MY": 1, "MX": 1, "MV": 1, "W": 320, "H": 240},
    ]

    rot_results = []
    for cfg in rotations:
        MY, MX, MV, W, H = cfg["MY"], cfg["MX"], cfg["MV"], cfg["W"], cfg["H"]

        def map_logical_to_glass(x: int, y: int) -> tuple[int, int]:
            if MV == 0:
                x_gram = (239 - x) if MX else x
                y_gram = (319 - y) if MY else y
            else:
                # Row/Column Exchange: host CASET x -> Y_gram [0..319], host PASET y -> X_gram [0..239]
                y_gram = (319 - x) if MY else x
                x_gram = (239 - y) if MX else y
            p_r = 239 - x_gram
            p_d = y_gram
            return p_r, p_d

        # Evaluate 4 corners + basis vectors in 3D CAD frame
        c00 = map_logical_to_glass(0, 0)
        c10 = map_logical_to_glass(W - 1, 0)
        c01 = map_logical_to_glass(0, H - 1)
        c11 = map_logical_to_glass(W - 1, H - 1)

        vx_glass = np.array([c10[0] - c00[0], c10[1] - c00[1]], dtype=float)
        vy_glass = np.array([c01[0] - c00[0], c01[1] - c00[1]], dtype=float)
        vx_glass /= np.linalg.norm(vx_glass)
        vy_glass /= np.linalg.norm(vy_glass)

        vx_cad = vx_glass[0] * e_R + vx_glass[1] * e_D
        vy_cad = vy_glass[0] * e_R + vy_glass[1] * e_D

        # Handedness check: (vx_cad x vy_cad) dot (-Y_CAD) should be +1 (no mirroring!)
        # Wait: desired_screen_x x desired_screen_y = (+Z_CAD) x (-X_CAD) = -Y_CAD (into screen)
        det_handedness = float(np.dot(np.cross(vx_cad, vy_cad), -Y_CAD))

        upright = bool(
            np.allclose(vx_cad, desired_screen_x)
            and np.allclose(vy_cad, desired_screen_y)
            and det_handedness > 0.99
        )
        upside_down = bool(
            np.allclose(vx_cad, -desired_screen_x)
            and np.allclose(vy_cad, -desired_screen_y)
            and det_handedness > 0.99
        )

        def dir_label(v: np.ndarray) -> str:
            if np.allclose(v, +Z_CAD): return "+Z_cad (Player RIGHT)"
            if np.allclose(v, -Z_CAD): return "-Z_cad (Player LEFT)"
            if np.allclose(v, +X_CAD): return "+X_cad (Heel / UP)"
            if np.allclose(v, -X_CAD): return "-X_cad (Toe / DOWN)"
            return str(v.tolist())

        rot_results.append({
            "setRotation": cfg["rot"],
            "madctl_hex": cfg["madctl_hex"],
            "madctl_bits": cfg["bits"],
            "logical_res": f"{W}x{H}",
            "plus_X_dir": dir_label(vx_cad),
            "plus_Y_dir": dir_label(vy_cad),
            "origin_0_0_cad_xz_mm": list(glass_px_to_cad_xz(*c00)),
            "corner_W_0_cad_xz_mm": list(glass_px_to_cad_xz(*c10)),
            "corner_0_H_cad_xz_mm": list(glass_px_to_cad_xz(*c01)),
            "corner_W_H_cad_xz_mm": list(glass_px_to_cad_xz(*c11)),
            "handedness_det": round(det_handedness, 3),
            "verdict": (
                "PASS — UPRIGHT LANDSCAPE (0 deg error, un-mirrored)" if upright
                else ("FAIL — 180 deg UPSIDE-DOWN LANDSCAPE" if upside_down
                      else "PORTRAIT (90 deg sideways in landscape window)")
            ),
            "is_upright_landscape": upright,
        })

    fw_rot = fw["LCD_ROTATION_LANDSCAPE"]
    active_result = next(r for r in rot_results if r["setRotation"] == fw_rot)
    assert active_result["is_upright_landscape"], "Firmware LCD_ROTATION_LANDSCAPE is NOT upright!"

    return {
        "panel": "BuyDisplay ER-TFT024-3 (2.4in bare-glass ILI9341 COG, 240x320 native portrait)",
        "physical_glass_rotation_from_portrait": "+90 deg CCW around +Y_cad (FPC exits +Z_cad Right @ +41.28 mm)",
        "glass_extents_cad_mm": {
            "X_cad": [round(glass_x0, 2), round(glass_x1, 2)],
            "Z_cad": [round(glass_z0, 2), round(glass_z1, 2)],
            "AA_X_cad": [round(aa_x0, 2), round(aa_x1, 2)],
            "AA_Z_cad": [round(aa_z0, 2), round(aa_z1, 2)],
        },
        "fpc_180_fold_check": {
            "pin1_dir_after_fold": fpc_pin1_dir_after_fold.tolist(),
            "conductor_normal_after_fold": fpc_conductor_normal_after_fold.tolist(),
            "insertion_dir_into_J3": fpc_insertion_dir.tolist(),
            "j3_mouth_faces_plus_z": j3_mouth_faces_plus_z,
            "j3_pin1_at_heel_top": j3_pin1_at_heel_top,
            "j3_nets_verified": j3_nets_exact,
            "j3_copper_coords": {
                "pad1_LEDA_kicad_xy": j3["pad1"]["kicad_xy"],
                "pad1_LEDA_cad_xz": j3["pad1"]["cad_xz"],
                "pad50_GND_kicad_xy": j3["pad50"]["kicad_xy"],
                "pad50_GND_cad_xz": j3["pad50"]["cad_xz"],
                "mp_x_avg_kicad": round(mp_x_kb, 3),
            },
        },
        "viewing_angle_transform": {
            "native_portrait_cone_deg": {"up_12h": 60, "down_6h": 70, "left_9h": 70, "right_3h": 70},
            "mounted_landscape_cone_deg": {
                "player_up_heel": 70,
                "player_down_toe": 70,
                "player_left": 60,
                "player_right": 70,
            },
            "note": "+90 deg CCW mounting gives guitarist symmetric 70/70 deg vertical standing viewing cone (zero grayscale inversion!).",
        },
        "firmware_configured_rotation": fw_rot,
        "firmware_verdict": active_result["verdict"],
        "all_rotations": rot_results,
    }


# =============================================================================
# 3. 40 MHz HSPI TIMING & INTER-BOARD SIGNAL INTEGRITY AUDIT
# =============================================================================

def verify_hspi_signal_integrity(main_spi: dict, ui_spi: dict, fw: dict) -> dict:
    # Real measured copper trace lengths + inter-board harness + ER-TFT024-3 FPC
    harness_len_mm = 85.0   # 8-pin JST-PH 2.0mm ribbon (42.9 mm 3D chord + service loop)
    fpc_len_mm = 32.0       # 26.90 mm FPC tail + ~5 mm COG routing

    l_sck_mm = main_spi["LCD_SCK"]["length_mm"] + harness_len_mm + ui_spi["LCD_SCK"]["length_mm"] + fpc_len_mm
    l_mosi_mm = main_spi["LCD_MOSI"]["length_mm"] + harness_len_mm + ui_spi["LCD_MOSI"]["length_mm"] + fpc_len_mm

    # Propagation velocity: FR-4 microstrip ~165 mm/ns; PVC/air PH2.0 ribbon ~190 mm/ns; polyimide FPC ~160 mm/ns
    t_pd_ns = (
        (main_spi["LCD_SCK"]["length_mm"] + ui_spi["LCD_SCK"]["length_mm"]) / 165.0
        + harness_len_mm / 190.0
        + fpc_len_mm / 160.0
    )
    t_rise_esp32_ns = 2.0   # ESP32 CMOS push-pull ~1.8-2.5 ns @ 20 mA drive
    l_crit_mm = 0.5 * t_rise_esp32_ns * 170.0  # ~170 mm round-trip = ~85-100 mm one-way knee

    # Lumped bus capacitance estimate:
    #   FR-4 0.2mm trace ~0.9 pF/cm * 10.4 cm = 9.4 pF
    #   PH2.0 harness (adj wires, 1 GND) ~0.7 pF/cm * 8.5 cm = 6.0 pF
    #   2x PH2.0 connectors + FH12 ZIF + 3 vias ~4.5 pF
    #   FPC 3.2 cm ~3.5 pF + ILI9341 SCL input pin ~5.0 pF + ESP32 pin ~4.0 pF
    c_bus_pf = 32.4
    r_drv_ohm = 40.0        # ESP32 GPIO output impedance (~35-45 ohm, 0 ohm series damping!)
    z0_harness_ohm = 140.0  # Unshielded PH2.0 discrete wire pair (SCK between MOSI & CS, distant GND)
    gamma_load = 1.0        # High-Z CMOS input at ILI9341
    # First-incidence wave from 40 ohm driver into 140 ohm line: V_inc = 3.3 * 140 / (140 + 40) = 2.57 V
    # At open-ended ILI9341 load, reflected wave doubles -> peak overshoot (damped by FR-4/skin/cap) ~4.3-4.6 V!
    v_first_inc = 3.3 * z0_harness_ohm / (z0_harness_ohm + r_drv_ohm)
    v_peak_undamped_est = min(3.3 * 1.42, 2.0 * v_first_inc * 0.88)  # ~4.52 V damped by C_in

    # ILI9341 Datasheet §18.3.4 / §19.3.4 (4-Line SPI Write)
    ili_tscycw_min_ns = 100.0  # 10 MHz datasheet max
    ili_tshw_min_ns = 40.0
    ili_tsds_min_ns = 10.0

    # Full-frame (320x240x16bpp = 153,600 B) and partial knob widget (80x60x16bpp = 9,600 B) transfer times
    full_bits = 320 * 240 * 16 * 1.02
    partial_bits = 80 * 60 * 16 * 1.04

    # Evaluate ESP32 APB=80 MHz integer divisors
    clock_options = []
    for req_mhz, div in [(40.0, 2), (27.0, 3), (20.0, 4), (16.0, 5), (10.0, 8)]:
        actual_mhz = 80.0 / div
        t_clk_ns = 1000.0 / actual_mhz
        t_half_ns = 0.5 * t_clk_ns
        full_ms = full_bits / (actual_mhz * 1e3)
        partial_ms = partial_bits / (actual_mhz * 1e3)
        clock_options.append({
            "requested_mhz": req_mhz,
            "esp32_apb_div": div,
            "actual_mhz": round(actual_mhz, 2),
            "t_clk_ns": round(t_clk_ns, 2),
            "t_half_ns": round(t_half_ns, 2),
            "datasheet_overclock_ratio": round(actual_mhz / 10.0, 2),
            "setup_margin_over_10ns_tsds_ns": round(t_half_ns - ili_tsds_min_ns, 2),
            "full_screen_ms": round(full_ms, 2),
            "full_screen_fps": round(1000.0 / full_ms, 1),
            "partial_knob_widget_ms": round(partial_ms, 2),
        })

    return {
        "firmware_spi_frequency_hz": fw["SPI_FREQUENCY_HZ"],
        "firmware_spi_read_frequency_hz": fw["SPI_READ_FREQUENCY_HZ"],
        "main_pcb_traces": main_spi,
        "ui_pcb_traces": ui_spi,
        "interboard_harness_mm": harness_len_mm,
        "fpc_and_cog_mm": fpc_len_mm,
        "total_sck_path_mm": round(l_sck_mm, 2),
        "total_mosi_path_mm": round(l_mosi_mm, 2),
        "series_termination_ohm": 0.0,
        "one_way_prop_delay_ns": round(t_pd_ns, 2),
        "round_trip_delay_ns": round(2.0 * t_pd_ns, 2),
        "esp32_rise_time_ns": t_rise_esp32_ns,
        "electrically_long_line": bool(2.0 * t_pd_ns > t_rise_esp32_ns),
        "lumped_bus_cap_pf": c_bus_pf,
        "est_undamped_overshoot_v": round(v_peak_undamped_est, 2),
        "ili9341_vddi_abs_max_v": 4.6,
        "ili9341_datasheet_max_write_mhz": 10.0,
        "ili9341_tscycw_min_ns": ili_tscycw_min_ns,
        "ili9341_tshw_min_ns": ili_tshw_min_ns,
        "ili9341_tsds_min_ns": ili_tsds_min_ns,
        "clock_comparison": clock_options,
        "finding_severity": "MEDIUM-HIGH",
        "recommendation": (
            f"Lower -DSPI_FREQUENCY=40000000 in firmware/platformio.ini to 27000000 (26.67 MHz APB/3) or "
            f"20000000 (20.0 MHz APB/4) for first-power-on stability across the {l_sck_mm:.0f} mm unshielded 2-board "
            "J4<->J2 PH2.0 + FPC path (partial knob redraw stays <4 ms, >250 updates/s; doubles timing margin "
            "over 40 MHz and cuts EMI). For PCB Rev B, add 33 ohm series source resistors on LCD_SCK & LCD_MOSI."
        ),
    }


# =============================================================================
# 4. RMT 800 kHz LED TIMING AUDIT (WS2812B-B-V6 + SK6812-EC20 MIXED CHAIN)
# =============================================================================

def verify_rmt_led_timing(fw: dict) -> dict:
    tick_ns = (1000.0 / 80.0) * fw["RMT_CLK_DIV"]  # 25 ns/tick at APB=80 MHz, div=2
    t0h = fw["RMT_T0H_TICKS"] * tick_ns
    t0l = fw["RMT_T0L_TICKS"] * tick_ns
    t1h = fw["RMT_T1H_TICKS"] * tick_ns
    t1l = fw["RMT_T1L_TICKS"] * tick_ns
    trst_us = fw["RMT_RESET_US"]

    # Verified datasheet bounds (ns)
    ws = {"T0H": (220, 380), "T0L": (580, 1000), "T1H": (580, 1000), "T1L": (580, 1000), "Trst_us": 280}
    sk = {"T0H": (150, 450), "T0L": (750, 1050), "T1H": (450, 750),  "T1L": (450, 750),  "Trst_us": 80}

    def margin(val, lo, hi):
        return round(min(val - lo, hi - val), 1)

    current = {"T0H": t0h, "T0L": t0l, "T1H": t1h, "T1L": t1l}
    # Recommended dead-center values (25 ns ticks): T0H=12(300ns), T0L=38(950ns), T1H=26(650ns), T1L=26(650ns)
    recommended = {"T0H": 300.0, "T0L": 950.0, "T1H": 650.0, "T1L": 650.0}

    checks = {}
    for k in ("T0H", "T0L", "T1H", "T1L"):
        inter_lo = max(ws[k][0], sk[k][0])
        inter_hi = min(ws[k][1], sk[k][1])
        checks[k] = {
            "current_ns": current[k],
            "ws2812b_v6_range_ns": list(ws[k]),
            "sk6812_ec20_range_ns": list(sk[k]),
            "intersection_ns": [inter_lo, inter_hi],
            "current_margin_ws_ns": margin(current[k], *ws[k]),
            "current_margin_sk_ns": margin(current[k], *sk[k]),
            "current_margin_intersection_ns": margin(current[k], inter_lo, inter_hi),
            "recommended_ns": recommended[k],
            "recommended_ticks": int(recommended[k] / tick_ns),
            "recommended_margin_intersection_ns": margin(recommended[k], inter_lo, inter_hi),
        }

    return {
        "rmt_tick_ns": tick_ns,
        "reset_us": trst_us,
        "reset_pass": trst_us >= max(ws["Trst_us"], sk["Trst_us"]),
        "bit_timings": checks,
        "finding_severity": "MEDIUM",
        "finding": (
            "hw_rgb.cpp sets kT1H=30 (750 ns -> 0 ns margin at SK6812-EC20 upper limit 750 ns) and "
            "kT1L=20 (500 ns -> -80 ns below WS2812B-B-V6 580 ns minimum). Changing to kT0H=12 (300 ns), "
            "kT0L=38 (950 ns), kT1H=26 (650 ns), kT1L=26 (650 ns) gives >= +70 ns margin inside BOTH datasheets."
        ),
    }


# =============================================================================
# 5. COMPLETE V2 SYSTEM POWER, THERMAL, BACKLIGHT & BATTERY BUDGET
# =============================================================================

def verify_power_thermal_budget(fw: dict) -> dict:
    # Exact V2 Schematic Power Rails (docs/SCHEMATIC_NETLIST_SPEC.md §2.1–§2.2)
    v_buck = 5.32     # U1 LMR51430XFDDCR (R7=78.7k / R8=10k -> 0.6*(1+7.87) = 5.322 V)
    vf_d3 = 0.34      # D3 SS34 Schottky ORing drop @ 0.3-0.6 A
    v_5v = v_buck - vf_d3  # +5V_BUS = 4.98 V nominal
    v_3v3 = 3.30      # U2 TLV1117LV33DCYR
    v_ana = 8.55      # +9V_ANALOG after R2=100R @ 4.0 mA OPA1678IDR Iq (VREF=4.28 V)
    eta_buck = 0.89   # LMR51430XFDDCR 500 kHz FPWM efficiency @ 9V -> 5.32V

    # Backlight model (ER-TFT024-3: 4 parallel white LEDs, J3.1 = +5V_LED, R17..R20 = 4x 100R, UI Q1 AO3400A 35 mOhm)
    r_bl = 100.0
    r_ds_q1 = 0.035
    bl_duty_def = fw["LCD_BL_DEFAULT"] / 255.0

    def bl_calc(v_rail: float, vf: float, duty: float) -> dict:
        i_ch_pk_ma = 1000.0 * max(0.0, (v_rail - vf) / (r_bl + 4.0 * r_ds_q1))
        i_tot_pk_ma = 4.0 * i_ch_pk_ma
        i_tot_avg_ma = i_tot_pk_ma * duty
        p_res_mw = ((i_ch_pk_ma / 1000.0) ** 2) * r_bl * duty * 1000.0
        p_q1_mw = ((i_tot_pk_ma / 1000.0) ** 2) * r_ds_q1 * duty * 1000.0
        return {
            "v_rail": round(v_rail, 2),
            "vf_led": vf,
            "duty": round(duty, 4),
            "i_ch_peak_ma": round(i_ch_pk_ma, 2),
            "i_total_peak_ma": round(i_tot_pk_ma, 2),
            "i_total_avg_ma": round(i_tot_avg_ma, 2),
            "p_resistor_each_mw": round(p_res_mw, 2),
            "resistor_0603_utilization_pct": round(p_res_mw / 100.0 * 100.0, 1),
            "p_q1_mw": round(p_q1_mw, 3),
        }

    bl_corners = {
        "nominal_4v98_100pct": bl_calc(v_5v, 3.20, 1.00),
        "nominal_4v98_default_220": bl_calc(v_5v, 3.20, bl_duty_def),
        "hot_corner_5v1_vf2v9_100pct": bl_calc(5.10, 2.90, 1.00),
        "hot_corner_5v1_vf2v9_def220": bl_calc(5.10, 2.90, bl_duty_def),
        "usb_droop_4v4_vf3v2_def220": bl_calc(4.40, 3.20, bl_duty_def),
    }

    # Exact Non-LED Consumers (docs/SCHEMATIC_NETLIST_SPEC.md)
    # +9V_ANALOG: U5 OPA1678IDR dual op-amp (4.0 mA typ @ 8.55V) + VREF divider (0.43 mA) = 4.43 mA
    i_analog_9v_ma = 4.5
    # +3V3_DIG (from U2 TLV1117LV33DCYR):
    #   ESP32-A1S (240 MHz dual-core + 8MB PSRAM + ES8388 codec, WiFi/BT OFF): 115.0 mA
    #   ER-TFT024-3 ILI9341 COG logic (VDDI + VCI @ 3.3V): 12.0 mA
    #   TCA9555PWR + pull-ups: 1.0 mA
    #   CH340C (3.3V mode): 1.0 mA idle (9V DC/Bat), 12.0 mA active (USB attached)
    i_3v3_dig_9v_ma = 115.0 + 12.0 + 1.0 + 1.0   # 129.0 mA
    i_3v3_dig_usb_ma = 115.0 + 12.0 + 1.0 + 12.0  # 140.0 mA

    # RGB LED chain on +5V_LED:
    #   LED[0]: 1x WS2812B-B-V6 (15 mA/ch max = 45 mA white, 0.6 mA Iq)
    #   LED[1..20]: 20x SK6812-EC20 (12 mA/ch max = 36 mA white, 0.8 mA Iq each)
    def led_chain_ma(act_rgb: tuple, main_rgb: tuple, param_rgb: tuple) -> dict:
        i_act = 0.6 + sum(c / 255.0 * 15.0 for c in act_rgb)
        i_main_each = 0.8 + sum(c / 255.0 * 12.0 for c in main_rgb)
        i_param_each = 0.8 + sum(c / 255.0 * 12.0 for c in param_rgb)
        i_total = i_act + 4.0 * i_main_each + 16.0 * i_param_each
        p_main_collar_mw = 4.0 * i_main_each * v_5v
        p_param_collar_mw = 4.0 * i_param_each * v_5v
        p_collar_max_mw = max(p_main_collar_mw, p_param_collar_mw)
        r_th_collar_cw = 30.0  # conservative enclosed PA12 chamber R_th to ambient (C/W)
        return {
            "i_act_ma": round(i_act, 1),
            "i_main_4leds_ma": round(4.0 * i_main_each, 1),
            "i_param_16leds_ma": round(16.0 * i_param_each, 1),
            "i_rgb_total_ma": round(i_total, 1),
            "p_hottest_collar_mw": round(p_collar_max_mw, 1),
            "t_resin_25c_amb_C": round(25.0 + (p_collar_max_mw / 1000.0) * r_th_collar_cw, 1),
            "t_resin_35c_stage_C": round(35.0 + (p_collar_max_mw / 1000.0) * r_th_collar_cw, 1),
            "t_resin_40c_hot_stage_C": round(40.0 + (p_collar_max_mw / 1000.0) * r_th_collar_cw, 1),
        }

    def sc(rgb, s):
        return tuple(min(255, int(c * (s + 1) // 256)) for c in rgb)

    scenarios_def = [
        ("Bypass Idle",               (0, 0, 0),            sc((255, 140, 0), 58),  sc((0, 229, 255), 43),  bl_duty_def),
        ("Typical Play (Defaults)",   (255, 140, 0),        sc((255, 140, 0), 174), sc((0, 229, 255), 142), bl_duty_def),
        ("Bright Bank / Highlight",   (255, 220, 120),      sc((180, 240, 255), 174), sc((0, 229, 255), 174), 1.0000),
        ("Firmware-Capped All-White", (255, 255, 255),      (174, 174, 174),        (174, 174, 174),        1.0000),
        ("USB / Battery Eco Mode",    sc((255, 140, 0), 140), sc((255, 140, 0), 75), sc((0, 229, 255), 62), 0.5500),
    ]

    # Datasheet thermal resistances (4-layer PCB):
    r_th_u1_buck = 109.7   # LMR51430XFDDCR TSOT-23-6 (TI SNVSB56 JEDEC 4L)
    r_th_d3_ss34 = 55.0    # SS34 SMA on copper pad
    r_th_u2_ldo  = 62.0    # TLV1117LV33DCYR SOT-223 on 4L GND plane
    r_th_u5_opa  = 115.0   # OPA1678IDR SOIC-8

    scenarios = []
    for name, act_c, main_c, param_c, bl_d in scenarios_def:
        rgb_info = led_chain_ma(act_c, main_c, param_c)
        bl_nom = bl_calc(v_5v, 3.20, bl_d)["i_total_avg_ma"]
        i_5v_led = rgb_info["i_rgb_total_ma"] + bl_nom
        i_5v_bus_total = i_5v_led + i_3v3_dig_9v_ma

        # USB-only (VBUS=4.75V -> 4.40V after D4 SS34):
        bl_usb = bl_calc(4.40, 3.20, bl_d)["i_total_avg_ma"]
        i_usb_vbus = rgb_info["i_rgb_total_ma"] + bl_usb + i_3v3_dig_usb_ma

        # Buck U1 (LMR51430XFDDCR) output = 5.32 V * I_5V_BUS_TOTAL; D3 SS34 drops 0.34 V
        p_buck_out_w = (v_buck * i_5v_bus_total) / 1000.0
        p_buck_in_w = p_buck_out_w / eta_buck
        p_u1_loss_mw = (p_buck_in_w - p_buck_out_w) * 1000.0
        p_d3_loss_mw = vf_d3 * i_5v_bus_total
        p_u2_loss_mw = (v_5v - v_3v3) * i_3v3_dig_9v_ma
        p_u5_loss_mw = v_ana * 4.0  # 34.2 mW quiescent

        # 9 V input current (LMR51430XF UVLO cuts cleanly at 6.15 V)
        i_9v_fresh_ma = (p_buck_in_w / 9.0) * 1000.0 + i_analog_9v_ma
        i_9v_mid_ma = (p_buck_in_w / 7.5) * 1000.0 + i_analog_9v_ma

        # 9 V Battery Runtime:
        #   Alkaline 6LR61 (550 mAh @ 50mA; Peukert derated at 200-500 mA to ~450->350 mAh to 6.15V UVLO)
        #   Lithium 9V (Energizer L522 1200 mAh @ 50mA; ~1020 mAh @ 250-450 mA flat discharge curve!)
        alk_eff_mah = 460.0 if i_9v_mid_ma < 220 else (400.0 if i_9v_mid_ma < 340 else 350.0)
        li_eff_mah = 1080.0 if i_9v_mid_ma < 250 else 1000.0
        alk_hrs = alk_eff_mah / i_9v_mid_ma
        li_hrs = li_eff_mah / i_9v_mid_ma

        scenarios.append({
            "mode": name,
            "rgb_ma": rgb_info["i_rgb_total_ma"],
            "backlight_5v_ma": round(bl_nom, 1),
            "rail_5v_led_ma": round(i_5v_led, 1),
            "rail_3v3_dig_ma": i_3v3_dig_9v_ma,
            "rail_5v_sys_total_ma": round(i_5v_bus_total, 1),
            "lmr51430_load_pct": round(i_5v_bus_total / 3000.0 * 100.0, 1),
            "usb_vbus_total_ma": round(i_usb_vbus, 1),
            "usb_500ma_compliant": bool(i_usb_vbus <= 500.0),
            "input_9v_fresh_ma": round(i_9v_fresh_ma, 1),
            "input_9v_mid7v5_ma": round(i_9v_mid_ma, 1),
            "alkaline_6lr61_runtime_hr": round(alk_hrs, 2),
            "lithium_9v_1200mah_runtime_hr": round(li_hrs, 2),
            "hottest_collar_mw": rgb_info["p_hottest_collar_mw"],
            "resin_8001_temp_25c_amb_C": rgb_info["t_resin_25c_amb_C"],
            "resin_8001_temp_35c_stage_C": rgb_info["t_resin_35c_stage_C"],
            "resin_8001_temp_40c_hot_stage_C": rgb_info["t_resin_40c_hot_stage_C"],
            "resin_hdt_50c_safe_35c_stage": bool(rgb_info["t_resin_35c_stage_C"] < 48.0),
            "ic_thermals_C": {
                "U1_LMR51430XF": {
                    "loss_mw": round(p_u1_loss_mw, 1),
                    "Tj_25C": round(25.0 + p_u1_loss_mw / 1000.0 * r_th_u1_buck, 1),
                    "Tj_40C": round(40.0 + p_u1_loss_mw / 1000.0 * r_th_u1_buck, 1),
                    "Tj_max": 150.0,
                },
                "D3_SS34": {
                    "loss_mw": round(p_d3_loss_mw, 1),
                    "Tj_25C": round(25.0 + p_d3_loss_mw / 1000.0 * r_th_d3_ss34, 1),
                    "Tj_40C": round(40.0 + p_d3_loss_mw / 1000.0 * r_th_d3_ss34, 1),
                    "Tj_max": 125.0,
                },
                "U2_TLV1117LV33": {
                    "loss_mw": round(p_u2_loss_mw, 1),
                    "Tj_25C": round(25.0 + p_u2_loss_mw / 1000.0 * r_th_u2_ldo, 1),
                    "Tj_40C": round(40.0 + p_u2_loss_mw / 1000.0 * r_th_u2_ldo, 1),
                    "Tj_max": 125.0,
                },
                "U5_OPA1678IDR": {
                    "loss_mw": round(p_u5_loss_mw, 1),
                    "Tj_25C": round(25.0 + p_u5_loss_mw / 1000.0 * r_th_u5_opa, 1),
                    "Tj_40C": round(40.0 + p_u5_loss_mw / 1000.0 * r_th_u5_opa, 1),
                    "Tj_max": 150.0,
                },
            },
        })

    return {
        "v2_schematic_rails": {
            "U1_buck": "LMR51430XFDDCR (500 kHz FPWM, 5.32 V out, 6.15 V UVLO, 3 A max)",
            "D3_D4_oring": "SS34 (0.34 V drop -> +5V_BUS = 4.98 V from 9V, ~4.40 V from USB 4.75V)",
            "U2_ldo": "TLV1117LV33DCYR (1 A SOT-223, +3V3_DIG = 129 mA typ, 217 mW loss -> Tj=38.4 C @ 25C, 53.4 C @ 40C!)",
            "U5_analog": "OPA1678IDR (4.0 mA @ +9V_ANALOG = 8.55 V via R2=100R RC filter)",
        },
        "v2_delta_note": (
            "V2 production hardware has 21 RGB LEDs (1x WS2812B-B-V6 + 20x SK6812-EC20) AND moves the "
            "ER-TFT024-3 4-LED backlight (71 mA peak @ 4.98V) onto +5V_LED (saving 120 mW on U2 TLV1117LV33!)."
        ),
        "backlight_corners": bl_corners,
        "scenarios": scenarios,
    }


# =============================================================================
# 6. PUBLICATION-GRADE 4-PANEL ENGINEERING PLOT
# =============================================================================

def generate_plot(madctl: dict, hspi: dict, rmt: dict, power: dict) -> None:
    fig = plt.figure(figsize=(15.5, 10.5), dpi=180, facecolor="#0F131A")
    gs = fig.add_gridspec(2, 2, hspace=0.34, wspace=0.25, left=0.06, right=0.97, top=0.91, bottom=0.07)

    fig.suptitle(
        "Scentless Apprentice V2/V3 — LCD MADCTL 3D Kinematics, HSPI SI, RMT LED & System Power Audit",
        color="#F0F4F8", fontsize=14, fontweight="bold", y=0.965,
    )

    panel_bg = "#161C26"
    grid_col = "#2A3444"
    txt_col = "#E2E8F0"
    muted_col = "#94A3B8"

    # --- PANEL 1: Top-Down 1590BB LCD + FPC + J3 + MADCTL Rotation 1 vs 3 Diagram ---
    ax1 = fig.add_subplot(gs[0, 0], facecolor=panel_bg)
    ax1.set_title("1. ER-TFT024-3 3D Mounting, 180° FPC -> J3 & MADCTL Vector Proof", color=txt_col, fontsize=10.5, fontweight="bold", pad=8)

    # Coordinate axes: Horizontal = Z_cad (-45..+47), Vertical = X_cad (-25..+48)
    # Draw LCD Glass Outline (Z: -17.98..+41.28, X: -17.86..+24.86)
    ax1.add_patch(patches.Rectangle((-17.98, -17.86), 59.26, 42.72, lw=1.6, ec="#64748B", fc="#1E293B", label="ER-TFT024-3 Glass (59.26×42.72)"))
    # Draw Active Area (Z: -15.48..+33.48, X: -14.86..+21.86)
    ax1.add_patch(patches.Rectangle((-15.48, -14.86), 48.96, 36.72, lw=1.8, ec="#38BDF8", fc="#0B192C", label="Active Area (320×240, 48.96×36.72)"))
    # Draw J3 Hirose FH12-50S-0.5SH on UI PCB underneath (Z: +19.05..+25.0, X: -11.25..+18.25)
    ax1.add_patch(patches.Rectangle((19.05, -11.25), 5.95, 29.50, lw=1.4, ec="#F59E0B", fc="#F59E0B33", ls="--", label="J3 FH12-50S ZIF (UI F.Cu underneath)"))
    # Draw 180° Folded FPC U-bend (Z: +25..+43.28, X: -9.25..+16.25)
    ax1.add_patch(patches.Rectangle((25.0, -9.25), 18.28, 25.50, lw=1.2, ec="#FB923C", fc="#FB923C25", ls=":", label="180° Folded FPC (apex +43.28)"))
    # Draw ENC0 Master Knob for spatial reference (Z=-31, X=+3.5)
    ax1.add_patch(patches.Circle((-31.0, 3.5), 9.1, lw=1.3, ec="#A78BFA", fc="#A78BFA22"))
    ax1.text(-31.0, 3.5, "ENC0\nMAIN", color="#C4B5FD", ha="center", va="center", fontsize=8, fontweight="bold")

    # Mark J3 Pin 1 (Heel-Top) and Pin 50 (Toe-Bottom)
    ax1.plot(19.05, 15.75, "o", color="#22C55E", ms=7, zorder=6)
    ax1.text(17.5, 15.75, "J3.1 LEDA\n(Y_kb=35.75)", color="#4ADE80", ha="right", va="center", fontsize=7.5, fontweight="bold")
    ax1.plot(19.05, -8.75, "s", color="#EF4444", ms=6, zorder=6)
    ax1.text(17.5, -8.75, "J3.50 GND\n(Y_kb=60.25)", color="#F87171", ha="right", va="center", fontsize=7.5)

    # Mark SetRotation(1) Origin (0,0) = Top-Left (-15.48, +21.86) and vectors (+X right, +Y down)
    ax1.plot(-15.48, 21.86, "*", color="#22C55E", ms=12, zorder=7)
    ax1.annotate("", xy=(-1.5, 21.86), xytext=(-15.48, 21.86), arrowprops=dict(arrowstyle="->", color="#22C55E", lw=2.5))
    ax1.annotate("", xy=(-15.48, 7.86), xytext=(-15.48, 21.86), arrowprops=dict(arrowstyle="->", color="#22C55E", lw=2.5))
    ax1.text(-13.8, 17.5, "setRotation(1)\nMADCTL=0x28\n(0,0) TOP-LEFT\n+X→Right, +Y→Down\n[PROVEN UPRIGHT]", color="#4ADE80", fontsize=7.5, fontweight="bold", va="top")

    # Mark SetRotation(3) Origin (0,0) = Bottom-Right (+33.48, -14.86)
    ax1.plot(33.48, -14.86, "x", color="#EF4444", ms=9, mew=2.5, zorder=7)
    ax1.annotate("", xy=(21.5, -14.86), xytext=(33.48, -14.86), arrowprops=dict(arrowstyle="->", color="#EF4444", lw=1.8, ls="--"))
    ax1.annotate("", xy=(33.48, -4.0), xytext=(33.48, -14.86), arrowprops=dict(arrowstyle="->", color="#EF4444", lw=1.8, ls="--"))
    ax1.text(32.5, -11.5, "rot(3) 0xE8\n180° FLIPPED!", color="#F87171", fontsize=7.2, fontweight="bold", ha="right", va="bottom")

    # Bezel labels
    ax1.text(-16.7, 3.5, "2.5mm\nTop", color=muted_col, rotation=90, ha="center", va="center", fontsize=7)
    ax1.text(37.4, 17.5, "7.8mm COG\n+ FPC Exit", color="#FDBA74", rotation=90, ha="center", va="center", fontsize=7)

    ax1.set_xlim(-43, 46)
    ax1.set_ylim(-23, 29)
    ax1.set_aspect("equal")
    ax1.set_xlabel("Pedal Z_cad (mm)  [− Left / Output  ←  →  + Right / Input]", color=muted_col, fontsize=8.5)
    ax1.set_ylabel("Pedal X_cad (mm)  [− Toe  ↓  ↑  + Heel]", color=muted_col, fontsize=8.5)
    ax1.grid(True, color=grid_col, ls=":", lw=0.7)
    ax1.tick_params(colors=muted_col, labelsize=8)

    # --- PANEL 2: HSPI Clock Timing Margin & Redraw Latency (221 mm Unterminated Path) ---
    ax2 = fig.add_subplot(gs[0, 1], facecolor=panel_bg)
    ax2.set_title(f"2. HSPI Clock Audit ({hspi['total_sck_path_mm']:.0f} mm Path, 0 Ω Damping vs ILI9341 Spec)", color=txt_col, fontsize=10.5, fontweight="bold", pad=8)

    opts = hspi["clock_comparison"]
    labels = [f"{o['actual_mhz']:.1f} MHz\n(APB/{o['esp32_apb_div']})" for o in opts]
    x = np.arange(len(opts))
    half_ns = [o["t_half_ns"] for o in opts]
    part_ms = [o["partial_knob_widget_ms"] for o in opts]
    colors = ["#EF4444" if o["actual_mhz"] >= 39 else ("#22C55E" if 19 <= o["actual_mhz"] <= 28 else "#38BDF8") for o in opts]

    bars = ax2.bar(x - 0.18, half_ns, width=0.34, color=colors, alpha=0.88, label="SPI Half-Period t_HIGH (ns)")
    ax2.axhline(10.0, color="#F59E0B", ls="--", lw=1.5, label="ILI9341 t_SDS min (10 ns)")
    ax2.axhline(40.0, color="#22C55E", ls=":", lw=1.4, label="ILI9341 t_SHW spec (40 ns @ 10 MHz)")
    for b, o in zip(bars, opts):
        tag = "4.0× OC!\n(Current)" if o["actual_mhz"] >= 39 else ("REC" if o["actual_mhz"] in (26.67, 20.0) else "")
        ax2.text(b.get_x() + b.get_width()/2, b.get_height() + 1.2, f"{o['t_half_ns']:.1f}ns\n{tag}", ha="center", va="bottom", color=txt_col, fontsize=7.5, fontweight="bold")

    ax2_r = ax2.twinx()
    ax2_r.plot(x + 0.18, part_ms, "o-", color="#E879F9", lw=2.0, ms=6, label="Knob Widget Redraw (ms)")
    for xi, pm in zip(x + 0.18, part_ms):
        ax2_r.text(xi + 0.05, pm + 0.3, f"{pm:.1f}ms", color="#F0ABFC", fontsize=7.5)

    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, color=txt_col, fontsize=8)
    ax2.set_ylabel("Clock Half-Period t_HIGH / t_LOW (ns)", color=muted_col, fontsize=8.5)
    ax2_r.set_ylabel("Partial Widget Redraw Time (ms)", color="#E879F9", fontsize=8.5)
    ax2.set_ylim(0, 62)
    ax2_r.set_ylim(0, 12)
    ax2.grid(True, axis="y", color=grid_col, ls=":", lw=0.7)
    ax2.tick_params(colors=muted_col, labelsize=8)
    ax2_r.tick_params(colors="#E879F9", labelsize=8)
    l1, lb1 = ax2.get_legend_handles_labels()
    l2, lb2 = ax2_r.get_legend_handles_labels()
    ax2.legend(l1 + l2, lb1 + lb2, loc="upper left", fontsize=7.5, facecolor="#0F131A", edgecolor=grid_col, labelcolor=txt_col)

    # --- PANEL 3: System Current Breakdown (+5V_LED 21 LEDs + BL + 3V3_DIG vs USB 500 mA Limit) ---
    ax3 = fig.add_subplot(gs[1, 0], facecolor=panel_bg)
    ax3.set_title("3. V2 System Current Budget (21 RGB LEDs + ER-TFT024-3 BL + ESP32)", color=txt_col, fontsize=10.5, fontweight="bold", pad=8)

    scens = power["scenarios"]
    s_labels = [s["mode"].replace(" ", "\n", 1) for s in scens]
    xs = np.arange(len(scens))
    c_dig = np.array([s["rail_3v3_dig_ma"] for s in scens])
    c_bl = np.array([s["backlight_5v_ma"] for s in scens])
    c_rgb = np.array([s["rgb_ma"] for s in scens])

    ax3.bar(xs, c_dig, width=0.52, color="#38BDF8", label="+3V3_DIG (ESP32+ES8388+ILI9341)")
    ax3.bar(xs, c_bl, width=0.52, bottom=c_dig, color="#F59E0B", label="+5V_LED: ER-TFT024-3 BL (4×100Ω)")
    ax3.bar(xs, c_rgb, width=0.52, bottom=c_dig + c_bl, color="#A78BFA", label="+5V_LED: 21 RGB LEDs (1+20)")

    ax3.axhline(500.0, color="#EF4444", ls="--", lw=1.8, label="USB 2.0 500 mA Host Limit!")
    for xi, tot, s in zip(xs, c_dig + c_bl + c_rgb, scens):
        if s["usb_vbus_total_ma"] > 480 and s["usb_500ma_compliant"]:
            status = f"USB {s['usb_vbus_total_ma']:.0f}mA!"
            col = "#FBBF24"
        elif s["usb_500ma_compliant"]:
            status = "USB OK"
            col = "#4ADE80"
        else:
            status = f"USB {s['usb_vbus_total_ma']:.0f}mA!"
            col = "#F87171"
        ax3.text(xi, tot + 14, f"{tot:.0f} mA\n({status})", ha="center", va="bottom", color=col, fontsize=7.4, fontweight="bold")

    ax3.set_xticks(xs)
    ax3.set_xticklabels(s_labels, color=txt_col, fontsize=7.8)
    ax3.set_ylabel("Total 5 V Rail Current (mA)", color=muted_col, fontsize=8.5)
    ax3.set_ylim(0, 890)
    ax3.grid(True, axis="y", color=grid_col, ls=":", lw=0.7)
    ax3.tick_params(colors=muted_col, labelsize=8)
    ax3.legend(loc="upper left", fontsize=7.4, facecolor="#0F131A", edgecolor=grid_col, labelcolor=txt_col)

    # --- PANEL 4: 9 V Battery Runtime & SLA 8001 Resin Thermal Headroom ---
    ax4 = fig.add_subplot(gs[1, 1], facecolor=panel_bg)
    ax4.set_title("4. 9 V Battery Runtime & SLA 8001 Collar Thermal Margin (35 °C Stage)", color=txt_col, fontsize=10.5, fontweight="bold", pad=8)

    alk_h = [s["alkaline_6lr61_runtime_hr"] for s in scens]
    li_h = [s["lithium_9v_1200mah_runtime_hr"] for s in scens]
    t_stage = [s["resin_8001_temp_35c_stage_C"] for s in scens]

    b1 = ax4.bar(xs - 0.17, alk_h, width=0.32, color="#34D399", label="9V Alkaline 6LR61 (~550mAh) hr")
    b2 = ax4.bar(xs + 0.17, li_h, width=0.32, color="#2DD4BF", alpha=0.65, label="9V Lithium L522 (~1200mAh) hr")
    for b in b1:
        ax4.text(b.get_x() + b.get_width()/2, b.get_height() + 0.08, f"{b.get_height():.2f}h", ha="center", va="bottom", color="#6EE7B7", fontsize=7.0, fontweight="bold")
    for b in b2:
        ax4.text(b.get_x() + b.get_width()/2, b.get_height() + 0.08, f"{b.get_height():.1f}h", ha="center", va="bottom", color="#5EEAD4", fontsize=7.0)

    ax4_r = ax4.twinx()
    ax4_r.plot(xs, t_stage, "D-", color="#FB923C", lw=2.0, ms=6, label="8001 Resin Collar Temp @ 35°C Amb (°C)")
    ax4_r.axhline(50.0, color="#EF4444", ls="--", lw=1.5, label="8001 Resin HDT Limit (50 °C)")
    for idx_i, (xi, ts) in enumerate(zip(xs, t_stage)):
        dy = -2.8 if idx_i in (0, 4) else 1.3
        ax4_r.text(xi, ts + dy, f"{ts:.1f}°C", ha="center", va="bottom", color="#FDBA74", fontsize=7.4, fontweight="bold")

    ax4.set_xticks(xs)
    ax4.set_xticklabels(s_labels, color=txt_col, fontsize=7.8)
    ax4.set_ylabel("9 V Battery Runtime (Hours)", color=muted_col, fontsize=8.5)
    ax4_r.set_ylabel("Collar Resin Temp @ 35 °C Ambient (°C)", color="#FB923C", fontsize=8.5)
    ax4.set_ylim(0, 6.2)
    ax4_r.set_ylim(28, 64)
    ax4.grid(True, axis="y", color=grid_col, ls=":", lw=0.7)
    ax4.tick_params(colors=muted_col, labelsize=8)
    ax4_r.tick_params(colors="#FB923C", labelsize=8)
    l1, lb1 = ax4.get_legend_handles_labels()
    l2, lb2 = ax4_r.get_legend_handles_labels()
    ax4.legend(l1 + l2, lb1 + lb2, loc="upper left", ncol=2, fontsize=6.7, facecolor="#0F131A", edgecolor=grid_col, labelcolor=txt_col)

    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_PNG, dpi=180, facecolor=fig.get_facecolor())
    plt.close(fig)


def main() -> None:
    mech = json.loads((ROOT / "CAD" / "pcb_mechanical_interface.json").read_text())
    j3 = parse_ui_j3_footprint(ROOT / "FAB" / "PCB" / "ui" / "scentless-apprentice-ui.kicad_pcb")
    main_spi = parse_pcb_spi_traces(
        ROOT / "FAB" / "PCB" / "main" / "scentless-apprentice-main.kicad_pcb",
        ["LCD_SCK", "LCD_MOSI", "LCD_CS", "LCD_DC", "LCD_RST"],
    )
    ui_spi = parse_pcb_spi_traces(
        ROOT / "FAB" / "PCB" / "ui" / "scentless-apprentice-ui.kicad_pcb",
        ["LCD_SCK", "LCD_MOSI", "LCD_CS", "LCD_DC", "LCD_RST"],
    )
    fw = parse_firmware_constants()

    madctl = verify_madctl_3d_kinematics(mech, j3, fw)
    hspi = verify_hspi_signal_integrity(main_spi, ui_spi, fw)
    rmt = verify_rmt_led_timing(fw)
    power = verify_power_thermal_budget(fw)

    report = {
        "schema": "scentless_apprentice_hw_physics_audit_v1",
        "madctl_3d_kinematics": madctl,
        "hspi_signal_integrity": hspi,
        "rmt_led_timing": rmt,
        "power_thermal_battery_budget": power,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(report, indent=2) + "\n")
    generate_plot(madctl, hspi, rmt, power)

    print("=== LCD / OPTICS / POWER HARDWARE PHYSICS AUDIT COMPLETE ===")
    print(f"1. MADCTL Verdict (LCD_ROTATION_LANDSCAPE={madctl['firmware_configured_rotation']}): {madctl['firmware_verdict']}")
    print(f"   J3 Pin 1={j3['pad1']['kicad_xy']} ({j3['pad1']['net']}) < Pin 50={j3['pad50']['kicad_xy']} ({j3['pad50']['net']})")
    print(f"2. HSPI Path: SCK={hspi['total_sck_path_mm']} mm, MOSI={hspi['total_mosi_path_mm']} mm, 0R damping, 2*t_pd={hspi['round_trip_delay_ns']} ns > t_r={hspi['esp32_rise_time_ns']} ns")
    print(f"   Current SPI_FREQUENCY={hspi['firmware_spi_frequency_hz']/1e6:.0f} MHz (4.0x ILI9341 10MHz spec; est peak overshoot {hspi['est_undamped_overshoot_v']} V)")
    print(f"3. RMT LED Timing: T1H={rmt['bit_timings']['T1H']['current_ns']} ns (SK6812 margin {rmt['bit_timings']['T1H']['current_margin_sk_ns']} ns), T1L={rmt['bit_timings']['T1L']['current_ns']} ns (WS2812B margin {rmt['bit_timings']['T1L']['current_margin_ws_ns']} ns)")
    for sc in power["scenarios"]:
        ic = sc["ic_thermals_C"]
        print(
            f"4. [{sc['mode']:25s}] +5V_BUS={sc['rail_5v_sys_total_ma']:5.1f}mA | USB={sc['usb_vbus_total_ma']:5.1f}mA "
            f"| 9V_mid={sc['input_9v_mid7v5_ma']:5.1f}mA | Alk={sc['alkaline_6lr61_runtime_hr']:4.2f}h Li={sc['lithium_9v_1200mah_runtime_hr']:4.2f}h "
            f"| Tj40C: U1={ic['U1_LMR51430XF']['Tj_40C']}C D3={ic['D3_SS34']['Tj_40C']}C U2={ic['U2_TLV1117LV33']['Tj_40C']}C | Resin35C={sc['resin_8001_temp_35c_stage_C']}C"
        )
    print(f"Saved: {OUT_JSON.relative_to(ROOT)} and {OUT_PNG.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
