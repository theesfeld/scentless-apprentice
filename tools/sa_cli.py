#!/usr/bin/env python3
"""
Scentless Apprentice V3.1 — USB-C Pedal Studio & Library CLI (115200 baud)

Supports the complete V3.1 USB-C Serial CLI JSON protocol:
  - Inspect on-board storage & installed models (`info`, `list`)
  - Upload iconic pedal models from the local library or custom JSON (`upload`)
  - Remove models from the pedal's on-board LittleFS memory (`remove`)
  - Export installed recipes to JSON for backup/sharing (`export`)
  - Restore the built-in factory library (`factory-reset`)
  - Read & update global device settings (`get-config`, `set-config`)
  - Inspect per-pedal live defaults, saved last settings & LED (`pedal-state`)
  - Customize per-pedal LED color, defaults, last settings & labels (`set-custom`)

Usage examples:
  python3 tools/sa_cli.py ports
  python3 tools/sa_cli.py info
  python3 tools/sa_cli.py list
  python3 tools/sa_cli.py upload ibanez-ts808 proco-rat2
  python3 tools/sa_cli.py upload --category Fuzz
  python3 tools/sa_cli.py upload all
  python3 tools/sa_cli.py upload ./my-custom-fuzz.json
  python3 tools/sa_cli.py remove boss-ds1
  python3 tools/sa_cli.py export klon-centaur -o klon.json
  python3 tools/sa_cli.py get-config
  python3 tools/sa_cli.py set-config --tuner-trigger double_tap --tuner-ref-hz 440 --remember-last on
  python3 tools/sa_cli.py pedal-state ibanez-ts808
  python3 tools/sa_cli.py set-custom ibanez-ts808 --led #00E5FF --save-last-as-default
  python3 tools/sa_cli.py factory-reset --yes
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
LIBRARY_DIR = REPO_ROOT / "library"
CATALOG_JSON = LIBRARY_DIR / "catalog.json"
PEDALS_DIR = LIBRARY_DIR / "pedals"

CATEGORY_NAMES = [
    "Overdrive",
    "Distortion",
    "Fuzz",
    "Boost & Preamp",
    "Amp & Cab Sim",
    "Dynamics & EQ",
    "Filter & Wah",
    "Modulation",
    "Delay & Echo",
    "Reverb",
    "Pitch & Synth",
    "Utility",
]

INPUT_PAD_NAMES = [
    "0: Active / Hot",
    "1: Humbucker",
    "2: Single-Coil",
    "3: Vintage Low",
    "4: Ultra Boost",
]

LED_PRESET_NAMES = [
    "0: Auto (Per-Pedal Color)",
    "1: Cyan",
    "2: Red",
    "3: Emerald",
    "4: Amber",
    "5: Magenta",
    "6: Violet",
    "7: White",
]

# Preferred USB-UART bridge VIDs for ESP32-A1S boards (CP210x, CH340, FTDI, Espressif)
ESP32_VIDS = {0x10C4, 0x1A86, 0x0403, 0x303A}


def _require_pyserial():
    try:
        import serial  # type: ignore
        import serial.tools.list_ports  # type: ignore
        return serial
    except ImportError:
        sys.stderr.write(
            "Error: pyserial is required for USB-C serial communication.\n"
            "Install it with:  pip install pyserial\n"
        )
        sys.exit(2)


def detect_serial_ports() -> List[Dict[str, Any]]:
    serial = _require_pyserial()
    ports = []
    for p in serial.tools.list_ports.comports():
        score = 0
        if p.vid in ESP32_VIDS:
            score += 10
        desc_lower = f"{p.description or ''} {p.manufacturer or ''} {p.device}".lower()
        for kw in ("cp210", "ch340", "ch341", "ftdi", "usb-serial", "uart", "ttyusb", "cu.usbserial", "slab"):
            if kw in desc_lower:
                score += 5
        ports.append({
            "device": p.device,
            "description": p.description or "",
            "manufacturer": p.manufacturer or "",
            "vid": p.vid,
            "pid": p.pid,
            "score": score,
        })
    ports.sort(key=lambda x: (-x["score"], x["device"]))
    return ports


def resolve_port(explicit_port: Optional[str]) -> str:
    if explicit_port:
        return explicit_port
    env_port = os.environ.get("SA_PORT")
    if env_port:
        return env_port
    ports = detect_serial_ports()
    if not ports:
        sys.stderr.write(
            "Error: No USB-C serial port detected. Plug in Scentless Apprentice or pass --port.\n"
        )
        sys.exit(1)
    best = ports[0]
    if best["score"] == 0 and len(ports) > 1:
        sys.stderr.write("Multiple serial ports found; please specify --port:\n")
        for p in ports:
            sys.stderr.write(f"  {p['device']}  ({p['description']})\n")
        sys.exit(1)
    return best["device"]


class PedalSerialClient:
    """Line-oriented JSON client for Scentless Apprentice V3 SerialCli (115200 baud)."""

    def __init__(self, port: str, baud: int = 115200, timeout: float = 3.0, verbose: bool = False):
        self.port = port
        self.baud = baud
        self.timeout = timeout
        self.verbose = verbose
        self._ser = None

    def __enter__(self) -> "PedalSerialClient":
        serial = _require_pyserial()
        self._ser = serial.Serial()
        self._ser.port = self.port
        self._ser.baudrate = self.baud
        self._ser.timeout = 0.25
        self._ser.write_timeout = self.timeout
        # Avoid toggling DTR/RTS to prevent resetting the ESP32 when opening port
        self._ser.dtr = False
        self._ser.rts = False
        self._ser.open()
        time.sleep(0.15)
        self._ser.reset_input_buffer()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._ser is not None:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None

    def send_command(self, cmd: str, timeout: Optional[float] = None) -> Dict[str, Any]:
        assert self._ser is not None
        deadline = time.monotonic() + (timeout if timeout is not None else self.timeout)
        wire = (cmd.strip() + "\n").encode("utf-8")
        if self.verbose:
            sys.stderr.write(f">>> {cmd[:140]}{'...' if len(cmd) > 140 else ''}\n")
        self._ser.reset_input_buffer()
        self._ser.write(wire)
        self._ser.flush()

        buf = bytearray()
        while time.monotonic() < deadline:
            chunk = self._ser.readline()
            if not chunk:
                continue
            line = chunk.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            if self.verbose:
                sys.stderr.write(f"<<< {line[:160]}{'...' if len(line) > 160 else ''}\n")
            # Ignore any ESP32 boot/log lines until we receive a JSON object line
            if line.startswith("{") and line.endswith("}"):
                try:
                    return json.loads(line)
                except json.JSONDecodeError:
                    pass
            else:
                buf.extend(chunk)
        raise TimeoutError(
            f"Timed out waiting for JSON response to `{cmd.split()[0]}` on {self.port}"
        )


def load_local_catalog() -> Dict[str, Any]:
    if CATALOG_JSON.exists():
        with CATALOG_JSON.open("r", encoding="utf-8") as f:
            return json.load(f)
    # Fallback: scan library/pedals/*.json
    pedals = []
    if PEDALS_DIR.is_dir():
        for p in sorted(PEDALS_DIR.glob("*.json")):
            with p.open("r", encoding="utf-8") as f:
                pedals.append(json.load(f))
    return {"version": "3.0.0", "pedals": pedals}


def recipe_to_wire_json(recipe: Dict[str, Any]) -> str:
    """Build a compact single-line JSON matching PedalLibrary::parseRecipeJson."""
    payload = {
        "slug": str(recipe["slug"])[:31],
        "name": str(recipe["name"])[:35],
        "brand": str(recipe.get("brand", ""))[:19],
        "year": int(recipe.get("year", 0)),
        "category": int(recipe["category"]),
        "engine": recipe["engine"],
        "trails": bool(recipe.get("trails", False)),
        "led": [int(c) & 0xFF for c in recipe.get("led", [0, 0, 0])[:3]],
        "circuit_tag": str(recipe.get("circuit_tag", recipe.get("circuitTag", "")))[:27],
        "defaults": [round(float(v), 4) for v in recipe.get("defaults", [0.0] * 12)[:12]],
        "param_labels": [str(s)[:9] for s in recipe.get("param_labels", recipe.get("paramLabels", [""] * 12))[:12]],
    }
    while len(payload["led"]) < 3:
        payload["led"].append(0)
    while len(payload["defaults"]) < 12:
        payload["defaults"].append(0.0)
    while len(payload["param_labels"]) < 12:
        payload["param_labels"].append("")
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=True)


def match_category_id(query: str) -> Optional[int]:
    q = query.strip().lower()
    if q.isdigit():
        cid = int(q)
        return cid if 0 <= cid < len(CATEGORY_NAMES) else None
    for idx, name in enumerate(CATEGORY_NAMES):
        norm = name.lower().replace("&", "").replace("  ", " ").strip()
        if q == name.lower() or q == norm or q in name.lower():
            return idx
    return None


def resolve_upload_recipes(targets: List[str], category_filter: Optional[str]) -> List[Dict[str, Any]]:
    catalog = load_local_catalog()
    all_pedals: List[Dict[str, Any]] = catalog.get("pedals", [])
    by_slug = {p["slug"]: p for p in all_pedals}
    starter_slugs = set(catalog.get("starter_pack_slugs", []))

    selected: List[Dict[str, Any]] = []
    seen: set[str] = set()

    def add_recipe(r: Dict[str, Any]) -> None:
        slug = r.get("slug", "")
        if slug and slug not in seen:
            seen.add(slug)
            selected.append(r)

    if category_filter is not None:
        cid = match_category_id(category_filter)
        if cid is None:
            sys.stderr.write(f"Error: Unknown category `{category_filter}`.\n")
            sys.stderr.write("Valid categories: " + ", ".join(CATEGORY_NAMES) + "\n")
            sys.exit(1)
        for p in all_pedals:
            if int(p["category"]) == cid:
                add_recipe(p)

    for t in targets:
        tl = t.strip().lower()
        if tl == "all":
            for p in all_pedals:
                add_recipe(p)
            continue
        if tl == "starter":
            for p in all_pedals:
                if not starter_slugs or p["slug"] in starter_slugs:
                    add_recipe(p)
            continue
        path = Path(t)
        if path.is_file():
            with path.open("r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                for item in data:
                    add_recipe(item)
            elif isinstance(data, dict) and "pedals" in data and isinstance(data["pedals"], list):
                for item in data["pedals"]:
                    add_recipe(item)
            elif isinstance(data, dict) and "recipe" in data:
                add_recipe(data["recipe"])
            elif isinstance(data, dict):
                add_recipe(data)
            continue
        if path.is_dir():
            for jf in sorted(path.glob("*.json")):
                with jf.open("r", encoding="utf-8") as f:
                    add_recipe(json.load(f))
            continue
        if t in by_slug:
            add_recipe(by_slug[t])
            continue
        pedal_file = PEDALS_DIR / f"{t}.json"
        if pedal_file.is_file():
            with pedal_file.open("r", encoding="utf-8") as f:
                add_recipe(json.load(f))
            continue
        sys.stderr.write(f"Error: Pedal slug or JSON path not found: `{t}`\n")
        sys.exit(1)

    return selected


def cmd_ports(_args: argparse.Namespace) -> int:
    ports = detect_serial_ports()
    if not ports:
        print("No serial ports detected.")
        return 0
    print(f"{'PORT':<24} {'VID:PID':<11} {'DESCRIPTION'}")
    print("-" * 72)
    for p in ports:
        vp = f"{p['vid']:04X}:{p['pid']:04X}" if p["vid"] is not None else "----:----"
        tag = " [ESP32]" if p["score"] >= 10 else ""
        print(f"{p['device']:<24} {vp:<11} {p['description']}{tag}")
    return 0


def cmd_catalog(args: argparse.Namespace) -> int:
    catalog = load_local_catalog()
    pedals = catalog.get("pedals", [])
    if args.category is not None:
        cid = match_category_id(args.category)
        if cid is None:
            sys.stderr.write(f"Error: Unknown category `{args.category}`\n")
            return 1
        pedals = [p for p in pedals if int(p["category"]) == cid]
    if args.search:
        q = args.search.lower()
        pedals = [
            p for p in pedals
            if q in p["name"].lower()
            or q in p["slug"].lower()
            or q in p.get("brand", "").lower()
            or q in p.get("circuit_tag", "").lower()
            or q in str(p.get("engine", "")).lower()
        ]
    if args.json:
        print(json.dumps(pedals, indent=2))
        return 0
    print(f"{'SLUG':<28} {'NAME':<36} {'CATEGORY':<16} {'ENGINE':<18} {'CIRCUIT'}")
    print("-" * 126)
    for p in pedals:
        cname = CATEGORY_NAMES[int(p["category"])] if 0 <= int(p["category"]) < len(CATEGORY_NAMES) else str(p["category"])
        print(f"{p['slug']:<28} {p['name']:<36} {cname:<16} {str(p['engine']):<18} {p.get('circuit_tag', '')}")
    print(f"\nTotal matching models in local library: {len(pedals)}")
    return 0


def cmd_info(args: argparse.Namespace) -> int:
    port = resolve_port(args.port)
    with PedalSerialClient(port, args.baud, args.timeout, args.verbose) as cli:
        res = cli.send_command("INFO")
    if args.json:
        print(json.dumps(res, indent=2))
        return 0 if res.get("ok") else 1
    if not res.get("ok"):
        sys.stderr.write(f"Error: {(res.get('err') or res.get('error') or res)}\n")
        return 1
    used_kb = res.get("fs_used_bytes", 0) / 1024.0
    total_kb = max(1, res.get("fs_total_bytes", 1536 * 1024)) / 1024.0
    pct = 100.0 * used_kb / total_kb
    print(f"{res.get('name', 'Scentless Apprentice')} v{res.get('fw', '?')} on {port}")
    print(f"  Installed Models : {res.get('installed', 0)} / {res.get('max_capacity', 160)}")
    print(f"  LittleFS Storage : {used_kb:.1f} KB / {total_kb:.0f} KB ({pct:.1f}%)")
    print(f"  Active Pedal     : slot #{res.get('active_slot', 0)} ({res.get('active_slug', '-')})")
    cats = res.get("categories", [])
    if cats:
        print("  Installed by Category:")
        for c in cats:
            print(f"    [{c['id']:2d}] {c['name']:<16} : {c.get('installed', 0):3d}")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    port = resolve_port(args.port)
    with PedalSerialClient(port, args.baud, args.timeout, args.verbose) as cli:
        res = cli.send_command("LIST", timeout=max(args.timeout, 5.0))
    if not res.get("ok"):
        sys.stderr.write(f"Error: {(res.get('err') or res.get('error') or res)}\n")
        return 1
    pedals = res.get("pedals", [])
    if args.category is not None:
        cid = match_category_id(args.category)
        if cid is None:
            sys.stderr.write(f"Error: Unknown category `{args.category}`\n")
            return 1
        pedals = [p for p in pedals if int(p.get("category", -1)) == cid]
    if args.json:
        print(json.dumps(pedals, indent=2))
        return 0
    active_slot = res.get("active_slot", -1)
    print(f"{'SLOT':<5} {'SLUG':<28} {'NAME':<36} {'CATEGORY':<16} {'ENGINE'}")
    print("-" * 108)
    for p in pedals:
        mark = "*" if p.get("slot") == active_slot else " "
        cname = p.get("category_name") or (
            CATEGORY_NAMES[int(p["category"])] if 0 <= int(p.get("category", -1)) < len(CATEGORY_NAMES) else "?"
        )
        print(f"{mark}{p.get('slot', 0):<4} {p.get('slug', ''):<28} {p.get('name', ''):<36} {cname:<16} {p.get('engine', '')}")
    print(f"\nInstalled on pedal: {len(pedals)} shown ({res.get('count', len(pedals))} / {res.get('max', 160)} total)")
    return 0


def cmd_upload(args: argparse.Namespace) -> int:
    recipes = resolve_upload_recipes(args.targets, args.category)
    if not recipes:
        sys.stderr.write("No pedal models matched. Pass a slug, .json path, `starter`, `all`, or `--category`.\n")
        return 1
    if args.dry_run:
        total_bytes = 0
        for r in recipes:
            wire = recipe_to_wire_json(r)
            total_bytes += len(wire.encode("utf-8"))
            print(f"[dry-run] INSTALL {wire}")
        print(f"\nDry run complete: {len(recipes)} models ({total_bytes / 1024.0:.1f} KB wire JSON).")
        return 0

    port = resolve_port(args.port)
    ok_count = 0
    fail_count = 0
    with PedalSerialClient(port, args.baud, args.timeout, args.verbose) as cli:
        total = len(recipes)
        for idx, r in enumerate(recipes, 1):
            wire = recipe_to_wire_json(r)
            res = cli.send_command(f"INSTALL {wire}")
            if res.get("ok"):
                ok_count += 1
                action = "updated" if res.get("updated") else "installed"
                print(f"[{idx:3d}/{total}] {action:<9} {r['slug']:<28} ({r['name']}) -> slot #{res.get('slot')}")
            else:
                fail_count += 1
                sys.stderr.write(f"[{idx:3d}/{total}] FAILED    {r['slug']}: {(res.get('err') or res.get('error') or res)}\n")
    print(f"\nUpload finished: {ok_count} succeeded, {fail_count} failed.")
    return 0 if fail_count == 0 else 1


def cmd_remove(args: argparse.Namespace) -> int:
    port = resolve_port(args.port)
    ok_count = 0
    fail_count = 0
    with PedalSerialClient(port, args.baud, args.timeout, args.verbose) as cli:
        for slug in args.slugs:
            res = cli.send_command(f"UNINSTALL {slug.strip()}")
            if res.get("ok"):
                ok_count += 1
                print(f"Removed `{slug}` (remaining installed: {res.get('installed')})")
            else:
                fail_count += 1
                sys.stderr.write(f"Failed to remove `{slug}`: {(res.get('err') or res.get('error') or res)}\n")
    return 0 if fail_count == 0 else 1


def cmd_export(args: argparse.Namespace) -> int:
    port = resolve_port(args.port)
    with PedalSerialClient(port, args.baud, args.timeout, args.verbose) as cli:
        res = cli.send_command(f"EXPORT {args.slug.strip()}")
    if not res.get("ok"):
        sys.stderr.write(f"Error exporting `{args.slug}`: {(res.get('err') or res.get('error') or res)}\n")
        return 1
    recipe = res.get("recipe", res)
    formatted = json.dumps(recipe, indent=2) + "\n"
    if args.output:
        out_path = Path(args.output)
        out_path.write_text(formatted, encoding="utf-8")
        print(f"Exported `{args.slug}` -> {out_path}")
    else:
        sys.stdout.write(formatted)
    return 0


def _parse_on_off(value: str) -> bool:
    v = value.strip().lower()
    if v in ("1", "true", "on", "yes"):
        return True
    if v in ("0", "false", "off", "no"):
        return False
    raise argparse.ArgumentTypeError(f"Expected on/off (or true/false/1/0), got `{value}`")


def _parse_rgb_color(value: str) -> List[int]:
    s = value.strip()
    if s.startswith("#"):
        h = s[1:]
        if len(h) != 6:
            raise ValueError(f"Hex color must be #RRGGBB, got `{value}`")
        return [int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)]
    parts = [p.strip() for p in s.split(",")]
    if len(parts) != 3:
        raise ValueError(f"LED color must be R,G,B or #RRGGBB, got `{value}`")
    rgb = [int(p) for p in parts]
    if any(c < 0 or c > 255 for c in rgb):
        raise ValueError(f"RGB components must be 0..255, got `{rgb}`")
    return rgb


def _parse_float_list12(value: str) -> List[float]:
    parts = [p.strip() for p in value.split(",") if p.strip() != ""]
    if len(parts) > 12:
        raise ValueError("Expected at most 12 float values")
    out = [round(max(0.0, min(1.0, float(p))), 4) for p in parts]
    while len(out) < 12:
        out.append(0.0)
    return out


def _parse_indexed_floats(items: List[str]) -> Dict[int, float]:
    out: Dict[int, float] = {}
    for item in items:
        if "=" not in item:
            raise ValueError(f"Expected IDX=VAL (0..11=0.0..1.0), got `{item}`")
        k, v = item.split("=", 1)
        idx = int(k.strip())
        if not (0 <= idx < 12):
            raise ValueError(f"Parameter index must be 0..11, got `{idx}`")
        val = max(0.0, min(1.0, float(v.strip())))
        out[idx] = round(val, 4)
    return out


def _parse_indexed_labels(items: List[str]) -> Dict[int, str]:
    out: Dict[int, str] = {}
    for item in items:
        if "=" not in item:
            raise ValueError(f"Expected IDX=LABEL (0..11=TEXT), got `{item}`")
        k, v = item.split("=", 1)
        idx = int(k.strip())
        if not (0 <= idx < 12):
            raise ValueError(f"Parameter index must be 0..11, got `{idx}`")
        out[idx] = v.strip()[:9]
    return out


def _format_param_value(pdef: Dict[str, Any], norm: float) -> str:
    kind = str(pdef.get("kind", "continuous")).lower()
    labels = pdef.get("labels") or []
    if kind == "toggle":
        idx = 1 if norm >= 0.5 else 0
        return str(labels[idx]) if idx < len(labels) else ("ON" if idx else "OFF")
    if kind == "enum3":
        idx = 0 if norm < 0.25 else (1 if norm < 0.75 else 2)
        return str(labels[idx]) if idx < len(labels) else str(idx)
    if kind == "enum4":
        idx = 0 if norm < 0.167 else (1 if norm < 0.500 else (2 if norm < 0.833 else 3))
        return str(labels[idx]) if idx < len(labels) else str(idx)
    dmin = float(pdef.get("min", 0.0))
    dmax = float(pdef.get("max", 100.0))
    unit = str(pdef.get("unit", ""))
    val = dmin + norm * (dmax - dmin)
    if unit == "%":
        return f"{val:.0f}%"
    if unit == "dB":
        return f"{val:+.1f}dB" if dmin < 0 < dmax else f"{val:.0f}dB"
    if unit == "st":
        return f"{val:+.0f}st"
    if unit == "Hz":
        if val >= 1000.0:
            return f"{val * 0.001:.1f}kHz"
        if dmax <= 20.0:
            return f"{val:.2f}Hz"
        return f"{val:.0f}Hz"
    if unit == "kHz":
        return f"{val:.1f}kHz"
    if unit == "ms":
        if dmax <= 5.0:
            return f"{val:.2f}ms"
        if val < 10.0:
            return f"{val:.1f}ms"
        return f"{val:.0f}ms"
    if unit == "bit":
        return f"{val:.0f}b"
    span = abs(dmax - dmin)
    return f"{val:.1f}{unit}" if span <= 20.0 else f"{val:.0f}{unit}"


def _print_config(cfg: Dict[str, Any]) -> None:
    pad = int(cfg.get("input_pad", 1))
    pad_str = INPUT_PAD_NAMES[pad] if 0 <= pad < len(INPUT_PAD_NAMES) else str(pad)
    preset = int(cfg.get("led_preset", 0))
    preset_str = LED_PRESET_NAMES[preset] if 0 <= preset < len(LED_PRESET_NAMES) else str(preset)
    lcd_b = int(cfg.get("lcd_brightness", 220))
    led_b = int(cfg.get("led_brightness", 255))
    print("Scentless Apprentice V3.1 — Global Device Configuration")
    print("-" * 60)
    print(f"  Active Pedal       : {cfg.get('active_slug', '-') or '-'} ({'BYPASSED' if cfg.get('bypass') else 'ACTIVE'})")
    print(f"  Input Headroom Pad : {pad_str}")
    print(f"  Delay/Rev Trails   : {'ON' if cfg.get('trails') else 'OFF'}")
    print(f"  Quick Tuner Trigger: {cfg.get('tuner_trigger', 'hold')}")
    print(f"  Hold Trigger Time  : {cfg.get('hold_ms', 650)} ms")
    print(f"  Double-Tap Window  : {cfg.get('double_tap_ms', 400)} ms")
    print(f"  Tuner Output Mode  : {'MUTED (Silent)' if cfg.get('tuner_mute', True) else 'THRU'}")
    print(f"  Tuner Concert A4   : {cfg.get('tuner_ref_hz', 440)} Hz")
    print(f"  Tap Tempo          : {'ON' if cfg.get('tap_tempo', True) else 'OFF'}")
    print(f"  Remember Last Knob : {'ON' if cfg.get('remember_last', True) else 'OFF'}")
    print(f"  LCD Brightness     : {round(lcd_b * 100 / 255)}% ({lcd_b}/255)")
    print(f"  RGB LED Brightness : {round(led_b * 100 / 255)}% ({led_b}/255, collar <=68% cap)")
    print(f"  Global LED Mode    : {preset_str}")


def cmd_get_config(args: argparse.Namespace) -> int:
    port = resolve_port(args.port)
    with PedalSerialClient(port, args.baud, args.timeout, args.verbose) as cli:
        res = cli.send_command("GET-CONFIG")
    if not res.get("ok"):
        sys.stderr.write(f"Error: {(res.get('err') or res.get('error') or res)}\n")
        return 1
    if args.output:
        out_path = Path(args.output)
        out_path.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
        print(f"Saved global config -> {out_path}")
        return 0
    if args.json:
        print(json.dumps(res, indent=2))
        return 0
    _print_config(res)
    return 0


def cmd_set_config(args: argparse.Namespace) -> int:
    payload: Dict[str, Any] = {}
    if args.file:
        data = json.loads(Path(args.file).read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("config"), dict):
            data = data["config"]
        allowed = {
            "input_pad", "trails", "tuner_trigger", "hold_ms", "double_tap_ms",
            "tuner_mute", "tuner_ref_hz", "tap_tempo", "remember_last",
            "lcd_brightness", "led_brightness", "led_preset",
        }
        for k, v in data.items():
            if k in allowed:
                payload[k] = v
    if args.raw_json:
        raw = json.loads(args.raw_json)
        if not isinstance(raw, dict):
            sys.stderr.write("Error: --raw-json must be a JSON object.\n")
            return 1
        payload.update(raw)

    if args.input_pad is not None:
        if not (0 <= args.input_pad <= 4):
            sys.stderr.write("Error: --input-pad must be 0..4.\n")
            return 1
        payload["input_pad"] = args.input_pad
    if args.trails is not None:
        payload["trails"] = args.trails
    if args.tuner_trigger is not None:
        payload["tuner_trigger"] = args.tuner_trigger
    if args.hold_ms is not None:
        payload["hold_ms"] = args.hold_ms
    if args.double_tap_ms is not None:
        payload["double_tap_ms"] = args.double_tap_ms
    if args.tuner_mute is not None:
        payload["tuner_mute"] = args.tuner_mute
    if args.tuner_ref_hz is not None:
        if not (432 <= args.tuner_ref_hz <= 448):
            sys.stderr.write("Error: --tuner-ref-hz must be 432..448.\n")
            return 1
        payload["tuner_ref_hz"] = args.tuner_ref_hz
    if args.tap_tempo is not None:
        payload["tap_tempo"] = args.tap_tempo
    if args.remember_last is not None:
        payload["remember_last"] = args.remember_last
    if args.lcd_brightness is not None:
        payload["lcd_brightness"] = max(51, min(255, args.lcd_brightness))
    if args.led_brightness is not None:
        payload["led_brightness"] = max(51, min(255, args.led_brightness))
    if args.led_preset is not None:
        if not (0 <= args.led_preset <= 7):
            sys.stderr.write("Error: --led-preset must be 0..7.\n")
            return 1
        payload["led_preset"] = args.led_preset

    if not payload:
        sys.stderr.write("Error: Provide at least one config option, --file, or --raw-json.\n")
        return 1

    wire = json.dumps(payload, separators=(",", ":"), ensure_ascii=True)
    if args.dry_run:
        print(f"[dry-run] SET-CONFIG {wire}")
        return 0

    port = resolve_port(args.port)
    with PedalSerialClient(port, args.baud, args.timeout, args.verbose) as cli:
        res = cli.send_command(f"SET-CONFIG {wire}")
    if not res.get("ok"):
        sys.stderr.write(f"Error: {(res.get('err') or res.get('error') or res)}\n")
        return 1
    if args.json:
        print(json.dumps(res, indent=2))
        return 0
    _print_config(res)
    return 0


def cmd_pedal_state(args: argparse.Namespace) -> int:
    slug = args.slug.strip()
    port = resolve_port(args.port)
    with PedalSerialClient(port, args.baud, args.timeout, args.verbose) as cli:
        res = cli.send_command(f"GET-PEDAL-STATE {slug}")
    if not res.get("ok"):
        sys.stderr.write(f"Error: {(res.get('err') or res.get('error') or res)}\n")
        return 1
    if args.output:
        out_path = Path(args.output)
        out_path.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
        print(f"Saved pedal state for `{slug}` -> {out_path}")
        return 0
    if args.json:
        print(json.dumps(res, indent=2))
        return 0

    cat_id = int(res.get("category", 0))
    cat_name = CATEGORY_NAMES[cat_id] if 0 <= cat_id < len(CATEGORY_NAMES) else str(cat_id)
    led = res.get("led", [0, 0, 0])
    led_hex = f"#{int(led[0]):02X}{int(led[1]):02X}{int(led[2]):02X}" if len(led) == 3 else "#000000"
    print(f"{res.get('name', slug)} ({res.get('brand', '')}, {res.get('year', '')})")
    print(f"  Slug / Engine : {res.get('slug')} / {res.get('engine')} | Category: {cat_name}")
    print(f"  Circuit Tag   : {res.get('circuit_tag', '')} | Trails: {'ON' if res.get('trails') else 'OFF'}")
    print(f"  Activated LED : rgb({led[0]}, {led[1]}, {led[2]}) {led_hex}")
    defaults = res.get("defaults", [0.0] * 12)
    last_params = res.get("last_params", defaults)
    params = res.get("params", [])
    print("")
    print(f"  {'BANK':<6} {'KNOB':<5} {'NAME':<14} {'KIND':<11} {'DEFAULT':<16} {'SAVED LAST':<16} {'DIFF'}")
    print("  " + "-" * 78)
    for p in params:
        idx = int(p.get("idx", 0))
        bank = idx // 4 + 1
        knob = idx % 4 + 1
        dval = float(defaults[idx]) if idx < len(defaults) else 0.0
        lval = float(last_params[idx]) if idx < len(last_params) else dval
        dfmt = f"{_format_param_value(p, dval)} ({dval:.2f})"
        lfmt = f"{_format_param_value(p, lval)} ({lval:.2f})"
        diff = "*" if abs(dval - lval) > 0.015 else ""
        print(f"  B{bank:<5} P{knob:<4} {str(p.get('name', '')):<14} {str(p.get('kind', '')):<11} {dfmt:<16} {lfmt:<16} {diff}")
    return 0


def cmd_set_custom(args: argparse.Namespace) -> int:
    slug = args.slug.strip()
    payload: Dict[str, Any] = {"slug": slug}

    if args.file:
        data = json.loads(Path(args.file).read_text(encoding="utf-8"))
        for k in ("led", "defaults", "last_params", "param_labels", "reset_last", "save_last_as_default"):
            if k in data:
                payload[k] = data[k]

    if args.led:
        payload["led"] = _parse_rgb_color(args.led)
    if args.defaults:
        payload["defaults"] = _parse_float_list12(args.defaults)
    if args.last_params:
        payload["last_params"] = _parse_float_list12(args.last_params)
    if args.param_labels:
        parts = [p.strip()[:9] for p in args.param_labels.split(",")][:12]
        while len(parts) < 12:
            parts.append("")
        payload["param_labels"] = parts

    idx_defaults = _parse_indexed_floats(args.default or [])
    idx_last = _parse_indexed_floats(args.last_param or [])
    idx_labels = _parse_indexed_labels(args.param_label or [])

    if args.reset_last:
        payload["reset_last"] = True
    if args.save_last_as_default:
        payload["save_last_as_default"] = True

    if len(payload) == 1 and not idx_defaults and not idx_last and not idx_labels:
        sys.stderr.write("Error: Specify at least one customization flag (e.g. --led, --default, --reset-last, --save-last-as-default).\n")
        return 1

    if args.dry_run:
        if idx_defaults:
            arr = list(payload.get("defaults", [0.0] * 12))
            for i, v in idx_defaults.items():
                arr[i] = v
            payload["defaults"] = arr
        if idx_last:
            arr = list(payload.get("last_params", [0.0] * 12))
            for i, v in idx_last.items():
                arr[i] = v
            payload["last_params"] = arr
        if idx_labels:
            arr = list(payload.get("param_labels", [""] * 12))
            for i, v in idx_labels.items():
                arr[i] = v
            payload["param_labels"] = arr
        wire = json.dumps(payload, separators=(",", ":"), ensure_ascii=True)
        print(f"[dry-run] SET-PEDAL-CUSTOM {wire}")
        return 0

    port = resolve_port(args.port)
    with PedalSerialClient(port, args.baud, args.timeout, args.verbose) as cli:
        # Merge partial index updates into current pedal state so unspecified knobs are preserved
        if idx_defaults or idx_last or idx_labels:
            cur = cli.send_command(f"GET-PEDAL-STATE {slug}")
            if not cur.get("ok"):
                sys.stderr.write(f"Error fetching current state for `{slug}`: {(cur.get('err') or cur.get('error') or cur)}\n")
                return 1
            if idx_defaults:
                arr = list(payload.get("defaults") or cur.get("defaults") or [0.0] * 12)[:12]
                while len(arr) < 12:
                    arr.append(0.0)
                for i, v in idx_defaults.items():
                    arr[i] = v
                payload["defaults"] = [round(float(x), 4) for x in arr]
            if idx_last:
                arr = list(payload.get("last_params") or cur.get("last_params") or [0.0] * 12)[:12]
                while len(arr) < 12:
                    arr.append(0.0)
                for i, v in idx_last.items():
                    arr[i] = v
                payload["last_params"] = [round(float(x), 4) for x in arr]
            if idx_labels:
                existing_labels = [""] * 12
                for p in cur.get("params", []):
                    pi = int(p.get("idx", -1))
                    if 0 <= pi < 12:
                        existing_labels[pi] = str(p.get("name", ""))[:9]
                arr = list(payload.get("param_labels") or existing_labels)[:12]
                while len(arr) < 12:
                    arr.append("")
                for i, v in idx_labels.items():
                    arr[i] = v
                payload["param_labels"] = arr

        wire = json.dumps(payload, separators=(",", ":"), ensure_ascii=True)
        res = cli.send_command(f"SET-PEDAL-CUSTOM {wire}")

    if not res.get("ok"):
        sys.stderr.write(f"Error: {(res.get('err') or res.get('error') or res)}\n")
        return 1
    if args.json:
        print(json.dumps(res, indent=2))
        return 0
    print(f"Updated custom settings for `{res.get('slug', slug)}`.")
    return 0


def cmd_factory_reset(args: argparse.Namespace) -> int:
    if not args.yes:
        ans = input("Reset Scentless Apprentice on-board library to factory defaults? [y/N]: ").strip().lower()
        if ans not in ("y", "yes"):
            print("Aborted.")
            return 0
    port = resolve_port(args.port)
    with PedalSerialClient(port, args.baud, args.timeout, args.verbose) as cli:
        res = cli.send_command("FACTORY-RESET", timeout=max(args.timeout, 15.0))
    if not res.get("ok"):
        sys.stderr.write(f"Factory reset failed: {(res.get('err') or res.get('error') or res)}\n")
        return 1
    print(f"Factory reset complete: {res.get('installed')} factory models installed.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sa_cli.py",
        description="Scentless Apprentice V3.1 — USB-C Pedal Studio, Config & Library CLI",
    )
    parser.add_argument("-p", "--port", help="Serial port (auto-detected if omitted, or $SA_PORT)")
    parser.add_argument("-b", "--baud", type=int, default=115200, help="Baud rate (default: 115200)")
    parser.add_argument("-t", "--timeout", type=float, default=3.0, help="Command timeout in seconds")
    parser.add_argument("-v", "--verbose", action="store_true", help="Log raw serial TX/RX lines")

    sub = parser.add_subparsers(dest="command", required=True)

    p_ports = sub.add_parser("ports", help="List detected USB-C serial ports")
    p_ports.set_defaults(func=cmd_ports)

    p_cat = sub.add_parser("catalog", help="Browse local iconic pedal library offline")
    p_cat.add_argument("-c", "--category", help="Filter by category name or ID (0..11)")
    p_cat.add_argument("-s", "--search", help="Search by pedal name, brand, slug, or circuit")
    p_cat.add_argument("--json", action="store_true", help="Output JSON")
    p_cat.set_defaults(func=cmd_catalog)

    p_info = sub.add_parser("info", help="Query pedal firmware, storage usage, and category counts")
    p_info.add_argument("--json", action="store_true", help="Output raw JSON")
    p_info.set_defaults(func=cmd_info)

    p_list = sub.add_parser("list", help="List all pedal models currently installed on the pedal")
    p_list.add_argument("-c", "--category", help="Filter by category name or ID")
    p_list.add_argument("--json", action="store_true", help="Output JSON")
    p_list.set_defaults(func=cmd_list)

    p_up = sub.add_parser("upload", help="Upload one or more pedal models to the pedal's memory")
    p_up.add_argument("targets", nargs="*", help="Pedal slug(s), .json file/dir path(s), `starter`, or `all`")
    p_up.add_argument("-c", "--category", help="Upload all pedals in a category (name or ID 0..11)")
    p_up.add_argument("--dry-run", action="store_true", help="Print INSTALL commands without opening serial port")
    p_up.set_defaults(func=cmd_upload)

    p_rm = sub.add_parser("remove", help="Remove one or more pedal models from the pedal's memory")
    p_rm.add_argument("slugs", nargs="+", help="Slug(s) of installed pedal(s) to remove")
    p_rm.set_defaults(func=cmd_remove)

    p_exp = sub.add_parser("export", help="Export an installed pedal's recipe JSON from the pedal")
    p_exp.add_argument("slug", help="Slug of the installed pedal to export")
    p_exp.add_argument("-o", "--output", help="Write JSON to file instead of stdout")
    p_exp.set_defaults(func=cmd_export)

    p_gcfg = sub.add_parser("get-config", help="Read global V3.1 device settings from the pedal (GET-CONFIG)")
    p_gcfg.add_argument("--json", action="store_true", help="Output raw JSON")
    p_gcfg.add_argument("-o", "--output", help="Save global config backup JSON to file")
    p_gcfg.set_defaults(func=cmd_get_config)

    p_scfg = sub.add_parser("set-config", help="Update global V3.1 device settings on the pedal (SET-CONFIG)")
    p_scfg.add_argument("--input-pad", type=int, choices=[0, 1, 2, 3, 4], help="ES8388 headroom pad (0:Active/Hot .. 4:Ultra Boost)")
    p_scfg.add_argument("--trails", type=_parse_on_off, help="Delay/Reverb trails (on/off)")
    p_scfg.add_argument("--tuner-trigger", choices=["hold", "double_tap", "off"], help="Quick Chromatic Tuner footswitch trigger")
    p_scfg.add_argument("--hold-ms", type=int, choices=[500, 650, 850], help="Footswitch hold trigger time in ms")
    p_scfg.add_argument("--double-tap-ms", type=int, choices=[300, 400, 500], help="Footswitch double-tap window in ms")
    p_scfg.add_argument("--tuner-mute", type=_parse_on_off, help="Mute audio output in Quick Tuner (on/off)")
    p_scfg.add_argument("--tuner-ref-hz", type=int, help="Tuner A4 concert pitch reference (432..448 Hz)")
    p_scfg.add_argument("--tap-tempo", type=_parse_on_off, help="Delay/Mod tap tempo (on/off)")
    p_scfg.add_argument("--remember-last", type=_parse_on_off, help="Remember per-pedal last knob settings (on/off)")
    p_scfg.add_argument("--lcd-brightness", type=int, help="LCD backlight brightness (51..255)")
    p_scfg.add_argument("--led-brightness", type=int, help="Global RGB LED brightness (51..255)")
    p_scfg.add_argument("--led-preset", type=int, choices=list(range(8)), help="Global LED override (0=Auto .. 7=White)")
    p_scfg.add_argument("--file", help="Load global settings from a JSON config backup file")
    p_scfg.add_argument("--raw-json", help="Raw JSON object of config keys to update")
    p_scfg.add_argument("--dry-run", action="store_true", help="Print SET-CONFIG command without opening serial port")
    p_scfg.add_argument("--json", action="store_true", help="Output raw JSON response")
    p_scfg.set_defaults(func=cmd_set_config)

    p_ps = sub.add_parser("pedal-state", help="Inspect an installed pedal's LED, defaults & saved last settings (GET-PEDAL-STATE)")
    p_ps.add_argument("slug", help="Slug of the installed pedal")
    p_ps.add_argument("--json", action="store_true", help="Output raw JSON")
    p_ps.add_argument("-o", "--output", help="Write pedal state JSON to file")
    p_ps.set_defaults(func=cmd_pedal_state)

    p_sc = sub.add_parser("set-custom", help="Customize an installed pedal's LED color, defaults, last settings & labels (SET-PEDAL-CUSTOM)")
    p_sc.add_argument("slug", help="Slug of the installed pedal")
    p_sc.add_argument("--led", help="Custom activated LED color as R,G,B or #RRGGBB")
    p_sc.add_argument("--default", action="append", metavar="IDX=VAL", help="Set default for knob index 0..11 (normalized 0.0..1.0); repeatable")
    p_sc.add_argument("--defaults", help="Comma-separated list of up to 12 default floats (0.0..1.0)")
    p_sc.add_argument("--last-param", action="append", metavar="IDX=VAL", help="Set saved last param for index 0..11; repeatable")
    p_sc.add_argument("--last-params", help="Comma-separated list of up to 12 saved last-param floats (0.0..1.0)")
    p_sc.add_argument("--param-label", action="append", metavar="IDX=LABEL", help="Set custom label (<=9 chars) for index 0..11; repeatable")
    p_sc.add_argument("--param-labels", help="Comma-separated list of up to 12 parameter labels")
    p_sc.add_argument("--reset-last", action="store_true", help="Reset the pedal's saved last settings back to its defaults")
    p_sc.add_argument("--save-last-as-default", action="store_true", help="Promote the pedal's saved last settings to become its new defaults")
    p_sc.add_argument("--file", help="Load customization fields from a JSON file")
    p_sc.add_argument("--dry-run", action="store_true", help="Print SET-PEDAL-CUSTOM command without opening serial port")
    p_sc.add_argument("--json", action="store_true", help="Output raw JSON response")
    p_sc.set_defaults(func=cmd_set_custom)

    p_fr = sub.add_parser("factory-reset", help="Restore the pedal's built-in factory library")
    p_fr.add_argument("-y", "--yes", action="store_true", help="Skip confirmation prompt")
    p_fr.set_defaults(func=cmd_factory_reset)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except KeyboardInterrupt:
        sys.stderr.write("\nInterrupted.\n")
        return 130
    except Exception as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
