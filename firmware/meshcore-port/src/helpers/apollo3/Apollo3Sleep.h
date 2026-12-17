// Idle sleep for MeshCore on the Apollo3 (APOLLO3_PLATFORM).
//
// The SparkFun core's mbed-os is built without DEVICE_SLEEP or MBED_TICKLESS. Its RTOS idle thread therefore
// spins, and Arduino's loop() never blocks, so the CPU never sleeps. This module changes both:
//  - installIdleHook() makes the RTOS idle thread run WFI (Apollo3 "normal" sleep: the core clock is gated,
//    and any interrupt wakes it, the 1 kHz RTOS tick at the latest). Every blocking wait now sleeps, including
//    delay(), the BLE thread's waits and the waits below.
//  - idleSleep() blocks the main thread in 1 ms RTOS sleeps until there's something to do: the SX1262 raised
//    DIO1 (packet received, transmit done), the serial port has input, a registered check fires (the BLE
//    link has data), or the time runs out.
//
// Deep sleep is not used: in deep sleep the Cortex-M4 SysTick (the RTOS tick on this core) stops, so the RTOS
// clock would stall. That needs the core rebuilt with MBED_TICKLESS on the STIMER; see the port README.
#pragma once

#include <stdint.h>

namespace apollo3 {

// Default upper bound for MainBoard::sleep(0) ("sleep until something happens"), in ms. MeshCore's timers
// (adverts, retries, ACK timeouts) are polled from loop(), so they run at most this late.
#ifndef APOLLO3_IDLE_SLEEP_MS
  #define APOLLO3_IDLE_SLEEP_MS 10
#endif

void installIdleHook();                 // once, from board.begin()
void addWakeCheck(bool (*check)());     // e.g. "BLE has data"; up to 4, called every ms while asleep
bool wakePending();                     // DIO1 high, serial input, or a wake check
void idleSleep(uint32_t max_ms);        // returns as soon as wakePending(), or after max_ms

}
