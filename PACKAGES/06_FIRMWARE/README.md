# Scentless Apprentice V3 — Production ESP32-A1S Firmware & Factory Pedal Library Package

This folder contains the **pre-compiled, release-verified ESP32-A1S V2.3 (`ES8388`) production binaries** for **Scentless Apprentice V3** — including all **56 white-box analog-modeled DSP engines** and a ready-to-play **1.50 MB LittleFS factory image pre-loaded with 137 iconic guitar & bass pedals** across 12 categories.

> **100% Standalone On-Stage Architecture:** Once flashed, you **never** need USB-C or a computer to play, browse all 12 categories and 137+ pedals (`MAIN` knob), shape all 12 parameters (`P1–P4` knobs + 3 RGB banks), use the sub-cent Chromatic Tuner or 10-second Stereo Looper, or adjust System Settings (Input Headroom Pad, Trails, LCD/LED Brightness, Activated LED Color). **USB-C is strictly for flashing firmware and uploading/removing pedal models in on-board LittleFS memory.**

---

## 1. Included Production Binaries & Exact Verified Flash Offsets

All offsets below are verified directly against [`firmware/partitions.csv`](../../firmware/partitions.csv) and `pio run -e esp32-a1s -v`:

| Binary File | Flash Offset | Partition / Role | Exact Size | Partition Budget / Usage |
| :--- | :---: | :--- | ---: | :--- |
| **`bootloader.bin`** | `0x1000` | ESP32 2nd-stage bootloader (`DIO`, `80 MHz`, `4 MB`) | `17,568 B` | Fits below `0x8000` |
| **`partitions.bin`** | `0x8000` | Custom 4 MB partition table (`nvs` 20 KB + `otadata` 8 KB + `app0` 2.44 MB + `spiffs`/LittleFS 1.50 MB) | `3,072 B` | `0x8000 – 0x9000` (`4 KB`) |
| **`boot_app0.bin`** | `0xe000` | Arduino ESP32 `otadata` initial boot selector (`app0`) | `8,192 B` | `0xe000 – 0x10000` (`8 KB`) |
| **`firmware.bin`** | `0x10000` | Scentless Apprentice V3 application (56 DSP engines + UI + HAL + Serial Loader) | `760,960 B` | `29.7%` of `2,555,904 B` (`2.44 MB` `app0`) |
| **`littlefs.bin`** | `0x280000` | Factory LittleFS image pre-loaded with **137 iconic pedal `.json` recipes** | `1,572,864 B` | `1.50 MB` (`1,536 KB`) — `47.7 KB` raw JSON (`146 / 384` 4 KB blocks = `38.0%`, ~952 KB free!) |

**Memory Budgets (ESP32-A1S V2.3 — 240 MHz Dual-Core, 320 KB Internal DRAM, 8 MB PSRAM, 4 MB Flash):**
- **Static Internal DRAM:** `73,592 / 327,680 B` (`22.5%`, leaving `~254 KB` free for FreeRTOS stacks, LittleFS buffers, and heap!)
- **Flash Program (`app0`):** `760,341 / 2,555,904 B` (`29.7%`, leaving `~1.71 MB` headroom!)
- **PSRAM Allocation (`8 MB`):** `5.5 MB` DSP ScratchPool (`2.1 MB` shared active-engine delay/reverb/mod workspace + `3.4 MB` persistent 10-second stereo Looper buffer) + `~57 KB` `PedalLibrary` 160-slot index.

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

# Full factory flash (Firmware + all 137 iconic pedals in LittleFS):
./flash.sh

# Or specify your port explicitly:
./flash.sh /dev/ttyUSB0                  # Linux
./flash.sh /dev/cu.wchusbserial1410      # macOS

# Later firmware update WITHOUT erasing your custom uploaded pedals:
./flash.sh --firmware-only
```

#### Windows (Command Prompt or PowerShell):
```bat
cd PACKAGES\06_FIRMWARE

REM Full factory flash (Firmware + all 137 iconic pedals in LittleFS):
flash.bat

REM Or specify your COM port from Device Manager -> Ports (COM & LPT):
flash.bat COM4

REM Later firmware update WITHOUT erasing your custom uploaded pedals:
flash.bat COM4 --firmware-only
```

### Alternative — Build & Flash From Source via PlatformIO
```bash
cd firmware
pio run -e esp32-a1s -t upload        # Compiles & flashes firmware
pio run -e esp32-a1s -t uploadfs      # Builds & flashes 137-pedal LittleFS image
```

---

## 3. Uploading & Removing Pedal Models — Graphical Web-Serial Uploader

After flashing, your pedal already boots with **all 137 iconic pedals** ready on board! Whenever you want to curate your pedal's memory (remove models you don't use, upload custom `.json` recipes, export backups, or batch-load a 24-pedal starter pack):

1. Open **[`tools/pedal-manager.html`](../../tools/pedal-manager.html)** directly in **Google Chrome, Microsoft Edge, or Opera** by double-clicking the file (**100% offline — zero internet or external CDN dependencies!**).
2. Click **Connect Pedal (USB-C)** in the top right and select your `CH340` / `USB-SERIAL` port (`115200 baud`).
   - *No hardware connected yet?* Click **Offline Demo Mode** to explore the full 137-pedal library, live LittleFS storage gauges, circuit badges, knob default inspector, and batch uploader immediately!
3. Use the left panel (**Iconic Pedal Library**) to search by name, brand, year, engine, or circuit topology (`TS808`, `RAT`, `Big Muff`, `Plexi`, `Space Echo`, etc.) and click **+ Upload to Pedal** (or **Upload Starter Pack (24)** / **Upload Filtered** / **Upload All**).
4. Use the right panel (**Installed on Pedal**) to inspect what is stored on your pedal, click **✕** to remove a model, click **JSON** to export any recipe, drag-and-drop a custom `.json` file to install it, or click **Factory Reset**.
5. Click **Disconnect USB-C** and unplug — your curated library is immediately available on the pedal's **`MAIN`** knob!

### Command-Line Alternative (`tools/sa_cli.py`)
Prefer the terminal? Install `pyserial` (`pip install pyserial`) and run:
```bash
python3 tools/sa_cli.py info                     # Check firmware version, model count & LittleFS usage
python3 tools/sa_cli.py list                     # List installed pedals on hardware
python3 tools/sa_cli.py upload starter           # Upload curated 24-pedal starter pack
python3 tools/sa_cli.py upload ibanez-ts808      # Upload a single iconic pedal
python3 tools/sa_cli.py upload ./my-fuzz.json    # Upload a custom JSON recipe
python3 tools/sa_cli.py remove boss-ds1          # Remove a model from LittleFS memory
python3 tools/sa_cli.py export klon-centaur -o klon.json
```

---

## 4. Troubleshooting

- **`Serial port permission denied` (Linux):** Run `sudo usermod -aG dialout $USER`, log out and back in, then re-run `./flash.sh`.
- **Upload fails mid-transfer on a long USB-C cable:** Lower the baud rate: `BAUD=460800 ./flash.sh` (macOS/Linux) or `set BAUD=460800 && flash.bat COMx` (Windows).
- **Web Serial unavailable in Firefox/Safari:** Open `tools/pedal-manager.html` in Chrome, Edge, or Opera (which implement the W3C Web Serial API), or use `python3 tools/sa_cli.py`.
- **Verify Binary Integrity:** Compare against the release build SHA-256 hashes in [`docs/FIRMWARE_QA_REPORT.md`](../../docs/FIRMWARE_QA_REPORT.md).
