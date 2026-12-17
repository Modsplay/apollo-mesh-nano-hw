#include "SerialBLEInterface.h"
#include <utility/ATT.h>        // ATT.mtu(): frames must fit one notification
#include <utility/HCITransport.h>   // HCITransport.available(): wakes the main loop from idle sleep
#include "Apollo3Sleep.h"
#include <InternalFileSystem.h>
using namespace Adafruit_LittleFS_Namespace;   // File, FILE_O_READ/FILE_O_WRITE
#include <string.h>
#include <stdio.h>

#define NUS_SERVICE_UUID "6E400001-B5A3-F393-E0A9-E50E24DCCA9E"
#define NUS_RX_UUID      "6E400002-B5A3-F393-E0A9-E50E24DCCA9E"
#define NUS_TX_UUID      "6E400003-B5A3-F393-E0A9-E50E24DCCA9E"

SerialBLEInterface* SerialBLEInterface::_instance = nullptr;

// ---------------- bond storage (InternalFS /ble_bonds) ----------------
// ArduinoBLE asks for keys through callbacks. Keep a few bonds in RAM, mirrored to flash on every change.
namespace {
  const char* BOND_FILE = "/ble_bonds";
  const int MAX_BONDS = 4;
  struct Bond { uint8_t used, addr_type, addr[6], ltk[16], irk[16]; };
  Bond bonds[MAX_BONDS];
  int next_slot = 0;                                   // round-robin replacement when full
  // getIRKs() hands out heap arrays that ArduinoBLE frees itself.

  void saveBonds() {
    InternalFS.remove(BOND_FILE);
    File f = InternalFS.open(BOND_FILE, FILE_O_WRITE);
    if (f) { f.write((const uint8_t*)bonds, sizeof(bonds)); f.close(); }
  }
  void loadBonds() {
    memset(bonds, 0, sizeof(bonds));
    File f = InternalFS.open(BOND_FILE, FILE_O_READ);
    if (f) {
      if (f.read((uint8_t*)bonds, sizeof(bonds)) != (int)sizeof(bonds)) memset(bonds, 0, sizeof(bonds));
      f.close();
    }
  }
  Bond* findBond(const uint8_t* addr) {
    for (auto& b : bonds) if (b.used && memcmp(b.addr, addr, 6) == 0) return &b;
    return nullptr;
  }
  Bond* slotFor(const uint8_t* addr) {
    Bond* b = findBond(addr);
    if (b) return b;
    for (auto& e : bonds) if (!e.used) { b = &e; break; }
    if (!b) { b = &bonds[next_slot]; next_slot = (next_slot + 1) % MAX_BONDS; }
    memset(b, 0, sizeof(*b));
    b->used = 1;
    memcpy(b->addr, addr, 6);
    return b;
  }

  int storeLTK(uint8_t* address, uint8_t* LTK) {
    Bond* b = slotFor(address);
    memcpy(b->ltk, LTK, 16);
    saveBonds();
    return 1;
  }
  int getLTK(uint8_t* address, uint8_t* LTK) {
    Bond* b = findBond(address);
    if (!b) return 0;
    memcpy(LTK, b->ltk, 16);
    return 1;
  }
  int storeIRK(uint8_t* address, uint8_t* IRK) {
    Bond* b = slotFor(address);
    memcpy(b->irk, IRK, 16);
    saveBonds();
    return 1;
  }
  int getIRKs(uint8_t* nIRKs, uint8_t** BDAddrType, uint8_t*** BDAddrs, uint8_t*** IRKs) {
    uint8_t n = 0;
    for (auto& b : bonds) if (b.used) n++;
    *nIRKs = n;
    *BDAddrType = new uint8_t[n ? n : 1];
    *BDAddrs = new uint8_t*[n ? n : 1];
    *IRKs = new uint8_t*[n ? n : 1];
    int i = 0;
    for (auto& b : bonds) {
      if (!b.used) continue;
      (*BDAddrType)[i] = b.addr_type;
      (*BDAddrs)[i] = new uint8_t[6];
      (*IRKs)[i] = new uint8_t[16];
      memcpy((*BDAddrs)[i], b.addr, 6);
      memcpy((*IRKs)[i], b.irk, 16);
      i++;
    }
    return 1;
  }
  bool acceptPairing() { return true; }   // only with no PIN (pin_code 0): see the header
}

// ---------------- interface ----------------
SerialBLEInterface::SerialBLEInterface()
  : _service(NUS_SERVICE_UUID),
    _rx(NUS_RX_UUID, BLEWrite | BLEWriteWithoutResponse | BLEEncryption, MAX_FRAME_SIZE, false),
    _tx(NUS_TX_UUID, BLERead | BLENotify | BLEEncryption, MAX_FRAME_SIZE, false) {
  _instance = this;
}

void SerialBLEInterface::begin(const char* prefix, char* name, uint32_t pin_code) {
  _pin_code = pin_code;
  loadBonds();
  BLE.setStoreLTK(storeLTK);
  BLE.setGetLTK(getLTK);
  BLE.setStoreIRK(storeIRK);
  BLE.setGetIRKs(getIRKs);
#ifndef ARDUINOBLE_HAS_STATIC_PASSKEY
  #error "needs ArduinoBLE with arduinoble-passkey.patch (build with firmware/meshcore-port/build.py)"
#endif
  if (pin_code != 0) {
    // Passkey entry: the node is DisplayOnly with this fixed PIN; the phone asks the user to type it.
    // Centrals that can't type it, and legacy pairing, are refused.
    BLE.setStaticPasskey((int32_t)(pin_code % 1000000));
  } else {
    // MeshCore's "no PIN" setting: accept any pairing (Just Works), still encrypted and bonded
    BLE.setStaticPasskey(-1);
    BLE.setBinaryConfirmPairing(acceptPairing);
  }

  if (!BLE.begin()) {
    BLE_DEBUG_PRINTLN("begin: BLE.begin() failed");
    return;
  }
  _started = true;
  BLE.setPairable(Pairable::YES);

  if (strcmp(name, "@@MAC") == 0) {
    String a = BLE.address();   // "aa:bb:cc:dd:ee:ff"
    int j = 0;
    for (unsigned i = 0; i < a.length() && j < 12; i++) {
      char c = a[i];
      if (c != ':') name[j++] = (c >= 'a' && c <= 'f') ? c - 32 : c;
    }
    name[j] = 0;   // modify (IN-OUT param)
  }
  char dev_name[32 + 16];
  snprintf(dev_name, sizeof(dev_name), "%s%s", prefix, name);
  BLE.setLocalName(dev_name);
  BLE.setDeviceName(dev_name);

  _service.addCharacteristic(_rx);
  _service.addCharacteristic(_tx);
  BLE.addService(_service);
  BLE.setAdvertisedService(_service);
  BLE.setEventHandler(BLEConnected, onConnectEvt);
  BLE.setEventHandler(BLEDisconnected, onDisconnectEvt);
  _rx.setEventHandler(BLEWritten, onRxWrittenEvt);

  apollo3::addWakeCheck(wakeCheck);   // board.sleep() returns when the BLE link has work
  BLE_DEBUG_PRINTLN("begin: name=%s", dev_name);
}

// ATT keys connections by handle, but BLEDevice keeps its address private: parse it back from the string
// ("aa:bb:cc:dd:ee:ff", most significant byte first) and try both address types.
static uint16_t handleOf(BLEDevice& central) {
  String s = central.address();
  uint8_t a[6];
  for (int i = 0; i < 6; i++) a[5 - i] = (uint8_t)strtoul(s.substring(i * 3, i * 3 + 2).c_str(), nullptr, 16);
  for (uint8_t type = 0; type < 4; type++) {
    uint16_t h = ATT.connectionHandle(type, a);
    if (h != 0xffff) return h;
  }
  return 0xffff;
}

void SerialBLEInterface::onConnectEvt(BLEDevice central) {
  BLE_DEBUG_PRINTLN("connected %s", central.address().c_str());
  if (_instance) {
    _instance->clearBuffers();
    _instance->_conn_handle = handleOf(central);
  }
}

void SerialBLEInterface::onDisconnectEvt(BLEDevice central) {
  BLE_DEBUG_PRINTLN("disconnected");
  if (_instance) {
    _instance->clearBuffers();
    if (_instance->_isEnabled) BLE.advertise();
  }
}

void SerialBLEInterface::onRxWrittenEvt(BLEDevice central, BLECharacteristic c) {
  if (_instance) _instance->onWritten();
}

void SerialBLEInterface::onWritten() {
  size_t len = _rx.valueLength();
  if (len == 0 || len > MAX_FRAME_SIZE) {
    BLE_DEBUG_PRINTLN("onWrite: bad frame len=%u", (unsigned)len);
    return;
  }
  if (recv_queue_len >= FRAME_QUEUE_SIZE) {
    BLE_DEBUG_PRINTLN("onWrite: recv queue full, dropping frame");
    return;
  }
  recv_queue[recv_queue_len].len = len;
  memcpy(recv_queue[recv_queue_len].buf, _rx.value(), len);
  recv_queue_len++;
}

void SerialBLEInterface::sendNext() {
  if (send_queue_len == 0) return;
  if (!isConnected()) {
    send_queue_len = 0;
    return;
  }
  Frame& f = send_queue[0];
  uint16_t mtu = ATT.mtu(_conn_handle);
  if (f.len + 3 > mtu) {
    // ArduinoBLE would silently truncate the notification; drop instead (the phone must negotiate a bigger MTU)
    BLE_DEBUG_PRINTLN("sendNext: frame len=%u exceeds mtu=%u, dropping", f.len, mtu);
  } else if (!_tx.writeValue(f.buf, f.len)) {   // notify; HCI waits for a free ACL buffer
    return;                                      // not sent (link going down): retry on the next loop()
  }
  send_queue_len--;
  memmove(&send_queue[0], &send_queue[1], send_queue_len * sizeof(Frame));
}

bool SerialBLEInterface::wakeCheck() {
  // HCI events from the stack's thread wait for BLE.poll(); queued frames wait for loop()
  SerialBLEInterface* s = _instance;
  return s && s->_started && (HCITransport.available() > 0 || s->send_queue_len > 0 || s->recv_queue_len > 0);
}

void SerialBLEInterface::loop() {
  if (!_started) return;
  BLE.poll();      // runs the stack; fires the event handlers above
  sendNext();
}

void SerialBLEInterface::enable() {
  if (_isEnabled || !_started) return;
  _isEnabled = true;
  clearBuffers();
  BLE.advertise();
}

void SerialBLEInterface::disconnect() {
  if (_started) BLE.disconnect();
}

void SerialBLEInterface::disable() {
  _isEnabled = false;
  BLE_DEBUG_PRINTLN("disable");
  disconnect();
  if (_started) BLE.stopAdvertise();
}

bool SerialBLEInterface::isConnected() const {
  // _tx needs an encrypted link, so a subscription means the phone has paired
  return _isEnabled && BLE.connected() && const_cast<BLECharacteristic&>(_tx).subscribed();
}

bool SerialBLEInterface::isWriteBusy() const {
  return send_queue_len >= (FRAME_QUEUE_SIZE * 2 / 3);
}

size_t SerialBLEInterface::writeFrame(const uint8_t src[], size_t len) {
  if (len == 0 || len > MAX_FRAME_SIZE) {
    BLE_DEBUG_PRINTLN("writeFrame(), frame too big, len=%u", (unsigned)len);
    return 0;
  }
  if (!isConnected() || send_queue_len >= FRAME_QUEUE_SIZE) return 0;
  send_queue[send_queue_len].len = len;
  memcpy(send_queue[send_queue_len].buf, src, len);
  send_queue_len++;
  return len;
}

size_t SerialBLEInterface::checkRecvFrame(uint8_t dest[]) {
  if (recv_queue_len == 0) return 0;
  size_t len = recv_queue[0].len;
  memcpy(dest, recv_queue[0].buf, len);
  recv_queue_len--;
  memmove(&recv_queue[0], &recv_queue[1], recv_queue_len * sizeof(Frame));
  return len;
}
