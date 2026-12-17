// LittleFS on the Apollo3's internal flash, for MeshCore (APOLLO3_PLATFORM).
// Same interface as the nRF52 and STM32 InternalFS, so MeshCore's DataStore and IdentityStore use it unchanged.
// The LittleFS core and the Adafruit_LittleFS wrapper are MeshCore's own copy in arch/stm32 (platform-independent).
#pragma once

#include "Adafruit_LittleFS.h"

// Flash map (SparkFun Apollo3 core 2.x, SVL bootloader):
//   0x00000000-0x0000FFFF  bootloader
//   0x00010000-0x000DFFFF  application (832 KB; the build checks the image fits)
//   0x000E0000-0x000FDFFF  this filesystem (15 x 8 KB pages = 120 KB)
//   0x000FE000-0x000FFFFF  the core's EEPROM emulation page (left alone)
#ifndef APOLLO3_LFS_BASE
  #define APOLLO3_LFS_BASE   0x000E0000UL
#endif
#ifndef APOLLO3_LFS_PAGES
  #define APOLLO3_LFS_PAGES  15
#endif
#define APOLLO3_LFS_PAGE_SIZE (8 * 1024)   // AM_HAL_FLASH_PAGE_SIZE: the erase unit

class InternalFileSystem : public Adafruit_LittleFS {
public:
  InternalFileSystem(void);
  // Mounts; if that fails (first boot, or corrupt), formats and mounts again.
  bool begin(void);
};

extern InternalFileSystem InternalFS;
