#include <Arduino.h>
#include "target.h"

ApolloNanoBoard board;

// The SX1262's SPI bus. MbedSPI takes its pins in the constructor (MISO, MOSI, SCK).
// radiolib_apollo3.h also makes this RadioLib's default SPI (the Artemis Module variant has none).
arduino::MbedSPI LoraSPI(PIN_LORA_MISO, PIN_LORA_MOSI, PIN_LORA_SCK);

RADIO_CLASS radio = new Module(P_LORA_NSS, P_LORA_DIO_1, P_LORA_RESET, P_LORA_BUSY, LoraSPI);
WRAPPER_CLASS radio_driver(radio, board);

VolatileRTCClock rtc_clock;
SensorManager sensors;

bool radio_init() {
  // CustomSX1262::std_init() calls LoraSPI.begin() and radio.begin() with LORA_FREQ/BW/SF/CR/TX_POWER,
  // SX126X_DIO3_TCXO_VOLTAGE and SX126X_DIO2_AS_RF_SWITCH from build.sh.
  return radio.std_init(&LoraSPI);
}

mesh::LocalIdentity radio_new_identity() {
  RadioNoiseListener rng(radio);   // keys from radio noise: the Apollo3 has no hardware RNG
  return mesh::LocalIdentity(&rng);
}
