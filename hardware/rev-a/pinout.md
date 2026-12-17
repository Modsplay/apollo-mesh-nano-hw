# RAK11720 pinout and Apollo3 GPIO assignments (final for Rev A draft 1)

Source: RAKwireless RAK11720 datasheet (docs.rakwireless.com), 34-pin module. Pins 12 (LoRa RF)
and 33 (BLE RF) are only present on the **no-IPEX / RF-pad variant**, the one this board needs.
Module supply is 1.8–3.6 V.

## Module pin assignments

| Pin | Module name | Net | Use |
|---|---|---|---|
| 1 | GP43 / UART1_RX | EXP_RX_MCU | Expansion UART RX (1 kΩ series) |
| 2 | GP42 / UART1_TX | EXP_TX_MCU | Expansion UART TX (1 kΩ series) |
| 3 | GP12 / ADC9 | VBAT_ADC | Switched battery divider |
| 4 | GP39 / UART0_TX | DBG_TX | Debug / RAK AT + FW update UART |
| 5 | GP40 / UART0_RX | DBG_RX | 〃 |
| 6 | GP45 | BTN_USER | User button (1 MΩ pull-up) |
| 7 | GP21 / SWDIO | SWDIO | Tag-Connect J4 |
| 8 | GP20 / SWDCK | SWCLK | Tag-Connect J4 |
| 9 | GP27 / I2C2_SCL | I2C_SCL | Expansion J6 |
| 10 | GP25 / I2C2_SDA | I2C_SDA | Expansion J6 |
| 12 | LORA RF | RF_LORA | → SKY13351 → internal / U.FL |
| 13–16 | GP7/6/5/1 (SPI0) | — | No-connect (spare) |
| 19 | GP4 | LED | Status LED via 4.7 kΩ |
| 20 | GP36 | BAT_SENSE_EN | Q5 gate (1 MΩ pull-down) |
| 21 | SWO (boot pin) | SWO | J4 + DNP 100 kΩ strap. **VERIFY the boot behaviour** |
| 22 | RST | NRST | Reset button + J4 |
| 24 | VDD | 3V3 | 10 µF + 100 nF |
| 25, 26, 31 | GP32 / GP31 / GP33 (ADC) | — | No-connect (spare) |
| 27 | GP37 | EXP_PWR_EN | → DIP5 → TPS22916 ON |
| 29 | GP44 | CHG_STAT1 | BQ25185 STAT1 (open-drain, 10 kΩ) |
| 30 | GP38 | CHG_STAT2 | BQ25185 STAT2 (open-drain, 10 kΩ) |
| 32 | GP13 / ADC8 | VBUS_DET | 1 MΩ / 1.5 MΩ from VBUS |
| 33 | BLE RF | RF_BLE | → π network → internal 2.4 GHz antenna |
| 11, 17, 18, 23, 28, 34 | GND | GND | |

RAK's page labels pins 1–2 "UART1" in the pin name but "UART2" in the description. Confirm
which Apollo3 UART instance they are when writing firmware.

## Internal SX1262 connections (inside the module)

| SX1262 | Apollo3 |
|---|---|
| NSS / SCK / MISO / MOSI | GP11 / GP8 / GP9 / GP10 |
| NRESET | GP17 |
| RF switch power (ANT_SW) | GP18 |
| DIO1 / BUSY | GP15 / GP16 |

**Still unknown:** TCXO vs crystal (and the DIO3 voltage), and whether DIO2 drives the RF switch.
`firmware/bringup/lora_ping` makes both configurable, so they can be found on a RAK11721.
