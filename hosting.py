"""Hosting capacity and 24-hour operation studies for the example feeder.

Uses the same balanced load flow as study.py. All profiles are synthetic.
"""

import argparse
import csv
from pathlib import Path

from study import load_feeder

V_MIN, V_MAX, THERMAL_PCT = 0.95, 1.05, 100.0
DAILY_PV_KW = {"B4": 600.0, "B6": 350.0}


def loading_pct(feeder, result):
    return {b.bus: abs(result.currents[b.bus]) * feeder.i_base / b.ampacity * 100
            for b in feeder.branches}


def pv_limit(feeder, bus, kw, multiplier, source_pu=1.0):
    """Name the limit that PV of this size breaks at one bus, or None if acceptable."""
    try:
        result = feeder.solve(multiplier, {bus: kw}, source_pu)
    except RuntimeError:
        return "no convergence"
    if max(abs(v) for v in result.voltages.values()) > V_MAX:
        return "overvoltage"
    if max(loading_pct(feeder, result).values()) > THERMAL_PCT:
        return "thermal"
    return None


def hosting_capacity(feeder, bus, multiplier=0.4, source_pu=1.0, tolerance_kw=0.5):
    """Largest unity-power-factor PV at one bus, by bisection: (kW, limiting constraint).

    Undervoltage is not a PV limit, because unity-power-factor PV raises voltage here.
    """
    limit = pv_limit(feeder, bus, 0.0, multiplier, source_pu)
    if limit:
        raise ValueError(f"Feeder already breaks a limit without PV: {limit}")
    low, high = 0.0, 100.0
    while (limit := pv_limit(feeder, bus, high, multiplier, source_pu)) is None:
        low, high = high, high * 2
    while high - low > tolerance_kw:
        middle = (low + high) / 2
        found = pv_limit(feeder, bus, middle, multiplier, source_pu)
        if found is None:
            low = middle
        else:
            high, limit = middle, found
    return low, limit


def load_profile(path):
    with open(path, newline="", encoding="utf-8") as file:
        return [(int(r["hour"]), float(r["load_multiplier"]), float(r["pv_fraction"]))
                for r in csv.DictReader(file)]


def daily_study(feeder, profile, pv_kw):
    """Solve each hour independently; each hour's power is held for one hour of energy."""
    rows = []
    for hour, multiplier, fraction in profile:
        result = feeder.solve(multiplier, {bus: kw * fraction for bus, kw in pv_kw.items()})
        magnitudes = [abs(v) for v in result.voltages.values()]
        rows.append({"hour": hour, "min_voltage_pu": round(min(magnitudes), 5),
                     "max_voltage_pu": round(max(magnitudes), 5),
                     "max_loading_pct": round(max(loading_pct(feeder, result).values()), 2),
                     "source_kw": round(result.source_kva.real, 2),
                     "loss_kw": round(result.losses_kw, 3)})
    return rows


def summarize(rows):
    return {"loss_kwh": round(sum(r["loss_kw"] for r in rows), 1),
            "import_kwh": round(sum(max(r["source_kw"], 0) for r in rows), 1),
            "export_kwh": round(sum(max(-r["source_kw"], 0) for r in rows), 1),
            "undervoltage_hours": sum(r["min_voltage_pu"] < V_MIN for r in rows),
            "min_voltage_pu": min(r["min_voltage_pu"] for r in rows),
            "max_voltage_pu": max(r["max_voltage_pu"] for r in rows)}


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def plot(capacity, without_pv, with_pv, output):
    import matplotlib.pyplot as plt

    fig, (bars, volts) = plt.subplots(1, 2, figsize=(12, 4.8), gridspec_kw={"width_ratios": [1, 1.4]})
    colors = {"overvoltage": "#bf5b35", "thermal": "#176b87", "no convergence": "#6b7280"}
    drawn = bars.bar([r["bus"] for r in capacity], [r["hosting_kw"] / 1000 for r in capacity],
                     color=[colors[r["limit"]] for r in capacity])
    bars.bar_label(drawn, fmt="%.2f", padding=3)
    for name in dict.fromkeys(r["limit"] for r in capacity):
        bars.bar(0, 0, color=colors[name], label=f"{name.capitalize()} limit")
    bars.set(title="PV hosting capacity, one bus at a time", ylabel="PV (MW)",
             ylim=(0, max(r["hosting_kw"] for r in capacity) / 1000 * 1.15))
    bars.legend(frameon=False)
    for rows, color, label in [(without_pv, "#6b7280", "No PV"), (with_pv, "#35845b", "950 kW PV")]:
        volts.plot([r["hour"] for r in rows], [r["min_voltage_pu"] for r in rows], "o-",
                   color=color, label=label, markersize=4)
    volts.axhline(V_MIN, color="#bf5b35", linestyle=":", label="0.95 p.u. threshold")
    volts.set(title="Lowest bus voltage through the day", xlabel="Hour", ylabel="Voltage (p.u.)",
              xticks=range(0, 24, 3))
    volts.legend(frameon=False)
    for ax in (bars, volts):
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(alpha=0.18, axis="y")
        ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(output / "hosting_study.png", dpi=160)
    plt.close(fig)


def main():
    root = Path(__file__).parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--feeder", type=Path, default=root / "examples/feeder.csv")
    parser.add_argument("--profile", type=Path, default=root / "examples/daily_profile.csv")
    parser.add_argument("--light-load", type=float, default=0.4)
    parser.add_argument("--output", type=Path, default=Path("results"))
    parser.add_argument("--plot", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    feeder, profile = load_feeder(args.feeder), load_profile(args.profile)

    capacity = []
    for branch in feeder.branches:
        kw, limit = hosting_capacity(feeder, branch.bus, args.light_load)
        capacity.append({"bus": branch.bus, "hosting_kw": round(kw), "limit": limit})
        print(f"{branch.bus}: {kw:7.0f} kW, limited by {limit}")
    write_csv(args.output / "hosting_capacity.csv", capacity)

    days = {"No PV": daily_study(feeder, profile, {}),
            "950 kW PV": daily_study(feeder, profile, DAILY_PV_KW)}
    write_csv(args.output / "daily_results.csv",
              [{"case": case, **row} for case, rows in days.items() for row in rows])
    for case, rows in days.items():
        print(f"{case}: {summarize(rows)}")
    if args.plot:
        plot(capacity, *days.values(), args.output)


if __name__ == "__main__":
    main()
