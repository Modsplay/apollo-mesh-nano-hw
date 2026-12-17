// MeshCore board support for Apollo Mesh Nano (RAK11720: Apollo3 Blue + SX1262).
// Pins come from board_pins.h and battery maths from battery.h, both shared with the bring-up sketch
// (build.sh puts their folders on the include path; tools/check_pinmap.py checks them against the schematic).
#pragma once

#include <Arduino.h>
#include <helpers/apollo3/Apollo3Board.h>
#include "board_pins.h"
#include "battery.h"   // firmware/common/battery.h, unit-tested on a PC: firmware/test

using apollo::BattChem;

class ApolloNanoBoard : public Apollo3Board {
public:
  void begin() override;

  // ---- mesh::MainBoard ----
  uint16_t getBattMilliVolts() override;
  const char* getManufacturerName() const override { return "Apollo Mesh Nano"; }
  void onBeforeTransmit() override;
  void onAfterTransmit() override;

  // ---- Apollo-specific extras (exposed as companion telemetry later) ----
  BattChem guessChemistry(uint16_t mv) const { return apollo::guessChemistry(mv); }  // DIP isn't readable in Rev A
  uint8_t  batteryPercent(uint16_t mv, BattChem chem) const { return apollo::batteryPercent(mv, chem); }
  bool     isLowBatteryShutdown(uint16_t mv, BattChem chem) const { return apollo::isLowBatteryShutdown(mv, chem); }
  void     setExpansionPower(bool on);           // SW5 must also be ON

private:
  void routeSerialToDebugPads();
  bool _led_on_tx = true;
};

extern ApolloNanoBoard board;
