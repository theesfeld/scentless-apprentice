# ============================================================================
# Scentless Apprentice V3 — Native x86_64 Audio DSP Lab & HIL Simulator Makefile
# Compiles the EXACT production C++ firmware sources with -DSIM_HOST=1 -O2
# ============================================================================

CXX      := g++
CXXFLAGS := -std=c++17 -O2 -Wall -Wextra -DSIM_HOST=1 -pthread \
            -I../firmware/include \
            -I../firmware/lib/blackstomp/src \
            -I.
LDFLAGS  := -lm -pthread

FW_DIR   := ../firmware
OUT_DIR  := output
BUILD_DIR:= build
PYTHON   := /tmp/cadenv/bin/python3

# Exact production DSP + Library + Blackstomp utility sources (ZERO forked logic!)
DSP_SRCS := \
	$(FW_DIR)/lib/blackstomp/src/effectmodule.cpp \
	$(FW_DIR)/lib/blackstomp/src/bsdsp.cpp \
	$(FW_DIR)/src/dsp/dsp_primitives.cpp \
	$(FW_DIR)/src/dsp/dsp_registry.cpp \
	$(FW_DIR)/src/dsp/dsp_drive.cpp \
	$(FW_DIR)/src/dsp/dsp_dist_fuzz.cpp \
	$(FW_DIR)/src/dsp/dsp_amp_dyn_filter.cpp \
	$(FW_DIR)/src/dsp/dsp_modulation.cpp \
	$(FW_DIR)/src/dsp/dsp_time_pitch_util.cpp \
	$(FW_DIR)/src/pedal_library.cpp \
	sim_mocks.cpp

# Full production UI + Encoders + RGB + Display + NVS + Serial CLI + PedalState
HIL_EXTRA_SRCS := \
	$(FW_DIR)/src/main.cpp \
	$(FW_DIR)/src/hw_encoders.cpp \
	$(FW_DIR)/src/hw_rgb.cpp \
	$(FW_DIR)/src/hw_display.cpp \
	$(FW_DIR)/src/storage_nvs.cpp \
	$(FW_DIR)/src/serial_cli.cpp

AUDIO_LAB_BIN := $(BUILD_DIR)/sa_audio_lab
HIL_PEDAL_BIN := $(BUILD_DIR)/sa_hil_pedal

.PHONY: all clean run test

all: $(AUDIO_LAB_BIN) $(HIL_PEDAL_BIN)

$(BUILD_DIR):
	@mkdir -p $(BUILD_DIR)

$(AUDIO_LAB_BIN): $(DSP_SRCS) sim_audio_lab.cpp sim_mocks.h | $(BUILD_DIR)
	$(CXX) $(CXXFLAGS) $(DSP_SRCS) sim_audio_lab.cpp -o $@ $(LDFLAGS)

$(HIL_PEDAL_BIN): $(DSP_SRCS) $(HIL_EXTRA_SRCS) sim_hil_pedal.cpp sim_mocks.h | $(BUILD_DIR)
	$(CXX) $(CXXFLAGS) $(DSP_SRCS) $(HIL_EXTRA_SRCS) sim_hil_pedal.cpp -o $@ $(LDFLAGS)

run: all
	@mkdir -p $(OUT_DIR)
	./$(AUDIO_LAB_BIN) $(FW_DIR)/data/pedals $(OUT_DIR)
	./$(HIL_PEDAL_BIN) $(FW_DIR)/data/pedals $(OUT_DIR)
	$(PYTHON) analyze_audio.py $(OUT_DIR)

test: run

clean:
	rm -rf $(BUILD_DIR) $(OUT_DIR)
