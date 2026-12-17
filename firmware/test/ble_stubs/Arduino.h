// Host stand-in for <Arduino.h>: just enough for ArduinoBLE's btct.cpp (test_ble_passkey only).
#pragma once
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint8_t byte;
#define HEX 16
struct HostSerial {
  void print(const char* s) { fputs(s, stdout); }
  void print(char c) { putchar(c); }
  void print(int v, int base = 10) { printf(base == HEX ? "%x" : "%d", v); }
  void println(const char* s = "") { puts(s); }
  void println(int v, int base = 10) { print(v, base); putchar('\n'); }
};
extern HostSerial Serial;
