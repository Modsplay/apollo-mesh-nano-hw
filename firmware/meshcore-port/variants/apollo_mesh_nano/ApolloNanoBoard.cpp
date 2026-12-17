#include "ApolloNanoBoard.h"
#include "am_mcu_apollo.h"
#include "PeripheralPinConfigs.h"   // g_AP3_PER_UART0_* pad settings (SparkFun Apollo3 core)

void ApolloNanoBoard::routeSerialToDebugPads() {
  // The core's Serial is UART0 on pads 48/49 (the Artemis Module's default), which the RAK11720 doesn't
  // bring out. UART0 can also use pads 39/40: the module's UART0 pins, wired to J5 (DBG_TX/DBG_RX).
  // Move it there, and release 48/49. Serial.begin() doesn't touch the pads, so the order doesn't matter.
  am_hal_gpio_pinconfig(48, g_AM_HAL_GPIO_DISABLE);
  am_hal_gpio_pinconfig(49, g_AM_HAL_GPIO_DISABLE);
  am_hal_gpio_pinconfig(PIN_DEBUG_TX, g_AP3_PER_UART0_TX_39);
  am_hal_gpio_pinconfig(PIN_DEBUG_RX, g_AP3_PER_UART0_RX_40);
}
static_assert(PIN_DEBUG_TX == 39 && PIN_DEBUG_RX == 40, "routeSerialToDebugPads assumes pads 39/40");

void ApolloNanoBoard::begin() {
  Apollo3Board::begin();
  routeSerialToDebugPads();

  pinMode(PIN_STATUS_LED, OUTPUT);
  digitalWrite(PIN_STATUS_LED, LOW);
  pinMode(PIN_USER_BUTTON, INPUT_PULLUP);

  pinMode(PIN_LORA_RFSW_PWR, OUTPUT);
  digitalWrite(PIN_LORA_RFSW_PWR, HIGH);   // powers the module-internal RF switch

#if PIN_BAT_SENSE_EN >= 0
  pinMode(PIN_BAT_SENSE_EN, OUTPUT);
  digitalWrite(PIN_BAT_SENSE_EN, LOW);     // divider off: no static drain
#endif
#if PIN_EXP_PWR_EN >= 0
  pinMode(PIN_EXP_PWR_EN, OUTPUT);
  digitalWrite(PIN_EXP_PWR_EN, LOW);
#endif
}

uint16_t ApolloNanoBoard::getBattMilliVolts() {
#if PIN_BAT_SENSE_EN >= 0
  digitalWrite(PIN_BAT_SENSE_EN, HIGH);
  delay(170);                               // 5 tau, 333k * 100nF
  analogReadResolution(14);
  uint32_t acc = 0;
  for (int i = 0; i < 8; i++) acc += analogRead(PIN_VBAT_ADC);
  digitalWrite(PIN_BAT_SENSE_EN, LOW);
  return apollo::adcToMilliVolts(acc, 8);   // 14-bit, 2.0 V reference: VERIFY on the bench
#else
  return 0;   // unknown; MeshCore treats 0 as "not available"
#endif
}

void ApolloNanoBoard::onBeforeTransmit() { if (_led_on_tx) digitalWrite(PIN_STATUS_LED, HIGH); }
void ApolloNanoBoard::onAfterTransmit()  { digitalWrite(PIN_STATUS_LED, LOW); }

void ApolloNanoBoard::setExpansionPower(bool on) {
#if PIN_EXP_PWR_EN >= 0
  if (!on) {
    // Avoid backfeeding an unpowered accessory through I2C/UART pins.
    pinMode(PIN_I2C_SDA, INPUT);
    pinMode(PIN_I2C_SCL, INPUT);
  }
  digitalWrite(PIN_EXP_PWR_EN, on ? HIGH : LOW);
#else
  (void)on;
#endif
}
