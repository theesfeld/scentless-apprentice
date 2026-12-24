# Blackstomp & ESP32-A1S (v2.3 ES8388) Hardware/Firmware Pin Contract

**Project:** Scentless Apprentice (Multi-Model Digital Guitar Pedal)  
**Target Audio Module:** AI-Thinker **ESP32-A1S (v2.3, ES8388 Codec, 38-pin SMD)**  
**Reference Firmware Audited:** `https://github.com/hamuro80/blackstomp` (v3.9, cloned read-only to `/tmp/blackstomp_ref`)  
**Primary Source Authorities (directly inspected, zero guesswork):**
- `/tmp/blackstomp_ref/arduino-library/Blackstomp/src/blackstomp.h` & `blackstomp.cpp`
- `/tmp/blackstomp_ref/arduino-library/Blackstomp/src/codec.h` & `codec.cpp`
- `/tmp/blackstomp_ref/arduino-library/Blackstomp/src/control.h` & `control.cpp`
- `/tmp/blackstomp_ref/arduino-library/Blackstomp/src/effectmodule.h` & `effectmodule.cpp`
- `/tmp/blackstomp_ref/arduino-library/Blackstomp/src/ledindicator.h` & `ledindicator.cpp`
- All 7 Blackstomp example sketches (`distortion`, `stereochorus`, `taptempodelay`, `gaindoubler`, `micmixer`, `blepedal`, `midipedal`) and hardware schematics (`BGPM-1`, `BGPM-2`, `Dev Pedal`)
- Official **AI-Thinker ESP32-A1S Specification V2.3** (2021-06-09, List 8–9, Fig. 3–8, internal schematics pp. 14–15)
- Official **Everest Semiconductor ES8388 Datasheet Rev. 5.0** (July 2018, 28-pin QFN, Registers 0–52, §5–§8)

---

## 1. ESP32-A1S (v2.3 ES8388) Complete 38-Pin Module Pinout & Internal Wiring

Physical module dimensions (ESP32-A1S Spec V2.3, List 1 & Fig. 4): **`31.5 × 19.0 × 3.1 (±0.2) mm`**, SMD-38 castellated pads, **`1.27 mm` pad pitch**, `0.9 mm` pad width, `5.1 mm` PCB antenna keep-out zone at top. Contains ESP32-D0WDQ6 (dual-core 240 MHz Xtensa LX6, 520 KB SRAM), 4 MB SPI Flash, 8 MB (64 Mbit) PSRAM, and Everest ES8388 stereo 24-bit codec. Supply: `3.0–3.6 V` (`3.3 V` nominal, `>500 mA` peak).

> **Orientation:** Looking at the **TOP** of the module (RF shield facing up, PCB antenna at top):
> - **Left column (top → bottom):** Pins **1 → 19**
> - **Right column (bottom → top):** Pins **20 → 38**

### 1.1 Complete 38-Pin Table

| Mod Pin | Datasheet Name | ESP32 / ES8388 Internal Net | Direction / Class | Strapping / Special Constraints | Scentless Apprentice Assignment |
|---:|---|---|---|---|---|
| **1** | `GND` | Power/Digital GND | Power | — | `GND` |
| **2** | `3V3` | `3.3V` (`AVCC` via `R47=0Ω`) | Power | `3.0–3.6 V`, `>500 mA`, low-noise LDO | `+3V3_CODEC` (LDO + ferrite + bulk/bypass caps) |
| **3** | `SENSOR_VN` | **GPIO39** (`ADC1_CH3`) | **Input-only** | No internal pull-up/pull-down; WiFi-safe ADC1 | **SPARE** (optional future Aux / Jack-Sense / Exp) |
| **4** | `SENSOR_VP` | **GPIO36** (`ADC1_CH0`) | **Input-only** | No internal pull-up/pull-down; WiFi-safe ADC1 | **SPARE / `VBAT_SENSE`** (optional 9V battery voltage divider) |
| **5** | `IO34` | **GPIO34** (`ADC1_CH6`) | **Input-only** | No internal pull-up/pull-down; supports GPIO ISR | **`EXP_INT`** (Active-LOW I2C Expander Interrupt, ext. `10 kΩ` pull-up) |
| **6** | `IO0` | **GPIO0** + **ES8388 Pin 1 (`MCLK`)** | **Internal Codec + Strap** | Internal `10 kΩ` pull-up (`R42`). Boot: `1`=Flash, `0`=UART DL. Runtime: `33.8688 MHz` `CLK_OUT1`! | **Auto-Flash `IO0`** (via `1 kΩ` series isolation to NPN collector; NO large cap!) |
| **7** | `IO14` | **GPIO14** (`HSPI_CLK`, `ADC2_CH6`) | Bidirectional | Brief ROM JTAG/PWM glitch at boot; safe when `LCD_CS` pulled HIGH | **`LCD_SCK`** (Native HSPI IOMUX, up to 40 MHz) |
| **8** | `IO12` | **GPIO12** (`MTDI`, `ADC2_CH5`) | **CRITICAL STRAP** | **MUST BE LOW/FLOAT AT BOOT!** (`0`=`3.3V` flash; `1`=`1.8V` **bricks boot!**) | **DO NOT CONNECT (NC / Leave Floating)** |
| **9** | `IO13` | **GPIO13** (`HSPI_MOSI`, `ADC2_CH4`) | Bidirectional | Clean GPIO, no boot strap | **`LCD_MOSI`** (Native HSPI IOMUX, up to 40 MHz) |
| **10** | `IO15` | **GPIO15** (`MTDO`, `HSPI_CS0`) | Bidirectional + Strap | Internal pull-up; `1`=normal UART0 boot log, `0`=silent boot log | **`LCD_CS`** (Active-LOW, Native HSPI CS0, ext. `10 kΩ` pull-up keeps HIGH at boot!) |
| **11** | `IO2` | **GPIO2** (`ADC2_CH2`) | Bidirectional + Strap | Internal pull-down; **MUST BE LOW** for UART download (`IO0=0, IO2=0`). Blackstomp `MAINLED_PIN` | **`RGB_DATA`** (RMT -> `SN74AHCT1G125` 3.3→5V shifter, ext. `10 kΩ` pull-down) |
| **12** | `IO4` | **GPIO4** (`ADC2_CH0`) | Bidirectional | Clean GPIO, no boot strap, LEDC PWM capable | **`LCD_BL`** (Backlight PWM via MOSFET gate, ext. `10 kΩ` pull-down = dark at boot) |
| **13** | `HBIAS` | `AVCC` via internal `R44=1kΩ` + `C52=10µF` | Analog Bias | Mic/headset bias | **NC** (Leave Floating) |
| **14** | `MIC2N` | ES8388 Pin 21 (`RIN2`) — **shared w/ Pin 21!** | Analog Input | **Shorted internally to `LINEINR` (Pin 21)!** | **NC** (Leave Floating — use Pin 21 if needed) |
| **15** | `MIC1N`* | ES8388 Pin 23 (`RIN1`) | Analog Input | Unused in Blackstomp `IM_LR` mode | **NC** (Leave Floating) |
| **16** | `MBIAS` | `AVCC` via internal `R45=1kΩ` + `C53=10µF` | Analog Bias | Electret mic bias | **NC** (Leave Floating) |
| **17** | `MIC1P`* | ES8388 Pin 24 (`LIN1`) | Analog Input | Unused in Blackstomp `IM_LR` mode | **NC** (Leave Floating) |
| **18** | `MIC2P` | ES8388 Pin 22 (`LIN2`) — **shared w/ Pin 22!** | Analog Input | **Shorted internally to `LINEINL` (Pin 22)!** | **NC** (Leave Floating — use Pin 22) |
| **19** | `GND` | `AGND` (tied to `GND` via `R46=0Ω`) | Analog GND | — | `GND` |
| **20** | `GND` | `AGND` (tied to `GND` via `R46=0Ω`) | Analog GND | — | `GND` |
| **21** | `LINEINR` | **ES8388 Pin 21 (`RIN2`)** | Analog Input | **NO internal coupling cap!** `VMID ≈ 1.65V` DC, `20 kΩ` Zin | **Right Audio In** (or AC-coupled to `AGND` via `1 µF` if mono-in; or fed identical buffered guitar signal) |
| **22** | `LINEINL` | **ES8388 Pin 22 (`LIN2`)** | Analog Input | **NO internal coupling cap!** `VMID ≈ 1.65V` DC, `20 kΩ` Zin. Primary mono guitar input! | **Primary Guitar Audio In** (from high-Z op-amp input buffer via series AC coupling cap!) |
| **23** | `NC` | Disconnected (`SPORP` on old AC101 only) | NC | Suspended handling | **NC** (Leave Floating) |
| **24** | `SPORN` | **ES8388 Pin 11 (`ROUT1`)** via internal `C23=1µF` | **Active Audio Out (R)** | **ENABLED by Blackstomp (`DACPOWER=0x30`)!** Internally AC-coupled (`1 µF`). | **Right Audio Out** (to output buffer/summer or NC if mono-L only; see §2.2) |
| **25** | `NC` | Disconnected (`SPOLP` on old AC101 only) | NC | Suspended handling | **NC** (Leave Floating) |
| **26** | `SPOLN` | **ES8388 Pin 12 (`LOUT1`)** via internal `C24=1µF` | **Active Audio Out (L)** | **ENABLED by Blackstomp (`DACPOWER=0x30`)!** Internally AC-coupled (`1 µF`). | **Primary Audio Out (L)** (to `VREF`-biased op-amp output buffer -> 1/4" Output Jack) |
| **27** | `HPOUTL` | **ES8388 Pin 15 (`LOUT2`)** via internal `C21=22µF` | Audio Out (Disabled) | **DISABLED by stock Blackstomp (`DACPOWER=0x30`, bit 3=0)!** | **NC** (Silent under stock Blackstomp) |
| **28** | `HPOUTR` | **ES8388 Pin 14 (`ROUT2`)** via internal `C22=22µF` | Audio Out (Disabled) | **DISABLED by stock Blackstomp (`DACPOWER=0x30`, bit 2=0)!** | **NC** (Silent under stock Blackstomp) |
| **29** | `IO5` | **GPIO5** + **ES8388 Pin 5 (`SCLK` / BCLK)** | **Internal Codec + Strap** | **HARD-RESERVED** for I2S Bit Clock (`I2S_BCK_IO_ES = 5`, `2.8224 MHz`). | **DO NOT CONNECT (NC)** |
| **30** | `IO18` | **GPIO18** + **ES8388 Pin 27 (`CDATA`/SDA)** | **Shared I2C Bus** | Internal `10 kΩ` pull-up (`R34`) + `100 Ω`/`22 pF` to ES8388 (`0x10`). | **`I2C_SDA`** (Shared: ES8388 `0x10` + Expander `0x20`; add `4.7 kΩ` ext. pull-up) |
| **31** | `IO23` | **GPIO23** + **ES8388 Pin 28 (`CCLK`/SCL)** | **Shared I2C Bus** | Internal `10 kΩ` pull-up (`R35`) + `100 Ω`/`22 pF` to ES8388 (`0x10`). | **`I2C_SCL`** (Shared: ES8388 `0x10` + Expander `0x20`; add `4.7 kΩ` ext. pull-up) |
| **32** | `IO19` | **GPIO19** (`VSPI_MISO`) | Bidirectional | Clean GPIO, no boot strap. Blackstomp `D1_PIN_ES8388` (`RE_BUTTON_PIN`)! | **`FOOTSW`** (Momentary Footswitch, active-LOW, ext. `10 kΩ` pull-up + `100 nF`) |
| **33** | `IO22` | **GPIO22** | Bidirectional | Clean GPIO, no boot strap. (Stock Blackstomp `D2` only if `EM_BUTTONS`) | **`LCD_RST`** (Active-LOW Hardware Display Reset) |
| **34** | `IO21` | **GPIO21** | Bidirectional | Clean GPIO, no boot strap. (Stock Blackstomp `D3` only if `EM_BUTTONS`) | **`LCD_DC`** (ILI9341 Data/Command Select) |
| **35** | `EN` | `CHIP_PU` (Active-HIGH Enable/Reset) | Reset | Internal `10 kΩ` pull-up (`R39`) to `3.3V`, **NO internal cap** | **`EN`** (Ext. `1 µF` to GND for POR + USB-UART auto-reset NPN collector) |
| **36** | `TXD0` | **GPIO1** (`U0TXD`) | UART0 TX | Boot ROM log output | **`UART_TXD`** (via `100–470 Ω` to USB-UART bridge `RXD`) |
| **37** | `RXD0` | **GPIO3** (`U0RXD`) | UART0 RX | Boot ROM flash input | **`UART_RXD`** (via `100–470 Ω` to USB-UART bridge `TXD`) |
| **38** | `GND` | Power/Digital GND | Power | — | `GND` |

*\*Note: List 8 (p. 13) labels Pin 15 `MIC1N` (`RIN1`) and Pin 17 `MIC1P` (`LIN1`), while Fig. 7 schematic (p. 15) swaps the `P`/`N` suffixes on `MIC1` — neither pin is used by Scentless Apprentice (`IM_LR` line-in mode only).*

### 1.2 Internal-Only ESP32 GPIOs (Not Exposed on 38-Pin Edge)

These ESP32 GPIOs are consumed strictly inside the ESP32-A1S shield (`ESP32-A1S_V2.3.pdf` Fig. 7 & `blackstomp.cpp` lines 84–87):

| ESP32 GPIO | Internal Connection inside ESP32-A1S (v2.3 ES8388) |
|---|---|
| **GPIO6–GPIO11** | Internal 4 MB QSPI Flash (`U6`) and 8 MB PSRAM (`U7`) data/clock/CMD bus |
| **GPIO16** | Internal 8 MB PSRAM Chip Select (`PSRAM_CS`, `10 kΩ` pull-up `R43`) |
| **GPIO17** | Internal 8 MB PSRAM Clock (`PSRAM_CLK`) |
| **GPIO25** | ES8388 Pin 7 **`LRCK`** (`I2S_WS_IO_ES = 25`, 44.1 kHz word select) |
| **GPIO26** | ES8388 Pin 6 **`DSDIN`** (`I2S_DO_IO_ES = 26`, ESP32 TX -> ES8388 DAC) |
| **GPIO35** | ES8388 Pin 8 **`ASDOUT`** (`I2S_DI_IO_ES = 35`, ES8388 ADC -> ESP32 RX, input-only) |
| **GPIO27, 32, 33** | Internal only — **see §1.3 Silicon Batch Compatibility Note below!** |

### 1.3 CRITICAL Hardware Batch Warning: ESP32-A1S `2974` vs Later `3378`/`B238` Batches

Inspecting `ESP32-A1S_V2.3.pdf` Fig. 7 (p. 15) reveals AI-Thinker's well-known module batch split:
- **Standard Blackstomp ES8388 batch (`ESP32-A1S 2974`, Fig. 7 left alias table, `blackstomp.cpp` lines 84–91):**
  - `I2C_SDA = GPIO18`, `I2C_SCL = GPIO23`, `I2S_BCK = GPIO5`, `I2S_WS = GPIO25`, `I2S_DO = GPIO26`, `I2S_DI = GPIO35`, `MCLK = GPIO0`.
- **Later Audio-Kit ES8388 batch (`3378` / `B238`, Fig. 7 center QFN48 drawing):**
  - `I2C_SDA = GPIO33`, `I2C_SCL = GPIO32`, `I2S_BCK = GPIO27`, `I2S_WS = GPIO25`, `I2S_DO = GPIO26`, `I2S_DI = GPIO35`, `MCLK = GPIO0`. (On these batches, `GPIO18`, `GPIO23`, and `GPIO5` are completely unconnected to the ES8388!)

**Why our pin assignment is 100% immune to this batch split:**
1. **`GPIO5` is left completely NC externally**, so whether `BCLK` is on `GPIO5` (`2974`) or internal `GPIO27` (`3378`), there is zero conflict.
2. **Our I2C Encoder Expander (`0x20`) sits on `GPIO18` (SDA) and `GPIO23` (SCL) with external `4.7 kΩ` pull-ups.**
   - On a `2974` module: ES8388 (`0x10`) and Expander (`0x20`) share `Wire(0)` on `(GPIO18, GPIO23)`.
   - On a `3378`/`B238` module: Firmware probes `0x10` on `(GPIO18, GPIO23)` at boot; if no ACK, it initializes `Wire1` on `(GPIO33, GPIO32)` for ES8388 (`0x10`) + sets `bck_io_num = GPIO27`, while `Wire(0)` on `(GPIO18, GPIO23)` talks cleanly to the Expander (`0x20`)!
   - **Zero PCB rework is ever required regardless of which genuine AI-Thinker ESP32-A1S ES8388 batch arrives!**

---

## 2. Audio Path Verification: Inputs, Active Outputs, DC Bias & Signal Levels

Every register value below was read directly from `/tmp/blackstomp_ref/arduino-library/Blackstomp/src/codec.cpp` (lines 590–881) and cross-referenced against **ES8388 Datasheet Rev. 5.0**.

### 2.1 Audio Inputs (`LINEINL` / `LINEINR` vs `MIC1` / `MIC2`)

- In `ES8388Codec::init()` (`codec.cpp` line 631–637), for standard guitar/line mode (`inputMode = IM_LR`, value `0`):
  - `ES8388_ADCCONTROL2 (0x0A) = 0x50` → **`LINSEL = 01` (`LIN2`), `RINSEL = 01` (`RIN2`)**.
  - Inside ESP32-A1S (Fig. 6 & Fig. 7): `LIN2` connects directly to **Pin 22 (`LINEINL`)** (and Pin 18 `MIC2P`); `RIN2` connects directly to **Pin 21 (`LINEINR`)** (and Pin 14 `MIC2N`).
  - `MIC1P`/`MIC1N` (`LIN1`/`RIN1`) are **NOT selected** in `IM_LR` mode (only used in `IM_LMIC` vocal/mic mode).
- **DC Bias & Impedance (CRITICAL):**
  - Inside ESP32-A1S Fig. 6 (`a1s_p14_zoom.png`), **`LINEINL` and `LINEINR` have NO internal AC coupling capacitors** — they wire straight to ES8388 silicon pins 22 & 21.
  - ES8388 datasheet §8.3 (p. 31):
    - Input impedance: **`20 kΩ` typical** (too low for passive guitar pickups!).
    - Internal DC bias at `LIN2`/`RIN2`: **`VMID ≈ AVDD / 2 = 1.65 V DC`** (at `AVDD = 3.3 V`).
    - Full-scale ADC input level at `0 dB` PGA: **`AVDD / 3.3 = 1.0 Vrms` (`2.83 Vpp`)**.
  - **Hardware Mandate:** Drive `LINEINL` from a **high-impedance (`≥ 1 MΩ`) op-amp guitar buffer** through a **series AC-coupling capacitor (`4.7 µF – 10 µF`)**! Never connect a passive guitar jack directly to `LINEINL`, and never DC-couple an op-amp biased to `4.5 V` directly into `LINEINL` (which sits at `1.65 V` and has a `3.6 V` abs-max pin limit!).
  - **Unused Right Channel (`LINEINR` on a mono-in pedal):** Either (a) feed the same AC-coupled mono buffered guitar signal to both `LINEINL` and `LINEINR` (so stereo Blackstomp algorithms like `stereochorus` / `taptempodelay` receive clean input on both channels even if `control` selects stereo-in), OR (b) AC-ground `LINEINR` to `AGND` via `1 µF` (never hard-short `LINEINR` to GND, which shorts internal `VMID` bias!). **Feeding the buffered guitar signal via a separate AC coupling cap to `LINEINR` (or tying `LINEINR` via `1 µF` to `AGND` when software copies `inLeft -> inRight`) is safe; never short to GND directly!**

### 2.2 Which Analog Outputs Blackstomp Enables & Drives (VERIFIED!)

From `codec.cpp` lines 623–626 and 704–729:
```cpp
// codec.cpp line 626:
res &= writeReg(ES8388_DACPOWER, 0x30); // Binary 0011_0000 -> LOUT1=1, ROUT1=1, LOUT2=0, ROUT2=0

// codec.cpp lines 720-729:
bool ES8388Codec::setOutVol(int vol) {
    if (vol > 30) vol = 30;
    res &= writeReg(ES8388_DACCONTROL24, vol); // LOUT1VOL (Reg 0x2E)
    res &= writeReg(ES8388_DACCONTROL25, vol); // ROUT1VOL (Reg 0x2F)
    // LOUT2VOL (0x30) and ROUT2VOL (0x31) are COMMENTED OUT!
}
```

| ES8388 Output | Module Pin | Enabled by Blackstomp? | Internal Coupling Cap in ESP32-A1S V2.3 | DC Bias at Module Pin | Full-Scale Output Level |
|---|---|---|---|---|---|
| **`LOUT1`** | **Pin 26 (`SPOLN`)** | **YES (PRIMARY LEFT OUT)** | **`C24 = 1 µF` (0402)** inside module | **0 V AC-coupled** (ES8388 die sits at `1.65 V`, blocked by internal `C24`) | **`1.0 Vrms` (`2.83 Vpp`)** at `0 dB` (`vol=30`); **`0.25 Vrms` (`707 mVpp`)** at default `optimizeConversion(2)` (`vol=22`, `-12 dB`) |
| **`ROUT1`** | **Pin 24 (`SPORN`)** | **YES (PRIMARY RIGHT OUT)** | **`C23 = 1 µF` (0402)** inside module | **0 V AC-coupled** (blocked by internal `C23`) | Same as `LOUT1` (`1.0 Vrms` max at `0 dB`, `0.25 Vrms` at default `range=2`) |
| **`LOUT2`** | Pin 27 (`HPOUTL`) | **NO — POWERED OFF** (`DACPOWER` bit 3 = 0) | `C21 = 22 µF` (0603) inside module | 0 V (disabled) | Silent unless firmware writes `DACPOWER=0x3C` & updates `DACCONTROL26/27` |
| **`ROUT2`** | Pin 28 (`HPOUTR`) | **NO — POWERED OFF** (`DACPOWER` bit 2 = 0) | `C22 = 22 µF` (0603) inside module | 0 V (disabled) | Silent unless firmware enables `ROUT2` |

> **CRITICAL ANALOG DESIGN IMPLICATIONS:**
> 1. **Use `SPOLN` (Pin 26) as the primary audio output** (and optionally sum `SPOLN` + `SPORN` via equal summing resistors if stereo-to-mono downmix is desired in hardware, OR perform stereo-to-mono sum cleanly in DSP on `outLeft[i]` and drive the mono output stage from `SPOLN` alone — **DSP mono-downmix onto `outLeft` -> `SPOLN` avoids analog phase cancellation and preserves exact unity gain in `analogBypass`!**).
> 2. **Verify DC reference at the output op-amp stage:** Because `SPOLN`/`SPORN` are already AC-coupled inside the module via `1 µF` (`C24`/`C23`), the carrier board's output stage **MUST bias the op-amp non-inverting input to `VREF` (`+9V_ANA / 2`)** through a `100 kΩ`–`470 kΩ` bias resistor (giving $f_c = 1 / (2\pi \cdot 1\text{ }\mu\text{F} \cdot 100\text{ k}\Omega) = 1.59\text{ Hz}$ — zero bass loss!). Never connect `SPOLN` directly to an unbiased single-supply op-amp input or GND-referenced stage!
> 3. **Gain Staging (`optimizeConversion(range)`):**
>    - `range = 0`: Input PGA `0 dB` (`1.0 Vrms / 2.83 Vpp` max), Output Vol `30` (`0 dB`). Best for hot active humbuckers / upstream boost pedals.
>    - `range = 1`: Input PGA `+6 dB` (`0.5 Vrms / 1.41 Vpp` max), Output Vol `26` (`-6 dB`). Good middle ground for medium/hot passive humbuckers.
>    - `range = 2` (**Blackstomp default**): Input PGA `+12 dB` (`0.25 Vrms / 707 mVpp` max), Output Vol `22` (`-12 dB`). Lowest noise floor for standard single-coil/passive guitars!
>    - `range = 3`: Input PGA `+18 dB` (`0.125 Vrms`), Output Vol `18` (`-18 dB`).
>    - `range = 4`: Input PGA `+24 dB` (`0.0625 Vrms`), Output Vol `14` (`-24 dB`).
>    - Note: `ES8388Codec::init()` sets `outCorrectionGain = 1.05924` (`+0.5 dB` in `i2s_task`) to compensate for the `-0.5 dB` ceiling of ES8388's always-on ALC (`ADCCONTROL10 = 0xC8`, `MAXGAIN = -0.5 dB`, `MINGAIN = -12 dB`, `ALCLVL = -1.5 dB`), which acts as a transparent anti-clipping safety limiter on hard pick transients!

### 2.3 Audio Bypass Behavior (`analogBypass` vs `analogSoftBypass`)

Verified directly in `codec.cpp` lines 700–702 and 822–881 + ES8388 Rev. 5.0 §6.3.16–6.3.20:

- **Init state (`WET` / Effect Active):**
  - `Reg 0x26` (`DACCONTROL16`) = `0x1B` → `LMIXSEL = 011` (Left ADC input **post-PGA**), `RMIXSEL = 011` (Right ADC input **post-PGA**).
  - `Reg 0x27` (`DACCONTROL17`) = `0x90` → `LD2LO = 1` (DAC ON), `LI2LO = 0` (Analog Bypass OFF), `LI2LOVOL = 010` (`0 dB`).
  - `Reg 0x2A` (`DACCONTROL20`) = `0x90` → `RD2RO = 1` (DAC ON), `RI2RO = 0` (Analog Bypass OFF), `RI2ROVOL = 010` (`0 dB`).
- **`analogBypass(true)` (Hard Analog Buffered Bypass — for Drive, Fuzz, Modulation, Dynamics):**
  - Sets `*muteLeftAdcIn = true`, `*muteRightAdcIn = true` (zeros DSP input buffers).
  - Writes `DACCONTROL17 = 0x50` (`LD2LO=0`, `LI2LO=1`, `0 dB`) and `DACCONTROL20 = 0x50` (`RD2RO=0`, `RI2RO=1`, `0 dB`).
  - **Signal path:** Guitar → Input Buffer → ES8388 Input PGA (`+12 dB` at default `range=2`) → ES8388 Analog Mixer (`0 dB`) → `LOUT1VOL` (`-12 dB`) → `SPOLN` → Output Buffer → Output Jack.
  - **Zero DSP latency, unity (0 dB) throughput gain, DAC completely disconnected** (eliminates high-gain DSP noise floor in bypass!).
- **`analogSoftBypass(true)` (Trails / Spillover Bypass — for Delay & Reverb):**
  - Sets `*muteLeftAdcIn = true`, `*muteRightAdcIn = true` (stops feeding new guitar signal into the delay/reverb engine).
  - Writes `DACCONTROL17 = 0xD0` (`LD2LO=1`, `LI2LO=1`, `0 dB`) and `DACCONTROL20 = 0xD0` (`RD2RO=1`, `RI2RO=1`, `0 dB`).
  - **Signal path:** Both the pure dry analog bypass signal AND the decaying DAC wet tails are summed in the ES8388 analog output mixer!
- **Important Power Note:** Both modes are **active buffered analog bypass inside the ES8388**. There is no mechanical true-bypass relay; audio requires pedal power (`9V DC` or `9V battery`).

---

## 3. Clean, Conflict-Free Pin Contract for Scentless Apprentice

Because all 4 rotary push-encoders are offloaded to a single 16-bit I2C GPIO expander sharing the ES8388 I2C bus, **every single peripheral gets dedicated, conflict-free hardware pins** with **zero strapping hazards** and **zero compromises**!

### 3.1 Master Pin Assignment Summary

| Subsystem | Signal | ESP32 GPIO | Mod Pin | Hardware Conditioning & Verification Notes |
|---|---|---|---|---|
| **Shared I2C Bus** | `I2C_SDA` | **GPIO18** | Pin 30 | ES8388 (`0x10`) + Expander (`0x20`). Add external **`4.7 kΩ` pull-up** to `3.3V` (parallel w/ internal `10 kΩ` = `3.2 kΩ` on `2974`; clean `4.7 kΩ` on `3378`). Run at `100 kHz` (max `400 kHz`), mutex-protected! |
| **Shared I2C Bus** | `I2C_SCL` | **GPIO23** | Pin 31 | Same as above (`4.7 kΩ` ext. pull-up to `3.3V`). Zero bus activity during steady-state audio playback (interrupt-driven!). |
| **Encoder Expander** | `EXP_INT` | **GPIO34** | Pin 5 | Input-only, zero strap, hardware `FALLING` ISR. **External `10 kΩ` pull-up to `3.3V` MANDATORY** (GPIO34 has no internal pull-up; expander `INT` is active-low open-drain). |
| **2.4" SPI ILI9341** | `LCD_SCK` | **GPIO14** | Pin 7 | Native `HSPI_CLK` IOMUX (up to `40 MHz` DMA). Boot glitch safely ignored because `LCD_CS` is pulled HIGH! |
| **2.4" SPI ILI9341** | `LCD_MOSI` | **GPIO13** | Pin 9 | Native `HSPI_MOSI` IOMUX. Zero strap. (Display is write-only; `MISO` not needed). |
| **2.4" SPI ILI9341** | `LCD_CS` | **GPIO15** | Pin 10 | Native `HSPI_CS0` IOMUX. **External `10 kΩ` pull-up to `3.3V` MANDATORY** — keeps ILI9341 deselected at boot AND keeps `MTDO` strapping pin cleanly HIGH! |
| **2.4" SPI ILI9341** | `LCD_DC` | **GPIO21** | Pin 34 | Clean bidirectional GPIO, zero strap. |
| **2.4" SPI ILI9341** | `LCD_RST` | **GPIO22** | Pin 33 | Clean bidirectional GPIO, zero strap. Software-controlled clean reset pulse at boot. |
| **2.4" SPI ILI9341** | `LCD_BL` | **GPIO4** | Pin 12 | Clean bidirectional GPIO, LEDC PWM -> low-side N-MOSFET / NPN backlight switch. **External `10 kΩ` pull-down on gate/base** prevents white flash at power-on! |
| **Unified RGB Bus** | `RGB_DATA` | **GPIO2** | Pin 11 | ESP32 **RMT hardware TX** -> **`SN74AHCT1G125DBVR`** (`3.3V→5V` level shifter) -> `330 Ω` series -> RGB chain (Status LED + 4 Encoder Collars). **External `10 kΩ` pull-down on GPIO2** enforces boot strap idle-LOW (`IO2=0` for UART flash) AND holds strip in RESET while booting! |
| **Footswitch** | `FOOTSW` | **GPIO19** | Pin 32 | Active-LOW momentary NO switch to `GND`. External **`10 kΩ` pull-up to `3.3V` + `1 kΩ` series + `100 nF` to `GND`** debounce/ESD filter. Matches Blackstomp `D1_PIN_ES8388 = 19`! |
| **USB-C Flashing** | `UART_TXD` | **GPIO1** | Pin 36 | Via `100–470 Ω` to USB-UART bridge `RXD`. |
| **USB-C Flashing** | `UART_RXD` | **GPIO3** | Pin 37 | Via `100–470 Ω` to USB-UART bridge `TXD`. |
| **USB-C Flashing** | `EN` | `CHIP_PU` | Pin 35 | External **`1 µF` cap to `GND`** (w/ internal `10 kΩ` pull-up = `10 ms` POR) + auto-flash NPN `Q1` collector. |
| **USB-C Flashing** | `IO0` | **GPIO0** | Pin 6 | Dual-role: UART boot strap + `33.8688 MHz` `MCLK`. Connect auto-flash NPN `Q2` collector via **`1 kΩ` series resistor** placed right next to Pin 6 (keeps `VIL ≈ 0.40 V` during flash while isolating collector capacitance from MCLK!). **NO bulk cap on `IO0`!** |
| **Codec Reserved** | `I2S_BCK` | **GPIO5** | Pin 29 | **HARD-RESERVED** for ES8388 `SCLK`. Leave **NC** externally! |
| **Strap Reserved** | `MTDI` | **GPIO12** | Pin 8 | **HARD-RESERVED** (`VDD_SDIO = 3.3V` boot strap). Leave **NC / Floating**! |
| **Spares (Free!)** | `ADC1_CH0/3` | **GPIO36, 39** | Pins 4, 3 | Completely free input-only WiFi-safe `ADC1` pins (e.g., `GPIO36` = optional 9V battery divider monitor; `GPIO39` = spare). |

---

### 3.2 I2C Address Map & Expander Pinout Verification

| Device | 7-Bit I2C Address (Arduino `Wire`) | 8-Bit Write / Read | Hardware Strap | Conflict Check |
|---|---|---|---|---|
| **ES8388 Audio Codec** (internal) | **`0x10`** (`0b0010000`) | `0x20` / `0x21` | `CE`/`AD0` pulled LOW via internal `R28 = 10 kΩ` | Fixed inside ESP32-A1S |
| **I2C Encoder Expander** (`MCP23017` or `TCA9555`) | **`0x20`** (`0b0100000`) | `0x40` / `0x41` | `A2 = GND, A1 = GND, A0 = GND` (`0x20–0x27` available) | **ZERO CONFLICT** (`0x10 ≠ 0x20`) |

> **CRITICAL SILICON ERRATUM (`MCP23017` vs `TCA9555`):**
> - **If using Microchip `MCP23017-E/SO`:** Per Microchip's 2022 datasheet revision (DS20001952D), **`GPA7` and `GPB7` are OUTPUT-ONLY** on current silicon! Do **NOT** wire any encoder channel or push-switch to `GPA7` or `GPB7`! Tie `/RESET` (Pin 18) to `3.3V` via `10 kΩ` (it has NO internal pull-up!). Enable `IOCON.MIRROR = 1` and `IOCON.ODR = 1` (open-drain active-LOW) so both ports share a single `INTA` wire to `GPIO34` (`EXP_INT`).
> - **If using TI `TCA9555` / NXP `PCA9555`:** All 16 pins (`P00–P07`, `P10–P17`) are full bidirectional inputs with a single native active-LOW open-drain `/INT` pin; **external `10 kΩ` pull-ups are required on all 12 encoder lines** (no internal pull-ups).
> - **Recommended Universal 12-Pin Mapping (Safe on BOTH `MCP23017` and `TCA9555`!):**

| Expander Pin (`MCP23017` / `TCA9555`) | Signal | Encoder Function | Hardware Filtering |
|---|---|---|---|
| `GPA0` / `P00` | `ENC0_A` | **Main Menu Encoder (Clicky, 24 detents)** — Phase A | `10 kΩ` pull-up to `3.3V` + `10 nF` to `GND` |
| `GPA1` / `P01` | `ENC0_B` | **Main Menu Encoder (Clicky)** — Phase B | `10 kΩ` pull-up + `10 nF` to `GND` |
| `GPA2` / `P02` | `ENC0_SW` | **Main Menu Encoder** — Push Switch (Active-LOW) | `10 kΩ` pull-up + `10 nF` to `GND` |
| `GPA3` / `P03` | `ENC1_A` | **Param Encoder 1 (Smooth)** — Phase A | `10 kΩ` pull-up + `10 nF` to `GND` |
| `GPA4` / `P04` | `ENC1_B` | **Param Encoder 1 (Smooth)** — Phase B | `10 kΩ` pull-up + `10 nF` to `GND` |
| `GPA5` / `P05` | `ENC1_SW` | **Param Encoder 1** — Push Switch (Active-LOW, Page Cycle) | `10 kΩ` pull-up + `10 nF` to `GND` |
| `GPA6` / `P06` | — | Unused (configure as Output LOW or tie via `10 kΩ`) | — |
| `GPA7` / `P07` | — | **Unused — OUTPUT-ONLY on post-2022 MCP23017!** | — |
| `GPB0` / `P10` | `ENC2_A` | **Param Encoder 2 (Smooth)** — Phase A | `10 kΩ` pull-up + `10 nF` to `GND` |
| `GPB1` / `P11` | `ENC2_B` | **Param Encoder 2 (Smooth)** — Phase B | `10 kΩ` pull-up + `10 nF` to `GND` |
| `GPB2` / `P12` | `ENC2_SW` | **Param Encoder 2** — Push Switch (Active-LOW, Page Cycle) | `10 kΩ` pull-up + `10 nF` to `GND` |
| `GPB3` / `P13` | `ENC3_A` | **Param Encoder 3 (Smooth)** — Phase A | `10 kΩ` pull-up + `10 nF` to `GND` |
| `GPB4` / `P14` | `ENC3_B` | **Param Encoder 3 (Smooth)** — Phase B | `10 kΩ` pull-up + `10 nF` to `GND` |
| `GPB5` / `P15` | `ENC3_SW` | **Param Encoder 3** — Push Switch (Active-LOW, Page Cycle) | `10 kΩ` pull-up + `10 nF` to `GND` |
| `GPB6` / `P16` | — | Unused (configure as Output LOW or spare) | — |
| `GPB7` / `P17` | — | **Unused — OUTPUT-ONLY on post-2022 MCP23017!** | — |

### 3.3 Unified Addressable RGB Bus (`GPIO2` + `SN74AHCT1G125` + RMT)

- **Boot Safety:** `GPIO2` is sampled LOW during UART download (`IO0=0, IO2=0`). Because `SN74AHCT1G125DBVR` has a pure high-Z CMOS input (`±1 µA` max), adding a `10 kΩ` pull-down resistor from `GPIO2` to `GND` guarantees `GPIO2 = 0 V` during reset and flashing while also holding the `5 V` `RGB_DATA_5V` line LOW (`RESET`) until firmware boots.
- **Level-Shifting Margin:** Powered from `+5V_LED`, `SN74AHCT1G125` has TTL input threshold `VIH(min) = 2.0 V`, `VIL(max) = 0.8 V` — driven cleanly by 3.3 V ESP32 logic (`VOH ≈ 3.1–3.3 V`), outputting crisp rail-to-rail `0 V / 5.0 V` pulses (`> 0.7 × 5 V = 3.5 V` WS2812B/SK6812 `VIH` requirement) through a `330 Ω` series damping resistor.
- **Protocol Uniformity Rule:** Keep ALL LEDs on the single daisy chain in the **same 800 kHz GRB family** (`WS2812B-2020` / `SK6812MINI-E` / `WS2812B-5050` — all 800 kHz GRB!). Do NOT mix `APA106`/`PL9823` (different timing/RGB order) onto the same data wire as `WS2812B`/`SK6812` without per-pixel color-order remapping.
- **ESP32 RMT Compatibility:** ESP32 has 8 hardware RMT channels routable to any output GPIO including `GPIO2`. RMT transmits the entire ~17–18 LED frame (`18 × 24 bits × 1.25 µs ≈ 540 µs`) in hardware via DMA/RAM without disabling interrupts — **zero audio dropouts on Core 1!**

### 3.4 USB-C UART Auto-Flash Requirements

- **USB-C Receptacle:** Mandatory independent **`5.1 kΩ` pull-down resistors on `CC1` and `CC2`** to `GND` (never tie CC1 & CC2 together) + `USBLC6-2SC6` ESD array on `D+`/`D-`/`VBUS`.
- **USB-UART Bridge (`CH340C` crystal-less or `CP2102N`):**
  - Classic ESP32 has **no native USB peripheral**; flashing requires UART0 (`TXD0`/`RXD0`) + `DTR`/`RTS` auto-reset.
  - Standard Espressif dual-NPN (`UMH3N` or 2× `MMBT3904` + 2× `10 kΩ` base resistors) cross-coupled `DTR`/`RTS` circuit driving `EN` (`Pin 35`, with `1 µF` to `GND`) and `IO0` (`Pin 6`, through **`1 kΩ` series resistor** close to Pin 6 to isolate `33.8688 MHz` MCLK from transistor collector capacitance).
  - Power multiplexing via Schottky diode-OR (zero back-feed into PC USB or 9V battery/supply; see `docs/ANALOG_POWER_ARCHITECTURE.md`).

---

## 4. Firmware Architecture Contract (Modifying Blackstomp for Scentless Apprentice)

### 4.1 Mandatory Modifications to Stock Blackstomp Library

| Stock Blackstomp Behavior | Conflict on Scentless Apprentice | Required Firmware Change |
|---|---|---|
| `blackstomp.cpp` L566: `codecBusInit(18, 23, 32000)` | 32 kHz I2C is too slow (~1.1 ms/read) for fast encoder twists; no mutex | Raise bus clock to **`100 kHz`** (optionally `400 kHz`), export shared `TwoWire*` + FreeRTOS **`SemaphoreHandle_t i2cMutex`** from `codec.h`, wrap every `ES8388Codec::readReg`/`writeReg` in `i2cMutex`, and add `0x10` auto-detect fallback to `(33, 32)` + `BCK=27` for `3378`/`B238` modules. |
| `blackstomp.cpp` L710: `_control.init(39,36,34,14,13,4,...)` | Calls `analogRead()` on `GPIO34, 14, 13, 4` → **clobbers `EXP_INT`, `LCD_SCK`, `LCD_MOSI`, `LCD_BL`!** | **Disable/replace `control.cpp` ADC task** completely with our interrupt-driven I2C encoder task (`i2c_control_task`). |
| `blackstomp.cpp` L657: `_auxLed.init(15, ...)` | Drives `GPIO15` as a blinking LED → **clobbers `LCD_CS`!** | **Remove `_auxLed` init/task** completely. |
| `blackstomp.cpp` L656: `_mainLed.init(2, ...)` | Uses `digitalWrite(2, ...)` expecting a dumb LED | **Replace `_mainLed`** with our RMT Addressable RGB driver on `GPIO2` (sending `(0,0,0)` to LED 0 on bypass; bright effect-category color when active). |
| `blackstomp.cpp` L354: `encoderMode == EM_BUTTONS` | Claims `GPIO22` and `GPIO21` as `INPUT_PULLUP` buttons → **clobbers `LCD_RST` and `LCD_DC`!** | Keep `encoderMode = EM_DISABLED` (only `D1_PIN_ES8388 = GPIO19` is read for the momentary footswitch!). |
| `blackstomp.cpp` L582: `EEPROM.begin()` / `EEPROM.commit()` | Legacy deprecated flash wear | Replace with ESP-IDF **`Preferences` (NVS)** on Core 0 (2 s debounced write, wear-leveled, never stalls Core 1!). |
| **WiFi / BT Radio** | Draws +150–240 mA spikes and injects RF noise into audio | **Keep WiFi and BT OFF (`WiFi.mode(WIFI_OFF)`) during pedal audio operation.** |

### 4.2 Dual-Core FreeRTOS Task & Threading Architecture

```
┌────────────────────────────────────────────────────────────────────────────┐
│ CORE 1 — DEDICATED REAL-TIME AUDIO DSP (loop() MUST REMAIN EMPTY!)         │
│                                                                            │
│  [i2s_task | Priority 10 | 44.1 kHz | 32-sample frames | DMA=2 (~2 ms)]    │
│   • Reads 24-bit stereo I2S DMA -> float[-1.0 .. +1.0]                     │
│   • Checks atomic swap request: 15 ms cosine fade-out -> swap EffectModel* │
│     -> 15 ms cosine fade-in (100% click-free pedal switching!)             │
│   • Smooths parameter targets per-sample (1-pole IIR -> zero zipper noise) │
│   • Calls activeModel->process(inL, inR, outL, outR, 32)                   │
│   • NEVER calls I2C, SPI, RMT, Serial, NVS, or malloc/free!                │
└────────────────────────────────────────────────────────────────────────────┘
           ▲ Lock-free atomic floats & double-buffered EffectModel*
┌──────────┴─────────────────────────────────────────────────────────────────┐
│ CORE 0 — CONTROL, I2C, UI DISPLAY, RGB LEDs, STORAGE                       │
│                                                                            │
│  [i2c_control_task | Priority 5]                                           │
│   • Woken by GPIO34 (EXP_INT) FALLING ISR via xTaskNotifyFromISR()         │
│   • Takes i2cMutex -> reads 16-bit MCP23017/TCA9555 port (0x20)            │
│   • Gray-code state machine for all 4 encoders (w/ velocity acceleration   │
│     on the 3 smooth parameter encoders!) + short/long push-switch detect   │
│   • Debounces GPIO19 Footswitch (short = bypass toggle via i2cMutex ->     │
│     analogBypass/analogSoftBypass; long = tap tempo / tuner / save)        │
│                                                                            │
│  [rgb_led_task | Priority 4]                                               │
│   • Drives GPIO2 via ESP32 RMT hardware (800 kHz GRB, zero IRQ disable!)   │
│   • LED 0 (Activated Status): OFF (0,0,0) in bypass; bright category color │
│     when active (or flashes tempo / tuner pitch!)                          │
│   • LEDs 1..N (Encoder Collars): Each smooth parameter knob glows in the   │
│     exact color of its currently active virtual-knob page!                 │
│                                                                            │
│  [ui_display_task | Priority 3]                                            │
│   • Drives 2.4" SPI ILI9341 on HSPI (40 MHz DMA, TFT_eSPI / LovyanGFX)     │
│   • Dirty-rect partial updates only (~2-5 ms); PWM backlight on GPIO4      │
│   • Renders 2-level Category -> Pedal menu + 3 live color-coded knob arcs  │
│                                                                            │
│  [nvs_storage_task | Priority 1]                                           │
│   • 2-second debounced auto-save of active pedal + per-pedal virtual       │
│     knob settings to ESP32 NVS (Preferences)                               │
└────────────────────────────────────────────────────────────────────────────┘
```

### 4.3 4-Push-Encoder UX & Virtual Knob Architecture

1. **Encoder 0 — Main Menu Encoder (Clicky / 24-Detent + Push Switch):**
   - **Normal Play Screen:** Turning scrolls the **Pedal Sub-Type** list within the current Category (previewing name & category color); **short press** loads the highlighted pedal (with 15 ms crossfade); **long press (≥ 600 ms)** jumps up to **Level 1 Category Selection** (*Drive/Fuzz*, *Modulation*, *Delay*, *Reverb*, *Filter/Synth*, *Dynamics/Utility*, *System Settings*) where turning selects the Category and short-pressing enters its Sub-Type list.
   - **Main Encoder RGB Collar** (if fitted in optics spec): glows softly in the active **Category Color** (matching the LCD header bar & Activated LED hue).
2. **Encoders 1, 2, 3 — Smooth Weighted Parameter Push-Encoders (0-Detent + Push Switch + Color-Coded RGB Collars):**
   - Every pedal model defines up to **9 virtual parameters** grouped into **up to 3 Pages × 3 Knobs** (e.g., for a 6-knob distortion like Metal Zone / Big Muff Deluxe: Page 1 [Cyan] = *Gain, Level, Tone*; Page 2 [Amber] = *Low, Mid, Mid Freq*; Page 3 [Magenta] = *High, Gate, Mix*).
   - **Turning** any smooth encoder adjusts its mapped virtual parameter (`0.0–1.0` normalized float, with optional fine/coarse velocity acceleration based on step Δt) — because encoders are endless, switching pedals or pages **never causes parameter-jump glitches** (unlike physical potentiometers!).
   - **Pressing** any parameter encoder cycles its **virtual knob page** (either per-encoder slot cycling `P1 → P4 → P7` OR synchronized 3-knob page cycling `Page 1 → Page 2 → Page 3`, skipping unused slots automatically!).
   - **Instant Visual Feedback:** Each encoder's 360° RGB collar immediately shifts to the active page's color (e.g., **Cyan = Page 1**, **Amber = Page 2**, **Magenta = Page 3**, **Dim/Off = Unused Slot**), matching the exact color-coded dial arc and label drawn on the 2.4" ILI9341 display!
3. **Activated Super-Bright Status LED (Index 0 on `RGB_DATA`):**
   - **Bypassed:** Sends `(0, 0, 0)` (completely dark — note WS2812/SK6812 latches its last frame, so firmware MUST explicitly transmit a zero frame on bypass!).
   - **Active:** Full-brightness category-coded color (e.g., Crimson/Red = Drive/Fuzz, Electric Blue = Modulation, Emerald Green = Delay, Violet = Reverb, Gold = Filter/Dynamics), using `analogBypass(false)` for Drive/Mod/Filter and `analogSoftBypass(false/true)` for Delay/Reverb trails!
4. **PSRAM Pre-Allocation Rule:**
   - ESP32-A1S v2.3 has **8 MB PSRAM** (`ps_malloc()`). Allocate a **single shared static DSP scratch pool** (e.g., `2 MB` in PSRAM for stereo delay lines / reverb FDN buffers) once at boot in `setup()`, and hand slices to each `EffectModel::init()`. This guarantees **zero heap fragmentation** across unlimited pedal switches!

---

## 5. Pre-PCB Verification Checklist

- [x] Verified all 38 pins of AI-Thinker ESP32-A1S (v2.3 ES8388) directly from official datasheet & internal schematics (`ESP32-A1S_V2.3.pdf` pp. 11–16).
- [x] Verified Blackstomp (`codec.cpp` L626, L720–729) enables **ONLY `LOUT1`/`ROUT1`** (`SPOLN` Pin 26 / `SPORN` Pin 24), which are **internally AC-coupled via `1 µF`** (`C24`/`C23`), while `HPOUTL`/`HPOUTR` (`LOUT2`/`ROUT2`) are powered OFF.
- [x] Verified `LINEINL`/`LINEINR` (Pins 22/21) have **NO internal AC coupling caps** and sit at `VMID ≈ 1.65 V DC` (`20 kΩ` Zin) → external high-Z buffer + series coupling caps mandatory.
- [x] Verified ES8388 7-bit I2C address is **`0x10`** (`AD0=0` via internal `R28=10kΩ`), leaving **`0x20`** completely conflict-free for `MCP23017`/`TCA9555`.
- [x] Verified post-2022 `MCP23017` `GPA7`/`GPB7` output-only silicon erratum and kept all 12 encoder lines strictly on `GPA0–5` / `GPB0–5`.
- [x] Verified `GPIO12` (`MTDI`) left completely NC, `GPIO5` (`I2S_BCK`) left completely NC, `GPIO15` (`LCD_CS`) pulled HIGH via `10 kΩ`, `GPIO2` (`RGB_DATA`) pulled LOW via `10 kΩ` into `SN74AHCT1G125` for 100% reliable boot & UART auto-flashing.
- [x] Verified `IO0` auto-flash uses `1 kΩ` series isolation near Pin 6 so `33.8688 MHz` `MCLK` is not loaded by transistor capacitance, and `EN` has external `1 µF` POR/auto-boot capacitor.
