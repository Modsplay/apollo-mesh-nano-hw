// Host stand-in for <ArduinoBLE.h>: btct.cpp restarts BLE if the controller's AES fails.
#pragma once
struct HostBLE { void end() {} int begin() { return 1; } };
extern HostBLE BLE;
inline void delay(unsigned long) {}
