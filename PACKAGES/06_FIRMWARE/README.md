# Scentless Apprentice V3.1 — Production ESP32-A1S Firmware & Factory Pedal Library Package

This folder contains the **pre-compiled, release-verified ESP32-A1S V2.3 (`ES8388`) production binaries** for **Scentless Apprentice V3.1** — including all **56 white-box analog-modeled DSP engines**, a ready-to-play **1.50 MB LittleFS factory image pre-loaded with 137 iconic guitar & bass pedals** across 12 categories, an **always-on built-in Muted Quick Chromatic Tuner (Option 3)**, a **15-item standalone on-device System Settings menu**, and **per-pedal Last Settings persistence**.

> **100% Standalone On-Stage Architecture:** Once flashed, you **never** need USB-C or a computer to play, browse all 12 categories and 137+ pedals (`MAIN` knob), shape all 12 parameters (`P1–P4` knobs + 3 RGB banks), trigger the built-in muted Quick Chromatic Tuner (`HOLD` default / `2xTAP` / `OFF`, single-tap exit), run the 8.0-second Stereo Looper, customize per-pedal Activated LED colors & knob defaults, or adjust all 15 System Settings. **USB-C is strictly for flashing firmware, uploading/removing pedal models in LittleFS, and optional graphical configuration/backup via the 3-Tab Studio Manager.**

---

## 1. Included Production Binaries & Exact Verified Flash Offsets

All offsets below are verified directly against [`firmware/partitions.csv`](../../firmware/partitions.csv), `pio run -e esp32-a1s -v`, and real ESP32 Xtensa LX6 QEMU cold-reboot boot tests:

| Binary File | Flash Offset | Partition / Role | Exact Size | Partition Budget / Usage |
| :--- | :---: | :--- | ---: | :--- |
| **`bootloader.bin`** | `0x1000` | ESP32 2nd-stage bootloader (`DIO`, `80 MHz`, `4 MB`) | `17,568 B` | Fits below `0x8000` |
| **`partitions.bin`** | `0x8000` | Custom 4 MB partition table (`nvs` 20 KB + `otadata` 8 KB + `app0` 2.44 MB + `spiffs`/LittleFS 1.50 MB) | `3,072 B` | `0x8000 – 0x9000` (`4 KB`) |
| **`boot_app0.bin`** | `0xe000` | Arduino ESP32 `otadata` initial boot selector (`app0`) | `8,192 B` | `0xe000 – 0x10000` (`8 KB`) |
| **`firmware.bin`** | `0x10000` | Scentless Apprentice V3.1 application (56 DSP engines + Quick Tuner + 15-Item Settings + UI + HAL + 11-Cmd CLI) | `772,256 B` | **`30.2%`** of `2,555,904 B` (`2.44 MB` `app0`) |
| **`littlefs.bin`** | `0x280000` | Factory LittleFS image pre-loaded with **137 iconic pedals** in atomic `/pedals.jsonl` | `1,572,864 B` | `1.50 MB` (`1,536 KB`) — `48,862 B` raw (`56 / 1,536 KB` = **`3.6%`**, `~1.44 MB` free!) |

**Memory Budgets (ESP32-A1S V2.3 — 240 MHz Dual-Core, 320 KB Internal DRAM, 8 MB PSRAM [4 MB MMU-mapped], 4 MB Flash):**
- **Static Internal DRAM:** `81,840 / 327,680 B` (**`25.0%`**, leaving `~240 KB` free for FreeRTOS stacks, LittleFS buffers, and heap!)
- **Flash Program (`app0`):** `771,629 / 2,555,904 B` (**`30.2%`**, leaving `~1.70 MB` headroom!)
- **PSRAM Allocation (`4 MB` MMU window):** `3.5 MB` (`3,584 KB`) DSP ScratchPool (`~700 KB` shared active-engine delay/reverb/mod workspace + `~2.82 MB` persistent **8.0-second** stereo float Looper buffer) + `~57 KB` `PedalLibrary` 160-slot index (`~455 KB` free MMU PSRAM headroom).
- **Non-Volatile Persistence:** Global settings commit atomically as a single 52-byte `cfg_v4` NVS blob, and tweaked pedals' last knob positions persist automatically in delta-only atomic LittleFS `/last_params.jsonl`.

---

## 2. Baby-Steps USB-C Flashing Guide (Zero IDE Required!)

The Scentless Apprentice Main PCB includes a **`CH340C` USB-C bridge + dual-NPN (`MMBT3904`) auto-reset circuit**, so flashing is completely hands-free — no boot buttons to hold, and safe even if a 9 V Boss power supply is plugged in simultaneously (dual `SS34` ORing prevents back-feed).

### Step 1 — Install `esptool` Once (Python 3)
```bash
pip install esptool
```
*(Windows/macOS users: if your PC does not automatically detect a `CH340` serial port when plugging in the pedal, install the official WCH CH340 USB-Serial driver.)*

### Step 2 — Connect Your Pedal via a USB-C Data Cable
Plug a USB-C **data** cable (not a charge-only cable) into the rear USB-C port of Scentless Apprentice.

### Step 3 — Run the One-Command Flasher

#### macOS / Linux:
```bash
cd PACKAGES/06_FIRMWARE

# Full factory flash (V3.1 Firmware + all 137 iconic pedals in LittleFS):
./flash.sh

# Or specify your port explicitly:
./flash.sh /dev/ttyUSB0                  # Linux
./flash.sh /dev/cu.wchusbserial1410      # macOS

# Later firmware update WITHOUT erasing your custom uploaded pedals or last settings:
./flash.sh --firmware-only
```

#### Windows (Command Prompt or PowerShell):
```bat
cd PACKAGES\06_FIRMWARE

REM Full factory flash (V3.1 Firmware + all 137 iconic pedals in LittleFS):
flash.bat

REM Or specify your COM port from Device Manager -> Ports (COM & LPT):
flash.bat COM4

REM Later firmware update WITHOUT erasing your custom uploaded pedals or last settings:
flash.bat COM4 --firmware-only
```

### Alternative — Build & Flash From Source via PlatformIO
```bash
cd firmware
pio run -e esp32-a1s -t upload        # Compiles & flashes V3.1 firmware
pio run -e esp32-a1s -t uploadfs      # Builds & flashes 137-pedal LittleFS image
```

---

## 3. Graphical 3-Tab USB-C Studio Manager (`tools/pedal-manager.html`)

After flashing, your pedal already boots with **all 137 iconic pedals** ready on board! Whenever you want to curate your library, edit per-pedal Activated LED colors/defaults/last settings, or adjust global triggers from your computer:

1. Open **[`tools/pedal-manager.html`](../../tools/pedal-manager.html)** directly in **Google Chrome, Microsoft Edge, or Opera** by double-clicking the file (**100% offline — zero internet or external CDN dependencies!**).
2. Click **Connect Pedal (USB-C)** in the top right and select your `CH340` / `USB-SERIAL` port (`115200 baud`).
   - *No hardware connected yet?* Click **Offline Demo Mode** to explore all 3 tabs interactively right away!
3. **Tab 1 — Pedal Library:** Search all 137 iconic pedals by name, brand, year, engine, or circuit topology (`TS808`, `RAT`, `Big Muff`, `Plexi`, `Space Echo`, etc.), upload/remove models, batch-load a 24-pedal Starter Pack, drag-and-drop custom `.json` recipes, export backups, or Factory Reset.
4. **Tab 2 — Pedal Defaults, Last Settings & Custom LED Colors:** Pick any installed pedal, customize its Activated LED color, view/edit factory default knob values or remembered last knob positions, save current tweaks as default, or reset to factory defaults.
5. **Tab 3 — Global Device Settings & Firmware Guide:** Configure Quick Chromatic Tuner trigger (`HOLD` / `2xTAP` / `OFF`), Hold time (`500/650/850 ms`), Double-Tap window (`300/400/500 ms`), Tuner Output (`MUTE` / `THRU`), A4 reference (`432–448 Hz`), Trails, Input Headroom Pad, Remember Last Settings, LCD/LED brightness, and Global LED override.
6. Click **Disconnect USB-C** and unplug — every change is saved on-board and works 100% standalone!

### Command-Line Alternative (`tools/sa_cli.py`)
Prefer the terminal? Install `pyserial` (`pip install pyserial`) and run:
```bash
python3 tools/sa_cli.py info                     # Check firmware version, model count & LittleFS usage
python3 tools/sa_cli.py list                     # List installed pedals on hardware
python3 tools/sa_cli.py upload starter           # Upload curated 24-pedal starter pack
python3 tools/sa_cli.py upload ibanez-ts808      # Upload a single iconic pedal
python3 tools/sa_cli.py remove boss-ds1          # Remove a model from LittleFS memory
python3 tools/sa_cli.py export klon-centaur -o klon.json
python3 tools/sa_cli.py get-config               # Read global device settings (JSON)
python3 tools/sa_cli.py set-config '{"tuner_trigger":"hold","tuner_mute":true,"remember_last":true}'
python3 tools/sa_cli.py pedal-state klon-centaur # Inspect per-pedal defaults, last settings & custom LED
python3 tools/sa_cli.py set-custom '{"slug":"klon-centaur","led":[255,180,0]}'
```

---

## 4. Troubleshooting

- **`Serial port permission denied` (Linux):** Run `sudo usermod -aG dialout $USER`, log out and back in, then re-run `./flash.sh`.
- **Upload fails mid-transfer on a long USB-C cable:** Lower the baud rate: `BAUD=460800 ./flash.sh` (macOS/Linux) or `set BAUD=460800 && flash.bat COMx` (Windows).
- **Web Serial unavailable in Firefox/Safari:** Open `tools/pedal-manager.html` in Chrome, Edge, or Opera (which implement the W3C Web Serial API), or use `python3 tools/sa_cli.py`.
- **Verify Binary Integrity:** Compare against the release build SHA-256 hashes in [`docs/FIRMWARE_QA_REPORT.md`](../../docs/FIRMWARE_QA_REPORT.md).
