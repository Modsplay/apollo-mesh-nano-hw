// MeshCore target for Apollo Mesh Nano: the global objects every MeshCore app expects.
#pragma once

#define RADIOLIB_STATIC_ONLY 1
#include <RadioLib.h>
#include <SPI.h>
#include <helpers/radiolib/RadioLibWrappers.h>
#include <helpers/radiolib/CustomSX1262Wrapper.h>
#include <helpers/ArduinoHelpers.h>
#include <helpers/SensorManager.h>
#include "ApolloNanoBoard.h"

extern arduino::MbedSPI LoraSPI;   // IOM1, the RAK11720's internal SX1262 bus
extern WRAPPER_CLASS radio_driver;
extern VolatileRTCClock rtc_clock;  // no RTC chip on Rev A: the companion app sets the time
extern SensorManager sensors;

bool radio_init();
mesh::LocalIdentity radio_new_identity();
