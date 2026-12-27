#!/usr/bin/env python3
"""
Real ESP32 Xtensa LX6 QEMU Production Firmware Boot & Live UART0 CLI Test Harness
for Scentless Apprentice V3.

1. Builds exact 4 MB SPI flash image (sim/hardware/qemu/flash_4mb.bin) matching
   PACKAGES/06_FIRMWARE/flash.sh offsets (0x1000, 0x8000, 0xe000, 0x10000, 0x280000).
2. Boots it on Espressif's official qemu-system-xtensa -machine esp32 (-m 4M PSRAM).
3. Waits for real ESP32 ROM -> 2nd-stage bootloader -> FreeRTOS -> LittleFS -> [CLI] Ready.
4. Sends live UART0 CLI commands over stdin to the running emulated ESP32 CPU:
     HELP, INFO, LIST, EXPORT ibanez-ts808, UNINSTALL ibanez-ts808,
     INSTALL <custom JSON>, EXPORT <custom slug>, INFO
5. Verifies real LittleFS SPI flash persistence of the installed custom pedal JSON
   and asserts zero panics / zero WDT resets.
6. Saves complete raw transcript to sim/hardware/qemu/qemu_boot_transcript.log
   and structured results to sim/hardware/qemu/boot_test_results.json.
"""

import json
import os
import re
import select
import shutil
import subprocess
import sys
import time

REPO_ROOT = "/home/antigravity/theesfeld/scentless-apprentice"
FW_PKG_DIR = os.path.join(REPO_ROOT, "PACKAGES/06_FIRMWARE")
QEMU_DIR = os.path.join(REPO_ROOT, "sim/hardware/qemu")
QEMU_BIN = "/tmp/esp-qemu/qemu/bin/qemu-system-xtensa"

FLASH_PRISTINE = os.path.join(QEMU_DIR, "flash_4mb.bin")
FLASH_WORK = "/dev/shm/sa_v3_qemu_work_4mb.bin"
TRANSCRIPT_PATH = os.path.join(QEMU_DIR, "qemu_boot_transcript.log")
RESULT_JSON_PATH = os.path.join(QEMU_DIR, "boot_test_results.json")

FLASH_LAYOUT = [
    (0x1000,   "bootloader.bin"),
    (0x8000,   "partitions.bin"),
    (0xe000,   "boot_app0.bin"),
    (0x10000,  "firmware.bin"),
    (0x280000, "littlefs.bin"),
]

PANIC_PATTERNS = [
    "Guru Meditation Error",
    "Core  0 panic",
    "Core  1 panic",
    "Task watchdog got triggered",
    "Interrupt wdt timeout",
    "assert failed",
    "abort() was called",
    "Backtrace:",
]


def build_flash_image() -> dict:
    os.makedirs(QEMU_DIR, exist_ok=True)
    img = bytearray(b"\xff" * (4 * 1024 * 1024))
    placed = []
    for off, fname in FLASH_LAYOUT:
        fpath = os.path.join(FW_PKG_DIR, fname)
        data = open(fpath, "rb").read()
        assert off + len(data) <= len(img), f"{fname} overflows 4 MB flash!"
        img[off : off + len(data)] = data
        placed.append({"file": fname, "offset": f"0x{off:x}", "bytes": len(data)})
    with open(FLASH_PRISTINE, "wb") as f:
        f.write(img)
    shutil.copy2(FLASH_PRISTINE, FLASH_WORK)
    return {"flash_image": FLASH_PRISTINE, "total_bytes": len(img), "segments": placed}


def read_until(fd, transcript_chunks, predicate, timeout_s=60.0):
    buf = ""
    line_buf = ""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        rem = max(0.05, min(1.0, deadline - time.time()))
        r, _, _ = select.select([fd], [], [], rem)
        if r:
            data = os.read(fd, 8192)
            if not data:
                break
            text = data.decode("utf-8", "replace")
            transcript_chunks.append(text)
            buf += text
            line_buf += text
            while "\n" in line_buf:
                ln, line_buf = line_buf.split("\n", 1)
                s = ln.strip()
                if s and any(s.startswith(t) for t in ("[BOOT]", "[DSP]", "[LIB]", "[AUDIO]", "[RGB]", "[LCD]", "[CTRL]", "[CLI]", "rst:", "Guru")):
                    print(f"[ESP32-LIVE] {s}", flush=True)
            if predicate(buf):
                return buf, True
    return buf, False


def send_cli_cmd(proc, fd, transcript_chunks, cmd_str, timeout_s=90.0):
    transcript_chunks.append(f"\n>>> HOST_TX: {cmd_str}\n")
    proc.stdin.write((cmd_str + "\r\n").encode("utf-8"))
    proc.stdin.flush()

    # Wait until we receive a complete JSON line starting with '{"ok":' and ending with '\n'
    buf = ""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        rem = max(0.05, min(1.0, deadline - time.time()))
        r, _, _ = select.select([fd], [], [], rem)
        if r:
            data = os.read(fd, 16384)
            if not data:
                break
            text = data.decode("utf-8", "replace")
            transcript_chunks.append(text)
            buf += text
            for line in text.splitlines():
                s = line.strip()
                if s and any(k in s for k in ("Guru", "panic", "Backtrace", "rst:", "abort", "assert", "stack", "wdt", "WDT", "CORRUPT", "ERROR")):
                    print(f"[ESP32-DIAG] {s}", flush=True)
            while "\n" in buf:
                line, buf = buf.split("\n", 1)
                s = line.strip()
                if s.startswith('{"ok":') and s.endswith("}"):
                    try:
                        return json.loads(s), s
                    except json.JSONDecodeError:
                        pass
    raise TimeoutError(f"Timed out waiting for JSON response to '{cmd_str}'. Buffer tail: {buf[-600:]!r}")


def main():
    boot_timeout_s = float(os.environ.get("QEMU_BOOT_TIMEOUT_S", "600"))
    psram_arg = os.environ.get("QEMU_PSRAM_MB", "4M")

    flash_meta = build_flash_image()
    print(f"[HARNESS] Built {FLASH_PRISTINE} ({flash_meta['total_bytes']} bytes)", flush=True)

    cmd = [
        QEMU_BIN,
        "-nographic",
        "-machine", "esp32",
        "-monitor", "none",
        "-drive", f"file={FLASH_WORK},if=mtd,format=raw,cache=writeback",
    ]
    if psram_arg and psram_arg != "0":
        cmd += ["-m", psram_arg]

    print(f"[HARNESS] Launching QEMU: {' '.join(cmd)}", flush=True)
    t_start = time.time()
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        bufsize=0,
    )
    fd = proc.stdout.fileno()
    transcript = []

    results = {
        "qemu_cmd": " ".join(cmd),
        "psram_config": psram_arg,
        "flash_layout": flash_meta,
        "boot_ok": False,
        "boot_elapsed_s": 0.0,
        "boot_lines": {},
        "cli_tests": {},
        "flash_persistence_verified": False,
        "panics_detected": [],
        "all_passed": False,
    }

    try:
        print(f"[HARNESS] Waiting up to {boot_timeout_s:.0f}s for real ESP32 ROM + FreeRTOS + LittleFS + [CLI] Ready...", flush=True)
        boot_buf, ready = read_until(
            fd,
            transcript,
            lambda s: "[CLI]" in s and "Ready" in s and "\n" in s[s.find("[CLI]"):],
            timeout_s=boot_timeout_s,
        )
        results["boot_elapsed_s"] = round(time.time() - t_start, 2)
        results["boot_ok"] = ready

        for line in boot_buf.splitlines():
            s = line.strip()
            for tag in ("[BOOT]", "[DSP]", "[LIB]", "[AUDIO]", "[RGB]", "[LCD]", "[CTRL]", "[CLI]"):
                if s.startswith(tag):
                    results["boot_lines"][tag] = s
                    print(f"[ESP32] {s}", flush=True)

        if not ready:
            raise RuntimeError(f"ESP32 did not reach [CLI] Ready within {boot_timeout_s}s!")

        # Small settle delay after [CLI] Ready so serial_cli_task is polling UART0
        time.sleep(0.5)

        # 1. HELP (V3.1: 11 commands)
        t0 = time.time()
        resp_help, _ = send_cli_cmd(proc, fd, transcript, "HELP")
        assert resp_help.get("ok") is True, f"HELP failed: {resp_help}"
        assert len(resp_help.get("commands", [])) == 11, f"Expected 11 commands: {resp_help}"
        results["cli_tests"]["HELP"] = {
            "passed": True,
            "elapsed_s": round(time.time() - t0, 2),
            "commands": resp_help["commands"],
        }
        print(f"[PASS] HELP -> {len(resp_help['commands'])} commands ({results['cli_tests']['HELP']['elapsed_s']}s)", flush=True)

        # 2. INFO
        t0 = time.time()
        resp_info, _ = send_cli_cmd(proc, fd, transcript, "INFO")
        assert resp_info.get("ok") is True
        assert resp_info.get("fw") == "3.0.0", f"Bad fw: {resp_info}"
        assert resp_info.get("installed") == 137, f"Expected 137 installed: {resp_info}"
        assert resp_info.get("max_capacity") == 160, f"Expected 160 max_capacity: {resp_info}"
        assert resp_info.get("fs_total_bytes", 0) > 1000000, f"LittleFS not mounted: {resp_info}"
        assert len(resp_info.get("engines", [])) == 56
        assert len(resp_info.get("categories", [])) == 12
        results["cli_tests"]["INFO"] = {
            "passed": True,
            "elapsed_s": round(time.time() - t0, 2),
            "fw": resp_info["fw"],
            "installed": resp_info["installed"],
            "max_capacity": resp_info["max_capacity"],
            "fs_used_bytes": resp_info["fs_used_bytes"],
            "fs_total_bytes": resp_info["fs_total_bytes"],
            "engines_count": len(resp_info["engines"]),
            "categories_count": len(resp_info["categories"]),
            "active_slug": resp_info.get("active_slug"),
        }
        print(f"[PASS] INFO -> fw={resp_info['fw']} installed={resp_info['installed']}/{resp_info['max_capacity']} LittleFS={resp_info['fs_used_bytes']}/{resp_info['fs_total_bytes']}B", flush=True)

        # 3. LIST
        t0 = time.time()
        resp_list, raw_list = send_cli_cmd(proc, fd, transcript, "LIST", timeout_s=60.0)
        assert resp_list.get("ok") is True
        assert resp_list.get("count") == 137
        assert len(resp_list.get("pedals", [])) == 137
        slugs = [p["slug"] for p in resp_list["pedals"]]
        assert "ibanez-ts808" in slugs
        results["cli_tests"]["LIST"] = {
            "passed": True,
            "elapsed_s": round(time.time() - t0, 2),
            "count": resp_list["count"],
            "json_bytes": len(raw_list),
            "sample_slugs": slugs[:5],
        }
        print(f"[PASS] LIST -> {resp_list['count']} pedals ({len(raw_list)} bytes JSON)", flush=True)

        # 4. EXPORT ibanez-ts808
        t0 = time.time()
        resp_exp, _ = send_cli_cmd(proc, fd, transcript, "EXPORT ibanez-ts808")
        assert resp_exp.get("ok") is True
        recipe = resp_exp.get("recipe", {})
        assert recipe.get("slug") == "ibanez-ts808"
        assert recipe.get("engine") == "tube_screamer"
        results["cli_tests"]["EXPORT"] = {
            "passed": True,
            "elapsed_s": round(time.time() - t0, 2),
            "slug": recipe["slug"],
            "name": recipe.get("name"),
            "engine": recipe["engine"],
        }
        print(f"[PASS] EXPORT ibanez-ts808 -> engine={recipe['engine']} name={recipe.get('name')}", flush=True)

        # 5. UNINSTALL ibanez-ts808
        t0 = time.time()
        resp_uninst, _ = send_cli_cmd(proc, fd, transcript, "UNINSTALL ibanez-ts808", timeout_s=180.0)
        assert resp_uninst.get("ok") is True
        assert resp_uninst.get("installed") == 136, f"Expected 136 after uninstall: {resp_uninst}"
        results["cli_tests"]["UNINSTALL"] = {
            "passed": True,
            "elapsed_s": round(time.time() - t0, 2),
            "slug": "ibanez-ts808",
            "installed_after": resp_uninst["installed"],
        }
        print(f"[PASS] UNINSTALL ibanez-ts808 -> installed={resp_uninst['installed']} ({results['cli_tests']['UNINSTALL']['elapsed_s']}s)", flush=True)

        # 6. INSTALL custom JSON recipe
        custom_recipe = {
            "slug": "qemu-silicon-od",
            "name": "QEMU Silicon Drive",
            "brand": "Xtensa Lab",
            "year": 2026,
            "category": 0,
            "engine": "tube_screamer",
            "trails": False,
            "led": [0, 229, 255],
            "circuit_tag": "JRC4558D QEMU Verified",
            "defaults": [0.68, 0.55, 0.72, 0.0],
        }
        t0 = time.time()
        resp_inst, _ = send_cli_cmd(
            proc, fd, transcript,
            "INSTALL " + json.dumps(custom_recipe, separators=(",", ":")),
            timeout_s=180.0,
        )
        assert resp_inst.get("ok") is True, f"INSTALL failed: {resp_inst}"
        assert resp_inst.get("installed") == 137, f"Expected 137 after install: {resp_inst}"
        assert resp_inst.get("slug") == "qemu-silicon-od"
        assert resp_inst.get("updated") is False
        results["cli_tests"]["INSTALL"] = {
            "passed": True,
            "elapsed_s": round(time.time() - t0, 2),
            "slug": resp_inst["slug"],
            "slot": resp_inst.get("slot"),
            "installed_after": resp_inst["installed"],
        }
        print(f"[PASS] INSTALL qemu-silicon-od -> slot={resp_inst.get('slot')} installed={resp_inst['installed']}", flush=True)

        # 7. EXPORT custom recipe back from ESP32
        t0 = time.time()
        resp_exp2, _ = send_cli_cmd(proc, fd, transcript, "EXPORT qemu-silicon-od")
        assert resp_exp2.get("ok") is True
        assert resp_exp2["recipe"]["slug"] == "qemu-silicon-od"
        assert resp_exp2["recipe"]["circuit_tag"] == "JRC4558D QEMU Verified"
        results["cli_tests"]["EXPORT_CUSTOM"] = {
            "passed": True,
            "elapsed_s": round(time.time() - t0, 2),
            "slug": resp_exp2["recipe"]["slug"],
        }
        print(f"[PASS] EXPORT qemu-silicon-od -> round-trip verified!", flush=True)

        # 8. LIST after UNINSTALL + INSTALL to verify live library state
        t0 = time.time()
        resp_list2, _ = send_cli_cmd(proc, fd, transcript, "LIST", timeout_s=60.0)
        assert resp_list2.get("ok") is True
        assert resp_list2.get("count") == 137
        slugs2 = [p["slug"] for p in resp_list2["pedals"]]
        assert "qemu-silicon-od" in slugs2 and "ibanez-ts808" not in slugs2
        results["cli_tests"]["LIST_AFTER_MUTATION"] = {
            "passed": True,
            "elapsed_s": round(time.time() - t0, 2),
            "count": resp_list2["count"],
            "has_custom": True,
            "removed_ts808": True,
        }
        print(f"[PASS] LIST (post-mutation) -> 137 pedals, qemu-silicon-od present, ibanez-ts808 removed!", flush=True)

        # 9. GET-CONFIG & SET-CONFIG (V3.1 global settings: Option 3 tuner trigger, timings, remember_last)
        t0 = time.time()
        resp_cfg, _ = send_cli_cmd(proc, fd, transcript, "GET-CONFIG")
        assert resp_cfg.get("ok") is True and resp_cfg.get("tuner_trigger") == "hold"
        assert resp_cfg.get("tuner_mute") is True and resp_cfg.get("remember_last") is True
        resp_setcfg, _ = send_cli_cmd(
            proc, fd, transcript,
            'SET-CONFIG {"tuner_trigger":"double_tap","hold_ms":850,"double_tap_ms":500,"tuner_ref_hz":432,"input_pad":2}',
            timeout_s=60.0,
        )
        assert resp_setcfg.get("ok") is True
        assert resp_setcfg.get("tuner_trigger") == "double_tap"
        assert resp_setcfg.get("hold_ms") == 850 and resp_setcfg.get("tuner_ref_hz") == 432
        results["cli_tests"]["CONFIG_ROUNDTRIP"] = {
            "passed": True,
            "elapsed_s": round(time.time() - t0, 2),
            "tuner_trigger": resp_setcfg["tuner_trigger"],
            "tuner_ref_hz": resp_setcfg["tuner_ref_hz"],
        }
        print(f"[PASS] GET/SET-CONFIG -> tuner_trigger={resp_setcfg['tuner_trigger']} hold={resp_setcfg['hold_ms']}ms ref={resp_setcfg['tuner_ref_hz']}Hz", flush=True)

        # 10. GET-PEDAL-STATE & SET-PEDAL-CUSTOM (V3.1 per-pedal custom LED color + last settings!)
        t0 = time.time()
        resp_ps, _ = send_cli_cmd(proc, fd, transcript, "GET-PEDAL-STATE klon-centaur")
        assert resp_ps.get("ok") is True and resp_ps.get("slug") == "klon-centaur"
        assert len(resp_ps.get("last_params", [])) == 12 and len(resp_ps.get("params", [])) >= 4
        resp_cust, _ = send_cli_cmd(
            proc, fd, transcript,
            'SET-PEDAL-CUSTOM {"slug":"klon-centaur","led":[255,0,180],"last_params":[0.88,0.62,0.74,0.5,0.5,0.5,1.0,0.0,0.0,0.0,0.0,0.0]}',
            timeout_s=120.0,
        )
        assert resp_cust.get("ok") is True and resp_cust.get("slug") == "klon-centaur"
        results["cli_tests"]["PEDAL_CUSTOM"] = {
            "passed": True,
            "elapsed_s": round(time.time() - t0, 2),
            "slug": "klon-centaur",
            "led": [255, 0, 180],
        }
        print(f"[PASS] GET-PEDAL-STATE / SET-PEDAL-CUSTOM -> klon-centaur custom LED [255,0,180] + last_params persisted!", flush=True)

        # Give SPI flash writeback a moment before shutting down cleanly
        time.sleep(0.5)

    finally:
        with open(TRANSCRIPT_PATH, "w", encoding="utf-8") as f:
            f.write("".join(transcript))
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()

    mut_flash = open(FLASH_WORK, "rb").read()
    littlefs_slice = mut_flash[0x280000:]
    persisted = (b"qemu-silicon-od" in littlefs_slice) and (b"JRC4558D QEMU Verified" in littlefs_slice)
    results["flash_persistence_verified"] = persisted
    print(f"[FLASH] LittleFS SPI flash persistence check (qemu-silicon-od in 0x280000..0x400000): {persisted}", flush=True)

    # Phase 2: Full ESP32 QEMU Power-Cycle Reboot on the mutated SPI flash image!
    print("[HARNESS] Phase 2: Cold-rebooting emulated ESP32 on mutated LittleFS + NVS SPI flash to verify persistence...", flush=True)
    transcript.append("\n\n=== PHASE 2: ESP32 QEMU COLD REBOOT PERSISTENCE CHECK ===\n")
    t_reb = time.time()
    proc2 = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        bufsize=0,
    )
    fd2 = proc2.stdout.fileno()
    reboot_res = {"passed": False}
    try:
        _, ready2 = read_until(
            fd2,
            transcript,
            lambda s: "[CLI]" in s and "Ready" in s and "\n" in s[s.find("[CLI]"):],
            timeout_s=120.0,
        )
        assert ready2, "Phase 2 reboot did not reach [CLI] Ready!"
        time.sleep(0.5)
        r_info2, _ = send_cli_cmd(proc2, fd2, transcript, "INFO")
        assert r_info2.get("ok") is True and r_info2.get("installed") == 137
        r_exp_reb, _ = send_cli_cmd(proc2, fd2, transcript, "EXPORT qemu-silicon-od")
        assert r_exp_reb.get("ok") is True and r_exp_reb["recipe"]["slug"] == "qemu-silicon-od"
        assert r_exp_reb["recipe"]["circuit_tag"] == "JRC4558D QEMU Verified"
        r_exp_del, _ = send_cli_cmd(proc2, fd2, transcript, "EXPORT ibanez-ts808")
        assert r_exp_del.get("ok") is False  # Confirms ibanez-ts808 stayed uninstalled across reboot!
        r_cfg_reb, _ = send_cli_cmd(proc2, fd2, transcript, "GET-CONFIG")
        assert r_cfg_reb.get("tuner_trigger") == "double_tap" and r_cfg_reb.get("tuner_ref_hz") == 432 and r_cfg_reb.get("hold_ms") == 850
        r_ps_reb, _ = send_cli_cmd(proc2, fd2, transcript, "GET-PEDAL-STATE klon-centaur")
        assert r_ps_reb.get("led") == [255, 0, 180], f"Custom LED lost after reboot: {r_ps_reb}"
        assert abs(r_ps_reb["last_params"][0] - 0.88) < 0.01, f"Last params lost after reboot: {r_ps_reb}"
        reboot_res = {
            "passed": True,
            "reboot_elapsed_s": round(time.time() - t_reb, 2),
            "installed_after_reboot": r_info2["installed"],
            "custom_pedal_persisted": True,
            "uninstalled_pedal_stayed_removed": True,
            "global_settings_persisted": True,
            "per_pedal_led_and_last_params_persisted": True,
        }
        print(f"[PASS] REBOOT PERSISTENCE -> installed={r_info2['installed']}, global settings + klon custom LED & last_params + qemu-silicon-od ALL survived cold reboot ({reboot_res['reboot_elapsed_s']}s)!", flush=True)
    finally:
        proc2.terminate()
        try:
            proc2.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc2.kill()
            proc2.wait()

    results["reboot_persistence_test"] = reboot_res

    full_transcript = "".join(transcript)
    with open(TRANSCRIPT_PATH, "w", encoding="utf-8") as f:
        f.write(full_transcript)

    # Scan full transcript for panics / WDT resets
    panics = [pat for pat in PANIC_PATTERNS if pat in full_transcript]
    results["panics_detected"] = panics

    results["all_passed"] = (
        results["boot_ok"]
        and all(t.get("passed") for t in results["cli_tests"].values())
        and len(results["cli_tests"]) >= 8
        and results["flash_persistence_verified"]
        and reboot_res.get("passed", False)
        and len(panics) == 0
    )

    with open(RESULT_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print(f"[HARNESS] Transcript saved to {TRANSCRIPT_PATH} ({len(full_transcript)} chars)", flush=True)
    print(f"[HARNESS] Summary saved to {RESULT_JSON_PATH} | ALL_PASSED={results['all_passed']}", flush=True)
    if not results["all_passed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
