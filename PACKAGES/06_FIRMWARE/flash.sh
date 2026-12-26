#!/usr/bin/env bash
# Scentless Apprentice V3 — One-Command USB-C Firmware & Factory Library Flasher (macOS / Linux)
# Hardware: AI-Thinker ESP32-A1S v2.3 (ES8388 + 4 MB Flash + 8 MB PSRAM, CH340C auto-reset)
#
# Usage:
#   ./flash.sh                       # Auto-detect USB-C port, flash firmware + 137-pedal LittleFS library
#   ./flash.sh /dev/ttyUSB0          # Specify serial port explicitly
#   ./flash.sh --firmware-only       # Flash firmware only (preserves your custom LittleFS pedal library!)
#   ./flash.sh /dev/cu.wchusbserial1410 --firmware-only
#   BAUD=460800 ./flash.sh           # Override baud rate if using a long USB-C cable

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BAUD="${BAUD:-921600}"
PORT=""
FIRMWARE_ONLY=0

for arg in "$@"; do
  case "$arg" in
    --firmware-only)
      FIRMWARE_ONLY=1
      ;;
    -h|--help)
      sed -n '2,10p' "$0"
      exit 0
      ;;
    *)
      if [[ -z "$PORT" ]]; then
        PORT="$arg"
      else
        echo "Error: Unexpected argument: $arg" >&2
        exit 1
      fi
      ;;
  esac
done

# Locate esptool (standalone binary or python3 -m esptool)
ESPTOOL_CMD=()
if command -v esptool.py >/dev/null 2>&1; then
  ESPTOOL_CMD=(esptool.py)
elif command -v esptool >/dev/null 2>&1; then
  ESPTOOL_CMD=(esptool)
elif command -v python3 >/dev/null 2>&1 && python3 -c "import esptool" >/dev/null 2>&1; then
  ESPTOOL_CMD=(python3 -m esptool)
else
  echo "Error: esptool is not installed." >&2
  echo "Install it with:  pip install esptool" >&2
  exit 1
fi

# Verify required binary files
REQUIRED_FILES=("bootloader.bin" "partitions.bin" "boot_app0.bin" "firmware.bin")
if [[ "$FIRMWARE_ONLY" -eq 0 ]]; then
  REQUIRED_FILES+=("littlefs.bin")
fi

for f in "${REQUIRED_FILES[@]}"; do
  if [[ ! -f "${SCRIPT_DIR}/${f}" ]]; then
    echo "Error: Missing binary file: ${SCRIPT_DIR}/${f}" >&2
    exit 1
  fi
done

# Auto-detect CH340C / CP210x USB-C serial port if not provided
if [[ -z "$PORT" ]]; then
  CANDIDATES=()
  for pattern in /dev/cu.wchusbserial* /dev/cu.usbserial* /dev/cu.SLAB_USBtoUART* /dev/ttyUSB* /dev/ttyACM*; do
    for dev in $pattern; do
      if [[ -e "$dev" ]]; then
        CANDIDATES+=("$dev")
      fi
    done
  done
  if [[ "${#CANDIDATES[@]}" -eq 1 ]]; then
    PORT="${CANDIDATES[0]}"
    echo "Auto-detected USB-C serial port: ${PORT}"
  elif [[ "${#CANDIDATES[@]}" -gt 1 ]]; then
    echo "Multiple serial ports detected — please pass one explicitly:" >&2
    printf '  %s\n' "${CANDIDATES[@]}" >&2
    echo "Example: ./flash.sh ${CANDIDATES[0]}" >&2
    exit 1
  else
    echo "No explicit serial port found — letting esptool auto-probe..."
  fi
fi

PORT_ARGS=()
if [[ -n "$PORT" ]]; then
  PORT_ARGS=(--port "$PORT")
fi

# Exact verified flash offsets (matches firmware/partitions.csv & PlatformIO esp32-a1s)
FLASH_ARGS=(
  0x1000  "${SCRIPT_DIR}/bootloader.bin"
  0x8000  "${SCRIPT_DIR}/partitions.bin"
  0xe000  "${SCRIPT_DIR}/boot_app0.bin"
  0x10000 "${SCRIPT_DIR}/firmware.bin"
)

if [[ "$FIRMWARE_ONLY" -eq 0 ]]; then
  FLASH_ARGS+=(0x280000 "${SCRIPT_DIR}/littlefs.bin")
  MODE_DESC="Full Factory Image (Firmware + 137-Pedal LittleFS Library)"
else
  MODE_DESC="Firmware-Only Update (Preserves existing LittleFS Pedal Library)"
fi

echo "=================================================================="
echo " Scentless Apprentice V3 — ESP32-A1S Production Flasher"
echo " Mode : ${MODE_DESC}"
echo " Baud : ${BAUD}"
[[ -n "$PORT" ]] && echo " Port : ${PORT}"
echo "=================================================================="

"${ESPTOOL_CMD[@]}" \
  --chip esp32 \
  "${PORT_ARGS[@]}" \
  --baud "${BAUD}" \
  --before default_reset \
  --after hard_reset \
  write_flash -z \
  --flash_mode dio \
  --flash_freq 80m \
  --flash_size 4MB \
  "${FLASH_ARGS[@]}"

echo ""
echo "Flash complete! Scentless Apprentice V3 is booting."
echo "Unplug USB-C to play 100% standalone, or open tools/pedal-manager.html"
echo "in Chrome/Edge to upload or remove pedal models in LittleFS memory."
