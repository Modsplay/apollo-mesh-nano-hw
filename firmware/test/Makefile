# Host checks for the firmware:  make -C firmware/test
# (The MeshCore board code is checked by the real Apollo3 build: python3 firmware/meshcore-port/build.py)
CXXFLAGS = -std=c++17 -Wall -Wextra -Werror -O1

# BLE passkey pairing: ArduinoBLE (installed by arduino-cli) + arduinoble-passkey.patch, on OpenSSL
ARDUINOBLE ?= $(HOME)/Arduino/libraries/ArduinoBLE
BLE_PATCH = ../meshcore-port/arduinoble-passkey.patch
BLE_DIR = .ble

test: test_battery test_ble_passkey
	./test_battery
	./test_ble_passkey

test_battery: test_battery.cpp ../common/battery.h
	$(CXX) $(CXXFLAGS) -o $@ test_battery.cpp

$(BLE_DIR)/stamp: $(BLE_PATCH)
	rm -rf $(BLE_DIR) && mkdir -p $(BLE_DIR)
	cp -r $(ARDUINOBLE) $(BLE_DIR)/ArduinoBLE
	# GIT_CEILING_DIRECTORIES: don't let git apply resolve paths against this repo (it would skip ignored .ble/)
	cd $(BLE_DIR)/ArduinoBLE && GIT_CEILING_DIRECTORIES=$(abspath $(BLE_DIR)) git apply --directory=. $(abspath $(BLE_PATCH))
	cp $(BLE_DIR)/ArduinoBLE/src/utility/btct.cpp $(BLE_DIR)/ArduinoBLE/src/utility/btct.h \
	   $(BLE_DIR)/ArduinoBLE/src/utility/PasskeyEntry.cpp $(BLE_DIR)/ArduinoBLE/src/utility/PasskeyEntry.h $(BLE_DIR)/
	touch $@

# btct.cpp is ArduinoBLE's own (warnings are upstream's, so no -Werror for it)
test_ble_passkey: test_ble_passkey.cpp $(BLE_DIR)/stamp ble_stubs/Arduino.h ble_stubs/HCI.h ble_stubs/ArduinoBLE.h
	$(CXX) -std=c++17 -O1 -w -Ible_stubs -I$(BLE_DIR) -c -o $(BLE_DIR)/btct.o $(BLE_DIR)/btct.cpp
	$(CXX) $(CXXFLAGS) -Ible_stubs -I$(BLE_DIR) -o $@ test_ble_passkey.cpp $(BLE_DIR)/PasskeyEntry.cpp $(BLE_DIR)/btct.o -lcrypto

clean:
	rm -rf test_battery test_ble_passkey $(BLE_DIR)

.PHONY: test clean
