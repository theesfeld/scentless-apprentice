#include "hw_display.h"
#include "board_config.h"
#include "pedal_library.h"
#include "pedal_state.h"
#include "dsp_effects.h"
#include "blackstomp.h"
#include "platform_compat.h"

#include <math.h>
#include <stdio.h>
#include <string.h>

#ifndef SIM_HOST
    #include <Arduino.h>
    #include <TFT_eSPI.h>
    #include <freertos/FreeRTOS.h>
    #include <freertos/task.h>
#endif

namespace HwDisplay {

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
static constexpr uint16_t COL_BLACK       = 0x0000;
static constexpr uint16_t COL_WHITE       = 0xFFFF;

enum class Datum : uint8_t {
    TopLeft   = 0,
    TopRight  = 1,
    MidLeft   = 2,
    MidRight  = 3,
    MidCenter = 4
};

static uint8_t s_backlight = BoardConfig::LCD_BL_DEFAULT;

// ============================================================================
// Dual-Target DisplayCanvas Abstraction
//   - ESP32:    Zero-overhead direct delegation to TFT_eSPI (HSPI ILI9341)
//   - SIM_HOST: Exact 320x240 RGB565 virtual framebuffer + built-in 5x7 font
// ============================================================================
#ifdef SIM_HOST

// Standard printable ASCII 5x7 column-major bitmap font (0x20 ' ' .. 0x7E '~')
static const uint8_t kFont5x7[95][5] = {
    {0x00,0x00,0x00,0x00,0x00}, // 0x20 ' '
    {0x00,0x00,0x5F,0x00,0x00}, // 0x21 '!'
    {0x00,0x07,0x00,0x07,0x00}, // 0x22 '"'
    {0x14,0x7F,0x14,0x7F,0x14}, // 0x23 '#'
    {0x24,0x2A,0x7F,0x2A,0x12}, // 0x24 '$'
    {0x23,0x13,0x08,0x64,0x62}, // 0x25 '%'
    {0x36,0x49,0x55,0x22,0x50}, // 0x26 '&'
    {0x00,0x05,0x03,0x00,0x00}, // 0x27 '''
    {0x00,0x1C,0x22,0x41,0x00}, // 0x28 '('
    {0x00,0x41,0x22,0x1C,0x00}, // 0x29 ')'
    {0x14,0x08,0x3E,0x08,0x14}, // 0x2A '*'
    {0x08,0x08,0x3E,0x08,0x08}, // 0x2B '+'
    {0x00,0x50,0x30,0x00,0x00}, // 0x2C ','
    {0x08,0x08,0x08,0x08,0x08}, // 0x2D '-'
    {0x00,0x60,0x60,0x00,0x00}, // 0x2E '.'
    {0x20,0x10,0x08,0x04,0x02}, // 0x2F '/'
    {0x3E,0x51,0x49,0x45,0x3E}, // 0x30 '0'
    {0x00,0x42,0x7F,0x40,0x00}, // 0x31 '1'
    {0x42,0x61,0x51,0x49,0x46}, // 0x32 '2'
    {0x21,0x41,0x45,0x4B,0x31}, // 0x33 '3'
    {0x18,0x14,0x12,0x7F,0x10}, // 0x34 '4'
    {0x27,0x45,0x45,0x45,0x39}, // 0x35 '5'
    {0x3C,0x4A,0x49,0x49,0x30}, // 0x36 '6'
    {0x01,0x71,0x09,0x05,0x03}, // 0x37 '7'
    {0x36,0x49,0x49,0x49,0x36}, // 0x38 '8'
    {0x06,0x49,0x49,0x29,0x1E}, // 0x39 '9'
    {0x00,0x36,0x36,0x00,0x00}, // 0x3A ':'
    {0x00,0x56,0x36,0x00,0x00}, // 0x3B ';'
    {0x08,0x14,0x22,0x41,0x00}, // 0x3C '<'
    {0x14,0x14,0x14,0x14,0x14}, // 0x3D '='
    {0x00,0x41,0x22,0x14,0x08}, // 0x3E '>'
    {0x02,0x01,0x51,0x09,0x06}, // 0x3F '?'
    {0x32,0x49,0x79,0x41,0x3E}, // 0x40 '@'
    {0x7E,0x11,0x11,0x11,0x7E}, // 0x41 'A'
    {0x7F,0x49,0x49,0x49,0x36}, // 0x42 'B'
    {0x3E,0x41,0x41,0x41,0x22}, // 0x43 'C'
    {0x7F,0x41,0x41,0x22,0x1C}, // 0x44 'D'
    {0x7F,0x49,0x49,0x49,0x41}, // 0x45 'E'
    {0x7F,0x09,0x09,0x09,0x01}, // 0x46 'F'
    {0x3E,0x41,0x49,0x49,0x7A}, // 0x47 'G'
    {0x7F,0x08,0x08,0x08,0x7F}, // 0x48 'H'
    {0x00,0x41,0x7F,0x41,0x00}, // 0x49 'I'
    {0x20,0x40,0x41,0x3F,0x01}, // 0x4A 'J'
    {0x7F,0x08,0x14,0x22,0x41}, // 0x4B 'K'
    {0x7F,0x40,0x40,0x40,0x40}, // 0x4C 'L'
    {0x7F,0x02,0x0C,0x02,0x7F}, // 0x4D 'M'
    {0x7F,0x04,0x08,0x10,0x7F}, // 0x4E 'N'
    {0x3E,0x41,0x41,0x41,0x3E}, // 0x4F 'O'
    {0x7F,0x09,0x09,0x09,0x06}, // 0x50 'P'
    {0x3E,0x41,0x51,0x21,0x5E}, // 0x51 'Q'
    {0x7F,0x09,0x19,0x29,0x46}, // 0x52 'R'
    {0x46,0x49,0x49,0x49,0x31}, // 0x53 'S'
    {0x01,0x01,0x7F,0x01,0x01}, // 0x54 'T'
    {0x3F,0x40,0x40,0x40,0x3F}, // 0x55 'U'
    {0x1F,0x20,0x40,0x20,0x1F}, // 0x56 'V'
    {0x3F,0x40,0x38,0x40,0x3F}, // 0x57 'W'
    {0x63,0x14,0x08,0x14,0x63}, // 0x58 'X'
    {0x07,0x08,0x70,0x08,0x07}, // 0x59 'Y'
    {0x61,0x51,0x49,0x45,0x43}, // 0x5A 'Z'
    {0x00,0x7F,0x41,0x41,0x00}, // 0x5B '['
    {0x02,0x04,0x08,0x10,0x20}, // 0x5C '\'
    {0x00,0x41,0x41,0x7F,0x00}, // 0x5D ']'
    {0x04,0x02,0x01,0x02,0x04}, // 0x5E '^'
    {0x40,0x40,0x40,0x40,0x40}, // 0x5F '_'
    {0x00,0x01,0x02,0x04,0x00}, // 0x60 '`'
    {0x20,0x54,0x54,0x54,0x78}, // 0x61 'a'
    {0x7F,0x48,0x44,0x44,0x38}, // 0x62 'b'
    {0x38,0x44,0x44,0x44,0x20}, // 0x63 'c'
    {0x38,0x44,0x44,0x48,0x7F}, // 0x64 'd'
    {0x38,0x54,0x54,0x54,0x18}, // 0x65 'e'
    {0x08,0x7E,0x09,0x01,0x02}, // 0x66 'f'
    {0x0C,0x52,0x52,0x52,0x3E}, // 0x67 'g'
    {0x7F,0x08,0x04,0x04,0x78}, // 0x68 'h'
    {0x00,0x44,0x7D,0x40,0x00}, // 0x69 'i'
    {0x20,0x40,0x44,0x3D,0x00}, // 0x6A 'j'
    {0x7F,0x10,0x28,0x44,0x00}, // 0x6B 'k'
    {0x00,0x41,0x7F,0x40,0x00}, // 0x6C 'l'
    {0x7C,0x04,0x18,0x04,0x78}, // 0x6D 'm'
    {0x7C,0x08,0x04,0x04,0x78}, // 0x6E 'n'
    {0x38,0x44,0x44,0x44,0x38}, // 0x6F 'o'
    {0x7C,0x14,0x14,0x14,0x08}, // 0x70 'p'
    {0x08,0x14,0x14,0x18,0x7C}, // 0x71 'q'
    {0x7C,0x08,0x04,0x04,0x08}, // 0x72 'r'
    {0x48,0x54,0x54,0x54,0x20}, // 0x73 's'
    {0x04,0x3F,0x44,0x40,0x20}, // 0x74 't'
    {0x3C,0x40,0x40,0x20,0x7C}, // 0x75 'u'
    {0x1C,0x20,0x40,0x20,0x1C}, // 0x76 'v'
    {0x3C,0x40,0x30,0x40,0x3C}, // 0x77 'w'
    {0x44,0x28,0x10,0x28,0x44}, // 0x78 'x'
    {0x0C,0x50,0x50,0x50,0x3C}, // 0x79 'y'
    {0x44,0x64,0x54,0x4C,0x44}, // 0x7A 'z'
    {0x00,0x08,0x36,0x41,0x00}, // 0x7B '{'
    {0x00,0x00,0x7F,0x00,0x00}, // 0x7C '|'
    {0x00,0x41,0x36,0x08,0x00}, // 0x7D '}'
    {0x10,0x08,0x08,0x10,0x08}, // 0x7E '~'
};

static uint16_t s_framebuffer[BoardConfig::LCD_WIDTH * BoardConfig::LCD_HEIGHT];

class DisplayCanvas {
public:
    static constexpr int W = BoardConfig::LCD_WIDTH;
    static constexpr int H = BoardConfig::LCD_HEIGHT;

    void putPixel(int x, int y, uint16_t color) {
        if (x >= 0 && x < W && y >= 0 && y < H) {
            s_framebuffer[y * W + x] = color;
        }
    }

    void fillScreen(uint16_t color) {
        for (int i = 0; i < W * H; i++) s_framebuffer[i] = color;
    }

    void fillRect(int x, int y, int w, int h, uint16_t color) {
        if (w <= 0 || h <= 0) return;
        int x0 = (x < 0) ? 0 : x;
        int y0 = (y < 0) ? 0 : y;
        int x1 = (x + w > W) ? W : (x + w);
        int y1 = (y + h > H) ? H : (y + h);
        for (int yy = y0; yy < y1; yy++) {
            uint16_t* row = &s_framebuffer[yy * W];
            for (int xx = x0; xx < x1; xx++) {
                row[xx] = color;
            }
        }
    }

    void drawFastHLine(int x, int y, int w, uint16_t color) {
        fillRect(x, y, w, 1, color);
    }

    void drawFastVLine(int x, int y, int h, uint16_t color) {
        fillRect(x, y, 1, h, color);
    }

    void drawRect(int x, int y, int w, int h, uint16_t color) {
        drawFastHLine(x, y, w, color);
        drawFastHLine(x, y + h - 1, w, color);
        drawFastVLine(x, y, h, color);
        drawFastVLine(x + w - 1, y, h, color);
    }

    void fillCircle(int cx, int cy, int r, uint16_t color) {
        if (r <= 0) { putPixel(cx, cy, color); return; }
        int r2 = r * r;
        for (int dy = -r; dy <= r; dy++) {
            int dx = static_cast<int>(sqrtf(static_cast<float>(r2 - dy * dy)) + 0.5f);
            drawFastHLine(cx - dx, cy + dy, 2 * dx + 1, color);
        }
    }

    void drawCircle(int cx, int cy, int r, uint16_t color) {
        if (r <= 0) { putPixel(cx, cy, color); return; }
        int x = r;
        int y = 0;
        int err = 1 - r;
        while (x >= y) {
            putPixel(cx + x, cy + y, color);
            putPixel(cx + y, cy + x, color);
            putPixel(cx - y, cy + x, color);
            putPixel(cx - x, cy + y, color);
            putPixel(cx - x, cy - y, color);
            putPixel(cx - y, cy - x, color);
            putPixel(cx + y, cy - x, color);
            putPixel(cx + x, cy - y, color);
            y++;
            if (err < 0) {
                err += 2 * y + 1;
            } else {
                x--;
                err += 2 * (y - x + 1);
            }
        }
    }

    void fillRoundRect(int x, int y, int w, int h, int r, uint16_t color) {
        if (w <= 0 || h <= 0) return;
        int maxR = ((w < h) ? w : h) / 2;
        if (r > maxR) r = maxR;
        if (r <= 0) { fillRect(x, y, w, h, color); return; }

        fillRect(x + r, y, w - 2 * r, h, color);
        fillRect(x, y + r, r, h - 2 * r, color);
        fillRect(x + w - r, y + r, r, h - 2 * r, color);

        int r2 = r * r;
        for (int dy = 0; dy <= r; dy++) {
            int dx = static_cast<int>(sqrtf(static_cast<float>(r2 - dy * dy)) + 0.5f);
            // Top-left & top-right
            drawFastHLine(x + r - dx, y + r - dy, dx, color);
            drawFastHLine(x + w - r,  y + r - dy, dx, color);
            // Bottom-left & bottom-right
            drawFastHLine(x + r - dx, y + h - 1 - r + dy, dx, color);
            drawFastHLine(x + w - r,  y + h - 1 - r + dy, dx, color);
        }
    }

    void drawRoundRect(int x, int y, int w, int h, int r, uint16_t color) {
        if (w <= 0 || h <= 0) return;
        int maxR = ((w < h) ? w : h) / 2;
        if (r > maxR) r = maxR;
        if (r <= 0) { drawRect(x, y, w, h, color); return; }

        drawFastHLine(x + r, y, w - 2 * r, color);
        drawFastHLine(x + r, y + h - 1, w - 2 * r, color);
        drawFastVLine(x, y + r, h - 2 * r, color);
        drawFastVLine(x + w - 1, y + r, h - 2 * r, color);

        int cxL = x + r;
        int cxR = x + w - 1 - r;
        int cyT = y + r;
        int cyB = y + h - 1 - r;

        int px = r, py = 0, err = 1 - r;
        while (px >= py) {
            putPixel(cxL - px, cyT - py, color);
            putPixel(cxL - py, cyT - px, color);
            putPixel(cxR + px, cyT - py, color);
            putPixel(cxR + py, cyT - px, color);
            putPixel(cxL - px, cyB + py, color);
            putPixel(cxL - py, cyB + px, color);
            putPixel(cxR + px, cyB + py, color);
            putPixel(cxR + py, cyB + px, color);
            py++;
            if (err < 0) err += 2 * py + 1;
            else { px--; err += 2 * (py - px + 1); }
        }
    }

    void setTextDatum(Datum d) { datum_ = d; }
    void setTextColor(uint16_t fg, uint16_t bg) { fg_ = fg; bg_ = bg; }

    void fontMetrics(int font, int& charW, int& charH, int& adv) const {
        switch (font) {
            case 6:  charW = 20; charH = 28; adv = 24; break; // Huge tuner note
            case 4:  charW = 10; charH = 14; adv = 12; break; // Stage heading
            case 2:  charW =  6; charH = 10; adv =  7; break; // Crisp medium UI
            default: charW =  5; charH =  7; adv =  6; break; // Compact Font 1
        }
    }

    int textWidth(const char* str, int font) const {
        if (!str || !str[0]) return 0;
        int cw = 5, ch = 7, adv = 6;
        fontMetrics(font, cw, ch, adv);
        int len = static_cast<int>(strlen(str));
        return (len > 0) ? ((len - 1) * adv + cw) : 0;
    }

    void drawString(const char* str, int x, int y, int font) {
        if (!str || !str[0]) return;
        int cw = 5, ch = 7, adv = 6;
        fontMetrics(font, cw, ch, adv);
        int tw = textWidth(str, font);

        int drawX = x;
        int drawY = y;
        switch (datum_) {
            case Datum::TopLeft: break;
            case Datum::TopRight: drawX = x - tw; break;
            case Datum::MidLeft: drawY = y - ch / 2; break;
            case Datum::MidRight: drawX = x - tw; drawY = y - ch / 2; break;
            case Datum::MidCenter: drawX = x - tw / 2; drawY = y - ch / 2; break;
        }

        // Exact crisp column/row maps for Font 2 (6x10) so glyphs have zero distortion
        static const uint8_t kColMap6[6]  = { 0, 1, 2, 2, 3, 4 };
        static const uint8_t kRowMap10[10]= { 0, 0, 1, 2, 3, 3, 4, 5, 6, 6 };

        for (const char* p = str; *p != '\0'; p++) {
            unsigned char chCode = static_cast<unsigned char>(*p);
            if (chCode < 0x20 || chCode > 0x7E) chCode = '?';
            const uint8_t* glyph = kFont5x7[chCode - 0x20];

            if (font == 2) {
                for (int cx = 0; cx < 6; cx++) {
                    uint8_t colBits = glyph[kColMap6[cx]];
                    for (int cy = 0; cy < 10; cy++) {
                        if ((colBits >> kRowMap10[cy]) & 1u) {
                            putPixel(drawX + cx, drawY + cy, fg_);
                        }
                    }
                }
            } else {
                int scale = (font == 6) ? 4 : ((font == 4) ? 2 : 1);
                for (int col = 0; col < 5; col++) {
                    uint8_t colBits = glyph[col];
                    for (int row = 0; row < 7; row++) {
                        if ((colBits >> row) & 1u) {
                            fillRect(drawX + col * scale, drawY + row * scale, scale, scale, fg_);
                        }
                    }
                }
            }
            drawX += adv;
        }
    }

private:
    Datum    datum_ = Datum::TopLeft;
    uint16_t fg_    = COL_WHITE;
    uint16_t bg_    = COL_BLACK;
};

static DisplayCanvas s_canvas;

#else // ESP32 Hardware TFT_eSPI

static TFT_eSPI     s_tft;
static TaskHandle_t s_uiTaskHandle = nullptr;

class DisplayCanvas {
public:
    void fillScreen(uint16_t color) { s_tft.fillScreen(color); }
    void fillRect(int x, int y, int w, int h, uint16_t color) { s_tft.fillRect(x, y, w, h, color); }
    void drawRect(int x, int y, int w, int h, uint16_t color) { s_tft.drawRect(x, y, w, h, color); }
    void drawFastHLine(int x, int y, int w, uint16_t color) { s_tft.drawFastHLine(x, y, w, color); }
    void drawFastVLine(int x, int y, int h, uint16_t color) { s_tft.drawFastVLine(x, y, h, color); }
    void fillCircle(int cx, int cy, int r, uint16_t color) { s_tft.fillCircle(cx, cy, r, color); }
    void drawCircle(int cx, int cy, int r, uint16_t color) { s_tft.drawCircle(cx, cy, r, color); }
    void fillRoundRect(int x, int y, int w, int h, int r, uint16_t color) { s_tft.fillRoundRect(x, y, w, h, r, color); }
    void drawRoundRect(int x, int y, int w, int h, int r, uint16_t color) { s_tft.drawRoundRect(x, y, w, h, r, color); }

    void setTextDatum(Datum d) {
        uint8_t td = TL_DATUM;
        switch (d) {
            case Datum::TopLeft: td = TL_DATUM; break;
            case Datum::TopRight: td = TR_DATUM; break;
            case Datum::MidLeft: td = ML_DATUM; break;
            case Datum::MidRight: td = MR_DATUM; break;
            case Datum::MidCenter: td = MC_DATUM; break;
        }
        s_tft.setTextDatum(td);
    }
    void setTextColor(uint16_t fg, uint16_t bg) { s_tft.setTextColor(fg, bg); }
    int  textWidth(const char* str, int font) const { return s_tft.textWidth(str, font); }
    void drawString(const char* str, int x, int y, int font) { s_tft.drawString(str, x, y, font); }
};

static DisplayCanvas s_canvas;

#endif // SIM_HOST

// ============================================================================
// Shared Pixel-Exact Drawing Primitives & All 6 V3 Screens
// ============================================================================
static uint16_t contrastTextFor(BoardConfig::RgbColor c)
{
    uint16_t luma = static_cast<uint16_t>(c.r) * 3u +
                    static_cast<uint16_t>(c.g) * 6u +
                    static_cast<uint16_t>(c.b);
    return (luma > 1300u) ? COL_BLACK : COL_WHITE;
}

static void drawThickArc(int cx, int cy, int rOuter, int rInner,
                         float startDeg, float endDeg, uint16_t color)
{
    const float stepDeg = 5.0f;
    if (endDeg < startDeg) return;
    int rMid = (rOuter + rInner) / 2;
    int thickness = (rOuter - rInner) / 2;
    if (thickness < 1) thickness = 1;

    for (float a = startDeg; a <= endDeg; a += stepDeg) {
        float rad = (a - 90.0f) * 0.0174532925f;
        int x = cx + static_cast<int>(roundf(cosf(rad) * static_cast<float>(rMid)));
        int y = cy + static_cast<int>(roundf(sinf(rad) * static_cast<float>(rMid)));
        s_canvas.fillCircle(x, y, thickness, color);
    }
}

static void drawFitText(const char* str, int x, int y, int maxW, Datum d,
                        uint16_t fg, uint16_t bg, int prefFont, int fallbackFont = 1)
{
    if (!str) return;
    int font = prefFont;
    if (s_canvas.textWidth(str, font) > maxW) {
        font = (prefFont > 2) ? 2 : fallbackFont;
    }
    if (s_canvas.textWidth(str, font) > maxW) {
        font = fallbackFont;
    }

    char clipped[48];
    snprintf(clipped, sizeof(clipped), "%s", str);
    size_t len = strlen(clipped);
    while (len > 3 && s_canvas.textWidth(clipped, font) > maxW) {
        clipped[--len] = '\0';
        if (len >= 2) {
            clipped[len - 1] = '.';
            clipped[len - 2] = '.';
        }
    }

    s_canvas.setTextDatum(d);
    s_canvas.setTextColor(fg, bg);
    s_canvas.drawString(clipped, x, y, font);
}

static void drawHeaderBar(const PedalState::RuntimeSnapshot& snap)
{
    if (snap.quickTunerActive) {
        uint16_t cyan565 = BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_0);
        s_canvas.fillRect(0, 0, 320, 44, COL_HEADER_BG);
        s_canvas.fillRect(0, 0, 6, 44, cyan565);
        s_canvas.drawFastHLine(0, 44, 320, cyan565);

        char sub[48];
        snprintf(sub, sizeof(sub), "QUICK TUNER | A4 %uHz", static_cast<unsigned>(snap.tunerRefHz));
        drawFitText(sub, 12, 4, 218, Datum::TopLeft, cyan565, COL_HEADER_BG, 1, 1);

        drawFitText("BOSS TU-3 / QUICK TUNER", 12, 24, 222, Datum::MidLeft, COL_TEXT_MAIN, COL_HEADER_BG, 2, 1);

        int bx = 238, by = 8, bw = 74, bh = 28;
        if (snap.tunerMuteOutput) {
            s_canvas.fillRoundRect(bx, by, bw, bh, 6, COL_METER_RED);
            s_canvas.setTextDatum(Datum::MidCenter);
            s_canvas.setTextColor(COL_WHITE, COL_METER_RED);
            s_canvas.drawString("MUTED", bx + bw / 2, by + bh / 2 + 1, 2);
        } else {
            s_canvas.fillRoundRect(bx, by, bw, bh, 6, COL_ON_GREEN);
            s_canvas.setTextDatum(Datum::MidCenter);
            s_canvas.setTextColor(COL_BLACK, COL_ON_GREEN);
            s_canvas.drawString("THRU", bx + bw / 2, by + bh / 2 + 1, 2);
        }
        return;
    }

    const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(snap.activeSlotIdx);
    if (!sl) return;

    const auto& catInfo = DspEffects::getCategoryInfo(sl->recipe.category);
    uint16_t cat565 = BoardConfig::rgbTo565(catInfo.color);

    // Header background + vibrant category accent bar
    s_canvas.fillRect(0, 0, 320, 44, COL_HEADER_BG);
    s_canvas.fillRect(0, 0, 6, 44, cat565);
    s_canvas.drawFastHLine(0, 44, 320, cat565);

    // Top sub-line: Category + Brand/Year
    char sub[48];
    if (sl->recipe.brand[0] && sl->recipe.year > 0) {
        snprintf(sub, sizeof(sub), "%s | %s '%02u",
                 catInfo.shortName, sl->recipe.brand, static_cast<unsigned>(sl->recipe.year % 100u));
    } else {
        snprintf(sub, sizeof(sub), "%s", catInfo.name);
    }
    drawFitText(sub, 12, 4, 180, Datum::TopLeft, cat565, COL_HEADER_BG, 1, 1);

    // Trails indicator if active
    if (snap.trailsActive) {
        s_canvas.setTextDatum(Datum::TopRight);
        s_canvas.setTextColor(COL_TEXT_DIM, COL_HEADER_BG);
        s_canvas.drawString("TRAILS", 232, 4, 1);
    }

    // Active Exact Iconic Pedal Name (auto-fits without colliding with ON/BYPASS badge)
    drawFitText(sl->recipe.name, 12, 22, 222, Datum::MidLeft, COL_TEXT_MAIN, COL_HEADER_BG, 4, 1);

    // ON / BYPASS Stage Pill Badge
    int bx = 238, by = 8, bw = 74, bh = 28;
    if (!snap.bypassed) {
        BoardConfig::RgbColor ledCol = PedalState::getActivatedLedColor(snap);
        uint16_t badge565 = BoardConfig::rgbTo565(ledCol);
        s_canvas.fillRoundRect(bx, by, bw, bh, 6, badge565);
        s_canvas.setTextDatum(Datum::MidCenter);
        s_canvas.setTextColor(contrastTextFor(ledCol), badge565);
        s_canvas.drawString("ON", bx + bw / 2, by + bh / 2 + 1, 4);
    } else {
        s_canvas.fillRoundRect(bx, by, bw, bh, 6, COL_BYPASS_BG);
        s_canvas.drawRoundRect(bx, by, bw, bh, 6, COL_TEXT_MUTED);
        s_canvas.setTextDatum(Datum::MidCenter);
        s_canvas.setTextColor(COL_TEXT_DIM, COL_BYPASS_BG);
        s_canvas.drawString("BYPASS", bx + bw / 2, by + bh / 2 + 1, 2);
    }
}

static void drawKnobCard(const PedalState::RuntimeSnapshot& snap, int knobIdx, uint32_t nowMs)
{
    DspEffects::PedalModel* pedal = PedalState::getActiveEngine();
    if (!pedal) return;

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
    s_canvas.fillRoundRect(cardX, cardY, cardW, cardH, 6, COL_CARD_BG);
    if (isHighlighted && used) {
        s_canvas.drawRoundRect(cardX, cardY, cardW, cardH, 6, accent565);
        s_canvas.drawRoundRect(cardX + 1, cardY + 1, cardW - 2, cardH - 2, 5, accent565);
    } else {
        s_canvas.drawRoundRect(cardX, cardY, cardW, cardH, 6, used ? COL_CARD_BORDER : 0x18E3);
    }

    // Top row: Knob slot ("P1".."P4") + Bank badge ("B1"/"B2"/"B3")
    char pTag[4];
    snprintf(pTag, sizeof(pTag), "P%d", knobIdx + 1);
    s_canvas.setTextDatum(Datum::TopLeft);
    s_canvas.setTextColor(used ? accent565 : COL_TEXT_MUTED, COL_CARD_BG);
    s_canvas.drawString(pTag, cardX + 5, cardY + 4, 2);

    const int badgeW = 22;
    const int badgeH = 13;
    const int badgeX = cardX + cardW - badgeW - 5;
    const int badgeY = cardY + 5;
    if (used) {
        char bTag[8];
        unsigned bankNum = (bank < DspEffects::NUM_PARAM_BANKS) ? static_cast<unsigned>(bank + 1) : 1u;
        snprintf(bTag, sizeof(bTag), "B%u", bankNum);
        s_canvas.fillRoundRect(badgeX, badgeY, badgeW, badgeH, 3, bank565);
        s_canvas.setTextDatum(Datum::MidCenter);
        s_canvas.setTextColor(contrastTextFor(bankRgb), bank565);
        s_canvas.drawString(bTag, badgeX + badgeW / 2, badgeY + badgeH / 2 + 1, 1);
    } else {
        s_canvas.drawRoundRect(badgeX, badgeY, badgeW, badgeH, 3, 0x2945);
        s_canvas.setTextDatum(Datum::MidCenter);
        s_canvas.setTextColor(COL_TEXT_MUTED, COL_CARD_BG);
        s_canvas.drawString("--", badgeX + badgeW / 2, badgeY + badgeH / 2 + 1, 1);
    }

    int cx = cardX + cardW / 2;

    // 3 Bank availability page dots
    for (int b = 0; b < DspEffects::NUM_PARAM_BANKS; b++) {
        int slotIdx = b * DspEffects::NUM_PARAM_KNOBS + knobIdx;
        int dotX = cx - 10 + b * 10;
        int dotY = cardY + 25;
        if (pedal->isParamUsed(slotIdx)) {
            uint16_t dotCol = (b == 0) ? BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_0)
                            : (b == 1) ? BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_1)
                                       : BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_2);
            if (b == bank) {
                s_canvas.fillCircle(dotX, dotY, 3, dotCol);
            } else {
                s_canvas.drawCircle(dotX, dotY, 2, dotCol);
            }
        } else {
            s_canvas.fillCircle(dotX, dotY, 1, COL_TEXT_MUTED);
        }
    }

    int cy = cardY + 67;

    if (!used) {
        s_canvas.setTextDatum(Datum::MidCenter);
        s_canvas.setTextColor(COL_TEXT_MUTED, COL_CARD_BG);
        s_canvas.drawString("---", cx, cy, 4);
        s_canvas.drawString("UNUSED", cx, cardY + 116, 1);
        return;
    }

    const auto& def = pedal->paramDef(paramIdx);
    float val = pedal->getParam(paramIdx);

    char valStr[16];
    pedal->formatParamValue(paramIdx, valStr, sizeof(valStr));

    if (def.kind == DspEffects::ParamKind::Toggle) {
        bool isOn = (val >= 0.5f);
        uint16_t pillCol = isOn ? accent565 : COL_TRACK_BG;
        s_canvas.drawCircle(cx, cy, 28, accent565);
        s_canvas.drawCircle(cx, cy, 27, accent565);
        s_canvas.fillRoundRect(cx - 30, cy - 11, 60, 22, 5, pillCol);
        drawFitText(valStr, cx, cy + 1, 56, Datum::MidCenter,
                    isOn ? COL_BLACK : COL_TEXT_MAIN, pillCol, 2, 1);
    } else if (def.kind == DspEffects::ParamKind::Enum3) {
        int sel = (val < 0.25f) ? 0 : ((val < 0.75f) ? 1 : 2);
        drawThickArc(cx, cy, 29, 23, -135.0f, 135.0f, COL_TRACK_BG);
        float segStart = -135.0f + static_cast<float>(sel) * 90.0f;
        drawThickArc(cx, cy, 29, 23, segStart, segStart + 82.0f, accent565);
        drawFitText(valStr, cx, cy + 1, 46, Datum::MidCenter, COL_TEXT_MAIN, COL_CARD_BG, 2, 1);
    } else if (def.kind == DspEffects::ParamKind::Enum4) {
        int sel = static_cast<int>(roundf(val * 3.0f));
        if (sel < 0) sel = 0;
        if (sel > 3) sel = 3;
        drawThickArc(cx, cy, 29, 23, -135.0f, 135.0f, COL_TRACK_BG);
        float segStart = -135.0f + static_cast<float>(sel) * 67.5f;
        drawThickArc(cx, cy, 29, 23, segStart, segStart + 60.0f, accent565);
        drawFitText(valStr, cx, cy + 1, 46, Datum::MidCenter, COL_TEXT_MAIN, COL_CARD_BG, 2, 1);
    } else {
        drawThickArc(cx, cy, 29, 23, -135.0f, 135.0f, COL_TRACK_BG);
        float sweepEnd = -135.0f + val * 270.0f;
        if (val > 0.01f) {
            drawThickArc(cx, cy, 29, 23, -135.0f, sweepEnd, accent565);
        }
        float rad = (sweepEnd - 90.0f) * 0.0174532925f;
        int px = cx + static_cast<int>(roundf(cosf(rad) * 18.0f));
        int py = cy + static_cast<int>(roundf(sinf(rad) * 18.0f));
        s_canvas.fillCircle(px, py, 2, COL_TEXT_MAIN);

        drawFitText(valStr, cx, cy + 1, 46, Datum::MidCenter, COL_TEXT_MAIN, COL_CARD_BG, 2, 1);
    }

    // Parameter Name (uses recipe custom label override if present!)
    const char* pName = pedal->effectiveParamName(paramIdx);
    drawFitText(pName, cx, cardY + 115, cardW - 6, Datum::MidCenter, COL_TEXT_MAIN, COL_CARD_BG, 2, 1);

    // Next bank preview hint
    for (int step = 1; step < DspEffects::NUM_PARAM_BANKS; step++) {
        int cand = (bank + step) % DspEffects::NUM_PARAM_BANKS;
        int cIdx = cand * DspEffects::NUM_PARAM_KNOBS + knobIdx;
        if (pedal->isParamUsed(cIdx)) {
            char nextHint[16];
            snprintf(nextHint, sizeof(nextHint), ">%s", pedal->effectiveParamName(cIdx));
            drawFitText(nextHint, cx, cardY + 137, cardW - 6, Datum::MidCenter, COL_TEXT_MUTED, COL_CARD_BG, 1, 1);
            break;
        }
    }
}

static void drawTunerView(const DspEffects::TunerData& td, bool isQuickTuner)
{
    uint16_t cyan = BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_0);
    s_canvas.fillRoundRect(10, 50, 300, 150, 8, COL_CARD_BG);
    s_canvas.drawRoundRect(10, 50, 300, 150, 8, cyan);

    s_canvas.setTextDatum(Datum::TopLeft);
    s_canvas.setTextColor(COL_TEXT_DIM, COL_CARD_BG);
    s_canvas.drawString(isQuickTuner ? "QUICK TUNER" : "CHROMATIC TUNER", 22, 58, 2);

    // MUTE / THRU badge
    uint16_t mBg = td.muted ? COL_METER_RED : COL_ON_GREEN;
    s_canvas.fillRoundRect(242, 56, 58, 16, 4, mBg);
    s_canvas.setTextDatum(Datum::MidCenter);
    s_canvas.setTextColor(td.muted ? COL_WHITE : COL_BLACK, mBg);
    s_canvas.drawString(td.muted ? "MUTED" : "THRU", 271, 64, 1);

    // Big centered Note readout
    bool hasNote = td.valid && td.freqHz > 40.0f;
    uint16_t noteCol = COL_TEXT_DIM;
    if (hasNote) {
        if (fabsf(td.cents) < 5.0f) noteCol = COL_ON_GREEN;
        else if (td.cents < 0.0f)   noteCol = COL_METER_AMBER;
        else                        noteCol = COL_METER_RED;
    }
    s_canvas.setTextDatum(Datum::MidCenter);
    s_canvas.setTextColor(noteCol, COL_CARD_BG);
    s_canvas.drawString(hasNote ? td.noteName : "---", 160, 106, 6);

    // Precision cents needle track (-50 .. 0 .. +50 ct)
    const int barX = 30, barY = 144, barW = 260, barH = 16;
    s_canvas.fillRoundRect(barX, barY, barW, barH, 4, COL_TRACK_BG);

    // Scale tick marks at -50, -25, 0, +25, +50
    for (int t = -2; t <= 2; t++) {
        int tx = 160 + t * 62;
        uint16_t tCol = (t == 0) ? COL_ON_GREEN : COL_TEXT_MUTED;
        s_canvas.drawFastVLine(tx, barY - 4, barH + 8, tCol);
    }
    // Center in-tune green window (+/- 5 cents)
    s_canvas.fillRect(160 - 12, barY + 2, 25, barH - 4, 0x0320);
    s_canvas.drawFastVLine(160, barY - 5, barH + 10, COL_ON_GREEN);

    if (hasNote) {
        float clamped = saClampf(td.cents, -50.0f, 50.0f);
        int markerX = 160 + static_cast<int>(roundf((clamped / 50.0f) * 124.0f));
        s_canvas.fillRoundRect(markerX - 4, barY - 3, 9, barH + 6, 2, noteCol);

        char hzBuf[40];
        snprintf(hzBuf, sizeof(hzBuf), "%.1f Hz   (%+.1f ct)", td.freqHz, td.cents);
        s_canvas.setTextDatum(Datum::MidCenter);
        s_canvas.setTextColor(COL_TEXT_MAIN, COL_CARD_BG);
        s_canvas.drawString(hzBuf, 160, 182, 2);
    } else {
        s_canvas.setTextDatum(Datum::MidCenter);
        s_canvas.setTextColor(COL_TEXT_MUTED, COL_CARD_BG);
        s_canvas.drawString(isQuickTuner ? "Pluck a string... (TAP FS: Exit)"
                                         : "Pluck a string... (A4 Reference)", 160, 182, 2);
    }
}

static void drawLooperView(const PedalState::RuntimeSnapshot& snap,
                           const DspEffects::LooperData& ld)
{
    uint16_t stateCol = COL_TEXT_DIM;
    const char* stateLabel = "EMPTY";
    switch (ld.state) {
        case DspEffects::LooperState::Recording: stateCol = COL_METER_RED;   stateLabel = "REC";     break;
        case DspEffects::LooperState::Playing:   stateCol = COL_ON_GREEN;    stateLabel = "PLAY";    break;
        case DspEffects::LooperState::Overdub:   stateCol = COL_METER_AMBER; stateLabel = "OVERDUB"; break;
        case DspEffects::LooperState::Stopped:   stateCol = BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_0); stateLabel = "STOPPED"; break;
        default: break;
    }

    // Top Transport Card (y=50..118)
    s_canvas.fillRoundRect(6, 50, 308, 68, 7, COL_CARD_BG);
    s_canvas.drawRoundRect(6, 50, 308, 68, 7, stateCol);

    // State badge pill
    s_canvas.fillRoundRect(14, 57, 94, 24, 5, stateCol);
    s_canvas.setTextDatum(Datum::MidCenter);
    s_canvas.setTextColor((ld.state == DspEffects::LooperState::Recording) ? COL_WHITE : COL_BLACK, stateCol);
    s_canvas.drawString(stateLabel, 61, 69, 2);

    // Loop time readout
    char timeBuf[32];
    snprintf(timeBuf, sizeof(timeBuf), "%.1fs / %.0fs", ld.loopSeconds, ld.maxSeconds > 0.0f ? ld.maxSeconds : 10.0f);
    s_canvas.setTextDatum(Datum::MidLeft);
    s_canvas.setTextColor(COL_TEXT_MAIN, COL_CARD_BG);
    s_canvas.drawString(timeBuf, 118, 69, 2);

    // Mode flags (REV / 1/2X / UNDO)
    int fx = 224;
    if (ld.reverse) {
        s_canvas.fillRoundRect(fx, 60, 28, 16, 3, BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_2));
        s_canvas.setTextDatum(Datum::MidCenter);
        s_canvas.setTextColor(COL_WHITE, BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_2));
        s_canvas.drawString("REV", fx + 14, 68, 1);
    }
    if (ld.halfSpeed) {
        s_canvas.fillRoundRect(fx + 32, 60, 26, 16, 3, BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_1));
        s_canvas.setTextDatum(Datum::MidCenter);
        s_canvas.setTextColor(COL_BLACK, BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_1));
        s_canvas.drawString("1/2", fx + 45, 68, 1);
    }
    if (ld.canUndo) {
        s_canvas.fillRoundRect(fx + 62, 60, 24, 16, 3, COL_TRACK_BG);
        s_canvas.setTextDatum(Datum::MidCenter);
        s_canvas.setTextColor(COL_TEXT_MAIN, COL_TRACK_BG);
        s_canvas.drawString("UND", fx + 74, 68, 1);
    }

    // Playhead Transport Progress Bar
    const int pbX = 14, pbY = 91, pbW = 292, pbH = 18;
    s_canvas.fillRoundRect(pbX, pbY, pbW, pbH, 4, COL_TRACK_BG);
    float prog = saClampf(ld.progress01, 0.0f, 1.0f);
    int fillW = static_cast<int>(roundf(prog * static_cast<float>(pbW - 4)));
    if (fillW > 2 && ld.state != DspEffects::LooperState::Empty) {
        s_canvas.fillRoundRect(pbX + 2, pbY + 2, fillW, pbH - 4, 3, stateCol);
        int headX = pbX + 2 + fillW;
        if (headX > pbX + pbW - 3) headX = pbX + pbW - 3;
        s_canvas.fillRect(headX - 1, pbY - 2, 3, pbH + 4, COL_WHITE);
    }

    // Compact 4-column knob cards below transport bar (y=124..202)
    DspEffects::PedalModel* pedal = PedalState::getActiveEngine();
    if (!pedal) return;

    constexpr int colPitch = 80;
    for (int k = 0; k < DspEffects::NUM_PARAM_KNOBS; k++) {
        int cardX = 2 + k * colPitch;
        int cardY = 124;
        int cardW = 76;
        int cardH = 78;
        uint8_t bank = snap.knobBank[k];
        int pIdx = static_cast<int>(bank) * DspEffects::NUM_PARAM_KNOBS + k;
        bool used = pedal->isParamUsed(pIdx);
        uint16_t acc565 = BoardConfig::rgbTo565(PedalState::getKnobCollarColor(snap, k));

        s_canvas.fillRoundRect(cardX, cardY, cardW, cardH, 5, COL_CARD_BG);
        s_canvas.drawRoundRect(cardX, cardY, cardW, cardH, 5, used ? acc565 : COL_CARD_BORDER);

        char pTag[8];
        snprintf(pTag, sizeof(pTag), "P%d B%u", k + 1, static_cast<unsigned>(bank + 1));
        s_canvas.setTextDatum(Datum::MidCenter);
        s_canvas.setTextColor(used ? acc565 : COL_TEXT_MUTED, COL_CARD_BG);
        s_canvas.drawString(pTag, cardX + cardW / 2, cardY + 11, 1);

        if (used) {
            char vStr[16];
            pedal->formatParamValue(pIdx, vStr, sizeof(vStr));
            drawFitText(vStr, cardX + cardW / 2, cardY + 38, cardW - 6, Datum::MidCenter, COL_TEXT_MAIN, COL_CARD_BG, 2, 1);
            drawFitText(pedal->effectiveParamName(pIdx), cardX + cardW / 2, cardY + 62, cardW - 6, Datum::MidCenter, COL_TEXT_DIM, COL_CARD_BG, 1, 1);
        } else {
            s_canvas.setTextDatum(Datum::MidCenter);
            s_canvas.setTextColor(COL_TEXT_MUTED, COL_CARD_BG);
            s_canvas.drawString("---", cardX + cardW / 2, cardY + 42, 2);
        }
    }
}

static void drawBottomStrip(const PedalState::RuntimeSnapshot& snap, uint32_t nowMs, bool looperActive)
{
    s_canvas.fillRect(0, 206, 320, 34, COL_HEADER_BG);
    s_canvas.drawFastHLine(0, 206, 320, COL_CARD_BORDER);

    if (snap.toastText[0] != '\0' && nowMs < snap.toastUntilMs) {
        drawFitText(snap.toastText, 160, 223, 308, Datum::MidCenter,
                    BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_1), COL_HEADER_BG, 2, 1);
        return;
    }

    if (snap.quickTunerActive) {
        drawFitText("TAP FOOTSWITCH TO EXIT", 160, 223, 310, Datum::MidCenter,
                    BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_0), COL_HEADER_BG, 2, 1);
        return;
    }

    if (looperActive) {
        drawFitText("TAP: REC/PLAY/DUB | 2x: STOP | HOLD: UNDO", 160, 223, 310, Datum::MidCenter,
                    COL_TEXT_DIM, COL_HEADER_BG, 1, 1);
        return;
    }

    float inPk  = getInputPeak();
    float outPk = getOutputPeak();
    int inPx  = static_cast<int>(fminf(1.0f, inPk * 2.2f) * 84.0f);
    int outPx = static_cast<int>(fminf(1.0f, outPk * 1.4f) * 84.0f);

    s_canvas.setTextDatum(Datum::TopLeft);
    s_canvas.setTextColor(COL_TEXT_DIM, COL_HEADER_BG);
    s_canvas.drawString("IN", 8, 212, 1);
    s_canvas.drawString("OUT", 8, 225, 1);

    s_canvas.fillRect(32, 212, 84, 7, COL_TRACK_BG);
    s_canvas.fillRect(32, 225, 84, 7, COL_TRACK_BG);
    if (inPx > 0) {
        uint16_t c = (inPx > 72) ? COL_METER_RED : ((inPx > 56) ? COL_METER_AMBER : COL_METER_GREEN);
        s_canvas.fillRect(32, 212, inPx, 7, c);
    }
    if (outPx > 0) {
        uint16_t c = (outPx > 76) ? COL_METER_RED : ((outPx > 60) ? COL_METER_AMBER : COL_METER_GREEN);
        s_canvas.fillRect(32, 225, outPx, 7, c);
    }

    char statBuf[48];
    int cpuPct = static_cast<int>(roundf(getCpuUsage() * 100.0f));
    snprintf(statBuf, sizeof(statBuf), "DSP %2d%% | %d/%d | P1-4:BNK",
             cpuPct, snap.activeSlotIdx + 1, PedalLibrary::getInstalledCount());
    drawFitText(statBuf, 312, 222, 190, Datum::MidRight, COL_TEXT_DIM, COL_HEADER_BG, 1, 1);
}

static void drawCategoryBrowser(const PedalState::RuntimeSnapshot& snap)
{
    s_canvas.fillScreen(COL_BG);

    // Header
    s_canvas.fillRect(0, 0, 320, 32, COL_HEADER_BG);
    s_canvas.drawFastHLine(0, 32, 320, BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_0));
    s_canvas.setTextDatum(Datum::MidLeft);
    s_canvas.setTextColor(COL_TEXT_MAIN, COL_HEADER_BG);
    s_canvas.drawString("PEDAL LIBRARY", 10, 16, 4);

    char capBuf[24];
    snprintf(capBuf, sizeof(capBuf), "%d / %d",
             PedalLibrary::getInstalledCount(), BoardConfig::MAX_LIBRARY_PEDALS);
    s_canvas.setTextDatum(Datum::MidRight);
    s_canvas.setTextColor(BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_0), COL_HEADER_BG);
    s_canvas.drawString(capBuf, 310, 16, 2);

    // 2 columns x 6 rows grid showing ALL 12 categories simultaneously with installed counts!
    const int catCount = DspEffects::getCategoryCount();
    for (int i = 0; i < catCount && i < 12; i++) {
        int col = i % 2;
        int row = i / 2;
        int x = 6 + col * 156;
        int y = 37 + row * 29;
        int w = 152;
        int h = 25;

        DspEffects::CategoryId cid = static_cast<DspEffects::CategoryId>(i);
        const auto& info = DspEffects::getCategoryInfo(cid);
        uint16_t c565 = BoardConfig::rgbTo565(info.color);
        int cnt = PedalLibrary::getCategoryInstalledCount(cid);
        bool selected = (i == snap.browseCatIndex);

        char cntStr[8];
        snprintf(cntStr, sizeof(cntStr), "%d", cnt);

        if (selected) {
            s_canvas.fillRoundRect(x, y, w, h, 5, c565);
            uint16_t txtCol = contrastTextFor(info.color);
            drawFitText(info.name, x + 8, y + h / 2, w - 34, Datum::MidLeft, txtCol, c565, 2, 1);
            s_canvas.setTextDatum(Datum::MidRight);
            s_canvas.setTextColor(txtCol, c565);
            s_canvas.drawString(cntStr, x + w - 7, y + h / 2, 2);
        } else {
            s_canvas.fillRoundRect(x, y, w, h, 5, COL_CARD_BG);
            s_canvas.drawRoundRect(x, y, w, h, 5, COL_CARD_BORDER);
            s_canvas.fillRect(x + 3, y + 4, 4, h - 8, c565);
            drawFitText(info.name, x + 12, y + h / 2, w - 38, Datum::MidLeft,
                        (cnt > 0) ? COL_TEXT_MAIN : COL_TEXT_MUTED, COL_CARD_BG, 2, 1);
            s_canvas.setTextDatum(Datum::MidRight);
            s_canvas.setTextColor((cnt > 0) ? c565 : COL_TEXT_MUTED, COL_CARD_BG);
            s_canvas.drawString(cntStr, x + w - 7, y + h / 2, 1);
        }
    }

    // Bottom hint
    s_canvas.fillRect(0, 214, 320, 26, COL_HEADER_BG);
    s_canvas.drawFastHLine(0, 214, 320, COL_CARD_BORDER);
    drawFitText("TURN: Category  PRESS: Open  HOLD: Settings", 160, 227, 310, Datum::MidCenter,
                COL_TEXT_DIM, COL_HEADER_BG, 1, 1);
}

static void drawPedalBrowser(const PedalState::RuntimeSnapshot& snap)
{
    s_canvas.fillScreen(COL_BG);

    const auto& catInfo = DspEffects::getCategoryInfo(snap.browseCategory);
    uint16_t cat565 = BoardConfig::rgbTo565(catInfo.color);

    int slots[BoardConfig::MAX_LIBRARY_PEDALS];
    int count = PedalLibrary::getSlotsInCategory(snap.browseCategory, slots, BoardConfig::MAX_LIBRARY_PEDALS);

    // Header
    s_canvas.fillRect(0, 0, 320, 36, COL_HEADER_BG);
    s_canvas.fillRect(0, 0, 6, 36, cat565);
    s_canvas.drawFastHLine(0, 36, 320, cat565);

    drawFitText(catInfo.name, 14, 18, 220, Datum::MidLeft, cat565, COL_HEADER_BG, 4, 2);

    char posBuf[32];
    if (count > 0) {
        snprintf(posBuf, sizeof(posBuf), "%d / %d", snap.browsePedalIndex + 1, count);
    } else {
        snprintf(posBuf, sizeof(posBuf), "EMPTY");
    }
    s_canvas.setTextDatum(Datum::MidRight);
    s_canvas.setTextColor(COL_TEXT_DIM, COL_HEADER_BG);
    s_canvas.drawString(posBuf, 310, 18, 2);

    // Scrollable 4-row pedal list (each card shows exact pedal name + brand/year + circuitTag!)
    constexpr int kVisible = 4;
    int scrollStart = 0;
    if (count > kVisible) {
        scrollStart = snap.browsePedalIndex - 1;
        if (scrollStart < 0) scrollStart = 0;
        if (scrollStart > count - kVisible) scrollStart = count - kVisible;
    }

    int cardW = (count > kVisible) ? 296 : 304;
    for (int row = 0; row < kVisible && (scrollStart + row) < count; row++) {
        int listIdx = scrollStart + row;
        int slotIdx = slots[listIdx];
        const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(slotIdx);
        if (!sl) continue;

        int x = 8;
        int y = 42 + row * 42;
        int h = 38;
        bool selected = (listIdx == snap.browsePedalIndex);
        bool isActive = (slotIdx == snap.activeSlotIdx);

        char subLine[64];
        if (sl->recipe.brand[0] && sl->recipe.year > 0 && sl->recipe.circuitTag[0]) {
            snprintf(subLine, sizeof(subLine), "%s (%u) | %s",
                     sl->recipe.brand, static_cast<unsigned>(sl->recipe.year), sl->recipe.circuitTag);
        } else if (sl->recipe.circuitTag[0]) {
            snprintf(subLine, sizeof(subLine), "%s", sl->recipe.circuitTag);
        } else {
            snprintf(subLine, sizeof(subLine), "%s", DspEffects::getEngineName(sl->recipe.engineId));
        }

        if (selected) {
            s_canvas.fillRoundRect(x, y, cardW, h, 6, cat565);
            uint16_t txtCol = contrastTextFor(catInfo.color);
            drawFitText(sl->recipe.name, x + 10, y + 12, cardW - 42, Datum::MidLeft, txtCol, cat565, 2, 1);
            drawFitText(subLine, x + 10, y + 29, cardW - 24, Datum::MidLeft, txtCol, cat565, 1, 1);
            if (isActive) {
                s_canvas.setTextDatum(Datum::MidRight);
                s_canvas.setTextColor(txtCol, cat565);
                s_canvas.drawString("*", x + cardW - 8, y + 12, 2);
            }
        } else {
            s_canvas.fillRoundRect(x, y, cardW, h, 6, COL_CARD_BG);
            s_canvas.drawRoundRect(x, y, cardW, h, 6, isActive ? cat565 : COL_CARD_BORDER);
            drawFitText(sl->recipe.name, x + 10, y + 12, cardW - 56, Datum::MidLeft, COL_TEXT_MAIN, COL_CARD_BG, 2, 1);
            drawFitText(subLine, x + 10, y + 29, cardW - 24, Datum::MidLeft, COL_TEXT_DIM, COL_CARD_BG, 1, 1);
            if (isActive) {
                s_canvas.setTextDatum(Datum::MidRight);
                s_canvas.setTextColor(cat565, COL_CARD_BG);
                s_canvas.drawString("ACTIVE", x + cardW - 8, y + 12, 1);
            }
        }
    }

    // Right-edge scrollbar when > 4 pedals in category
    if (count > kVisible) {
        const int sbX = 310, sbY = 42, sbH = 164;
        s_canvas.fillRect(sbX, sbY, 4, sbH, COL_TRACK_BG);
        int thumbH = (sbH * kVisible) / count;
        if (thumbH < 14) thumbH = 14;
        int thumbY = sbY + ((sbH - thumbH) * scrollStart) / (count - kVisible);
        s_canvas.fillRoundRect(sbX, thumbY, 4, thumbH, 2, cat565);
    }

    // Bottom hint
    s_canvas.fillRect(0, 214, 320, 26, COL_HEADER_BG);
    s_canvas.drawFastHLine(0, 214, 320, COL_CARD_BORDER);
    drawFitText("TURN: Browse  PRESS: Load  HOLD: Settings", 160, 227, 310, Datum::MidCenter,
                COL_TEXT_DIM, COL_HEADER_BG, 1, 1);
}

static void drawSettingsScreen(const PedalState::RuntimeSnapshot& snap, uint32_t nowMs)
{
    s_canvas.fillScreen(COL_BG);

    const int totalItems = static_cast<int>(PedalState::SettingItem::Count); // 15
    uint16_t cyan = BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_0);
    s_canvas.fillRect(0, 0, 320, 34, COL_HEADER_BG);
    s_canvas.fillRect(0, 0, 6, 34, cyan);
    s_canvas.drawFastHLine(0, 34, 320, cyan);

    s_canvas.setTextDatum(Datum::MidLeft);
    s_canvas.setTextColor(COL_TEXT_MAIN, COL_HEADER_BG);
    s_canvas.drawString("SYSTEM SETTINGS", 14, 17, 4);

    char posBuf[16];
    snprintf(posBuf, sizeof(posBuf), "%d/%d", snap.settingsIndex + 1, totalItems);
    s_canvas.setTextDatum(Datum::MidRight);
    s_canvas.setTextColor(cyan, COL_HEADER_BG);
    s_canvas.drawString(posBuf, 310, 17, 2);

    static const char* kLabels[15] = {
        "Input Headroom Pad",
        "Delay/Rev Trails",
        "Quick Tuner Trig",
        "FS Hold Time",
        "FS Double-Tap Win",
        "Tuner Audio Out",
        "Tuner Ref A4",
        "FS Tap Tempo",
        "Remember Last Set",
        "LCD Brightness",
        "LED Brightness",
        "Pedal LED Color",
        "Global LED Overr.",
        "Save As Default",
        "Reset Active Pedal"
    };
    static const char* kPadNames[5] = {
        "0: HOT ACTIVE",
        "1: HUMBUCKER",
        "2: SINGLE-COIL",
        "3: VINTAGE LOW",
        "4: MAX GAIN"
    };
    static const char* kTunerTrigNames[3] = {
        "HOLD", "2xTAP", "OFF"
    };
    static const char* kPresetNames[8] = {
        "AUTO", "CYAN", "RED", "EMERALD", "AMBER", "MAGENTA", "VIOLET", "WHITE"
    };
    static const BoardConfig::RgbColor kPresetSwatch[8] = {
        { 140, 160, 180 }, {   0, 229, 255 }, { 255,  28,  28 }, {  30, 255, 100 },
        { 255, 170,   0 }, { 255,   0, 200 }, { 150,  50, 255 }, { 255, 255, 255 }
    };
    static const char* kPedalColNames[9] = {
        "DEFAULT", "CYAN", "RED", "EMERALD", "AMBER", "MAGENTA", "VIOLET", "GOLD", "WHITE"
    };
    static const BoardConfig::RgbColor kPedalColRgb[9] = {
        {   0,   0,   0 }, {   0, 229, 255 }, { 255,  28,  28 }, {  30, 255, 100 },
        { 255, 170,   0 }, { 255,   0, 200 }, { 150,  50, 255 }, { 255, 215,   0 },
        { 255, 255, 255 }
    };

    // Crisp 6-row scrolling viewport with right-edge scrollbar
    constexpr int kVisible = 6;
    int scrollStart = snap.settingsIndex - 2;
    if (scrollStart < 0) scrollStart = 0;
    if (scrollStart > totalItems - kVisible) scrollStart = totalItems - kVisible;

    const int x = 8;
    const int w = 296;
    const int h = 24;

    for (int row = 0; row < kVisible && (scrollStart + row) < totalItems; row++) {
        int i = scrollStart + row;
        int y = 40 + row * 28;
        bool sel = (i == snap.settingsIndex);

        uint16_t bgCol  = sel ? cyan : COL_CARD_BG;
        uint16_t txtCol = sel ? COL_BLACK : COL_TEXT_MAIN;
        uint16_t valCol = sel ? COL_BLACK : cyan;

        s_canvas.fillRoundRect(x, y, w, h, 5, bgCol);
        if (!sel) {
            s_canvas.drawRoundRect(x, y, w, h, 5, COL_CARD_BORDER);
        }

        drawFitText(kLabels[i], x + 10, y + h / 2, 162, Datum::MidLeft, txtCol, bgCol, 2, 1);

        char valBuf[28] = {};
        switch (static_cast<PedalState::SettingItem>(i)) {
            case PedalState::SettingItem::InputPad: {
                int rng = getOptimizedRange();
                if (rng < 0) rng = 0;
                if (rng > 4) rng = 4;
                snprintf(valBuf, sizeof(valBuf), "%s", kPadNames[rng]);
                break;
            }
            case PedalState::SettingItem::TrailsEnable:
                snprintf(valBuf, sizeof(valBuf), "%s", snap.globalTrailsEnabled ? "ON" : "OFF");
                break;
            case PedalState::SettingItem::TunerTrigger: {
                uint8_t t = static_cast<uint8_t>(snap.tunerTrigger);
                if (t > 2) t = 0;
                snprintf(valBuf, sizeof(valBuf), "%s", kTunerTrigNames[t]);
                break;
            }
            case PedalState::SettingItem::HoldMs:
                snprintf(valBuf, sizeof(valBuf), "%u ms", static_cast<unsigned>(snap.holdTimeMs));
                break;
            case PedalState::SettingItem::DoubleTapMs:
                snprintf(valBuf, sizeof(valBuf), "%u ms", static_cast<unsigned>(snap.doubleTapWindowMs));
                break;
            case PedalState::SettingItem::TunerMute:
                snprintf(valBuf, sizeof(valBuf), "%s", snap.tunerMuteOutput ? "MUTE" : "THRU");
                break;
            case PedalState::SettingItem::TunerRefHz:
                snprintf(valBuf, sizeof(valBuf), "%u Hz", static_cast<unsigned>(snap.tunerRefHz));
                break;
            case PedalState::SettingItem::TapTempoEnable:
                snprintf(valBuf, sizeof(valBuf), "%s", snap.tapTempoEnabled ? "ON" : "OFF");
                break;
            case PedalState::SettingItem::RememberLast:
                snprintf(valBuf, sizeof(valBuf), "%s", snap.rememberLastParams ? "ON" : "OFF");
                break;
            case PedalState::SettingItem::LcdBrightness:
                snprintf(valBuf, sizeof(valBuf), "%u%%", static_cast<unsigned>((snap.lcdBrightness * 100u) / 255u));
                break;
            case PedalState::SettingItem::LedBrightness:
                snprintf(valBuf, sizeof(valBuf), "%u%%", static_cast<unsigned>((snap.ledBrightness * 100u) / 255u));
                break;
            case PedalState::SettingItem::PedalLedColor: {
                const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(snap.activeSlotIdx);
                BoardConfig::RgbColor lc = sl ? sl->recipe.ledColor : BoardConfig::COLOR_BLACK;
                const char* cname = "CUSTOM";
                for (int c = 0; c < 9; c++) {
                    if (lc.r == kPedalColRgb[c].r && lc.g == kPedalColRgb[c].g && lc.b == kPedalColRgb[c].b) {
                        cname = kPedalColNames[c];
                        break;
                    }
                }
                snprintf(valBuf, sizeof(valBuf), "%s", cname);
                BoardConfig::RgbColor sw = lc;
                if (sw.r == 0 && sw.g == 0 && sw.b == 0 && sl) {
                    sw = DspEffects::getCategoryInfo(sl->recipe.category).color;
                }
                uint16_t sw565 = BoardConfig::rgbTo565(sw);
                s_canvas.fillRoundRect(x + w - 88, y + 5, 14, 14, 3, sw565);
                s_canvas.drawRoundRect(x + w - 88, y + 5, 14, 14, 3, sel ? COL_BLACK : COL_WHITE);
                break;
            }
            case PedalState::SettingItem::GlobalLedOvr: {
                uint8_t p = (snap.ledColorPreset < 8) ? snap.ledColorPreset : 0;
                snprintf(valBuf, sizeof(valBuf), "%s", kPresetNames[p]);
                uint16_t sw565 = BoardConfig::rgbTo565(kPresetSwatch[p]);
                s_canvas.fillRoundRect(x + w - 88, y + 5, 14, 14, 3, sw565);
                s_canvas.drawRoundRect(x + w - 88, y + 5, 14, 14, 3, sel ? COL_BLACK : COL_WHITE);
                break;
            }
            case PedalState::SettingItem::SaveAsDefault:
                snprintf(valBuf, sizeof(valBuf), "[PRESS MAIN]");
                break;
            case PedalState::SettingItem::ResetPedal:
                snprintf(valBuf, sizeof(valBuf), "[PRESS MAIN]");
                break;
            default:
                break;
        }
        drawFitText(valBuf, x + w - 8, y + h / 2, 114, Datum::MidRight, valCol, bgCol, 2, 1);
    }

    // Right-edge scrollbar
    if (totalItems > kVisible) {
        const int sbX = 310, sbY = 40, sbH = 165;
        s_canvas.fillRect(sbX, sbY, 4, sbH, COL_TRACK_BG);
        int thumbH = (sbH * kVisible) / totalItems;
        if (thumbH < 16) thumbH = 16;
        int thumbY = sbY + ((sbH - thumbH) * scrollStart) / (totalItems - kVisible);
        s_canvas.fillRoundRect(sbX, thumbY, 4, thumbH, 2, cyan);
    }

    // Bottom hint (or toast notification!)
    s_canvas.fillRect(0, 214, 320, 26, COL_HEADER_BG);
    s_canvas.drawFastHLine(0, 214, 320, COL_CARD_BORDER);
    if (snap.toastText[0] != '\0' && nowMs < snap.toastUntilMs) {
        drawFitText(snap.toastText, 160, 227, 308, Datum::MidCenter,
                    BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_1), COL_HEADER_BG, 2, 1);
    } else {
        drawFitText("MAIN: Scroll/Set  P1-4: Adj  HOLD: Exit", 160, 227, 310, Datum::MidCenter,
                    COL_TEXT_DIM, COL_HEADER_BG, 1, 1);
    }
}

static void renderFullPlayScreen(const PedalState::RuntimeSnapshot& snap, uint32_t nowMs)
{
    s_canvas.fillScreen(COL_BG);
    drawHeaderBar(snap);

    DspEffects::PedalModel* pedal = PedalState::getActiveEngine();
    DspEffects::TunerData td  = {};
    DspEffects::LooperData ld = {};
    bool tunerLive  = (snap.quickTunerActive && pedal && pedal->getTunerData(td)) ||
                      (pedal && pedal->getTunerData(td));
    bool looperLive = (!tunerLive && pedal && pedal->getLooperData(ld));

    if (tunerLive) {
        drawTunerView(td, snap.quickTunerActive);
    } else if (looperLive) {
        drawLooperView(snap, ld);
    } else {
        for (int k = 0; k < DspEffects::NUM_PARAM_KNOBS; k++) {
            drawKnobCard(snap, k, nowMs);
        }
    }
    drawBottomStrip(snap, nowMs, looperLive);
}

void drawBootSplashNow()
{
    s_canvas.fillScreen(COL_BG);
    uint16_t cyan = BoardConfig::rgbTo565(BoardConfig::COLOR_BANK_0);
    uint16_t red  = BoardConfig::rgbTo565(DspEffects::getCategoryInfo(DspEffects::CategoryId::Distortion).color);

    s_canvas.drawRoundRect(14, 20, 292, 200, 12, cyan);
    s_canvas.setTextDatum(Datum::MidCenter);
    s_canvas.setTextColor(COL_TEXT_MAIN, COL_BG);
    s_canvas.drawString("SCENTLESS", 160, 74, 4);
    s_canvas.setTextColor(red, COL_BG);
    s_canvas.drawString("APPRENTICE", 160, 110, 4);
    s_canvas.setTextColor(COL_TEXT_DIM, COL_BG);
    s_canvas.drawString("24-BIT WHITE-BOX DSP ENGINE", 160, 148, 2);

    char ver[48];
    snprintf(ver, sizeof(ver), "FW v%s | %d PEDALS READY",
             BoardConfig::FW_VERSION, PedalLibrary::getInstalledCount());
    s_canvas.setTextColor(cyan, COL_BG);
    s_canvas.drawString(ver, 160, 182, 2);
}

void renderFrameNow(uint32_t nowMs)
{
    if (nowMs == 0) nowMs = millis();
    PedalState::RuntimeSnapshot snap;
    PedalState::getSnapshot(snap);

    switch (snap.uiMode) {
        case PedalState::UiMode::BrowseCat:
            drawCategoryBrowser(snap);
            break;
        case PedalState::UiMode::BrowsePedal:
            drawPedalBrowser(snap);
            break;
        case PedalState::UiMode::Settings:
            drawSettingsScreen(snap, nowMs);
            break;
        case PedalState::UiMode::Play:
        default:
            renderFullPlayScreen(snap, nowMs);
            break;
    }
}

#ifndef SIM_HOST
static void ui_display_task(void* arg)
{
    (void)arg;
    uint32_t lastRev = 0xFFFFFFFFu;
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

        DspEffects::PedalModel* pedal = PedalState::getActiveEngine();
        DspEffects::TunerData td = {};
        DspEffects::LooperData ld = {};
        bool tunerLive  = (snap.uiMode == PedalState::UiMode::Play && pedal && pedal->getTunerData(td));
        bool looperLive = (snap.uiMode == PedalState::UiMode::Play && !tunerLive && pedal && pedal->getLooperData(ld));

        bool needFull = (snap.uiRevision != lastRev) ||
                        (snap.uiMode != lastMode) ||
                        (highlightNow != lastHighlight) ||
                        (toastNow != lastToast);

        if (needFull) {
            lastRev       = snap.uiRevision;
            lastMode      = snap.uiMode;
            lastHighlight = highlightNow;
            lastToast     = toastNow;
            renderFrameNow(nowMs);
            lastMeterMs = nowMs;
        } else if (snap.uiMode == PedalState::UiMode::Play && (nowMs - lastMeterMs) >= 80u) {
            lastMeterMs = nowMs;
            if (tunerLive) {
                drawTunerView(td, snap.quickTunerActive);
            } else if (looperLive) {
                drawLooperView(snap, ld);
            }
            drawBottomStrip(snap, nowMs, looperLive);
        }

        ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(50));
    }
}

bool begin()
{
    ledcSetup(BoardConfig::LCD_BL_LEDC_CH, BoardConfig::LCD_BL_PWM_FREQ, BoardConfig::LCD_BL_PWM_BITS);
    ledcAttachPin(BoardConfig::PIN_LCD_BL, BoardConfig::LCD_BL_LEDC_CH);
    ledcWrite(BoardConfig::LCD_BL_LEDC_CH, 0);

    s_tft.init();
    s_tft.setRotation(LCD_ROTATION_LANDSCAPE);
    s_tft.fillScreen(COL_BG);

    drawBootSplashNow();
    setBacklight(BoardConfig::LCD_BL_DEFAULT);
    delay(450);

    xTaskCreatePinnedToCore(
        ui_display_task,
        "ui_display",
        6144,
        nullptr,
        BoardConfig::PRIO_DISPLAY_UI,
        &s_uiTaskHandle,
        BoardConfig::CORE_UI
    );
    return true;
}

void setBacklight(uint8_t level)
{
    s_backlight = level;
    ledcWrite(BoardConfig::LCD_BL_LEDC_CH, level);
}

void requestRedraw()
{
    if (s_uiTaskHandle != nullptr) {
        xTaskNotifyGive(s_uiTaskHandle);
    }
}

const uint16_t* getFramebuffer() { return nullptr; }
bool saveFramebufferPpm(const char* path) { (void)path; return false; }

#else // SIM_HOST

bool begin()
{
    s_backlight = BoardConfig::LCD_BL_DEFAULT;
    s_canvas.fillScreen(COL_BG);
    drawBootSplashNow();
    return true;
}

void setBacklight(uint8_t level)
{
    s_backlight = level;
}

void requestRedraw()
{
    renderFrameNow(millis());
}

const uint16_t* getFramebuffer()
{
    return s_framebuffer;
}

bool saveFramebufferPpm(const char* path)
{
    if (!path || !path[0]) return false;
    FILE* fp = fopen(path, "wb");
    if (!fp) return false;
    fprintf(fp, "P6\n%d %d\n255\n", BoardConfig::LCD_WIDTH, BoardConfig::LCD_HEIGHT);
    uint8_t rgb[3];
    for (int i = 0; i < BoardConfig::LCD_WIDTH * BoardConfig::LCD_HEIGHT; i++) {
        uint16_t px = s_framebuffer[i];
        rgb[0] = static_cast<uint8_t>(((px >> 11) & 0x1Fu) * 255u / 31u);
        rgb[1] = static_cast<uint8_t>(((px >> 5)  & 0x3Fu) * 255u / 63u);
        rgb[2] = static_cast<uint8_t>(( px        & 0x1Fu) * 255u / 31u);
        fwrite(rgb, 1, 3, fp);
    }
    fclose(fp);
    return true;
}

#endif // SIM_HOST

uint8_t getBacklight()
{
    return s_backlight;
}

} // namespace HwDisplay
