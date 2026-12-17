// Apollo Mesh Nano bring-up, Phase 2 steps 1–3:
//   boot Apollo3, initialise the SX1262, send and receive LoRa packets.
//
// Hardware: RAK11721 breakout (or Rev A board). Flash two units, or one unit plus a
//           MeshCore node running the same radio settings, to check reception.
// Core:     SparkFun Apollo3 Arduino core v2.x (board: "Artemis Module")
// Library:  RadioLib 7.x (8.0 changed begin() and the IRQ API; MeshCore also uses 7.x)
// Build:    ./build.sh  (adds radiolib_apollo3.h; see firmware/README.md). Compiled with
//           SparkFun:apollo3@2.2.1 + RadioLib 7.8.1: 155 KB flash, 42 KB RAM.
//
// Serial commands (115200 baud):
//   p  send one ping now            a  toggle auto-ping every 10 s
//   +  TX power +1 dBm              -  TX power -1 dBm
//   m  switch preset (MeshCore US <-> long-range test)
//   s  sleep the radio for current measurement (any key wakes it)
//   b  read battery voltage (Rev A board only)

#include <Arduino.h>
#include <SPI.h>
#include <RadioLib.h>
#include "board_pins.h"
#include "battery.h"   // symlink to firmware/common/battery.h (Arduino only compiles the sketch folder)

#define DEBUG_SERIAL Serial
// On the Rev A board, the debug UART is on GP39/GP40 instead:
//   UART DebugUart(PIN_DEBUG_TX, PIN_DEBUG_RX);
//   #define DEBUG_SERIAL DebugUart

#if defined(ARDUINO_ARCH_MBED)
// The SX1262 sits on IOM1 (pads 8/9/10). Constructor order: MISO, MOSI, SCK.
MbedSPI LoraSPI(PIN_LORA_MISO, PIN_LORA_MOSI, PIN_LORA_SCK);
#else
#define LoraSPI SPI
#endif

SX1262 radio = new Module(PIN_LORA_NSS, PIN_LORA_DIO1, PIN_LORA_RESET, PIN_LORA_BUSY, LoraSPI);

struct Preset { const char* name; float freq, bw; uint8_t sf, cr; };
// MeshCore "USA/Canada (Recommended)" preset. VERIFY against your mesh's settings.
static const Preset PRESETS[] = {
  { "MeshCore US", 910.525f, 62.5f, 7, 5 },
  { "Range test",  915.000f, 125.0f, 11, 8 },
};
static uint8_t presetIdx = 0;
static int8_t txPower = 14;          // start moderate. Max is 22 (needs a solid supply)
static const uint8_t SYNC_WORD = RADIOLIB_SX126X_SYNC_WORD_PRIVATE;  // 0x12, as MeshCore uses

static volatile bool rxFlag = false;
static bool autoPing = false;
static uint32_t lastPing = 0, pingSeq = 0;

static void onDio1() { rxFlag = true; }

static void check(int16_t st, const char* what) {
  if (st == RADIOLIB_ERR_NONE) return;
  DEBUG_SERIAL.print("ERR "); DEBUG_SERIAL.print(what); DEBUG_SERIAL.print(": "); DEBUG_SERIAL.println(st);
}

static bool radioInit() {
  const Preset& p = PRESETS[presetIdx];
  int16_t st = radio.begin(p.freq, p.bw, p.sf, p.cr, SYNC_WORD, txPower, 16, LORA_TCXO_VOLTAGE);
  if (st != RADIOLIB_ERR_NONE) {
    DEBUG_SERIAL.print("radio.begin failed: "); DEBUG_SERIAL.println(st);
    DEBUG_SERIAL.println("  -2 = chip not found: check SPI pins / GP18 / reset");
    DEBUG_SERIAL.println("  -707/-706 = TCXO issue: try LORA_TCXO_VOLTAGE 0.0 or 3.3");
    return false;
  }
  if (LORA_DIO2_AS_RFSW) check(radio.setDio2AsRfSwitch(true), "dio2 rfsw");
  check(radio.setCurrentLimit(140.0f), "ocp");
  check(radio.setCRC(true), "crc");
  radio.setPacketReceivedAction(onDio1);
  DEBUG_SERIAL.print("Radio OK: "); DEBUG_SERIAL.print(p.name);
  DEBUG_SERIAL.print(" "); DEBUG_SERIAL.print(p.freq, 3); DEBUG_SERIAL.print(" MHz BW");
  DEBUG_SERIAL.print(p.bw); DEBUG_SERIAL.print(" SF"); DEBUG_SERIAL.print(p.sf);
  DEBUG_SERIAL.print(" CR4/"); DEBUG_SERIAL.print(p.cr);
  DEBUG_SERIAL.print(" "); DEBUG_SERIAL.print(txPower); DEBUG_SERIAL.println(" dBm");
  check(radio.startReceive(), "startReceive");
  return true;
}

static void sendPing() {
  char msg[48];
  snprintf(msg, sizeof msg, "APOLLO-NANO PING #%lu %ddBm", (unsigned long)++pingSeq, txPower);
  digitalWrite(PIN_STATUS_LED, HIGH);
  uint32_t t0 = millis();
  int16_t st = radio.transmit(msg);
  uint32_t dt = millis() - t0;
  digitalWrite(PIN_STATUS_LED, LOW);
  rxFlag = false;  // transmit() completion also fires DIO1
  if (st == RADIOLIB_ERR_NONE) {
    DEBUG_SERIAL.print("TX  \""); DEBUG_SERIAL.print(msg);
    DEBUG_SERIAL.print("\" airtime "); DEBUG_SERIAL.print(dt); DEBUG_SERIAL.println(" ms");
  } else {
    check(st, "transmit");
  }
  check(radio.startReceive(), "startReceive");
}

static float readBatteryVolts() {
#if PIN_BAT_SENSE_EN >= 0
  pinMode(PIN_BAT_SENSE_EN, OUTPUT);
  digitalWrite(PIN_BAT_SENSE_EN, HIGH);
  delay(170);  // 5 tau of the 333k * 100nF sense node
  analogReadResolution(14);
  uint32_t raw = analogRead(PIN_VBAT_ADC);
  digitalWrite(PIN_BAT_SENSE_EN, LOW);
  // VERIFY: the reference used by analogRead on this core (assumed 2.0 V full-scale here).
  return apollo::adcToMilliVolts(raw, 1) / 1000.0f;
#else
  return NAN;
#endif
}

void setup() {
  DEBUG_SERIAL.begin(115200);
  delay(500);
  DEBUG_SERIAL.println("\n== Apollo Mesh Nano: LoRa bring-up ==");

  pinMode(PIN_STATUS_LED, OUTPUT);
  digitalWrite(PIN_STATUS_LED, LOW);
  pinMode(PIN_USER_BUTTON, INPUT_PULLUP);

  // Power the module-internal RF switch before talking to the radio.
  pinMode(PIN_LORA_RFSW_PWR, OUTPUT);
  digitalWrite(PIN_LORA_RFSW_PWR, HIGH);
  delay(10);

  LoraSPI.begin();
  if (!radioInit()) {
    while (true) { digitalWrite(PIN_STATUS_LED, !digitalRead(PIN_STATUS_LED)); delay(150); }
  }
}

void loop() {
  if (rxFlag) {
    rxFlag = false;
    String s;
    int16_t st = radio.readData(s);
    if (st == RADIOLIB_ERR_NONE) {
      DEBUG_SERIAL.print("RX  \""); DEBUG_SERIAL.print(s);
      DEBUG_SERIAL.print("\" RSSI "); DEBUG_SERIAL.print(radio.getRSSI());
      DEBUG_SERIAL.print(" dBm SNR "); DEBUG_SERIAL.print(radio.getSNR());
      DEBUG_SERIAL.print(" dB len "); DEBUG_SERIAL.println(s.length());
    } else if (st == RADIOLIB_ERR_CRC_MISMATCH) {
      DEBUG_SERIAL.println("RX  CRC error");
    } else {
      check(st, "readData");
    }
    check(radio.startReceive(), "startReceive");
  }

  if (digitalRead(PIN_USER_BUTTON) == LOW) { delay(30); sendPing(); while (digitalRead(PIN_USER_BUTTON) == LOW) {} }
  if (autoPing && millis() - lastPing > 10000) { lastPing = millis(); sendPing(); }

  if (DEBUG_SERIAL.available()) {
    char c = DEBUG_SERIAL.read();
    switch (c) {
      case 'p': sendPing(); break;
      case 'a': autoPing = !autoPing; DEBUG_SERIAL.println(autoPing ? "auto-ping ON" : "auto-ping OFF"); break;
      case '+': if (txPower < 22) txPower++; check(radio.setOutputPower(txPower), "pwr");
                DEBUG_SERIAL.print("TX power "); DEBUG_SERIAL.println(txPower); break;
      case '-': if (txPower > -9) txPower--; check(radio.setOutputPower(txPower), "pwr");
                DEBUG_SERIAL.print("TX power "); DEBUG_SERIAL.println(txPower); break;
      case 'm': presetIdx = (presetIdx + 1) % (sizeof PRESETS / sizeof PRESETS[0]); radioInit(); break;
      case 'b': DEBUG_SERIAL.print("VBAT "); DEBUG_SERIAL.println(readBatteryVolts(), 3); break;
      case 's':
        DEBUG_SERIAL.println("Radio sleeping. Measure current now; send any key to wake.");
        check(radio.sleep(false), "sleep");  // cold sleep: lowest SX1262 current
        while (!DEBUG_SERIAL.available()) delay(100);
        while (DEBUG_SERIAL.available()) DEBUG_SERIAL.read();
        radioInit();
        break;
    }
  }
}
