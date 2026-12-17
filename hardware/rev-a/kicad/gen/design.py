"""Apollo Mesh Nano Rev A: complete board netlist, one block per functional group.

Part(ref, symbol, value, footprint, {pin: net}, unit=1, dnp=False, note="")
Pin numbers are the symbol's pin numbers (see symbols.py). "NC" marks an intentional no-connect.
"R?"/"C?"/"L?" references are numbered automatically in sheet order.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Part:
    ref: str
    sym: str
    value: str
    fp: str
    nets: dict[str, str]
    unit: int = 1
    dnp: bool = False
    note: str = ""


@dataclass
class Block:
    title: str
    parts: list[Part]
    note: str = ""


@dataclass
class Sheet:
    name: str
    file: str
    title: str
    blocks: list[Block]
    notes: list[str] = field(default_factory=list)


R0603 = "Resistor_SMD:R_0603_1608Metric"
R0402 = "Resistor_SMD:R_0402_1005Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0402 = "Capacitor_SMD:C_0402_1005Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
C1206 = "Capacitor_SMD:C_1206_3216Metric"
SOT23 = "Package_TO_SOT_SMD:SOT-23"
SOT363 = "Package_TO_SOT_SMD:SOT-363_SC-70-6"
SC70_5 = "Package_TO_SOT_SMD:SOT-353_SC-70-5"
JP_BR = "Jumper:SolderJumper-2_P1.3mm_Bridged_RoundedPad1.0x1.5mm"
JP_OPEN = "Jumper:SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm"
APOLLO = "apollo-mesh-nano"  # project-local footprint library (apollo-mesh-nano.pretty, see gen/footprints.py)
TC2030 = "Connector:Tag-Connect_TC2030-IDC-NL_2x03_P1.27mm_Vertical"
ANT915 = f"{APOLLO}:TI_SWRA416_868-915MHz_PadCopper"
NOT_IN_BOM = {JP_BR, JP_OPEN, TC2030, ANT915}   # board copper only: nothing to buy


def R(v, a, b, fp=R0603, dnp=False, note=""):
    return Part("R?", "R", v, fp, {"1": a, "2": b}, dnp=dnp, note=note)


def C(v, a, b="GND", fp=C0603, dnp=False, note=""):
    return Part("C?", "C", v, fp, {"1": a, "2": b}, dnp=dnp, note=note)


def DIP(pos, a, b):
    # DIP1 unit n == DIP position n (silkscreen 1..6)
    return Part("DIP1", "SW_DIP_x06", "CHS-06B", "Button_Switch_SMD:SW_DIP_SPSTx06_Slide_Copal_CHS-06B_W7.62mm_P1.27mm", {str(pos): a, str(13 - pos): b}, unit=pos)


# =====================================================================================
SHEETS: list[Sheet] = []

# ------------------------------------------------------------------ 1. USB-C + charger
SHEETS.append(Sheet("Power In", "power_in.kicad_sch", "USB-C input and BQ25185 charger", [
    Block("USB-C (power only, sink)", [
        Part("J2", "USB_C_16P", "USB4105-GF-A", "Connector_USB:USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal",
             {"A4": "VBUS", "A9": "VBUS", "B4": "VBUS", "B9": "VBUS", "A5": "CC1", "B5": "CC2",
              "A6": "NC", "B6": "NC", "A7": "NC", "B7": "NC", "A8": "NC", "B8": "NC",
              "A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "SH": "GND"}),
        R("5.1k", "CC1", "GND"), R("5.1k", "CC2", "GND"),
        Part("D1", "D_TVS", "ESD5Z5.0T1G", "Diode_SMD:D_SOD-523", {"1": "VBUS", "2": "GND"}),
        C("4.7u", "VBUS", fp=C0805),
    ], note="CC 5.1k pull-downs = UFP sink. D+/D- unused: Apollo3 has no USB."),
    Block("BQ25185 linear charger + power path", [
        Part("U2", "BQ25185", "BQ25185DLH", "Package_DFN_QFN:Texas_DLH0010A_WSON-10-1EP_2.2x2mm_P0.4mm_EP0.9x1.5mm",
             {"10": "VBUS", "4": "CHG_CE", "6": "CHG_TS", "7": "CHG_VSET", "8": "CHG_ISET",
              "1": "CHG_SYS", "2": "CHG_BAT", "9": "CHG_STAT1", "3": "CHG_STAT2", "5": "GND", "11": "GND"}),
        C("10u", "CHG_SYS", fp=C0805), C("1u", "CHG_BAT"),
        R("1M", "CHG_CE", "CHG_SYS", note="CE pull-up: charging DISABLED unless battery sheet pulls CE low"),
        R("10k", "CHG_TS", "GND", note="TS bias per datasheet when NTC unused; DNP if pack NTC used"),
        Part("JP3", "SolderJumper_Open", "NTC", JP_OPEN, {"1": "CHG_TS", "2": "BAT_NTC"}),
    ], note="CE is active-low. Thermal pad (11) to GND."),
    Block("Charge voltage (DIP 2 / DIP 6)", [
        R("10M", "CHG_VSET", "GND", note=">180k = charge disabled (default)"),
        R("18k 1%", "CHG_VSET", "VSET_42"), DIP(2, "VSET_42", "GND"),
        R("3.6k 1%", "CHG_VSET", "VSET_36"), DIP(6, "VSET_36", "GND"),
    ], note="Open=charge disabled. DIP2: 18k=4.20V LiPo. DIP6: 3.6k=3.60V LiFePO4. Both: 3.0k -> 3.6V (safe). Read at power-up."),
    Block("Charge current (DIP 4)", [
        R("3.0k 1%", "CHG_ISET", "GND"),
        R("2.0k 1%", "CHG_ISET", "ISET_HI"), DIP(4, "ISET_HI", "GND"),
    ], note="ICHG = 300 / RISET: 3.0k = 100 mA; 3.0k||2.0k = 1.2k = 250 mA."),
    Block("Status + USB detect", [
        R("10k", "CHG_STAT1", "3V3"), R("10k", "CHG_STAT2", "3V3"),
        R("1M", "VBUS", "VBUS_DET"), R("1.5M", "VBUS_DET", "GND"),
    ], note="STAT open-drain, 1k-20k pull-up per datasheet. VBUS_DET = 3.0 V at 5 V."),
], notes=["Rev A draft 1. Values from TI SLUSF65B (BQ25185). See power-architecture.md."]))

# ------------------------------------------------------------------ 2. Battery input + mode logic
SHEETS.append(Sheet("Battery", "battery.kicad_sch", "Universal battery input, charge-path isolation, sense", [
    Block("Battery connector", [
        Part("J1", "Conn_JST_PH_3_Bat", "JST-PH 3P", "Connector_JST:JST_PH_S3B-PH-SM4-TB_1x03-1MP_P2.00mm_Horizontal",
             {"1": "BAT_CONN", "2": "GND", "3": "BAT_NTC", "MP": "NC"}),
        Part("JP1", "SolderJumper_Bridged", "I_BAT", JP_BR, {"1": "BAT_CONN", "2": "VBAT_IN"}),
        C("10u", "VBAT_IN", fp=C0805),
    ], note="JP1: cut to measure battery-side current. Reverse polarity: LM66100 VIN withstands -6 V; Q1 pair blocks both ways."),
    Block("Charge-path enable (DIP 3) - fail-safe: OPEN = no charging", [
        DIP(3, "VBAT_IN", "MODE_CHG"),
        R("10M", "MODE_CHG", "GND"), C("1n", "MODE_CHG"),
        Part("Q2", "NMOS_Dual", "NTJD4001N", SOT363, {"2": "MODE_CHG", "6": "Q1_G", "1": "GND"}, unit=1),
        Part("Q2", "NMOS_Dual", "NTJD4001N", SOT363, {"5": "MODE_CHG", "3": "CHG_CE", "4": "GND"}, unit=2),
    ], note="Q2A switches Q1 on. Q2B pulls BQ25185 CE low (charge enable). Both off when DIP3 open. Q2 loads are uA, so VGS(th) <= 1.5 V is fine at VBAT >= 2.5 V."),
    Block("Charge-path disconnect (back-to-back PMOS)", [
        Part("Q1", "PMOS_Dual", "NTJD4152P", SOT363, {"6": "VBAT_IN", "1": "Q1_S", "2": "Q1_G"}, unit=1),
        Part("Q1", "PMOS_Dual", "NTJD4152P", SOT363, {"3": "CHG_BAT", "4": "Q1_S", "5": "Q1_G"}, unit=2),
        R("10M", "Q1_S", "Q1_G"),
    ], note="Common-source pair: body diodes oppose, so OFF blocks both directions."),
    Block("Discharge path: ideal-diode OR into VSYS", [
        Part("U6", "LM66100", "LM66100DCK", SOT363,
             {"1": "VBAT_IN", "3": "U6_CE", "4": "NC", "6": "VSYS", "5": "GND", "2": "GND"}),
        R("1k", "U6_CE", "VSYS", note="RCE: CE-to-VOUT (reverse-current blocking) via series R for RPP"),
        Part("U7", "LM66100", "LM66100DCK", SOT363,
             {"1": "CHG_SYS", "3": "VSYS", "4": "NC", "6": "VSYS", "5": "GND", "2": "GND"}),
        C("10u", "VSYS", fp=C0805),
    ], note="CE tied to VOUT = always-on reverse current blocking (SLVSEZ8A 8.3.2). ST unused -> GND."),
    Block("Switched battery-voltage divider", [
        Part("Q4", "PMOS", "DMG2305UX", SOT23, {"2": "VBAT_IN", "1": "Q4_G", "3": "VDIV_TOP"}),
        R("10M", "Q4_G", "VBAT_IN"),
        Part("Q5", "NMOS", "2N7002", SOT23, {"3": "Q4_G", "1": "BAT_SENSE_EN", "2": "GND"}),
        R("1M", "BAT_SENSE_EN", "GND"),
        R("1M 1%", "VDIV_TOP", "VBAT_ADC"), R("499k 1%", "VBAT_ADC", "GND"), C("100n", "VBAT_ADC"),
    ], note="High-side switched: ADC never sees VBAT. Ratio 0.333; settle 170 ms."),
], notes=["Default (all DIP OFF) is safe with ANY battery, including alkaline."]))

# ------------------------------------------------------------------ 3. Regulator
SHEETS.append(Sheet("Regulator", "regulator.kicad_sch", "TPS63900 buck-boost, 3.3 V", [
    Block("TPS63900 3.3 V buck-boost (75 nA Iq)", [
        Part("U3", "TPS63900", "TPS63900DSK", "Package_SON:WSON-10-1EP_2.5x2.5mm_P0.5mm_EP1.2x2mm",
             {"10": "VSYS", "1": "VSYS", "2": "VSYS", "3": "CFG1", "4": "CFG2", "5": "CFG3",
              "6": "3V3_REG", "9": "LX1", "7": "LX2", "8": "GND", "11": "GND"}),
        Part("L?", "L", "2.2u DFE252012F-2R2M", "Inductor_SMD:L_1008_2520Metric", {"1": "LX1", "2": "LX2"}),
        R("36.5k 1%", "CFG1", "GND"), R("0", "CFG2", "GND"), R("0", "CFG3", "GND"),
        C("10u", "VSYS", fp=C0603), C("22u", "3V3_REG", fp=C0603),
    ], note="SEL high -> VO(2): CFG1 36.5k + CFG2 0R = 3.3 V, no input limit. CFG3 0R (VO1 1.8 V, unused). >400 mA at VIN >= 2.0 V."),
    Block("Output, measurement jumper, bulk", [
        Part("JP2", "SolderJumper_Bridged", "I_3V3", JP_BR, {"1": "3V3_REG", "2": "3V3"}),
        C("100u low-leak", "3V3", fp=C1206),
    ], note="JP2: cut to measure load-side current (compare vs nRF52840)."),
]))

# ------------------------------------------------------------------ 4. MCU + RF
SHEETS.append(Sheet("MCU RF", "mcu_rf.kicad_sch", "RAK11720 (Apollo3 Blue + SX1262), LoRa and BLE RF", [
    Block("RAK11720 module (no-IPEX / RF-pad variant)", [
        Part("U1", "RAK11720", "RAK11720-9-SM-NI", f"{APOLLO}:RAK11720_NoIPEX_15.5x15mm_P1.0mm",
             {"1": "EXP_RX_MCU", "2": "EXP_TX_MCU", "3": "VBAT_ADC", "4": "DBG_TX", "5": "DBG_RX",
              "6": "BTN_USER", "7": "SWDIO", "8": "SWCLK", "9": "I2C_SCL", "10": "I2C_SDA", "11": "GND",
              "12": "RF_LORA", "13": "NC", "14": "NC", "15": "NC", "16": "NC", "17": "GND",
              "34": "GND", "33": "RF_BLE", "32": "VBUS_DET", "31": "NC", "30": "CHG_STAT2", "29": "CHG_STAT1",
              "28": "GND", "27": "EXP_PWR_EN", "26": "NC", "25": "NC", "24": "3V3", "23": "GND",
              "22": "NRST", "21": "SWO", "20": "BAT_SENSE_EN", "19": "LED", "18": "GND"}),
        C("10u", "3V3"), C("100n", "3V3", fp=C0402),
    ], note="Internal: SX1262 NSS GP11, SCK GP8, MISO GP9, MOSI GP10, RST GP17, ANT_SW GP18, DIO1 GP15, BUSY GP16."),
    Block("LoRa antenna select (DIP 1): OFF = internal", [
        DIP(1, "3V3", "ANT_SEL"), R("1M", "ANT_SEL", "GND"),
        Part("U8", "74LVC1G04", "SN74LVC1G04DCK", SC70_5, {"5": "3V3", "2": "ANT_SEL", "1": "NC", "4": "ANT_SEL_N", "3": "GND"}),
        C("100n", "3V3", fp=C0402),
        C("33p", "ANT_SEL", fp=C0402), C("33p", "ANT_SEL_N", fp=C0402),
    ], note="SKY13351: VCTL1=0/VCTL2=1 -> OUTPUT1 (internal); VCTL1=1/VCTL2=0 -> OUTPUT2 (U.FL)."),
    Block("LoRa RF path (50 ohm GCPW)", [
        C("100p", "RF_LORA", "SW_IN", fp=C0402, note="DC block (all SKY13351 RF ports must be DC blocked)"),
        Part("U4", "SKY13351-378LF", "SKY13351-378LF", f"{APOLLO}:Skyworks_MLPD-6_1x1mm_P0.35mm",
             {"5": "SW_IN", "6": "ANT_SEL", "4": "ANT_SEL_N", "1": "SW_OUT1", "3": "SW_OUT2", "2": "GND"}),
        C("100p", "SW_OUT1", "LORA_M_IN", fp=C0402),
        C("DNP", "LORA_M_IN", fp=C0402, dnp=True), R("0", "LORA_M_IN", "LORA_FEED", fp=R0402),
        C("DNP", "LORA_FEED", fp=C0402, dnp=True),
        Part("AE1", "Antenna", "TI SWRA416 PCB antenna 868/915", ANT915, {"1": "LORA_FEED"}),
        C("100p", "SW_OUT2", "UFL_RF", fp=C0402),
        Part("J3", "Conn_UFL", "U.FL", "Connector_Coaxial:U.FL_Hirose_U.FL-R-SMT-1_Vertical", {"1": "UFL_RF", "2": "GND"}),
        Part("D3", "D", "ESD601DPY", "Diode_SMD:D_0402_1005Metric", {"1": "UFL_RF", "2": "GND"}),
    ], note="Pi network: series 0R + 2x DNP shunts, tune on VNA in enclosure. SKY13351 P0.5dB +30 dBm @2.7V ctrl."),
    Block("BLE RF path", [
        C("DNP", "RF_BLE", fp=C0402, dnp=True), R("0", "RF_BLE", "BLE_FEED", fp=R0402),
        C("DNP", "BLE_FEED", fp=C0402, dnp=True),
        Part("AE2", "Antenna_Chip", "Johanson 2450AT18A100", "RF_Antenna:Johanson_2450AT18x100", {"1": "BLE_FEED", "2": "NC"}),
    ], note="Keep AE2 at the opposite board end from AE1."),
]))

# ------------------------------------------------------------------ 5. User I/O, debug, expansion
SHEETS.append(Sheet("IO", "io.kicad_sch", "User I/O, SWD/UART debug, expansion port", [
    Block("Button, reset, LED", [
        Part("SW1", "SW_Push", "USER B3U-3000P", "Button_Switch_SMD:SW_SPST_B3U-3000P", {"1": "BTN_USER", "2": "GND"}),
        R("1M", "BTN_USER", "3V3"),
        Part("SW2", "SW_Push", "RESET B3U-1000P", "Button_Switch_SMD:SW_SPST_B3U-1000P", {"1": "NRST", "2": "GND"}),
        R("4.7k", "LED", "LED_A"),
        Part("D2", "LED", "LTST-C191KGKT", "LED_SMD:LED_0603_1608Metric", {"2": "LED_A", "1": "GND"}),
    ]),
    Block("Debug: SWD (Tag-Connect) + UART pads", [
        Part("J4", "Conn_TC2030_SWD", "TC2030-NL", TC2030,
             {"1": "3V3", "2": "SWDIO", "3": "NRST", "4": "SWCLK", "5": "GND", "6": "SWO"}),
        R("100k", "SWO", "GND", dnp=True, note="SWO is the Apollo3 boot pin: strap option, VERIFY"),
        Part("J5", "Conn_UART_Pads", "UART pads", f"{APOLLO}:TestPads_1x03_P1.5mm_D1.0mm", {"1": "DBG_TX", "2": "DBG_RX", "3": "GND"}),
    ], note="UART0 (GP39/GP40) is the RAK AT/FW-update port."),
    Block("Expansion port (DIP 5 = hard power enable)", [
        DIP(5, "EXP_PWR_EN", "EXP_ON"),
        Part("U5", "TPS22916", "TPS22916CYFP", f"{APOLLO}:Texas_YFP0004_DSBGA-4_0.78x0.78mm_Layout2x2_P0.4mm", {"A2": "3V3", "B2": "EXP_ON", "A1": "3V3_EXP", "B1": "GND"}),
        C("100n", "3V3", fp=C0402), C("1u", "3V3_EXP"),
        R("4.7k", "I2C_SDA", "3V3_EXP"), R("4.7k", "I2C_SCL", "3V3_EXP"),
        R("1k", "EXP_TX_MCU", "EXP_TX"), R("1k", "EXP_RX", "EXP_RX_MCU"),
        Part("J6", "Conn_JST_SH_6_Exp", "JST-SH 6P", "Connector_JST:JST_SH_SM06B-SRSS-TB_1x06-1MP_P1.00mm_Horizontal",
             {"1": "3V3_EXP", "2": "GND", "3": "EXP_TX", "4": "EXP_RX", "5": "I2C_SDA", "6": "I2C_SCL", "MP": "NC"}),
    ], note="ON has a 750k smart pull-down; DIP5 open = port unpowered. Pull-ups on switched rail; 1k series limits UART backfeed."),
]))
