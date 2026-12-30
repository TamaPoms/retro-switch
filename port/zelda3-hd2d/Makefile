# Zelda 3 HD-2D (github.com/promptnpray/zelda-a-link-to-the-past-3d-remaster) for the Switch 2: libounce and OunceVK's OpenGL
# (Zink over its Vulkan), devkitPro's switch-sdl2. Run from the game's source folder: make -f <this file> (build_ci.sh does it).
ifeq ($(strip $(DEVKITPRO)),)
$(error "Please set DEVKITPRO in your environment. export DEVKITPRO=<path to>/devkitpro")
endif
TOPDIR ?= $(CURDIR)
include $(DEVKITPRO)/libounce/switch2_rules

TARGET      := zelda3-hd2d
BUILD       := build-switch2
SOURCES     := src snes hd2d third_party/gl_core third_party/opus-1.3.1-stripped
INCLUDES    := .
APP_TITLE   := Zelda 3 HD-2D
APP_AUTHOR  := snesrev, promptnpray; Switch 2: Retro Switch
APP_VERSION ?= 1.0
ICON        := $(TOPDIR)/src/platform/switch/icon.jpg

ARCH     := $(SWITCH2_CPU) -mtp=soft -fPIE
CFLAGS   := -g0 -O2 -ffunction-sections -fdata-sections -Wno-parentheses $(ARCH) $(DEFINES) \
            -DSYSTEM_VOLUME_MIXER_AVAILABLE=0 -DSTBI_NO_THREAD_LOCALS $(shell $(PREFIX)pkg-config --cflags sdl2 2>/dev/null || sdl2-config --cflags)
CFLAGS   += $(INCLUDE)
CXXFLAGS := $(CFLAGS) -std=gnu++17 -fno-rtti
CFLAGS   += -std=gnu11
ASFLAGS  := $(ARCH)
LDFLAGS  = -specs=$(LIBNX)/switch.specs $(ARCH) -Wl,--gc-sections -Wl,-Map,$(notdir $*.map)
LIBS     := $(shell $(PREFIX)pkg-config --libs sdl2) -lEGL -lglapi -ldrm_nouveau -lnx -lm
LIBDIRS  := $(PORTLIBS) $(LIBNX)

ifneq ($(BUILD),$(notdir $(CURDIR)))
export OUTPUT   := $(CURDIR)/$(TARGET)
export TOPDIR   := $(CURDIR)
export VPATH    := $(foreach dir,$(SOURCES),$(CURDIR)/$(dir))
export DEPSDIR  := $(CURDIR)/$(BUILD)
CFILES          := $(foreach dir,src snes hd2d,$(notdir $(wildcard $(dir)/*.c))) gl_core_3_1.c opus_decoder_amalgam.c
CPPFILES        := $(notdir $(wildcard hd2d/*.cpp))
export LD       := $(CXX)
export OFILES   := $(CPPFILES:.cpp=.o) $(CFILES:.c=.o)
export INCLUDE  := $(foreach dir,$(INCLUDES),-I$(CURDIR)/$(dir)) $(foreach dir,$(LIBDIRS),-I$(dir)/include) -I$(CURDIR)/$(BUILD)
export LIBPATHS := $(foreach dir,$(LIBDIRS),-L$(dir)/lib)
export APP_ICON := $(ICON)
export NROFLAGS += --icon=$(APP_ICON) --nacp=$(CURDIR)/$(TARGET).nacp
.PHONY: $(BUILD) clean all
all: $(BUILD)
$(BUILD):
	@[ -d $@ ] || mkdir -p $@
	@$(MAKE) --no-print-directory -C $(BUILD) -f $(abspath $(firstword $(MAKEFILE_LIST)))
clean:
	@rm -fr $(BUILD) $(TARGET).nro $(TARGET).nacp $(TARGET).elf
else
DEPENDS := $(OFILES:.o=.d)
all: $(OUTPUT).nro
$(OUTPUT).nro: $(OUTPUT).elf $(OUTPUT).nacp
$(OUTPUT).elf: $(OFILES)
-include $(DEPENDS)
endif
