// Host test for arduinoble-passkey.patch (LE Secure Connections passkey entry, responder side).
// The patched PasskeyEntry.cpp and ArduinoBLE's own btct.cpp (AES-CMAC on the BLE controller's AES, OpenSSL
// here) play the node; an initiator written independently here, straight from the Core spec (Vol 3 Part H
// 2.2.6 f4, 2.2.8 f6, 2.3.5.6.3 passkey entry) on OpenSSL's CMAC, plays the phone.
#include <openssl/evp.h>
#include <openssl/cmac.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "Arduino.h"
#include "HCI.h"
#include "ArduinoBLE.h"
#include "btct.h"
#include "PasskeyEntry.h"

HostSerial Serial;
HostBLE BLE;
HostHCI HCI;

// The controller's LE Encrypt as btct sees it: plain AES-128, big-endian key and block.
int HostHCI::leEncrypt(uint8_t* key, uint8_t* in, uint8_t* status, uint8_t* out) {
  *status = 0;
  EVP_CIPHER_CTX* c = EVP_CIPHER_CTX_new();
  int n = 0;
  EVP_EncryptInit_ex(c, EVP_aes_128_ecb(), nullptr, key, nullptr);
  EVP_CIPHER_CTX_set_padding(c, 0);
  EVP_EncryptUpdate(c, out, &n, in, 16);
  EVP_CIPHER_CTX_free(c);
  return 1;
}

static int fails = 0, checks = 0;
#define CHECK(cond, ...) do { checks++; if (!(cond)) { fails++; printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

static void hex(const char* s, uint8_t* out, size_t n) {
  for (size_t i = 0; i < n; i++) { while (*s == ' ') s++; sscanf(s, "%2hhx", &out[i]); s += 2; }
}

// --- independent initiator crypto (OpenSSL CMAC) ---
#pragma GCC diagnostic ignored "-Wdeprecated-declarations"
static void cmac(const uint8_t key[16], const uint8_t* m, size_t n, uint8_t out[16]) {
  CMAC_CTX* c = CMAC_CTX_new();
  size_t len = 16;
  CMAC_Init(c, key, 16, EVP_aes_128_cbc(), nullptr);
  CMAC_Update(c, m, n);
  CMAC_Final(c, out, &len);
  CMAC_CTX_free(c);
}
static void ref_f4(const uint8_t U[32], const uint8_t V[32], const uint8_t X[16], uint8_t Z, uint8_t out[16]) {
  uint8_t m[65]; memcpy(m, U, 32); memcpy(m + 32, V, 32); m[64] = Z; cmac(X, m, 65, out);
}
static void ref_f6(const uint8_t W[16], const uint8_t N1[16], const uint8_t N2[16], const uint8_t R[16],
                   const uint8_t io[3], const uint8_t A1[7], const uint8_t A2[7], uint8_t out[16]) {
  uint8_t m[65]; memcpy(m, N1, 16); memcpy(m + 16, N2, 16); memcpy(m + 32, R, 16); memcpy(m + 48, io, 3);
  memcpy(m + 51, A1, 7); memcpy(m + 58, A2, 7); cmac(W, m, 65, out);
}
static void rnd(uint8_t* b, size_t n) { for (size_t i = 0; i < n; i++) b[i] = rand(); }
static void rev16(const uint8_t in[16], uint8_t out[16]) { for (int i = 0; i < 16; i++) out[15 - i] = in[i]; }

// Runs the 20 rounds; the phone types `typed`, the node has `pin`. Returns the round the node refused (0-19),
// or 20 if all passed. The phone also checks every Cb the node sends.
static int run_pairing(int32_t pin, int32_t typed, PasskeyEntry& node) {
  uint8_t pkA[32], pkB[32];   // X coordinates of the phone's (A) and node's (B) public keys, big-endian
  rnd(pkA, 32); rnd(pkB, 32);
  node.setPasskey(pin);
  node.reset();
  for (int i = 0; i < 20; i++) {
    uint8_t z = 0x80 | ((typed >> i) & 1);
    uint8_t Na[16], Ca[16], CaAir[16], Nb[16], CbAir[16], Cb[16], want[16];
    rnd(Na, 16); rnd(Nb, 16);
    ref_f4(pkA, pkB, Na, z, Ca);
    rev16(Ca, CaAir);
    if (!node.onConfirm(CaAir, Nb, pkB, pkA, CbAir)) return i;
    rev16(CbAir, Cb);
    ref_f4(pkB, pkA, Nb, z, want);            // phone checks Cbi once it has Nbi
    bool okNode = node.onRandom(Na, pkB, pkA);
    if (!okNode) return i;
    CHECK(memcmp(Cb, want, 16) == 0, "round %d: node's Cb does not verify at the phone", i);
  }
  return 20;
}

int main() {
  // 1. Spec sample data (Core spec Vol 3 Part H, Appendix D): f4 and f6 through btct and the reference.
  uint8_t U[32], V[32], X[16], out[16], ref[16], want[16];
  hex("20b003d2f297be2c5e2c83a7e9f9a5b9eff49111acf4fddbcc0301480e359de6", U, 32);
  hex("55188b3d32f6bb9a900afcfbeed4e72a59cb9ac2f19d7cfb6b4fdd49f47fc5fd", V, 32);
  hex("d5cb8454d177733effffb2ec712baeab", X, 16);
  hex("f2c916f107a9bd1cf1eda1bea974872d", want, 16);
  PasskeyEntry::f4(U, V, X, 0x00, out);
  ref_f4(U, V, X, 0x00, ref);
  CHECK(memcmp(out, want, 16) == 0, "f4 spec sample (node)");
  CHECK(memcmp(ref, want, 16) == 0, "f4 spec sample (reference)");

  uint8_t W[16], N1[16], N2[16], R[16], io[3], A1[7], A2[7];
  hex("2965f176a1084a02fd3f6a20ce636e20", W, 16);
  hex("d5cb8454d177733effffb2ec712baeab", N1, 16);
  hex("a6e8e7cc25a75f6e216583f7ff3dc4cf", N2, 16);
  hex("12a3343bb453bb5408da42d20c2d0fc8", R, 16);
  hex("010102", io, 3);
  hex("0056123737bfce", A1, 7);
  hex("00a713702dcfc1", A2, 7);
  hex("e3c473989cd0e8c5d26c0b09da958f61", want, 16);
  btct.f6(W, N1, N2, R, io, A1, A2, out);
  ref_f6(W, N1, N2, R, io, A1, A2, ref);
  CHECK(memcmp(out, want, 16) == 0, "f6 spec sample (btct)");
  CHECK(memcmp(ref, want, 16) == 0, "f6 spec sample (reference)");

  // 2. Right PIN: all 20 rounds pass, both sides agree on R for the DHKey check.
  PasskeyEntry node;
  srand(1);
  const int32_t pins[] = {123456, 0, 999999, 1, 524288, 777777};
  for (int32_t pin : pins) {
    CHECK(run_pairing(pin, pin, node) == 20 && node.complete(), "pin %06d: pairing did not complete", pin);
    uint8_t r[16], rr[16] = {0};
    node.r(r);
    rr[12] = pin >> 24; rr[13] = pin >> 16; rr[14] = pin >> 8; rr[15] = pin;
    CHECK(memcmp(r, rr, 16) == 0, "pin %06d: R for f6", pin);
    // Ea from the phone (R = typed passkey) matches what the node computes with btct
    uint8_t Ea_phone[16], Ea_node[16];
    rnd(W, 16); rnd(N1, 16); rnd(N2, 16);
    ref_f6(W, N1, N2, rr, io, A1, A2, Ea_phone);
    btct.f6(W, N1, N2, r, io, A1, A2, Ea_node);
    CHECK(memcmp(Ea_phone, Ea_node, 16) == 0, "pin %06d: DHKey check Ea", pin);
  }

  // 3. Wrong PIN: refused in the round of the lowest differing bit, and never complete.
  for (int bit = 0; bit < 20; bit++) {
    int32_t typed = 123456 ^ (1 << bit);
    int at = run_pairing(123456, typed, node);
    CHECK(at == bit && !node.complete(), "wrong pin (bit %d): refused at round %d", bit, at);
    // and stays refused: no more confirms accepted until the next Pairing Request
    uint8_t z16[16] = {0}, z32[32] = {0}, o[16];
    CHECK(!node.onConfirm(z16, z16, z32, z32, o), "wrong pin (bit %d): accepted a confirm after failing", bit);
  }
  CHECK(run_pairing(123456, 654321, node) < 20, "654321 for 123456 accepted");

  // 4. Out of order: a Random before its Confirm, or a DHKey check before 20 rounds, is refused.
  node.setPasskey(123456);
  uint8_t z16[16] = {0}, z32[32] = {0};
  CHECK(!node.onRandom(z16, z32, z32), "random before confirm accepted");
  CHECK(!node.complete(), "complete with no rounds");

  // 5. Disabled / out of range.
  node.setPasskey(-1);
  CHECK(!node.enabled(), "-1 should disable");
  node.setPasskey(1000000);
  CHECK(!node.enabled(), "1000000 should be refused");

  // 6. Who may pair: only Secure Connections centrals that can type (KeyboardOnly 0x02, KeyboardDisplay 0x04).
  CHECK(PasskeyEntry::acceptsInitiator(0x04, 0x2D), "phone (KeyboardDisplay, SC) refused");
  CHECK(PasskeyEntry::acceptsInitiator(0x02, 0x0D), "KeyboardOnly SC refused");
  CHECK(!PasskeyEntry::acceptsInitiator(0x03, 0x2D), "NoInputNoOutput accepted (would be Just Works)");
  CHECK(!PasskeyEntry::acceptsInitiator(0x01, 0x2D), "DisplayYesNo accepted (would be Just Works)");
  CHECK(!PasskeyEntry::acceptsInitiator(0x00, 0x2D), "DisplayOnly accepted (would be Just Works)");
  CHECK(!PasskeyEntry::acceptsInitiator(0x04, 0x05), "legacy pairing accepted");

  printf("test_ble_passkey: %d checks, %d failures\n", checks, fails);
  return fails ? 1 : 0;
}
