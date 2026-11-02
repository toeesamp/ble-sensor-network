"""Classify the node's wakes in PPK2 captures and average them per wake type.

Reads CSV files exported from nRF Connect Power Profiler (columns
Timestamp(ms), Current(uA), D0-D7) recorded with the firmware's phase markers
on D0-D4. Each wake is found from the current, classified from the markers
and measured; the summary gives the mean and standard deviation per type.
The per-wake values are also saved to
measurements/results/<first capture>-wakes.csv.

Usage: python measurements/analyze_wakes.py [--commit HASH] [--voltage V]
       CAPTURE.csv [CAPTURE.csv ...]
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass, field
from datetime import date
from itertools import pairwise
from pathlib import Path
import statistics

# Phase markers in D0-D4 order, as in the firmwares' phase modules.
PHASES = ("setup", "advertising", "connected", "drawing", "refresh")
SETUP, ADVERTISING, CONNECTED, DRAWING, REFRESH = range(len(PHASES))

# The node is awake while the current is above this; sleep is below 1 mA.
WAKE_THRESHOLD_UA = 5_000
# Dips below the threshold shorter than this stay part of the wake.
WAKE_MERGE_MS = 200
# Before a power-up there is no supply: the current is near zero, not the
# ~0.6 mA of sleep.
POWER_UP_BELOW_UA = 100
# A full refresh takes ~3.7 s, a partial one ~0.7 s.
FULL_REFRESH_MIN_MS = 2_000
# Longer wakes, or longer gaps before a wake, are anomalies.
ANOMALY_WAKE_MS = 15_000
ANOMALY_GAP_FACTOR = 1.5
# Sleep current is averaged from this long after a wake on.
SLEEP_SETTLE_MS = 500

# PPK2 source voltage, unless given with --voltage.
SUPPLY_VOLTAGE = 3.7
UA_MS_PER_UAH = 3_600_000

RESULTS_DIR = Path(__file__).parent / "results"


@dataclass
class Wake:
    """One wake: its time span, phase intervals and charge."""

    file: str
    start_ms: float
    end_ms: float = 0.0
    pre_current_ua: float | None = None
    charge_ua_ms: float = 0.0
    peak_ua: float = 0.0
    phase_charge_ua_ms: list[float] = field(default_factory=lambda: [0.0] * 5)
    phase_ms: list[float] = field(default_factory=lambda: [0.0] * 5)
    first_rise_ms: list[float | None] = field(default_factory=lambda: [None] * 5)
    cut_off: bool = False
    gap_before_ms: float | None = None
    kind: str = ""

    @property
    def active_ms(self) -> float:
        """Return the time from the first to the last sample above the threshold."""
        return self.end_ms - self.start_ms

    @property
    def boot_ms(self) -> float | None:
        """Return the time from the wake to the setup marker."""
        rise = self.first_rise_ms[SETUP]
        return None if rise is None else rise - self.start_ms

    @property
    def wake_to_advertise_ms(self) -> float | None:
        """Return the time from the wake to the advertising marker."""
        rise = self.first_rise_ms[ADVERTISING]
        return None if rise is None else rise - self.start_ms

    @property
    def charge_uah(self) -> float:
        """Return the charge of the whole wake in µAh."""
        return self.charge_ua_ms / UA_MS_PER_UAH


def classify(wake: Wake, median_gap_ms: float | None) -> str:
    """Return the wake's type from its markers, duration and surroundings."""
    if wake.cut_off:
        return "cut off"
    if wake.active_ms > ANOMALY_WAKE_MS or (
        wake.gap_before_ms is not None
        and median_gap_ms is not None
        and wake.gap_before_ms > ANOMALY_GAP_FACTOR * median_gap_ms
    ):
        return "anomaly"
    if wake.pre_current_ua is not None and wake.pre_current_ua < POWER_UP_BELOW_UA:
        return "power-up"
    if wake.first_rise_ms[CONNECTED] is None:
        if wake.phase_ms[REFRESH] == 0:
            return "no connection, no refresh"
        return "no connection, refresh"
    if wake.phase_ms[REFRESH] == 0:
        return "no refresh"
    if wake.phase_ms[REFRESH] < FULL_REFRESH_MIN_MS:
        return "partial refresh"
    return "full refresh"


@dataclass
class Capture:
    """The wakes and sleep current found in one CSV file."""

    wakes: list[Wake]
    sleep_ua_ms: float
    sleep_ms: float


def read_capture(path: Path) -> Capture:
    """Find the wakes in a capture, reading it one row at a time."""
    wakes: list[Wake] = []
    sleep_ua_ms = sleep_ms = 0.0
    wake: Wake | None = None
    last_above_ms = -1e18
    last_wake_end_ms = -1e18
    # Recent samples before a wake, for the current just before it starts.
    recent: list[tuple[float, float]] = []
    bits_before = "0" * len(PHASES)
    prev_ms: float | None = None
    first = True

    with path.open(newline="") as f:
        reader = csv.reader(f)
        next(reader)
        for row in reader:
            t = float(row[0])
            current = float(row[1])
            bits = row[2][: len(PHASES)]
            dt = 0.0 if prev_ms is None else t - prev_ms
            prev_ms = t

            if current > WAKE_THRESHOLD_UA:
                if wake is None:
                    pre = [c for (ts, c) in recent if t - ts <= 50]
                    wake = Wake(
                        file=path.name,
                        start_ms=t,
                        pre_current_ua=sum(pre) / len(pre) if pre else None,
                        cut_off=first,
                    )
                last_above_ms = t
            elif wake is not None and t - last_above_ms > WAKE_MERGE_MS:
                wake.end_ms = last_above_ms
                wakes.append(wake)
                last_wake_end_ms = last_above_ms
                wake = None
            first = False

            if wake is not None:
                wake.charge_ua_ms += current * dt
                wake.peak_ua = max(wake.peak_ua, current)
                for i, bit in enumerate(bits):
                    # At lower sample rates, X marks a sample during which the
                    # input changed: counted as half high.
                    share = {"1": 1.0, "X": 0.5}.get(bit, 0.0)
                    if share:
                        wake.phase_ms[i] += share * dt
                        wake.phase_charge_ua_ms[i] += share * current * dt
                        if bits_before[i] == "0" and wake.first_rise_ms[i] is None:
                            wake.first_rise_ms[i] = t
            else:
                recent.append((t, current))
                if len(recent) > 1 and t - recent[0][0] > 100:
                    recent.pop(0)
                if t - last_wake_end_ms > SLEEP_SETTLE_MS:
                    sleep_ua_ms += current * dt
                    sleep_ms += dt
            bits_before = bits

    if wake is not None:
        wake.end_ms = last_above_ms
        wake.cut_off = True
        wakes.append(wake)

    for before, after in pairwise(wakes):
        after.gap_before_ms = after.start_ms - before.end_ms
    return Capture(wakes, sleep_ua_ms, sleep_ms)


def mean_sd(values: list[float]) -> str:
    """Format the mean and standard deviation of the values."""
    if not values:
        return "-"
    if len(values) == 1:
        return f"{values[0]:.1f}"
    return f"{statistics.mean(values):.1f} ± {statistics.stdev(values):.1f}"


def write_wakes_csv(path: Path, wakes: list[Wake], commit: str) -> None:
    """Write one row per wake, the left-out ones included, for further analysis."""
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "file",
                "start_s",
                "type",
                "active_ms",
                "boot_ms",
                "wake_to_advertise_ms",
                *(f"{name}_ms" for name in PHASES),
                *(f"{name}_uah" for name in PHASES),
                "charge_uah",
                "peak_ma",
                "gap_before_s",
                "firmware_commit",
            ]
        )
        for w in wakes:
            writer.writerow(
                [
                    w.file,
                    f"{w.start_ms / 1000:.3f}",
                    w.kind,
                    f"{w.active_ms:.2f}",
                    "" if w.boot_ms is None else f"{w.boot_ms:.2f}",
                    ""
                    if w.wake_to_advertise_ms is None
                    else f"{w.wake_to_advertise_ms:.2f}",
                    *(f"{ms:.2f}" for ms in w.phase_ms),
                    *(f"{q / UA_MS_PER_UAH:.4f}" for q in w.phase_charge_ua_ms),
                    f"{w.charge_uah:.4f}",
                    f"{w.peak_ua / 1000:.1f}",
                    "" if w.gap_before_ms is None else f"{w.gap_before_ms / 1000:.3f}",
                    commit,
                ]
            )


def main() -> None:
    """Analyse the given captures and print the wakes and the summary."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("csv", nargs="+", type=Path)
    parser.add_argument(
        "--voltage",
        type=float,
        default=SUPPLY_VOLTAGE,
        help=f"supply voltage of the captures in V (default {SUPPLY_VOLTAGE})",
    )
    parser.add_argument(
        "--commit",
        default="",
        help="commit of the measured firmware (git rev-parse --short HEAD)",
    )
    args = parser.parse_args()

    print(f"Firmware commit: {args.commit or 'not given'}")
    print(f"Supply voltage:  {args.voltage} V")
    print(f"Analysed:        {date.today().isoformat()}")
    print("Captures:")
    for path in args.csv:
        print(f"  {path}")
    print()

    wakes: list[Wake] = []
    sleep_ua_ms = sleep_ms = 0.0
    for path in args.csv:
        capture = read_capture(path)
        wakes += capture.wakes
        sleep_ua_ms += capture.sleep_ua_ms
        sleep_ms += capture.sleep_ms

    gaps = [w.gap_before_ms for w in wakes if w.gap_before_ms is not None]
    median_gap = statistics.median(gaps) if gaps else None
    for wake in wakes:
        wake.kind = classify(wake, median_gap)

    print("Wakes (times in ms, charge in µAh):")
    for w in wakes:
        phases = " ".join(
            f"{name[:3]} {ms:6.0f}" for name, ms in zip(PHASES, w.phase_ms)
        )
        print(
            f"  {w.file} {w.start_ms / 1000:8.1f} s  {w.kind:25}  "
            f"active {w.active_ms:6.0f}  boot {w.boot_ms or 0:5.0f}  "
            f"to adv {w.wake_to_advertise_ms or 0:5.0f}  {phases}  "
            f"{w.charge_uah:6.2f} µAh"
        )

    print("\nPer type (mean ± standard deviation):")
    order = (
        "power-up",
        "no refresh",
        "partial refresh",
        "full refresh",
        "no connection, no refresh",
        "no connection, refresh",
    )
    for kind in order:
        group = [w for w in wakes if w.kind == kind]
        if not group:
            continue
        charges = [w.charge_uah for w in group]
        print(f"\n  {kind} ({len(group)} wakes)")
        print(f"    active time        {mean_sd([w.active_ms for w in group])} ms")
        print(
            f"    boot               {mean_sd([w.boot_ms for w in group if w.boot_ms is not None])} ms"
        )
        to_adv = [
            w.wake_to_advertise_ms for w in group if w.wake_to_advertise_ms is not None
        ]
        print(f"    wake to advertise  {mean_sd(to_adv)} ms")
        for i, name in enumerate(PHASES):
            times = [w.phase_ms[i] for w in group if w.phase_ms[i] > 0]
            charge = [
                w.phase_charge_ua_ms[i] / UA_MS_PER_UAH
                for w in group
                if w.phase_ms[i] > 0
            ]
            if times:
                print(f"    {name:18} {mean_sd(times)} ms, {mean_sd(charge)} µAh")
        mean_charge = statistics.mean(charges)
        energy_mj = mean_charge * 3.6 * args.voltage
        print(
            f"    charge per wake    {mean_sd(charges)} µAh ({energy_mj:.0f} mJ at {args.voltage} V)"
        )
        peaks = [w.peak_ua / 1000 for w in group]
        print(
            f"    peak current       {mean_sd(peaks)} mA, highest {max(peaks):.1f} mA"
        )

    excluded = [w for w in wakes if w.kind in ("anomaly", "cut off")]
    if excluded:
        print("\nLeft out of the averages:")
        for w in excluded:
            gap = (
                ""
                if w.gap_before_ms is None
                else f", gap before {w.gap_before_ms / 1000:.0f} s"
            )
            print(
                f"  {w.file} {w.start_ms / 1000:.1f} s: {w.kind}, active {w.active_ms / 1000:.1f} s{gap}"
            )

    if sleep_ms:
        print(
            f"\nSleep current: {sleep_ua_ms / sleep_ms:.1f} µA over {sleep_ms / 1000:.0f} s"
        )

    RESULTS_DIR.mkdir(exist_ok=True)
    wakes_csv = RESULTS_DIR / f"{args.csv[0].stem}-wakes.csv"
    write_wakes_csv(wakes_csv, wakes, args.commit)
    print(f"\nPer-wake values saved to {wakes_csv}")


if __name__ == "__main__":
    main()
