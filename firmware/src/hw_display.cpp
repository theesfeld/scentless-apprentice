#include "hw_display.h"
#include "board_config.h"
#include "pedal_state.h"
#include "dsp_effects.h"
#include "blackstomp.h"

#include <Arduino.h>
#include <TFT_eSPI.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <math.h>
#include <stdio.h>

namespace HwDisplay {

static TFT_eSPI     _tft;
static TaskHandle_t _uiTaskHandle = nullptr;
static uint8_t      _backlight    = BoardConfig::LCD_BL_DEFAULT;

// High-Contrast Stage-Readable Dark Palette (RGB565)
static constexpr uint16_t COL_BG          = 0x0841; // Deep matte charcoal (#080808)
static constexpr uint16_t COL_HEADER_BG   = 0x10A2; // Dark slate header
static constexpr uint16_t COL_CARD_BG     = 0x10A3; // Subtle dark card fill
static constexpr uint16_t COL_CARD_BORDER = 0x3186; // Muted border
static constexpr uint16_t COL_TRACK_BG    = 0x2945; // Dial background arc
static constexpr uint16_t COL_TEXT_MAIN   = 0xFFFF; // Crisp pure white
static constexpr uint16_t COL_TEXT_DIM    = 0x9CD3; // Cool silver-gray
static constexpr uint16_t COL_TEXT_MUTED  = 0x5ACB; // Subtle gray
static constexpr uint16_t COL_BYPASS_BG   = 0x2945; // Dark neutral badge
static constexpr uint16_t COL_ON_GREEN    = 0x07E8; // Vivid stage green
static constexpr uint16_t COL_METER_GREEN = 0x07E0;
static constexpr uint16_t COL_METER_AMBER = 0xFD20;
static constexpr uint16_t COL_METER_RED   = 0xF800;

static void drawThickArc(int cx, int cy, int rOuter, int rInner,
                         float startDeg, float endDeg, uint16_t color)
{
    // Draw smooth segmented arc (0 deg = 12 o'clock, clockwise positive)
    const float stepDeg = 5.0f;
    if (endDeg < startDeg) return;
    int rMid = (rOuter + rInner) / 2;
    int thickness = (rOuter - rInner) / 2;
    if (thickness < 1) thickness = 1;

    for (float a = startDeg; a <= endDeg; a += stepDeg) {
        float rad = (a - 90.0f) * 0.0174532925f;
        int x = cx + static_cast<int>(roundf(cosf(rad) * static_cast<float>(rMid)));
        int y = cy + static_cast<int>(roundf(sinf(rad) * static_cast<float>(rMid)));
        _tft.fillCircle(x, y, thickness, color);
    }
}

static void drawHeaderBar(const PedalState::RuntimeSnapshot& snap)
{
    DspEffects::PedalModel* pedal = DspEffects::getPedalById(snap.activePedalId);
    if (!pedal) return;

    const auto& catInfo = DspEffects::getCategoryInfo(pedal->category());
    uint16_t cat565 = BoardConfig::rgbTo565(catInfo.color);

    // Header background + vibrant category left accent bar
    _tft.fillRect(0, 0, 320, 44, COL_HEADER_BG);
    _tft.fillRect(0, 0, 6, 44, cat565);
    _tft.drawFastHLine(0, 44, 320, cat565);

    // Category label (small, category-colored)
    _tft.setTextDatum(TL_DATUM);
    _tft.setTextColor(cat565, COL_HEADER_BG);
    _tft.drawString(catInfo.name, 14, 4, 2);

    // Active Pedal Name (large bold stage-readable)
    _tft.setTextColor(COL_TEXT_MAIN, COL_HEADER_BG);
    _tft.drawString(pedal->displayName(), 14, 20, 4);

    // Trails indicator if pedal supports analogSoftBypass
    if (pedal->supportsTrails()) {
        _tft.setTextDatum(TR_DATUM);
        _tft.setTextColor(COL_TEXT_DIM, COL_HEADER_BG);
        _tft.drawString("TRAILS", 232, 4, 1);
    }

    // ON / BYPASS Stage Pill Badge
    int bx = 238, by = 8, bw = 74, bh = 28;
    if (!snap.bypassed) {
        _tft.fillRoundRect(bx, by, bw, bh, 6, cat565);
        _tft.setTextDatum(MC_DATUM);
        // Dark text on bright yellow/cyan/green badges, white on deep red/violet/blue
        uint16_t luma = static_cast<uint16_t>(catInfo.color.r) * 3 +
                        static_cast<uint16_t>(catInfo.color.g) * 6 +
                        static_cast<uint16_t>(catInfo.color.b);
        uint16_t txtCol = (luma > 1300) ? TFT_BLACK : TFT_WHITE;
        _tft.setTextColor(txtCol, cat565);
        _tft.drawString("ON", bx + bw / 2, by + bh / 2 + 1, 4);
    } else {
        _tft.fillRoundRect(bx, by, bw, bh, 6, COL_BYPASS_BG);
        _tft.drawRoundRect(bx, by, bw, bh, 6, COL_TEXT_MUTED);
        _tft.setTextDatum(MC_DATUM);
        _tft.setTextColor(COL_TEXT_DIM, COL_BYPASS_BG);
        _tft.drawString("BYPASS", bx + bw / 2, by + bh / 2 + 1, 2);
    }
}

static void drawKnobCard(const PedalState::RuntimeSnapshot& snap, int knobIdx, uint32_t nowMs)
{
    DspEffects::PedalModel* pedal = DspEffects::getPedalById(snap.activePedalId);
    if (!pedal) return;

    // 4 crisp 80 px columns across 320 px width, aligned directly beneath ENC1..ENC4 (P1..P4):
    // Column centers: cx = 40, 120, 200, 280; cardX = 2, 82, 162, 242; cardW = 76, cardH = 152.
    constexpr int colPitch = BoardConfig::LCD_WIDTH / DspEffects::NUM_PARAM_KNOBS; // 80 px
    constexpr int cardW    = colPitch - 4;                                         // 76 px
    constexpr int cardH    = 152;
    const int cardX        = 2 + knobIdx * colPitch;
    const int cardY        = 50;

    uint8_t bank = snap.knobBank[knobIdx];
    int paramIdx = static_cast<int>(bank) * DspEffects::NUM_PARAM_KNOBS + knobIdx;
    bool used    = pedal->isParamUsed(paramIdx);

    BoardConfig::RgbColor bankRgb = (bank == 0) ? BoardConfig::COLOR_BANK_0
                                  : (bank == 1) ? BoardConfig::COLOR_BANK_1
                                                : BoardConfig::COLOR_BANK_2;
    uint16_t bank565 = BoardConfig::rgbTo565(bankRgb);

    BoardConfig::RgbColor collarRgb = PedalState::getKnobCollarColor(snap, knobIdx);
    uint16_t accent565 = BoardConfig::rgbTo565(collarRgb);
    bool isHighlighted = (snap.highlightedKnob == knobIdx && nowMs < snap.highlightUntilMs);

    // Card frame
    _tft.fillRoundRect(cardX, cardY, cardW, cardH, 6, COL_CARD_BG);
    if (isHighlighted && used) {
        _tft.drawRoundRect(cardX, cardY, cardW, cardH, 6, accent565);
        _tft.drawRoundRect(cardX + 1, cardY + 1, cardW - 2, cardH - 2, 5, accent565);
    } else {
        _tft.drawRoundRect(cardX, cardY, cardW, cardH, 6, used ? COL_CARD_BORDER : 0x18E3);
    }

    // Top row: Knob slot label ("P1".."P4") on left + colored Bank badge ("B1"/"B2"/"B3") on right
    char pTag[4];
    snprintf(pTag, sizeof(pTag), "P%d", knobIdx + 1);
    _tft.setTextDatum(TL_DATUM);
    _tft.setTextColor(used ? accent565 : COL_TEXT_MUTED, COL_CARD_BG);
    _tft.drawString(pTag, cardX + 5, cardY + 4, 2);

    // Per-knob Bank color badge (Cyan B1, Amber B2, Magenta B3)
    const int badgeW = 22;
    const int badgeH = 13;
    const int badgeX = cardX + cardW - badgeW - 5;
    const int badgeY = cardY + 5;
    if (used) {
        char bTag[8];
        unsigned bankNum = (bank < DspEffects::NUM_PARAM_BANKS) ? static_cast<unsigned>(bank + 1) : 1u;
        snprintf(bTag, sizeof(bTag), "B%u", bankNum);
        _tft.fillRoundRect(badgeX, badgeY, badgeW, badgeH, 3, bank565);
        // Dark text on bright Cyan/Amber badges, white on deep Magenta
        uint16_t bLuma = static_cast<uint16_t>(bankRgb.r) * 3 +
                         static_cast<uint16_t>(bankRgb.g) * 6 +
                         static_cast<uint16_t>(bankRgb.b);
        uint16_t bTxtCol = (bLuma > 1200) ? TFT_BLACK : TFT_WHITE;
        _tft.setTextDatum(MC_DATUM);
        _tft.setTextColor(bTxtCol, bank565);
        _tft.drawString(bTag, badgeX + badgeW / 2, badgeY + badgeH / 2 + 1, 1);
    } else {
        _tft.drawRoundRect(badgeX, badgeY, badgeW, badgeH, 3, 0x2945);
        _tft.setTextDatum(MC_DATUM);
        _tft.setTextColor(COL_TEXT_MUTED, COL_CARD_BG);
        _tft.drawString("--", badgeX + badgeW / 2, badgeY + badgeH / 2 + 1, 1);
    }

    int cx = cardX + cardW / 2;

    // 3 Bank availability page dots centered under top bar (● ○ ·)
    for (int b = 0; b < DspEffects::NUM_PARAM_BANKS; b++) {
        int slotIdx = b * DspEffects::NUM_PARAM_KNOBS + knobIdx;
        int dotX = cx - 10 + b * 10;
        int dotY = cardY + 25;
        if (pedal->isParamUsed(slotIdx)) {
            uint16_t dotCol = (b == 0) ? BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_0)
                            : (b == 1) ? BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_1)
                                       : BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_2);
            if (b == bank) {
                _tft.fillCircle(dotX, dotY, 3, dotCol);
            } else {
                _tft.drawCircle(dotX, dotY, 2, dotCol);
            }
        } else {
            _tft.fillCircle(dotX, dotY, 1, COL_TEXT_MUTED);
        }
    }

    int cy = cardY + 67;

    if (!used) {
        _tft.setTextDatum(MC_DATUM);
        _tft.setTextColor(COL_TEXT_MUTED, COL_CARD_BG);
        _tft.drawString("---", cx, cy, 4);
        _tft.drawString("UNUSED", cx, cardY + 116, 1);
        return;
    }

    const auto& def = pedal->paramDef(paramIdx);
    float val = pedal->getParam(paramIdx);

    char valStr[16];
    pedal->formatParamValue(paramIdx, valStr, sizeof(valStr));

    if (def.kind == DspEffects::ParamKind::Toggle) {
        // Bold Toggle Switch Pill inside circular accent ring (fits 76 px column cleanly)
        bool isOn = (val >= 0.5f);
        uint16_t pillCol = isOn ? accent565 : COL_TRACK_BG;
        _tft.drawCircle(cx, cy, 28, accent565);
        _tft.drawCircle(cx, cy, 27, accent565);
        _tft.fillRoundRect(cx - 30, cy - 11, 60, 22, 5, pillCol);
        int vFont = (_tft.textWidth(valStr, 2) <= 54) ? 2 : 1;
        _tft.setTextDatum(MC_DATUM);
        _tft.setTextColor(isOn ? TFT_BLACK : COL_TEXT_MAIN, pillCol);
        _tft.drawString(valStr, cx, cy + 1, vFont);
    } else if (def.kind == DspEffects::ParamKind::Enum3) {
        // 3-Way Selector Ring + Value Readout
        int sel = (val < 0.25f) ? 0 : ((val < 0.75f) ? 1 : 2);
        drawThickArc(cx, cy, 29, 23, -135.0f, 135.0f, COL_TRACK_BG);
        float segStart = -135.0f + static_cast<float>(sel) * 90.0f;
        drawThickArc(cx, cy, 29, 23, segStart, segStart + 82.0f, accent565);
        int vFont = (_tft.textWidth(valStr, 2) <= 44) ? 2 : 1;
        _tft.setTextDatum(MC_DATUM);
        _tft.setTextColor(COL_TEXT_MAIN, COL_CARD_BG);
        _tft.drawString(valStr, cx, cy + 1, vFont);
    } else {
        // Classic 270-degree Rotary Dial Gauge (-135 deg to +135 deg)
        drawThickArc(cx, cy, 29, 23, -135.0f, 135.0f, COL_TRACK_BG);
        float sweepEnd = -135.0f + val * 270.0f;
        if (val > 0.01f) {
            drawThickArc(cx, cy, 29, 23, -135.0f, sweepEnd, accent565);
        }
        // Crisp pointer tip
        float rad = (sweepEnd - 90.0f) * 0.0174532925f;
        int px = cx + static_cast<int>(roundf(cosf(rad) * 18.0f));
        int py = cy + static_cast<int>(roundf(sinf(rad) * 18.0f));
        _tft.fillCircle(px, py, 2, COL_TEXT_MAIN);

        // Numeric value readout centered inside dial (auto-selects Font 2 or Font 1 to prevent clipping)
        int vFont = (_tft.textWidth(valStr, 2) <= 44) ? 2 : 1;
        _tft.setTextDatum(MC_DATUM);
        _tft.setTextColor(COL_TEXT_MAIN, COL_CARD_BG);
        _tft.drawString(valStr, cx, cy + 1, vFont);
    }

    // Parameter Name (high-contrast label below dial; auto-fits 76 px column)
    int nameFont = (_tft.textWidth(def.name, 2) <= (cardW - 6)) ? 2 : 1;
    _tft.setTextDatum(MC_DATUM);
    _tft.setTextColor(COL_TEXT_MAIN, COL_CARD_BG);
    _tft.drawString(def.name, cx, cardY + 115, nameFont);

    // Subtle hint of next bank parameter if knob has >1 bank
    for (int step = 1; step < DspEffects::NUM_PARAM_BANKS; step++) {
        int cand = (bank + step) % DspEffects::NUM_PARAM_BANKS;
        int cIdx = cand * DspEffects::NUM_PARAM_KNOBS + knobIdx;
        if (pedal->isParamUsed(cIdx)) {
            char nextHint[16];
            snprintf(nextHint, sizeof(nextHint), ">%s", pedal->paramDef(cIdx).name);
            _tft.setTextColor(COL_TEXT_MUTED, COL_CARD_BG);
            _tft.drawString(nextHint, cx, cardY + 137, 1);
            break;
        }
    }
}

static void drawTunerOverlay(const DspEffects::TunerData& td)
{
    _tft.fillRoundRect(16, 54, 288, 146, 10, COL_CARD_BG);
    _tft.drawRoundRect(16, 54, 288, 146, 10, BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_0));

    _tft.setTextDatum(MC_DATUM);
    _tft.setTextColor(COL_TEXT_DIM, COL_CARD_BG);
    _tft.drawString("CHROMATIC TUNER (MUTED)", 160, 70, 2);

    uint16_t noteCol = COL_TEXT_DIM;
    if (td.freqHz > 55.0f) {
        noteCol = (fabsf(td.cents) < 5.0f) ? COL_ON_GREEN : COL_METER_AMBER;
    }
    _tft.setTextColor(noteCol, COL_CARD_BG);
    _tft.drawString(td.noteName, 160, 114, 6);

    // Tuning cents bar (-50 .. +50 cents)
    int barX = 40, barY = 152, barW = 240, barH = 14;
    _tft.fillRoundRect(barX, barY, barW, barH, 4, COL_TRACK_BG);
    _tft.drawFastVLine(160, barY - 3, barH + 6, COL_ON_GREEN);

    if (td.freqHz > 55.0f) {
        float clamped = td.cents;
        if (clamped < -50.0f) clamped = -50.0f;
        if (clamped >  50.0f) clamped =  50.0f;
        int markerX = 160 + static_cast<int>((clamped / 50.0f) * 114.0f);
        _tft.fillRoundRect(markerX - 4, barY - 2, 9, barH + 4, 2, noteCol);

        char hzBuf[32];
        snprintf(hzBuf, sizeof(hzBuf), "%.1f Hz  (%+.0f ct)", td.freqHz, td.cents);
        _tft.setTextColor(COL_TEXT_MAIN, COL_CARD_BG);
        _tft.drawString(hzBuf, 160, 182, 2);
    } else {
        _tft.setTextColor(COL_TEXT_MUTED, COL_CARD_BG);
        _tft.drawString("Pluck a string...", 160, 182, 2);
    }
}

static void drawBottomStrip(const PedalState::RuntimeSnapshot& snap, uint32_t nowMs)
{
    _tft.fillRect(0, 206, 320, 34, COL_HEADER_BG);
    _tft.drawFastHLine(0, 206, 320, COL_CARD_BORDER);

    if (snap.toastText[0] != '\0' && nowMs < snap.toastUntilMs) {
        _tft.setTextDatum(MC_DATUM);
        _tft.setTextColor(BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_1), COL_HEADER_BG);
        _tft.drawString(snap.toastText, 160, 223, 2);
        return;
    }

    // Live Input / Output Signal Level Bar + CPU Load telemetry
    float inPk  = getInputPeak();
    float outPk = getOutputPeak();
    int inPx  = static_cast<int>(fminf(1.0f, inPk * 2.2f) * 90.0f);
    int outPx = static_cast<int>(fminf(1.0f, outPk * 1.4f) * 90.0f);

    _tft.setTextDatum(TL_DATUM);
    _tft.setTextColor(COL_TEXT_DIM, COL_HEADER_BG);
    _tft.drawString("IN", 8, 212, 1);
    _tft.drawString("OUT", 8, 225, 1);

    _tft.fillRect(32, 212, 90, 7, COL_TRACK_BG);
    _tft.fillRect(32, 225, 90, 7, COL_TRACK_BG);
    if (inPx > 0) {
        uint16_t c = (inPx > 78) ? COL_METER_RED : ((inPx > 60) ? COL_METER_AMBER : COL_METER_GREEN);
        _tft.fillRect(32, 212, inPx, 7, c);
    }
    if (outPx > 0) {
        uint16_t c = (outPx > 82) ? COL_METER_RED : ((outPx > 65) ? COL_METER_AMBER : COL_METER_GREEN);
        _tft.fillRect(32, 225, outPx, 7, c);
    }

    char statBuf[40];
    int cpuPct = static_cast<int>(roundf(getCpuUsage() * 100.0f));
    snprintf(statBuf, sizeof(statBuf), "DSP %2d%% | PRESS P1-4: BANK", cpuPct);
    _tft.setTextDatum(TR_DATUM);
    _tft.setTextColor(COL_TEXT_DIM, COL_HEADER_BG);
    _tft.drawString(statBuf, 312, 217, 2);
}

static void drawCategoryBrowser(const PedalState::RuntimeSnapshot& snap)
{
    _tft.fillScreen(COL_BG);

    // Overlay Header
    _tft.fillRect(0, 0, 320, 36, COL_HEADER_BG);
    _tft.drawFastHLine(0, 36, 320, BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_0));
    _tft.setTextDatum(TL_DATUM);
    _tft.setTextColor(COL_TEXT_MAIN, COL_HEADER_BG);
    _tft.drawString("EFFECT CATEGORIES", 12, 8, 4);
    _tft.setTextDatum(TR_DATUM);
    _tft.setTextColor(COL_TEXT_DIM, COL_HEADER_BG);
    _tft.drawString("LEVEL 1", 310, 11, 2);

    // 2 columns x 4 rows grid of all 8 categories (crisp & immediately scannable on stage)
    const int catCount = DspEffects::getCategoryCount();
    for (int i = 0; i < catCount; i++) {
        int col = i % 2;
        int row = i / 2;
        int x = 10 + col * 154;
        int y = 44 + row * 41;
        int w = 146;
        int h = 35;

        const auto& info = DspEffects::getCategoryInfo(static_cast<DspEffects::CategoryId>(i));
        uint16_t c565 = BoardConfig::rgbTo565(info.color);
        bool selected = (i == snap.browseCatIndex);

        if (selected) {
            _tft.fillRoundRect(x, y, w, h, 6, c565);
            uint16_t luma = static_cast<uint16_t>(info.color.r) * 3 +
                            static_cast<uint16_t>(info.color.g) * 6 +
                            static_cast<uint16_t>(info.color.b);
            uint16_t txtCol = (luma > 1300) ? TFT_BLACK : TFT_WHITE;
            _tft.setTextDatum(ML_DATUM);
            _tft.setTextColor(txtCol, c565);
            _tft.drawString(info.name, x + 12, y + h / 2 + 1, 2);
        } else {
            _tft.fillRoundRect(x, y, w, h, 6, COL_CARD_BG);
            _tft.drawRoundRect(x, y, w, h, 6, COL_CARD_BORDER);
            _tft.fillRect(x + 4, y + 6, 5, h - 12, c565);
            _tft.setTextDatum(ML_DATUM);
            _tft.setTextColor(COL_TEXT_MAIN, COL_CARD_BG);
            _tft.drawString(info.name, x + 16, y + h / 2 + 1, 2);
        }
    }

    // Bottom hint
    _tft.fillRect(0, 212, 320, 28, COL_HEADER_BG);
    _tft.setTextDatum(MC_DATUM);
    _tft.setTextColor(COL_TEXT_DIM, COL_HEADER_BG);
    _tft.drawString("TURN: Select Category   PRESS: Open Models", 160, 226, 2);
}

static void drawPedalBrowser(const PedalState::RuntimeSnapshot& snap)
{
    _tft.fillScreen(COL_BG);

    const auto& catInfo = DspEffects::getCategoryInfo(snap.browseCategory);
    uint16_t cat565 = BoardConfig::rgbTo565(catInfo.color);

    // Overlay Header
    _tft.fillRect(0, 0, 320, 38, COL_HEADER_BG);
    _tft.fillRect(0, 0, 6, 38, cat565);
    _tft.drawFastHLine(0, 38, 320, cat565);

    _tft.setTextDatum(TL_DATUM);
    _tft.setTextColor(cat565, COL_HEADER_BG);
    _tft.drawString(catInfo.name, 14, 9, 4);
    _tft.setTextDatum(TR_DATUM);
    _tft.setTextColor(COL_TEXT_DIM, COL_HEADER_BG);
    _tft.drawString("HOLD: BACK", 310, 12, 2);

    int ids[16];
    int count = DspEffects::getPedalsInCategory(snap.browseCategory, ids, 16);

    for (int i = 0; i < count && i < 4; i++) {
        DspEffects::PedalModel* p = DspEffects::getPedalById(ids[i]);
        if (!p) continue;

        int x = 12;
        int y = 48 + i * 40;
        int w = 296;
        int h = 34;

        bool selected = (i == snap.browsePedalIndex);
        bool isActive = (p->id() == snap.activePedalId);

        if (selected) {
            _tft.fillRoundRect(x, y, w, h, 6, cat565);
            uint16_t luma = static_cast<uint16_t>(catInfo.color.r) * 3 +
                            static_cast<uint16_t>(catInfo.color.g) * 6 +
                            static_cast<uint16_t>(catInfo.color.b);
            uint16_t txtCol = (luma > 1300) ? TFT_BLACK : TFT_WHITE;
            _tft.setTextDatum(ML_DATUM);
            _tft.setTextColor(txtCol, cat565);
            _tft.drawString(p->displayName(), x + 14, y + h / 2 + 1, 4);

            char meta[20];
            snprintf(meta, sizeof(meta), "%s%dP", isActive ? "* " : "", p->activeParamCount());
            _tft.setTextDatum(MR_DATUM);
            _tft.drawString(meta, x + w - 12, y + h / 2 + 1, 2);
        } else {
            _tft.fillRoundRect(x, y, w, h, 6, COL_CARD_BG);
            _tft.drawRoundRect(x, y, w, h, 6, isActive ? cat565 : COL_CARD_BORDER);
            _tft.setTextDatum(ML_DATUM);
            _tft.setTextColor(COL_TEXT_MAIN, COL_CARD_BG);
            _tft.drawString(p->displayName(), x + 14, y + h / 2 + 1, 4);

            char meta[20];
            snprintf(meta, sizeof(meta), "%s%dP", isActive ? "ACTIVE " : "", p->activeParamCount());
            _tft.setTextDatum(MR_DATUM);
            _tft.setTextColor(isActive ? cat565 : COL_TEXT_DIM, COL_CARD_BG);
            _tft.drawString(meta, x + w - 12, y + h / 2 + 1, 2);
        }
    }

    // Bottom hint
    _tft.fillRect(0, 212, 320, 28, COL_HEADER_BG);
    _tft.setTextDatum(MC_DATUM);
    _tft.setTextColor(COL_TEXT_DIM, COL_HEADER_BG);
    _tft.drawString("PRESS: Load Pedal   HOLD: Categories", 160, 226, 2);
}

static void renderFullPlayScreen(const PedalState::RuntimeSnapshot& snap, uint32_t nowMs)
{
    _tft.fillScreen(COL_BG);
    drawHeaderBar(snap);

    DspEffects::PedalModel* pedal = DspEffects::getPedalById(snap.activePedalId);
    DspEffects::TunerData td = {};
    if (pedal && pedal->getTunerData(td) && td.valid) {
        drawTunerOverlay(td);
    } else {
        for (int k = 0; k < DspEffects::NUM_PARAM_KNOBS; k++) {
            drawKnobCard(snap, k, nowMs);
        }
    }
    drawBottomStrip(snap, nowMs);
}

static void drawBootSplash()
{
    _tft.fillScreen(COL_BG);
    uint16_t cyan = BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_0);
    uint16_t red  = BoardConfig::rgbTo565(DspEffects::getCategoryInfo(DspEffects::CategoryId::Distortion).color);

    _tft.drawRoundRect(16, 24, 288, 192, 12, cyan);
    _tft.setTextDatum(MC_DATUM);
    _tft.setTextColor(COL_TEXT_MAIN, COL_BG);
    _tft.drawString("SCENTLESS", 160, 84, 4);
    _tft.setTextColor(red, COL_BG);
    _tft.drawString("APPRENTICE", 160, 122, 4);
    _tft.setTextColor(COL_TEXT_DIM, COL_BG);
    _tft.drawString("24-BIT ES8388 DSP ENGINE", 160, 162, 2);
    char ver[32];
    snprintf(ver, sizeof(ver), "FW v%s", BoardConfig::FW_VERSION);
    _tft.drawString(ver, 160, 188, 2);
}

static void ui_display_task(void* arg)
{
    (void)arg;
    uint32_t lastRev = 0xFFFFFFFF;
    PedalState::UiMode lastMode = PedalState::UiMode::Play;
    bool lastHighlight = false;
    bool lastToast = false;
    uint32_t lastMeterMs = 0;

    while (true) {
        PedalState::RuntimeSnapshot snap;
        PedalState::getSnapshot(snap);
        uint32_t nowMs = millis();

        bool highlightNow = (snap.highlightedKnob >= 0 && nowMs < snap.highlightUntilMs);
        bool toastNow     = (snap.toastText[0] != '\0' && nowMs < snap.toastUntilMs);

        DspEffects::PedalModel* pedal = DspEffects::getPedalById(snap.activePedalId);
        DspEffects::TunerData td = {};
        bool tunerLive = (snap.uiMode == PedalState::UiMode::Play && pedal && pedal->getTunerData(td) && td.valid);

        bool needFull = (snap.uiRevision != lastRev) ||
                        (snap.uiMode != lastMode) ||
                        (highlightNow != lastHighlight) ||
                        (toastNow != lastToast);

        if (needFull) {
            lastRev       = snap.uiRevision;
            lastMode      = snap.uiMode;
            lastHighlight = highlightNow;
            lastToast     = toastNow;

            if (snap.uiMode == PedalState::UiMode::BrowseCat) {
                drawCategoryBrowser(snap);
            } else if (snap.uiMode == PedalState::UiMode::BrowsePedal) {
                drawPedalBrowser(snap);
            } else {
                renderFullPlayScreen(snap, nowMs);
            }
            lastMeterMs = nowMs;
        } else if (snap.uiMode == PedalState::UiMode::Play && (nowMs - lastMeterMs) >= 85) {
            // Lightweight partial bottom-strip meter or tuner refresh (zero full-screen flicker)
            lastMeterMs = nowMs;
            if (tunerLive) {
                drawTunerOverlay(td);
            }
            drawBottomStrip(snap, nowMs);
        }

        ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(50));
    }
}

bool begin()
{
    // Configure GPIO4 Backlight PWM at 20 kHz (above audible band) — start DARK (0)
    ledcSetup(BoardConfig::LCD_BL_LEDC_CH, BoardConfig::LCD_BL_PWM_FREQ, BoardConfig::LCD_BL_PWM_BITS);
    ledcAttachPin(BoardConfig::PIN_LCD_BL, BoardConfig::LCD_BL_LEDC_CH);
    ledcWrite(BoardConfig::LCD_BL_LEDC_CH, 0);

    // Initialize 2.4" BuyDisplay ER-TFT024-3 (ILI9341, 4-wire SPI II) on native HSPI
    // Pins: SCK=14, MOSI=13, CS=15, DC=21, RST=22, BL=4
    // FPC tail exits right (+Z):
    //   LCD_ROTATION_LANDSCAPE=1 -> MADCTL=0x28 (MV | BGR, standard 320x240 landscape)
    //   LCD_ROTATION_LANDSCAPE=3 -> MADCTL=0xE8 (MX | MY | MV | BGR, 180-deg flip)
    // To flip 180 deg, set -DLCD_ROTATION_LANDSCAPE=3 in platformio.ini or board_config.h.
    _tft.init();
    _tft.setRotation(LCD_ROTATION_LANDSCAPE);
    _tft.fillScreen(COL_BG);

    drawBootSplash();
    setBacklight(BoardConfig::LCD_BL_DEFAULT);
    delay(450);

    xTaskCreatePinnedToCore(
        ui_display_task,
        "ui_display",
        6144,
        nullptr,
        BoardConfig::PRIO_DISPLAY_UI,
        &_uiTaskHandle,
        BoardConfig::CORE_UI
    );
    return true;
}

void setBacklight(uint8_t level)
{
    _backlight = level;
    ledcWrite(BoardConfig::LCD_BL_LEDC_CH, level);
}

uint8_t getBacklight()
{
    return _backlight;
}

void requestRedraw()
{
    if (_uiTaskHandle != nullptr) {
        xTaskNotifyGive(_uiTaskHandle);
    }
}

} // namespace HwDisplay
