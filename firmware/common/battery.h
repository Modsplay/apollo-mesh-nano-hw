// Apollo Mesh Nano battery logic: pure C++, no Arduino or Ambiq headers, so it builds and is
// unit-tested on a PC (firmware/test). Used by the MeshCore variant and the bring-up sketch.
#pragma once
#include <stdint.h>

namespace apollo {

enum class BattChem : uint8_t { LiPo, LiFePO4, Alkaline2S };

// Sense divider: 1M over 499k, switched by BAT_SENSE_EN. Apollo3 ADC: 14-bit, 2.0 V reference.
constexpr float kDividerRatio = (1000.0f + 499.0f) / 499.0f;   // ~3.004
constexpr float kAdcRefVolts = 2.0f;                            // VERIFY on the bench
constexpr uint32_t kAdcFullScale = 16383;

// Average of `n` raw 14-bit samples (summed in `sum`) -> battery millivolts.
inline uint16_t adcToMilliVolts(uint32_t sum, uint32_t n) {
  if (n == 0) return 0;
  float v = (float)sum / (float)n / (float)kAdcFullScale * kAdcRefVolts * kDividerRatio;
  if (v < 0) v = 0;
  if (v > 65.535f) v = 65.535f;
  return (uint16_t)(v * 1000.0f + 0.5f);
}

// The DIP chemistry switches aren't readable in Rev A, so infer from resting voltage.
// The bands overlap around 3.2-3.4 V (a nearly flat LiPo vs. a LiFePO4); a sense line fixes this in Rev B.
inline BattChem guessChemistry(uint16_t mv) {
  if (mv < 3150) return BattChem::Alkaline2S;  // 2xAA: 3.2 V fresh -> 2.0 V empty
  if (mv > 3700) return BattChem::LiPo;
  return BattChem::LiFePO4;
}

inline uint8_t interp(uint16_t mv, const uint16_t* v, const uint8_t* p, int n) {
  if (mv >= v[0]) return p[0];
  for (int i = 1; i < n; i++) {
    if (mv >= v[i]) return (uint8_t)(p[i] + (uint32_t)(mv - v[i]) * (p[i - 1] - p[i]) / (v[i - 1] - v[i]));
  }
  return 0;
}

// Rough resting-voltage curves; replace with measured curves from Phase 3.
inline uint8_t batteryPercent(uint16_t mv, BattChem chem) {
  static const uint16_t lipo_v[] = {4150, 4000, 3850, 3750, 3650, 3500, 3300};
  static const uint8_t  lipo_p[] = { 100,   85,   60,   40,   20,    5,    0};
  static const uint16_t lfp_v[]  = {3400, 3330, 3300, 3270, 3200, 3000, 2600};
  static const uint8_t  lfp_p[]  = { 100,   90,   70,   40,   20,    5,    0};
  static const uint16_t alk_v[]  = {3100, 2800, 2600, 2400, 2200, 2000};
  static const uint8_t  alk_p[]  = { 100,   75,   50,   25,   10,    0};
  switch (chem) {
    case BattChem::LiPo:    return interp(mv, lipo_v, lipo_p, 7);
    case BattChem::LiFePO4: return interp(mv, lfp_v,  lfp_p,  7);
    default:                return interp(mv, alk_v,  alk_p,  6);
  }
}

// 0 mV means "no reading": never shut down on it.
inline bool isLowBatteryShutdown(uint16_t mv, BattChem chem) {
  if (mv == 0) return false;
  switch (chem) {
    case BattChem::LiPo:    return mv < 3000;
    case BattChem::LiFePO4: return mv < 2500;
    default:                return mv < 2000;   // near the TPS63900 minimum input (1.8 V)
  }
}

}  // namespace apollo
