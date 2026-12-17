// Force-included into every C++ file of the build (bringup/lora_ping/build.sh, meshcore-port/build.py).
// The SparkFun Apollo3 core's "Artemis Module" variant defines no global SPI object (VARIANT_SPI_INTFCS 0),
// but RadioLib's Arduino HAL needs a default one. Point it at the board's LoraSPI (IOM1, the RAK11720's
// internal SX1262 bus), defined in lora_ping.ino / the MeshCore variant's target.cpp.
// (Adafruit BusIO has the same assumption; the MeshCore build sets SPI_INTERFACES_COUNT=0 for it.)
#pragma once
#if defined(__cplusplus) && !defined(RADIOLIB_DEFAULT_SPI)
namespace arduino { class MbedSPI; }
extern arduino::MbedSPI LoraSPI;
#define RADIOLIB_DEFAULT_SPI LoraSPI
#endif
