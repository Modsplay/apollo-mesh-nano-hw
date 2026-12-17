// Host stand-in for ArduinoBLE's HCI.h: btct only needs leEncrypt (AES-128, done by the BLE controller on
// the board, by OpenSSL here).
#pragma once
#include <stdint.h>
struct HostHCI {
  int leEncrypt(uint8_t* key, uint8_t* plaintext, uint8_t* status, uint8_t* ciphertext);
};
extern HostHCI HCI;
