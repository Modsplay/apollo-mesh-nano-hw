#!/bin/sh
# Compile (and with a port argument, upload) the bring-up sketch for the RAK11720 / Apollo3.
#   ./build.sh                 compile only
#   ./build.sh /dev/ttyUSB0    compile and upload over the module's UART bootloader
# Needs: arduino-cli, core SparkFun:apollo3@2.2.1, RadioLib 7.x (see firmware/README.md).
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
FQBN=SparkFun:apollo3:sfe_artemis_module
PROPS="compiler.cxx.extra_flags=-include $HERE/radiolib_apollo3.h"
arduino-cli compile --fqbn "$FQBN" --build-property "$PROPS" --warnings default "$HERE" ${1:+--upload --port "$1"}
