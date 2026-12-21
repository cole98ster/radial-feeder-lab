"""Balanced three-phase radial distribution load flow in per-unit."""

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Branch:
    parent: str
    bus: str
    r_ohm: float
    x_ohm: float
    ampacity: float
    kw: float
    kvar: float


@dataclass(frozen=True)
class Solution:
    voltages: dict[str, complex]
    currents: dict[str, complex]
    losses_kw: float
    source_kva: complex
    iterations: int


class Feeder:
    def __init__(self, branches: list[Branch], base_kv: float, base_mva: float):
        if not all(math.isfinite(v) and v > 0 for v in (base_kv, base_mva)):
            raise ValueError("Base voltage and power must be positive and finite")
        self.branches = branches
        self.base_kv = base_kv
        self.base_mva = base_mva
        self.z_base = base_kv**2 / base_mva
        self.i_base = base_mva * 1000 / (math.sqrt(3) * base_kv)
        known = {"source"}
        for branch in branches:
            values = (branch.r_ohm, branch.x_ohm, branch.ampacity, branch.kw, branch.kvar)
            if not all(math.isfinite(v) for v in values):
                raise ValueError("Branch values must be finite")
            if branch.parent not in known or branch.bus in known or not branch.bus:
                raise ValueError("List branches parent-first in a connected radial tree")
            if branch.r_ohm < 0 or branch.x_ohm < 0 or branch.ampacity <= 0:
                raise ValueError("Invalid impedance or ampacity")
            known.add(branch.bus)

    def solve(self, multiplier=1.0, pv_kw=None, source_pu=1.0, tolerance=1e-9,
              max_iterations=100):
        pv_kw = {} if pv_kw is None else pv_kw
        if not math.isfinite(multiplier) or multiplier < 0 or not math.isfinite(source_pu) or source_pu <= 0:
            raise ValueError("Invalid load multiplier or source voltage")
        buses = {branch.bus for branch in self.branches}
        if any(bus not in buses or not math.isfinite(kw) or kw < 0 for bus, kw in pv_kw.items()):
            raise ValueError("PV must be nonnegative and connected to an existing load bus")
        if max_iterations < 1 or not math.isfinite(tolerance) or tolerance <= 0:
            raise ValueError("Invalid solver limit or tolerance")
        scale = self.base_mva * 1000
        demands = {b.bus: complex(b.kw * multiplier - pv_kw.get(b.bus, 0),
                                  b.kvar * multiplier) / scale for b in self.branches}
        impedance = {b.bus: complex(b.r_ohm, b.x_ohm) / self.z_base for b in self.branches}
        voltages = {bus: complex(source_pu) for bus in buses | {"source"}}

        def backward_sweep():
            if any(abs(voltages[bus]) < 1e-10 for bus in buses):
                raise RuntimeError("Voltage collapsed during load flow")
            currents = {bus: (demands[bus] / voltages[bus]).conjugate() for bus in buses}
            currents["source"] = 0j
            for branch in reversed(self.branches):
                currents[branch.parent] += currents[branch.bus]
            return currents

        for iteration in range(1, max_iterations + 1):
            currents = backward_sweep()
            updated = {"source": complex(source_pu)}
            for branch in self.branches:
                updated[branch.bus] = updated[branch.parent] - impedance[branch.bus] * currents[branch.bus]
            error = max(abs(updated[bus] - voltages[bus]) for bus in updated)
            voltages = updated
            if error <= tolerance:
                currents = backward_sweep()
                loss_pu = sum(impedance[bus].real * abs(currents[bus])**2 for bus in buses)
                source_kva = voltages["source"] * currents["source"].conjugate() * scale
                return Solution(voltages, currents, loss_pu * scale, source_kva, iteration)
        raise RuntimeError(f"Load flow did not converge in {max_iterations} iterations")
