// Host unit tests for firmware/common/battery.h:  make -C firmware/test
#include <cstdio>
#include <initializer_list>
#include "../common/battery.h"
using namespace apollo;

static int fails = 0, checks = 0;
#define CHECK(c) do { checks++; if (!(c)) { fails++; std::printf("FAIL %s:%d  %s\n", __FILE__, __LINE__, #c); } } while (0)

int main() {
  // ADC conversion: full scale is 2.0 V at the pin, x3.004 at the battery.
  CHECK(adcToMilliVolts(0, 8) == 0);
  CHECK(adcToMilliVolts(0, 0) == 0);
  uint16_t fs = adcToMilliVolts(16383u * 8, 8);
  CHECK(fs > 6000 && fs < 6020);
  // 4.20 V LiPo -> 1.398 V at the pin -> raw ~11452: must read back within 2 mV, and below full scale
  uint32_t raw = (uint32_t)(4.2f / kDividerRatio / kAdcRefVolts * kAdcFullScale + 0.5f);
  uint16_t mv = adcToMilliVolts(raw * 8, 8);
  CHECK(mv >= 4198 && mv <= 4202);
  CHECK(4.2f / kDividerRatio < kAdcRefVolts);   // the divider keeps a full LiPo inside the ADC range

  // Chemistry guess
  CHECK(guessChemistry(4100) == BattChem::LiPo);
  CHECK(guessChemistry(3300) == BattChem::LiFePO4);
  CHECK(guessChemistry(2900) == BattChem::Alkaline2S);

  // Percent curves: endpoints, monotonic, clamped
  for (BattChem c : {BattChem::LiPo, BattChem::LiFePO4, BattChem::Alkaline2S}) {
    CHECK(batteryPercent(5000, c) == 100);
    CHECK(batteryPercent(1000, c) == 0);
    uint8_t prev = 0;
    bool mono = true;
    for (uint16_t v = 1500; v <= 4500; v += 5) {
      uint8_t p = batteryPercent(v, c);
      if (p < prev || p > 100) mono = false;
      prev = p;
    }
    CHECK(mono);
  }
  CHECK(batteryPercent(3750, BattChem::LiPo) == 40);
  CHECK(batteryPercent(3800, BattChem::LiPo) == 50);   // halfway between 3750 (40%) and 3850 (60%)

  // Shutdown thresholds stay above each chemistry's damage / regulator limit
  CHECK(isLowBatteryShutdown(2990, BattChem::LiPo));
  CHECK(!isLowBatteryShutdown(3010, BattChem::LiPo));
  CHECK(isLowBatteryShutdown(2400, BattChem::LiFePO4));
  CHECK(isLowBatteryShutdown(1950, BattChem::Alkaline2S));
  CHECK(!isLowBatteryShutdown(0, BattChem::LiPo));       // no reading never shuts down

  std::printf("%d checks, %d failure(s)\n", checks, fails);
  return fails ? 1 : 0;
}
