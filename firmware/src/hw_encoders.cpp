#include "hw_encoders.h"
#include "board_config.h"
#include "pedal_state.h"
#include "blackstomp.h"

#include <Arduino.h>
#include <Wire.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>

namespace HwEncoders {

// TI TCA9555 / NXP PCA9555 Register Addresses
static constexpr uint8_t TCA_REG_INPUT_0  = 0x00;
static constexpr uint8_t TCA_REG_INPUT_1  = 0x01;
static constexpr uint8_t TCA_REG_OUTPUT_0 = 0x02;
static constexpr uint8_t TCA_REG_OUTPUT_1 = 0x03;
static constexpr uint8_t TCA_REG_POL_0    = 0x04;
static constexpr uint8_t TCA_REG_POL_1    = 0x05;
static constexpr uint8_t TCA_REG_CONFIG_0 = 0x06;
static constexpr uint8_t TCA_REG_CONFIG_1 = 0x07;

// Microchip MCP23017 Register Addresses (BANK=0)
static constexpr uint8_t MCP_REG_IODIRA   = 0x00;
static constexpr uint8_t MCP_REG_IODIRB   = 0x01;
static constexpr uint8_t MCP_REG_GPINTENA = 0x04;
static constexpr uint8_t MCP_REG_GPINTENB = 0x05;
static constexpr uint8_t MCP_REG_INTCONA  = 0x08;
static constexpr uint8_t MCP_REG_INTCONB  = 0x09;
static constexpr uint8_t MCP_REG_IOCON    = 0x0A;
static constexpr uint8_t MCP_REG_GPPUA    = 0x0C;
static constexpr uint8_t MCP_REG_GPPUB    = 0x0D;
static constexpr uint8_t MCP_REG_GPIOA    = 0x12;

static TaskHandle_t _controlTaskHandle = nullptr;
static ExpanderChip _detectedChip      = ExpanderChip::None;
static volatile uint16_t _lastPort     = 0xFFFF;
static volatile bool     _footswDown   = false;

// 4-state Gray-code quadrature transition lookup table (prevAB << 2 | currAB)
static const int8_t kQuadTable[16] = {
     0, -1, +1,  0,
    +1,  0,  0, -1,
    -1,  0,  0, +1,
     0, +1, -1,  0
};

struct EncoderChannel {
    uint8_t  bitA;
    uint8_t  bitB;
    uint8_t  bitSw;
    bool     isDetented; // true = 4 transitions/step (Main), false = smooth w/ velocity accel
    uint8_t  prevAB;
    int8_t   accum;
    uint32_t lastStepMs;

    // Push-switch debounce & short/long press tracker
    bool     swStable;
    bool     swRawPrev;
    uint32_t swDebounceMs;
    uint32_t swPressStartMs;
    bool     swLongFired;
};

static EncoderChannel _enc[BoardConfig::NUM_ENCODERS] = {
    { BoardConfig::EXP_BIT_ENC0_A, BoardConfig::EXP_BIT_ENC0_B, BoardConfig::EXP_BIT_ENC0_SW, true,  3, 0, 0, false, false, 0, 0, false },
    { BoardConfig::EXP_BIT_ENC1_A, BoardConfig::EXP_BIT_ENC1_B, BoardConfig::EXP_BIT_ENC1_SW, false, 3, 0, 0, false, false, 0, 0, false },
    { BoardConfig::EXP_BIT_ENC2_A, BoardConfig::EXP_BIT_ENC2_B, BoardConfig::EXP_BIT_ENC2_SW, false, 3, 0, 0, false, false, 0, 0, false },
    { BoardConfig::EXP_BIT_ENC3_A, BoardConfig::EXP_BIT_ENC3_B, BoardConfig::EXP_BIT_ENC3_SW, false, 3, 0, 0, false, false, 0, 0, false },
    { BoardConfig::EXP_BIT_ENC4_A, BoardConfig::EXP_BIT_ENC4_B, BoardConfig::EXP_BIT_ENC4_SW, false, 3, 0, 0, false, false, 0, 0, false },
};

// Hardware FALLING ISR on GPIO34 (EXP_INT) — wakes Core 0 i2c_control_task immediately!
static void IRAM_ATTR expIntIsr()
{
    BaseType_t xHigherPriorityTaskWoken = pdFALSE;
    if (_controlTaskHandle != nullptr) {
        vTaskNotifyGiveFromISR(_controlTaskHandle, &xHigherPriorityTaskWoken);
        if (xHigherPriorityTaskWoken) {
            portYIELD_FROM_ISR();
        }
    }
}

// Mutex-protected I2C helpers on primary bus (GPIO18/23)
static bool i2cWriteReg(uint8_t reg, uint8_t val)
{
    TwoWire* wire = codecGetExpanderWire();
    SemaphoreHandle_t mtx = codecGetI2cMutex();
    if (wire == nullptr) return false;
    if (mtx && xSemaphoreTake(mtx, pdMS_TO_TICKS(30)) != pdTRUE) return false;

    wire->beginTransmission(BoardConfig::I2C_ADDR_EXPANDER);
    wire->write(reg);
    wire->write(val);
    bool ok = (wire->endTransmission(true) == 0);

    if (mtx) xSemaphoreGive(mtx);
    return ok;
}

static bool i2cReadReg2(uint8_t startReg, uint8_t& b0, uint8_t& b1)
{
    TwoWire* wire = codecGetExpanderWire();
    SemaphoreHandle_t mtx = codecGetI2cMutex();
    if (wire == nullptr) return false;
    if (mtx && xSemaphoreTake(mtx, pdMS_TO_TICKS(30)) != pdTRUE) return false;

    wire->beginTransmission(BoardConfig::I2C_ADDR_EXPANDER);
    wire->write(startReg);
    bool ok = (wire->endTransmission(false) == 0);
    if (ok && wire->requestFrom(BoardConfig::I2C_ADDR_EXPANDER, static_cast<uint8_t>(2), static_cast<uint8_t>(true)) == 2) {
        b0 = wire->read();
        b1 = wire->read();
    } else {
        ok = false;
    }

    if (mtx) xSemaphoreGive(mtx);
    return ok;
}

static bool probeAndConfigureExpander()
{
    TwoWire* wire = codecGetExpanderWire();
    SemaphoreHandle_t mtx = codecGetI2cMutex();
    if (wire == nullptr) return false;

    bool ack = false;
    if (mtx && xSemaphoreTake(mtx, pdMS_TO_TICKS(50)) == pdTRUE) {
        wire->beginTransmission(BoardConfig::I2C_ADDR_EXPANDER);
        ack = (wire->endTransmission(true) == 0);
        xSemaphoreGive(mtx);
    }
    if (!ack) {
        _detectedChip = ExpanderChip::None;
        return false;
    }

    // Configure as TI TCA9555PWR (locked BOM part @ 0x20):
    //   Port 0 (bits 0..7):  P0.0..P0.7 all inputs (ENC0, ENC1, ENC2 A/B) -> 0xFF
    //   Port 1 (bits 8..15): P1.0..P1.6 inputs (ENC2 SW, ENC3, ENC4); P1.7 spare tied to GND -> 0xFF (hi-Z)
    bool ok = true;
    ok &= i2cWriteReg(TCA_REG_OUTPUT_0, 0x00);
    ok &= i2cWriteReg(TCA_REG_OUTPUT_1, 0x00);
    ok &= i2cWriteReg(TCA_REG_POL_0,    0x00); // Normal polarity
    ok &= i2cWriteReg(TCA_REG_POL_1,    0x00);
    ok &= i2cWriteReg(TCA_REG_CONFIG_0, BoardConfig::EXP_CONFIG_PORT0);
    ok &= i2cWriteReg(TCA_REG_CONFIG_1, BoardConfig::EXP_CONFIG_PORT1);

    // Verify TCA9555PWR by reading back CONFIG_0/CONFIG_1 and POL_0/POL_1
    uint8_t cfg0 = 0, cfg1 = 0, pol0 = 0xFF, pol1 = 0xFF;
    if (ok &&
        i2cReadReg2(TCA_REG_CONFIG_0, cfg0, cfg1) &&
        i2cReadReg2(TCA_REG_POL_0, pol0, pol1) &&
        cfg0 == BoardConfig::EXP_CONFIG_PORT0 &&
        cfg1 == BoardConfig::EXP_CONFIG_PORT1 &&
        pol0 == 0x00 && pol1 == 0x00) {
        _detectedChip = ExpanderChip::TCA9555;
        // Perform initial read to clear any latched /INT
        uint8_t p0 = 0xFF, p1 = 0xFF;
        if (i2cReadReg2(TCA_REG_INPUT_0, p0, p1)) {
            _lastPort = static_cast<uint16_t>(p0) | (static_cast<uint16_t>(p1) << 8);
        }
        return true;
    }

    // Legacy fallback: Microchip MCP23017 (MIRROR=1, ODR=1 open-drain active-low /INT)
    // Note: post-2022 MCP23017 has GPA7 output-only, so TCA9555PWR is mandatory for 5-knob Rev 2 hardware.
    ok = true;
    ok &= i2cWriteReg(MCP_REG_IOCON,    0x44); // MIRROR=1 (bit6), ODR=1 (bit2)
    ok &= i2cWriteReg(MCP_REG_IODIRA,   0xFF); // GPA0..7 inputs
    ok &= i2cWriteReg(MCP_REG_IODIRB,   0x7F); // GPB0..6 inputs, GPB7 spare
    ok &= i2cWriteReg(MCP_REG_GPPUA,    0xFF);
    ok &= i2cWriteReg(MCP_REG_GPPUB,    0x7F);
    ok &= i2cWriteReg(MCP_REG_INTCONA,  0x00); // Interrupt on any pin change vs previous
    ok &= i2cWriteReg(MCP_REG_INTCONB,  0x00);
    ok &= i2cWriteReg(MCP_REG_GPINTENA, 0xFF);
    ok &= i2cWriteReg(MCP_REG_GPINTENB, 0x7F);

    if (ok) {
        _detectedChip = ExpanderChip::MCP23017;
        uint8_t p0 = 0xFF, p1 = 0xFF;
        if (i2cReadReg2(MCP_REG_GPIOA, p0, p1)) {
            _lastPort = static_cast<uint16_t>(p0) | (static_cast<uint16_t>(p1) << 8);
        }
        return true;
    }

    _detectedChip = ExpanderChip::None;
    return false;
}

static bool readExpanderPort(uint16_t& outPort)
{
    if (_detectedChip == ExpanderChip::None) return false;
    uint8_t reg = (_detectedChip == ExpanderChip::TCA9555) ? TCA_REG_INPUT_0 : MCP_REG_GPIOA;
    uint8_t p0 = 0xFF, p1 = 0xFF;
    if (!i2cReadReg2(reg, p0, p1)) return false;
    outPort = static_cast<uint16_t>(p0) | (static_cast<uint16_t>(p1) << 8);
    _lastPort = outPort;
    return true;
}

// Compute velocity-sensitive software acceleration step for smooth weighted encoders (P1..P4)
static float computeVelocityStep(uint32_t dtMs)
{
    if (dtMs <= 14) return 0.060f; // Rapid sweep (6% per step)
    if (dtMs <= 28) return 0.032f; // Medium-fast turn (3.2%)
    if (dtMs <= 48) return 0.018f; // Medium turn (1.8%)
    return 0.010f;                 // Fine precision turn (1.0% step)
}

static void processEncodersFromPort(uint16_t port, uint32_t nowMs)
{
    for (int i = 0; i < BoardConfig::NUM_ENCODERS; i++) {
        EncoderChannel& e = _enc[i];

        // 1. Gray-code quadrature decoding
        uint8_t a = (port >> e.bitA) & 0x01;
        uint8_t b = (port >> e.bitB) & 0x01;
        uint8_t currAB = static_cast<uint8_t>((a << 1) | b);
        if (currAB != e.prevAB) {
            int8_t dir = kQuadTable[(e.prevAB << 2) | currAB];
            e.prevAB = currAB;
            if (dir != 0) {
                e.accum += dir;
                if (e.isDetented) {
                    // Main clicky 24-detent encoder: 4 quarter-steps = 1 crisp detent
                    if (e.accum >= 4) {
                        e.accum = 0;
                        PedalState::onMainEncoderTurn(+1);
                    } else if (e.accum <= -4) {
                        e.accum = 0;
                        PedalState::onMainEncoderTurn(-1);
                    }
                } else {
                    // Smooth weighted parameter encoder: 2 transitions = 1 responsive step w/ acceleration
                    if (e.accum >= 2 || e.accum <= -2) {
                        int stepDir = (e.accum > 0) ? +1 : -1;
                        e.accum = 0;
                        uint32_t dt = nowMs - e.lastStepMs;
                        e.lastStepMs = nowMs;
                        float stepSize = computeVelocityStep(dt);
                        PedalState::adjustParameterKnob(i - 1, stepDir, stepSize);
                    }
                }
            }
        }

        // 2. Active-LOW push-switch debounce + short/long press detection
        bool rawPressed = (((port >> e.bitSw) & 0x01) == 0);
        if (rawPressed != e.swRawPrev) {
            e.swRawPrev = rawPressed;
            e.swDebounceMs = nowMs;
        }
        if ((nowMs - e.swDebounceMs) >= 18) {
            if (rawPressed != e.swStable) {
                e.swStable = rawPressed;
                if (e.swStable) {
                    e.swPressStartMs = nowMs;
                    e.swLongFired = false;
                } else {
                    if (!e.swLongFired) {
                        if (i == 0) {
                            PedalState::onMainEncoderShortPress();
                        } else {
                            PedalState::cycleParameterKnobBank(i - 1);
                        }
                    }
                }
            }
        }
        if (e.swStable && !e.swLongFired && (nowMs - e.swPressStartMs) >= BoardConfig::LONG_PRESS_MS) {
            e.swLongFired = true;
            if (i == 0) {
                PedalState::onMainEncoderLongPress();
            }
        }
    }
}

static void i2c_control_task(void* arg)
{
    (void)arg;

    // Seed initial encoder AB states from boot port read
    uint16_t initPort = _lastPort;
    for (int i = 0; i < BoardConfig::NUM_ENCODERS; i++) {
        uint8_t a = (initPort >> _enc[i].bitA) & 0x01;
        uint8_t b = (initPort >> _enc[i].bitB) & 0x01;
        _enc[i].prevAB = static_cast<uint8_t>((a << 1) | b);
    }

    // Footswitch debounce & short/long press state (GPIO19, active-LOW)
    bool     fsStable     = false;
    bool     fsRawPrev    = false;
    uint32_t fsDebounceMs = 0;
    uint32_t fsPressStart = 0;
    bool     fsLongFired  = false;

    while (true) {
        // Wait for EXP_INT FALLING edge notification (or 15 ms tick for footswitch/long-press/housekeeping).
        // CRITICAL: Zero I2C traffic happens during idle timeouts unless EXP_INT actually fired or is LOW!
        uint32_t notified = ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(15));
        uint32_t nowMs = millis();

        // 1. Service I2C expander ONLY when EXP_INT fired or pin is currently pulled LOW
        if (_detectedChip != ExpanderChip::None) {
            bool intAsserted = (notified > 0) || (digitalRead(BoardConfig::PIN_EXP_INT) == LOW);
            if (intAsserted) {
                uint16_t port = _lastPort;
                if (readExpanderPort(port)) {
                    processEncodersFromPort(port, nowMs);
                }
            } else {
                // Still advance long-press timer for any currently held encoder button without touching I2C!
                for (int i = 0; i < BoardConfig::NUM_ENCODERS; i++) {
                    if (_enc[i].swStable && !_enc[i].swLongFired &&
                        (nowMs - _enc[i].swPressStartMs) >= BoardConfig::LONG_PRESS_MS) {
                        _enc[i].swLongFired = true;
                        if (i == 0) PedalState::onMainEncoderLongPress();
                    }
                }
            }
        }

        // 2. Service Momentary Footswitch on GPIO19 (direct GPIO read, zero I2C traffic)
        bool fsRaw = (digitalRead(BoardConfig::PIN_FOOTSWITCH) == LOW);
        if (fsRaw != fsRawPrev) {
            fsRawPrev = fsRaw;
            fsDebounceMs = nowMs;
        }
        if ((nowMs - fsDebounceMs) >= 20) {
            if (fsRaw != fsStable) {
                fsStable = fsRaw;
                _footswDown = fsStable;
                if (fsStable) {
                    fsPressStart = nowMs;
                    fsLongFired = false;
                } else {
                    if (!fsLongFired) {
                        PedalState::onFootswitchShortPress();
                    }
                }
            }
        }
        if (fsStable && !fsLongFired && (nowMs - fsPressStart) >= BoardConfig::FOOTSW_LONG_PRESS_MS) {
            fsLongFired = true;
            PedalState::onFootswitchLongPress();
        }

        // 3. Periodic menu timeout & housekeeping
        PedalState::tickHousekeeping();
    }
}

bool begin()
{
    // GPIO19 Footswitch (active-LOW momentary NO; external 10k pull-up + internal pull-up backup)
    pinMode(BoardConfig::PIN_FOOTSWITCH, INPUT_PULLUP);

    // GPIO34 EXP_INT (input-only, external 10k pull-up mandatory per BLACKSTOMP_PIN_CONTRACT)
    pinMode(BoardConfig::PIN_EXP_INT, INPUT);

    bool expOk = probeAndConfigureExpander();

    xTaskCreatePinnedToCore(
        i2c_control_task,
        "i2c_control",
        4096,
        nullptr,
        BoardConfig::PRIO_CONTROL_I2C,
        &_controlTaskHandle,
        BoardConfig::CORE_UI
    );

    if (expOk) {
        attachInterrupt(digitalPinToInterrupt(BoardConfig::PIN_EXP_INT), expIntIsr, FALLING);
    }

    return expOk;
}

ExpanderChip getDetectedChip() { return _detectedChip; }
uint16_t     getLastPortState() { return _lastPort; }
bool         isFootswitchPressed() { return _footswDown; }

} // namespace HwEncoders
