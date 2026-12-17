// Generic Apollo3 board support for MeshCore (APOLLO3_PLATFORM): what every Apollo3 board shares:
// reset reason, reboot and idle sleep.
// Board variants derive from this and add their pins, battery reading and LEDs.
#pragma once

#include <MeshCore.h>
#include <Arduino.h>
#include <helpers/KeyValueStore.h>
#include "am_mcu_apollo.h"
#include "Apollo3Sleep.h"

class Apollo3Board : public mesh::MainBoard {
protected:
  uint8_t startup_reason = BD_STARTUP_NORMAL;
  uint32_t reset_status = 0;   // raw RSTGEN STAT bits, for getResetReason()

public:
  virtual void begin() {
    am_hal_reset_status_t rs;
    if (am_hal_reset_status_get(&rs) == AM_HAL_STATUS_SUCCESS) reset_status = rs.eStatus;
    am_hal_reset_control(AM_HAL_RESET_CONTROL_STATUSCLEAR, 0);
    startup_reason = BD_STARTUP_NORMAL;
    apollo3::installIdleHook();   // blocked threads now sleep (WFI) instead of spinning
  }

  void attachDynamicPrefs(KeyValueStore* prefs) { (void)prefs; }   // no board-specific prefs yet

  uint8_t getStartupReason() const override { return startup_reason; }
  uint32_t getResetReason() const override { return reset_status; }

  void reboot() override {
    am_hal_reset_control(AM_HAL_RESET_CONTROL_SWPOI, 0);
    while (true) {}
  }

  // Called by MeshCore's loop when the mesh has no pending work. Sleeps until the radio raises DIO1, the
  // serial port or BLE link has input, or the time is up: secs, or APOLLO3_IDLE_SLEEP_MS for 0 (the
  // nRF52-style "sleep until something happens" call). See Apollo3Sleep.h.
  void sleep(uint32_t secs) override {
    apollo3::idleSleep(secs ? secs * 1000 : APOLLO3_IDLE_SLEEP_MS);
  }

  bool startOTAUpdate(const char* id, char reply[]) override { (void)id; (void)reply; return false; }
};
