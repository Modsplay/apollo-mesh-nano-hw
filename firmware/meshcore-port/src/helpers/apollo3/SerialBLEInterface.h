// MeshCore companion link over BLE on the Apollo3 (APOLLO3_PLATFORM), using ArduinoBLE on the core's
// Cordio stack: the Nordic UART service, one MeshCore frame per GATT write / notification, like the
// nRF52, ESP32 and RP2040 interfaces.
//
// Security, and how it differs from the other ports:
//  - The characteristics need an encrypted link, so a phone must pair before it can talk to the node.
//    Bonds (LTK/IRK) are kept in InternalFS (/ble_bonds), so a paired phone reconnects without pairing again.
//  - Pairing is LE Secure Connections passkey entry with the PIN (pin_code, BLE_PIN_CODE or the app's
//    setting), like the nRF52 port: the phone asks for the PIN, and a wrong PIN fails the pairing.
//    Upstream ArduinoBLE only does numeric comparison; build.py builds it with arduinoble-passkey.patch,
//    which adds the 20 passkey rounds (utility/PasskeyEntry.cpp) and refuses Just Works and legacy pairing.
//  - pin_code 0 (MeshCore's "no PIN") falls back to Just Works: encrypted, but anyone in range can pair.
#pragma once

#include "../BaseSerialInterface.h"
#include <ArduinoBLE.h>

class SerialBLEInterface : public BaseSerialInterface {
  struct Frame {
    uint8_t len;
    uint8_t buf[MAX_FRAME_SIZE];
  };
  #define FRAME_QUEUE_SIZE  8

  BLEService _service;
  BLECharacteristic _rx;   // phone -> node (write)
  BLECharacteristic _tx;   // node -> phone (notify)
  bool _isEnabled = false;
  bool _started = false;
  uint32_t _pin_code = 0;
  uint16_t _conn_handle = 0xffff;   // for ATT.mtu()

  uint8_t send_queue_len = 0;
  Frame send_queue[FRAME_QUEUE_SIZE];
  uint8_t recv_queue_len = 0;
  Frame recv_queue[FRAME_QUEUE_SIZE];

  void clearBuffers() { send_queue_len = 0; recv_queue_len = 0; }
  void onWritten();
  void sendNext();

  static SerialBLEInterface* _instance;   // ArduinoBLE event handlers are plain functions
  static void onConnectEvt(BLEDevice central);
  static void onDisconnectEvt(BLEDevice central);
  static void onRxWrittenEvt(BLEDevice central, BLECharacteristic c);
  static bool wakeCheck();

public:
  SerialBLEInterface();

  /**
   * init the BLE interface.
   * @param prefix   a prefix for the device name
   * @param name     IN/OUT - a name for the device (combined with prefix). If "@@MAC", replaced by the address
   * @param pin_code the BLE PIN, 0..999999, required for pairing; 0 = no PIN (Just Works)
   */
  void begin(const char* prefix, char* name, uint32_t pin_code);

  void disconnect();
  void enable() override;
  void disable() override;
  bool isEnabled() const override { return _isEnabled; }
  bool isConnected() const override;
  void loop() override;
  bool isWriteBusy() const override;
  size_t writeFrame(const uint8_t src[], size_t len) override;
  size_t checkRecvFrame(uint8_t dest[]) override;
};

#if BLE_DEBUG_LOGGING && ARDUINO
  #define BLE_DEBUG_PRINT(F, ...) Serial.printf("BLE: " F, ##__VA_ARGS__)
  #define BLE_DEBUG_PRINTLN(F, ...) Serial.printf("BLE: " F "\n", ##__VA_ARGS__)
#else
  #define BLE_DEBUG_PRINT(...) {}
  #define BLE_DEBUG_PRINTLN(...) {}
#endif
