@echo off
REM Scentless Apprentice V3 — One-Command USB-C Firmware & Factory Library Flasher (Windows)
REM Hardware: AI-Thinker ESP32-A1S v2.3 (ES8388 + 4 MB Flash + 8 MB PSRAM, CH340C auto-reset)
REM
REM Usage:
REM   flash.bat                         Auto-detect COM port, flash firmware + 137-pedal LittleFS library
REM   flash.bat COM4                    Specify COM port explicitly
REM   flash.bat --firmware-only         Flash firmware only (preserves your custom LittleFS pedal library!)
REM   flash.bat COM4 --firmware-only    Specify COM port + firmware-only mode

setlocal enabledelayedexpansion

set "SCRIPT_DIR=%~dp0"
if "%BAUD%"=="" set "BAUD=921600"
set "PORT="
set "FIRMWARE_ONLY=0"

:parse_args
if "%~1"=="" goto args_done
if /i "%~1"=="--firmware-only" (
    set "FIRMWARE_ONLY=1"
    shift
    goto parse_args
)
if /i "%~1"=="-h" goto show_help
if /i "%~1"=="--help" goto show_help
if "%PORT%"=="" (
    set "PORT=%~1"
    shift
    goto parse_args
)
echo Error: Unexpected argument: %~1
exit /b 1

:show_help
echo Usage:
echo   flash.bat [COMx] [--firmware-only]
echo.
echo Examples:
echo   flash.bat                         Auto-probe port, flash firmware + 137-pedal library
echo   flash.bat COM4                    Flash COM4 with firmware + 137-pedal library
echo   flash.bat COM4 --firmware-only    Update firmware while keeping your LittleFS pedals
exit /b 0

:args_done

REM Verify required binary files
for %%F in (bootloader.bin partitions.bin boot_app0.bin firmware.bin) do (
    if not exist "%SCRIPT_DIR%%%F" (
        echo Error: Missing binary file: "%SCRIPT_DIR%%%F"
        exit /b 1
    )
)
if "%FIRMWARE_ONLY%"=="0" (
    if not exist "%SCRIPT_DIR%littlefs.bin" (
        echo Error: Missing binary file: "%SCRIPT_DIR%littlefs.bin"
        exit /b 1
    )
)

REM Locate esptool
set "ESPTOOL_CMD="
where esptool.py >nul 2>&1 && set "ESPTOOL_CMD=esptool.py"
if "%ESPTOOL_CMD%"=="" (
    where esptool >nul 2>&1 && set "ESPTOOL_CMD=esptool"
)
if "%ESPTOOL_CMD%"=="" (
    python -c "import esptool" >nul 2>&1 && set "ESPTOOL_CMD=python -m esptool"
)
if "%ESPTOOL_CMD%"=="" (
    py -3 -c "import esptool" >nul 2>&1 && set "ESPTOOL_CMD=py -3 -m esptool"
)
if "%ESPTOOL_CMD%"=="" (
    echo Error: esptool is not installed.
    echo Install Python 3 and run:  pip install esptool
    exit /b 1
)

set "PORT_ARGS="
if not "%PORT%"=="" set "PORT_ARGS=--port %PORT%"

echo ==================================================================
echo  Scentless Apprentice V3 - ESP32-A1S Production Flasher (Windows)
if "%FIRMWARE_ONLY%"=="0" (
    echo  Mode : Full Factory Image ^(Firmware + 137-Pedal LittleFS Library^)
) else (
    echo  Mode : Firmware-Only Update ^(Preserves LittleFS Pedal Library^)
)
echo  Baud : %BAUD%
if not "%PORT%"=="" echo  Port : %PORT%
echo ==================================================================

if "%FIRMWARE_ONLY%"=="0" (
    %ESPTOOL_CMD% --chip esp32 %PORT_ARGS% --baud %BAUD% --before default_reset --after hard_reset write_flash -z --flash_mode dio --flash_freq 80m --flash_size 4MB 0x1000 "%SCRIPT_DIR%bootloader.bin" 0x8000 "%SCRIPT_DIR%partitions.bin" 0xe000 "%SCRIPT_DIR%boot_app0.bin" 0x10000 "%SCRIPT_DIR%firmware.bin" 0x280000 "%SCRIPT_DIR%littlefs.bin"
) else (
    %ESPTOOL_CMD% --chip esp32 %PORT_ARGS% --baud %BAUD% --before default_reset --after hard_reset write_flash -z --flash_mode dio --flash_freq 80m --flash_size 4MB 0x1000 "%SCRIPT_DIR%bootloader.bin" 0x8000 "%SCRIPT_DIR%partitions.bin" 0xe000 "%SCRIPT_DIR%boot_app0.bin" 0x10000 "%SCRIPT_DIR%firmware.bin"
)

if errorlevel 1 (
    echo.
    echo Flash FAILED. Check your USB-C data cable, CH340 driver, and COM port.
    echo Tip: Try a slower baud rate with:  set BAUD=460800 ^&^& flash.bat COMx
    exit /b 1
)

echo.
echo Flash complete! Scentless Apprentice V3 is booting.
echo Unplug USB-C to play 100%% standalone, or double-click tools\pedal-manager.html
echo in Chrome or Edge to upload or remove pedal models in LittleFS memory.
exit /b 0
