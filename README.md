# Radial Feeder Lab

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white) ![Analysis](https://img.shields.io/badge/Power%20systems-Distribution%20load%20flow-176b87)

A reproducible Python simulation of a balanced three-phase distribution feeder. The case study explores voltage drop, conductor loading, resistive losses, and the effect of distributed solar generation under different demand conditions.

![Voltage and losses across four simulated operating scenarios](results/feeder_study.png)

## Engineering question

How do changes in demand and distributed solar generation affect a radial 12.47 kV feeder? Can a simple power-flow algorithm identify undervoltage, line loading, losses and reverse power flow?

The feeder is a synthetic seven-bus network with individually specified line impedances, ampacities, and real/reactive loads. Every result can be reproduced from the input CSV.

```mermaid
graph LR
    S[Source] --- B1
    B1 --- B2
    B2 --- B3
    B3 --- B4[Bus 4 + PV]
    B2 --- B5
    B5 --- B6[Bus 6 + PV]
```

## Results

| Scenario | Minimum voltage | Maximum loading | Losses | Source real power |
| :--- | ---: | ---: | ---: | ---: |
| Base load | 0.9613 p.u. | 54.2% | 62.50 kW | 2,252.50 kW |
| Peak load (160%) | 0.9367 p.u. | 88.6% | 166.96 kW | 3,670.96 kW |
| Peak load + 950 kW PV | 0.9575 p.u. | 64.0% | 84.41 kW | 2,638.41 kW |
| Light load (40%) + 950 kW PV | 0.9994 p.u. | 18.8% | 3.61 kW | −70.39 kW |

- Peak demand creates undervoltage at B3, B4 and B6 relative to the study's assumed 0.95 p.u. lower threshold.
- Adding unity-power-factor PV at B4 and B6 reduces peak feeder losses by approximately 49.4% and raises the minimum voltage above 0.95 p.u.
- During light demand, generation exceeds net consumption and approximately 70 kW flows back through the source.

## Method

The model uses a backward/forward sweep with constant-power loads. All powers are balanced three-phase totals on a 1 MVA base and voltages use a 12.47 kV line-to-line base.

1. Calculate each load current with $I_i = (S_i/V_i)^*$, including generation as negative real demand.
2. Sum downstream currents in the backward sweep using Kirchhoff's current law.
3. Update bus voltages in the forward sweep using $V_i = V_{parent} - Z_i I_i$.
4. Iterate until the maximum complex voltage change is below $10^{-9}$ p.u. or report nonconvergence.
5. Convert branch currents to amperes and compute total real loss using $\sum R_i |I_i|^2$ in per-unit, scaled to kW.

For each scenario, the CSV results include per-bus voltage, branch current, percent ampacity, and flags for the assumed 0.95–1.05 p.u. voltage band and 100% thermal threshold.

## Run the study

```bash
git clone https://github.com/cole98ster/radial-feeder-lab.git
cd radial-feeder-lab
python study.py
python -m unittest discover -s tests -v
```

The solver and CSV results require only Python's standard library. To regenerate the chart install Matplotlib.

```bash
python -m pip install -r requirements.txt
python study.py --plot
```

The checked-in example includes the four default scenarios. Modify `examples/feeder.csv` to change line impedances and loads, or edit the scenario definitions in `study.py` to compare generation and demand dispatches. Custom input branches must be listed parent-first. The default scenarios expect B4 and B6 as PV buses.

## Verification

Seven automated tests cover no-load behavior, real/reactive power balance, current conservation, a closed-form two-bus resistive solution, PV voltage support and export, topology checks, and nonconvergence. The example CI workflow in `examples/ci-checks.yml` can be moved to `.github/workflows/checks.yml` to run the tests and the example study on pushes and pull requests.

## Assumptions and scope

This is an educational, AI-assisted portfolio simulation using synthetic inputs. It represents a balanced radial steady-state circuit with constant-power loads and unity-power-factor generation. Voltage regulation, shunt capacitance, transformer models, time series, protection coordination, unbalanced phases, and validated utility data are outside the present model.

Study thresholds are illustrative engineering assumptions. The model is intended for learning, reproducible analysis and discussion.

## Next steps

- Compare results against an established distribution-system solver using the same topology and inputs.
- Add hourly demand/PV profiles and a hosting-capacity sweep.
- Introduce tap-changing regulation and reactive-power control.
