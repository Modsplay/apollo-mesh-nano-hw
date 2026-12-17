// LittleFS block device on the Apollo3's internal flash. See InternalFileSystem.h for the flash map.
// Uses the AmbiqSuite flash helpers (am_hal_flash_*), which run from the boot ROM, so they are safe
// to call while executing from flash.
#include <Arduino.h>
#include <string.h>
#include "InternalFileSystem.h"
#include "am_mcu_apollo.h"

static_assert(APOLLO3_LFS_PAGE_SIZE == AM_HAL_FLASH_PAGE_SIZE, "flash page size mismatch");
static_assert(APOLLO3_LFS_BASE % AM_HAL_FLASH_PAGE_SIZE == 0, "filesystem must start on a page boundary");
static_assert(APOLLO3_LFS_BASE + APOLLO3_LFS_PAGES * APOLLO3_LFS_PAGE_SIZE <= 0x000FE000UL,
              "filesystem overlaps the EEPROM page or runs past the end of flash");

#define LFS_RW_SIZE 256   // read/program granularity (a multiple of the 4-byte flash word)

static inline uint32_t blockAddr(lfs_block_t block, lfs_off_t off) {
  return APOLLO3_LFS_BASE + block * APOLLO3_LFS_PAGE_SIZE + off;
}

static int _flash_read(const struct lfs_config* c, lfs_block_t block, lfs_off_t off, void* buffer, lfs_size_t size) {
  (void)c;
  if (!buffer || !size || block >= APOLLO3_LFS_PAGES) return LFS_ERR_INVAL;
  memcpy(buffer, (const void*)blockAddr(block, off), size);   // flash is memory-mapped
  return LFS_ERR_OK;
}

static int _flash_prog(const struct lfs_config* c, lfs_block_t block, lfs_off_t off, const void* buffer, lfs_size_t size) {
  (void)c;
  if (!buffer || !size || block >= APOLLO3_LFS_PAGES || (off | size) % 4) return LFS_ERR_INVAL;
  static uint32_t words[LFS_RW_SIZE / 4];   // the ROM helper needs a word-aligned source
  uint32_t dst = blockAddr(block, off);
  const uint8_t* src = (const uint8_t*)buffer;
  while (size) {
    lfs_size_t n = size < sizeof(words) ? size : sizeof(words);
    memcpy(words, src, n);
    if (am_hal_flash_program_main(AM_HAL_FLASH_PROGRAM_KEY, words, (uint32_t*)dst, n / 4) != 0) return LFS_ERR_IO;
    dst += n; src += n; size -= n;
  }
  return LFS_ERR_OK;
}

static int _flash_erase(const struct lfs_config* c, lfs_block_t block) {
  (void)c;
  if (block >= APOLLO3_LFS_PAGES) return LFS_ERR_INVAL;
  uint32_t addr = blockAddr(block, 0);
  int rc = am_hal_flash_page_erase(AM_HAL_FLASH_PROGRAM_KEY, AM_HAL_FLASH_ADDR2INST(addr), AM_HAL_FLASH_ADDR2PAGE(addr));
  return rc == 0 ? LFS_ERR_OK : LFS_ERR_IO;
}

static int _flash_sync(const struct lfs_config* c) { (void)c; return LFS_ERR_OK; }

static struct lfs_config _InternalFSConfig = {
  .context = NULL,
  .read = _flash_read,
  .prog = _flash_prog,
  .erase = _flash_erase,
  .sync = _flash_sync,
  .read_size = LFS_RW_SIZE,
  .prog_size = LFS_RW_SIZE,
  .block_size = APOLLO3_LFS_PAGE_SIZE,
  .block_count = APOLLO3_LFS_PAGES,
  .lookahead = 32,   // blocks; littlefs v1 needs a multiple of 32
  .read_buffer = NULL,
  .prog_buffer = NULL,
  .lookahead_buffer = NULL,
  .file_buffer = NULL,
};

InternalFileSystem InternalFS;

InternalFileSystem::InternalFileSystem(void) : Adafruit_LittleFS(&_InternalFSConfig) {}

bool InternalFileSystem::begin(void) {
#ifdef FORMAT_FS
  const bool force_format = true;
#else
  const bool force_format = false;
#endif
  if (force_format || !Adafruit_LittleFS::begin()) {
    this->format();
    if (!Adafruit_LittleFS::begin()) return false;
  }
  return true;
}
