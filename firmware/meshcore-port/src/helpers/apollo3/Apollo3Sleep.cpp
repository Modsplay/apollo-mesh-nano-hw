// Idle sleep for MeshCore on the Apollo3: see Apollo3Sleep.h.
#include <Arduino.h>
#include "mbed.h"
#include "am_mcu_apollo.h"
#include "Apollo3Sleep.h"

namespace apollo3 {

static bool (*wake_checks[4])() = {nullptr, nullptr, nullptr, nullptr};

static void idleHook() {
  // Runs in the RTOS idle thread, i.e. whenever every thread is blocked. am_hal_sysctrl_sleep() masks
  // interrupts around WFI, so an interrupt that arrives just before can't be missed: it ends the WFI at once.
  am_hal_sysctrl_sleep(AM_HAL_SYSCTRL_SLEEP_NORMAL);
}

void installIdleHook() {
  rtos::Kernel::attach_idle_hook(idleHook);
}

void addWakeCheck(bool (*check)()) {
  for (auto& c : wake_checks) {
    if (c == check) return;
    if (c == nullptr) { c = check; return; }
  }
}

bool wakePending() {
#ifdef P_LORA_DIO_1
  // DIO1 stays high until RadioLib clears the SX1262's IRQ status, so a level check can't miss it. Read the
  // pad register directly: digitalRead() would reconfigure the pin RadioLib's interrupt is attached to.
  uint32_t dio1 = 0;
  am_hal_gpio_state_read(P_LORA_DIO_1, AM_HAL_GPIO_INPUT_READ, &dio1);
  if (dio1) return true;
#endif
  if (Serial.available() > 0) return true;
  for (auto c : wake_checks) {
    if (c && c()) return true;
  }
  return false;
}

void idleSleep(uint32_t max_ms) {
  uint32_t start = millis();
  while (!wakePending() && (uint32_t)(millis() - start) < max_ms) {
    rtos::ThisThread::sleep_for(rtos::Kernel::Clock::duration_u32(1));
  }
}

}
