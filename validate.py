"""Compare this solver with pandapower's Newton-Raphson AC power flow.

Requires: python -m pip install -r requirements-validation.txt
"""

import argparse
import csv
from pathlib import Path

import pandapower as pp

from study import SCENARIOS, load_feeder


def solve_pandapower(feeder, multiplier, pv_kw):
    net = pp.create_empty_network()
    buses = {"source": pp.create_bus(net, vn_kv=feeder.base_kv)}
    pp.create_ext_grid(net, buses["source"], vm_pu=1.0)
    for b in feeder.branches:
        buses[b.bus] = pp.create_bus(net, vn_kv=feeder.base_kv)
        # A 1 km line, so per-km values equal the branch totals. No shunt capacitance.
        pp.create_line_from_parameters(net, buses[b.parent], buses[b.bus], length_km=1,
                                       r_ohm_per_km=b.r_ohm, x_ohm_per_km=b.x_ohm,
                                       c_nf_per_km=0, max_i_ka=b.ampacity / 1000)
        pp.create_load(net, buses[b.bus], b.kw * multiplier / 1000, b.kvar * multiplier / 1000)
    for bus, kw in pv_kw.items():
        pp.create_sgen(net, buses[bus], kw / 1000)
    pp.runpp(net, algorithm="nr", tolerance_mva=1e-9, numba=False)
    voltages = {bus: net.res_bus.vm_pu.at[index] for bus, index in buses.items()}
    loading = dict(zip([b.bus for b in feeder.branches], net.res_line.loading_percent))
    return voltages, loading, net.res_line.pl_mw.sum() * 1000


def compare(feeder):
    rows = []
    for name, (multiplier, pv_kw) in SCENARIOS.items():
        ours = feeder.solve(multiplier, pv_kw)
        voltages, loading, losses = solve_pandapower(feeder, multiplier, pv_kw)
        rows.append({
            "scenario": name,
            "max_voltage_diff_pu": max(abs(abs(ours.voltages[b]) - v) for b, v in voltages.items()),
            "max_loading_diff_pct": max(
                abs(abs(ours.currents[b.bus]) * feeder.i_base / b.ampacity * 100 - loading[b.bus])
                for b in feeder.branches),
            "loss_kw": ours.losses_kw, "pandapower_loss_kw": losses})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("results/validation.csv"))
    args = parser.parse_args()
    rows = compare(load_feeder(Path(__file__).parent / "examples/feeder.csv"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(rows[0])
        for r in rows:
            writer.writerow([r["scenario"], f"{r['max_voltage_diff_pu']:.1e}",
                             f"{r['max_loading_diff_pct']:.1e}", f"{r['loss_kw']:.4f}",
                             f"{r['pandapower_loss_kw']:.4f}"])
    failed = False
    for r in rows:
        bad = (r["max_voltage_diff_pu"] > 1e-6 or r["max_loading_diff_pct"] > 1e-3
               or abs(r["loss_kw"] - r["pandapower_loss_kw"]) > 1e-3)
        failed |= bad
        print(f"{r['scenario']:16} dV={r['max_voltage_diff_pu']:.1e} pu  "
              f"loss {r['loss_kw']:.4f} / {r['pandapower_loss_kw']:.4f} kW  {'FAIL' if bad else 'ok'}")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
