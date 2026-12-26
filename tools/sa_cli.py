#!/usr/bin/env python3
"""
Scentless Apprentice V3 — USB-C Pedal Library Manager CLI (115200 baud)

Strictly focused on on-board pedal library management over USB-C:
  - Inspect on-board storage & installed models (`info`, `list`)
  - Upload iconic pedal models from the local library or custom JSON (`upload`)
  - Remove models from the pedal's on-board LittleFS memory (`remove`)
  - Export installed recipes to JSON for backup/sharing (`export`)
  - Restore the built-in factory library (`factory-reset`)

All live playing, browsing, parameter shaping, and settings remain 100% standalone
on the pedal itself (MAIN knob + P1..P4 + Footswitch).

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
        description="Scentless Apprentice V3 — USB-C Pedal Library Uploader & Remover CLI",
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
