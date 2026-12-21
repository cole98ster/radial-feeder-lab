"""Run a reproducible synthetic 12.47 kV distribution feeder study."""

import argparse
import csv
from pathlib import Path
from feeder import Branch, Feeder


SCENARIOS = {
    "Base load": (1.0, {}),
    "Peak load": (1.6, {}),
    "Peak + PV": (1.6, {"B4": 600.0, "B6": 350.0}),
    "Light load + PV": (0.4, {"B4": 600.0, "B6": 350.0}),
}


def load_feeder(path):
    with open(path, newline="", encoding="utf-8") as file:
        branches = [Branch(row["parent"], row["bus"], *[float(row[key]) for key in
                    ("r_ohm", "x_ohm", "ampacity", "kw", "kvar")]) for row in csv.DictReader(file)]
    return Feeder(branches, base_kv=12.47, base_mva=1.0)


def write_results(feeder, output):
    output.mkdir(parents=True, exist_ok=True)
    summaries, details = [], []
    for name, (multiplier, pv) in SCENARIOS.items():
        result = feeder.solve(multiplier, pv)
        voltages = {bus: abs(voltage) for bus, voltage in result.voltages.items()}
        loading = {b.bus: abs(result.currents[b.bus]) * feeder.i_base / b.ampacity * 100
                   for b in feeder.branches}
        min_bus = min(voltages, key=voltages.get)
        summaries.append({"scenario": name, "min_voltage_pu": round(voltages[min_bus], 5),
                          "min_bus": min_bus, "max_voltage_pu": round(max(voltages.values()), 5),
                          "max_loading_pct": round(max(loading.values()), 2),
                          "source_kw": round(result.source_kva.real, 2),
                          "loss_kw": round(result.losses_kw, 2), "iterations": result.iterations})
        for b in feeder.branches:
            details.append({"scenario": name, "bus": b.bus, "parent": b.parent,
                            "voltage_pu": round(voltages[b.bus], 6),
                            "current_a": round(abs(result.currents[b.bus]) * feeder.i_base, 3),
                            "loading_pct": round(loading[b.bus], 3),
                            "voltage_flag": not 0.95 <= voltages[b.bus] <= 1.05,
                            "thermal_flag": loading[b.bus] > 100})
    for filename, rows in [("summary.csv", summaries), ("bus_results.csv", details)]:
        with (output / filename).open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    return summaries, details


def plot_results(summaries, details, output):
    import matplotlib.pyplot as plt

    colors = ["#176b87", "#bf5b35", "#35845b", "#8858a7"]
    fig, (voltage, loss) = plt.subplots(1, 2, figsize=(12, 5), gridspec_kw={"width_ratios": [1.6, 1]})
    for color, summary in zip(colors, summaries):
        rows = [row for row in details if row["scenario"] == summary["scenario"]]
        voltage.plot([r["bus"] for r in rows], [r["voltage_pu"] for r in rows], "o",
                     color=color, label=summary["scenario"], markersize=5)
    voltage.axhline(0.95, color="#6b7280", linestyle=":", label="Study threshold")
    voltage.axhline(1.05, color="#6b7280", linestyle=":")
    voltage.set(ylabel="Voltage (p.u.)", title="Bus voltage comparison", ylim=(0.90, 1.06))
    voltage.legend(fontsize=9, loc="lower right")
    bars = loss.barh([row["scenario"] for row in summaries], [row["loss_kw"] for row in summaries], color=colors)
    loss.bar_label(bars, fmt="%.1f", padding=4)
    loss.set(xlabel="Resistive loss (kW)", title="Total feeder loss", xlim=(0, max(r["loss_kw"] for r in summaries) * 1.2))
    loss.invert_yaxis()
    for ax in (voltage, loss):
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(alpha=0.18)
        ax.set_axisbelow(True)
    fig.suptitle("Distribution feeder | Load and solar sensitivity", fontsize=17, fontweight="bold")
    fig.tight_layout()
    fig.savefig(output / "feeder_study.png", dpi=160, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--feeder", type=Path, default=Path(__file__).parent / "examples/feeder.csv")
    parser.add_argument("--output", type=Path, default=Path("results"))
    parser.add_argument("--plot", action="store_true")
    args = parser.parse_args()
    summary, details = write_results(load_feeder(args.feeder), args.output)
    if args.plot:
        plot_results(summary, details, args.output)
    for row in summary:
        print(f"{row['scenario']:18} Vmin={row['min_voltage_pu']:.4f} pu | "
              f"loss={row['loss_kw']:.2f} kW | loading={row['max_loading_pct']:.1f}%")
