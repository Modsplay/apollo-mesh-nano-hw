#!/usr/bin/env python3
"""Apollo Mesh Nano power and runtime calculator.

Every figure here is a model and none of it is measured. Replace the constants in
COMPONENTS with Joulescope or PPK2 readings once Rev A boards exist.

Usage:
  python3 power_budget.py                     # print every standard table
  python3 power_budget.py --chem lipo --mah 1200 --rx-duty 1.0 --tx-per-hour 6
  python3 power_budget.py --selftest
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass

USABLE = 0.85          # usable capacity x conversion efficiency
V_SYS = 3.3            # regulated rail

# Nominal volts per pack (2S for alkaline).
CHEM_VNOM = {"lipo": 3.7, "lifepo4": 3.2, "alkaline": 3.0}

# Currents in mA at 3.3 V, from datasheets and the chat's estimates (UNVERIFIED).
COMPONENTS = {
    "lora_rx": 4.6,          # SX1262 RX, boosted gain off; LDO vs DC-DC changes this
    "lora_tx_10dbm": 25.0,
    "lora_tx_22dbm": 118.0,
    "lora_sleep": 0.0006,
    "apollo_active": 0.29,   # ~6 uA/MHz @ 48 MHz
    "apollo_sleep": 0.001,
    "nrf52840_active": 3.3,
    "board_static": 0.2,     # regulator, ideal diodes, pull-downs, LED off, BLE idle share
    "gps_active": 8.0,
}


@dataclass
class Load:
    rx_duty: float = 1.0        # fraction of time the LoRa receiver is on
    cpu_duty: float = 0.10      # fraction of time the MCU is awake
    tx_per_hour: float = 0.0    # transmitted packets per hour
    tx_airtime_s: float = 0.4   # per packet
    tx_dbm: int = 22
    mcu: str = "apollo3"        # or "nrf52840"
    gps_interval_s: float | None = None  # None = expansion port off
    gps_fix_s: float = 30.0

    def avg_ma(self) -> float:
        c = COMPONENTS
        radio = self.rx_duty * c["lora_rx"] + (1 - self.rx_duty) * c["lora_sleep"]
        mcu_active = c["apollo_active"] if self.mcu == "apollo3" else c["nrf52840_active"]
        mcu = self.cpu_duty * mcu_active + (1 - self.cpu_duty) * c["apollo_sleep"]
        tx_ma = c["lora_tx_22dbm"] if self.tx_dbm >= 20 else c["lora_tx_10dbm"]
        tx = tx_ma * self.tx_per_hour * self.tx_airtime_s / 3600.0
        gps = 0.0
        if self.gps_interval_s:
            gps = c["gps_active"] * min(1.0, self.gps_fix_s / self.gps_interval_s)
        return radio + mcu + tx + gps + c["board_static"]


def runtime_h_battery_side(mah: float, ma: float) -> float:
    """Chat model used for Rev 0.4 tables: current measured at the battery."""
    return mah * USABLE / ma


def runtime_h_energy(mah: float, chem: str, ma_at_3v3: float, cells_in_series: int = 1) -> float:
    """Energy model: battery Wh x efficiency / system power at 3.3 V."""
    wh = mah / 1000 * CHEM_VNOM[chem]
    return wh * USABLE / (V_SYS * ma_at_3v3 / 1000)


def pulse_cap_farads(i_ma: float, t_s: float, dv: float) -> float:
    return (i_ma / 1000) * t_s / dv


def days(h: float) -> str:
    return f"{h / 24:6.1f} d"


def table(title: str, rows: list[tuple], headers: tuple) -> None:
    print(f"\n## {title}")
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows)]
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    print(fmt.format(*headers))
    print(fmt.format(*["-" * w for w in widths]))
    for r in rows:
        print(fmt.format(*r))


def standard_report() -> None:
    print("# Apollo Mesh Nano: modelled runtimes (UNMEASURED)")
    print(f"usable x efficiency = {USABLE}, rail = {V_SYS} V")

    a = Load(mcu="apollo3").avg_ma()
    n = Load(mcu="nrf52840").avg_ma()
    table("MCU comparison, continuous RX, CPU 10% awake, no TX", [
        ("nRF52840", f"{n:.2f} mA", days(runtime_h_battery_side(500, n))),
        ("Apollo3 Blue", f"{a:.2f} mA", days(runtime_h_battery_side(500, a))),
        ("Apollo3 gain", f"{(1 - a / n) * 100:.1f}% less current", f"+{(n / a - 1) * 100:.1f}% runtime"),
    ], ("MCU", "avg current", "500 mAh"))

    rows = []
    for mah in (150, 300, 500, 1000, 1200, 2000, 3000, 5000):
        rows.append((f"{mah} mAh", days(runtime_h_battery_side(mah, 5.0))))
    table("LiPo, 5 mA battery-side (Rev 0.4 model)", rows, ("capacity", "runtime"))

    rows = [
        ("2x AAA alkaline", "1000", days(runtime_h_energy(1000, "alkaline", 5.0))),
        ("2x AA alkaline", "2500", days(runtime_h_energy(2500, "alkaline", 5.0))),
        ("LiPo", "1000", days(runtime_h_energy(1000, "lipo", 5.0))),
        ("LiFePO4", "1000", days(runtime_h_energy(1000, "lifepo4", 5.0))),
        ("LiPo (keyfob)", "500", days(runtime_h_energy(500, "lipo", 5.0))),
        ("LiPo 603450", "1200", days(runtime_h_energy(1200, "lipo", 5.0))),
        ("LiPo 804050", "2000", days(runtime_h_energy(2000, "lipo", 5.0))),
    ]
    table("By chemistry, 5 mA at 3.3 V (energy model)", rows, ("battery", "mAh", "runtime"))

    rows = []
    for label, kw in [
        ("Continuous RX, light traffic", dict(rx_duty=1.0, tx_per_hour=6)),
        ("Continuous RX, busy mesh", dict(rx_duty=1.0, tx_per_hour=60)),
        ("RX duty-cycled 40%", dict(rx_duty=0.4, tx_per_hour=6)),
        ("RX duty-cycled 10% (mailbox)", dict(rx_duty=0.1, tx_per_hour=2, cpu_duty=0.02)),
        ("Beacon: RX off, 1 TX/h", dict(rx_duty=0.0, tx_per_hour=1, cpu_duty=0.001)),
    ]:
        ma = Load(**kw).avg_ma()
        rows.append((label, f"{ma:.3f} mA", days(runtime_h_energy(1000, "lipo", ma))))
    table("Operating modes, 1000 mAh LiPo, +22 dBm TX, 0.4 s airtime", rows,
          ("mode", "avg", "runtime"))

    rows = []
    for label, iv in [("off (SW5 OFF)", None), ("continuous", 1), ("every 1 min", 60),
                      ("every 5 min", 300), ("every 15 min", 900), ("every 30 min", 1800)]:
        ma = Load(gps_interval_s=iv).avg_ma()
        rows.append((label, f"{ma:.2f} mA", days(runtime_h_energy(1000, "lipo", ma))))
    table("External GPS on expansion port, 1000 mAh LiPo", rows, ("GPS", "avg", "runtime"))

    c = pulse_cap_farads(118, 0.5, 0.3)
    print(f"\n## Pulse capacitor (coin-cell idea, dropped in Rev 0.4)\n"
          f"118 mA for 500 ms with 0.30 V droop needs >= {c:.3f} F ({c * 1e6:,.0f} uF)")


def selftest() -> None:
    # Figures quoted in the design chat; the model must reproduce them.
    def close(x, y, tol=0.06):
        assert abs(x - y) <= tol, (x, y)

    close(runtime_h_battery_side(1000, 5) / 24, 7.1)
    close(runtime_h_battery_side(5000, 5) / 24, 35.4)
    close(runtime_h_energy(1000, "lipo", 5) / 24, 7.9)
    close(runtime_h_energy(1000, "lifepo4", 5) / 24, 6.9)
    close(runtime_h_energy(1000, "alkaline", 5) / 24, 6.4)
    close(runtime_h_energy(2500, "alkaline", 5) / 24, 16.1)
    close(runtime_h_energy(500, "lipo", 5) / 24, 3.97)  # chat quoted 3.9 (truncated)
    close(Load(mcu="nrf52840").avg_ma(), 5.13, 0.01)
    close(Load(mcu="apollo3").avg_ma(), 4.83, 0.01)
    close(pulse_cap_farads(118, 0.5, 0.3), 0.1967, 0.001)
    assert Load(rx_duty=0).avg_ma() < Load().avg_ma()
    assert Load(gps_interval_s=60).avg_ma() > Load(gps_interval_s=900).avg_ma() > Load().avg_ma()
    print("selftest OK")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--chem", choices=CHEM_VNOM)
    ap.add_argument("--mah", type=float, default=1000)
    ap.add_argument("--rx-duty", type=float, default=1.0)
    ap.add_argument("--cpu-duty", type=float, default=0.10)
    ap.add_argument("--tx-per-hour", type=float, default=6)
    ap.add_argument("--tx-dbm", type=int, default=22)
    ap.add_argument("--gps-interval", type=float, default=None, help="seconds between fixes")
    args = ap.parse_args()

    if args.selftest:
        selftest()
    elif args.chem:
        load = Load(rx_duty=args.rx_duty, cpu_duty=args.cpu_duty, tx_per_hour=args.tx_per_hour,
                    tx_dbm=args.tx_dbm, gps_interval_s=args.gps_interval)
        ma = load.avg_ma()
        h = runtime_h_energy(args.mah, args.chem, ma)
        print(f"{args.chem} {args.mah:.0f} mAh, avg {ma:.3f} mA at 3.3 V -> {h:.0f} h ({h / 24:.1f} days)")
    else:
        standard_report()


if __name__ == "__main__":
    main()
