// Apollo Mesh Nano / RAK11720 pin map, as Apollo3 pad numbers.
// Internal SX1262 wiring is from the RAK11720 datasheet.
// VERIFY: with the SparkFun Apollo3 Arduino core (v2, Mbed) and the "Artemis Module"
// variant, Arduino pin N == Apollo3 pad N. If you use a different core or variant
// (for example RAK's own BSP), remap these.
#pragma once

// ---- SX1262 (inside the RAK11720) ----
#define PIN_LORA_NSS      11
#define PIN_LORA_SCK      8    // IOM1 SCK
#define PIN_LORA_MISO     9    // IOM1 MISO
#define PIN_LORA_MOSI     10   // IOM1 MOSI
#define PIN_LORA_RESET    17
#define PIN_LORA_DIO1     15
#define PIN_LORA_BUSY     16
#define PIN_LORA_RFSW_PWR 18   // powers the module-internal RF switch

// SX1262 options. VERIFY both on a RAK11721 breakout.
#define LORA_TCXO_VOLTAGE 1.8f // 0.0f if the module uses a plain crystal
#define LORA_DIO2_AS_RFSW true

// ---- Apollo Mesh Nano board signals (proposed) ----
#define PIN_VBAT_ADC      12   // through a 1M/499k switched divider
#define PIN_USER_BUTTON   45
#define PIN_STATUS_LED    4
#define PIN_I2C_SDA       25
#define PIN_I2C_SCL       27
#define PIN_DEBUG_TX      39
#define PIN_DEBUG_RX      40
#define PIN_BAT_SENSE_EN  36   // module pin 20; set -1 on a RAK11721 breakout
#define PIN_EXP_PWR_EN    37   // module pin 27 (through DIP5)
#define PIN_CHG_STAT1     44   // module pin 29, active low
#define PIN_CHG_STAT2     38   // module pin 30, active low
#define PIN_VBUS_DET      13   // module pin 32, high = USB present
#define PIN_EXP_UART_TX   42   // module pin 2
#define PIN_EXP_UART_RX   43   // module pin 1

// Battery divider ratio and ADC scaling: apollo::kDividerRatio in firmware/common/battery.h
