# MCU ↔ FPGA Peripheral Hub

![CI](https://github.com/NICKSP1083/hub-fpga/actions/workflows/ci.yml/badge.svg)

A small SPI-to-registers bridge for an FPGA, built as a **design verification** portfolio project: the RTL is deliberately simple, and most of the work is proving it correct.

```
        MCU (SPI master)                    FPGA (this design)
   +--------------------+  SCLK/CS/MOSI   +--------------------------------+
   |                    | --------------> | spi_slave --> hub_regs --> GPIO |
   |                    | <-------------- |                  |              |
   +--------------------+   MISO, irq     +------------------+--------------+
```

- SPI slave, mode 0, 16-bit frames: `R/W | ADDR[6:0] | DATA[7:0]`.
- Eight registers: `ID`, `VERSION`, `SCRATCH`, `GPIO_DIR`, `GPIO_OUT`, `GPIO_IN`, `IRQ_STATUS` (write-1-to-clear) and `IRQ_ENABLE`.
- Rising-edge detection on 8 GPIO inputs with a level interrupt.
- Full specification with numbered requirements: [`docs/spec.md`](docs/spec.md).

## How it is verified

The plan is in [`docs/vplan.md`](docs/vplan.md); every requirement has at least one method.

| Method | What it does |
|---|---|
| Constrained-random and directed tests | cocotb testbench: timed SPI driver (any SCLK speed and phase), passive monitor, Python reference model, scoreboard |
| Functional coverage | 93 bins with `cocotb-coverage` (addresses, frame lengths, SCLK speed and phase, interrupt scenarios, reset) |
| Code coverage | Verilator: lines, toggles, branches, expressions |
| Formal verification | SymbiYosys proofs by k-induction (register rules, W1C, edge never lost, MISO rules, reset behavior) |
| Mutation analysis | 17 deliberate RTL bugs; each must be caught by the tests and, where possible, by formal |

## Results

Measured with Icarus Verilog 12.0, cocotb 2.1.0, Verilator 5.055 and SymbiYosys 0.71 on Ubuntu 24.04.

The CI pins OSS CAD Suite 2026-11-24 (the version used for these numbers) and reproduces them on a clean runner; see the Actions tab. The simulation job uses Ubuntu's Icarus Verilog and the versions in `requirements.txt`.


| | Result |
|---|---|
| Tests | 31 of 31 pass (Icarus and Verilator), across several random seeds |
| Functional coverage | 93 of 93 bins (100%) |
| Code coverage | Lines 97.8%, toggles 100%, branches 97.7%, expressions 94.3% |
| Formal | All properties proven; cover scenarios reachable |
| Mutations | 17 of 17 caught by the simulation environment; 15 of 17 by formal (the other two are data-path errors, which simulation catches) |

## Synthesis (iCE40 UP5k)

Yosys and nextpnr-ice40, target iCE40 UP5k in the SG48 package, 12 MHz clock. The top level is [`fpga/ice40_top.v`](fpga/ice40_top.v): a reset synchronizer and tri-state pads around `hub_top`.

| | Result |
|---|---|
| Logic cells | 200 of 5280 (3.8%): 115 LUT4, 100 flip-flops |
| I/O pins | 15 of 39 (7 control and SPI pins, 8 GPIO) |
| Maximum clock | 59.8 MHz, against the 12 MHz target (5.0x margin) |
| Critical path | `rd_addr` register, read multiplexer, `tx_shift` load: the combinational register read |
| Gate-level simulation | 28 tests pass on the synthesized netlist, 2 skipped (they probe an internal signal), 0 fail |

The GPIO synchronizer maps to plain `SB_DFF` cells (no reset), as `REQ-REG-07` needs; the same module with a reset maps to `SB_DFFSR` plus a LUT (`make -C synth flops`). Pins are not constrained yet because the board is not chosen, so the maximum clock is for internal paths and input/output timing is not analyzed.

```
source ~/oss-cad-suite/environment       # terminal with the suite, no virtual environment
make -C synth                            # synthesis, place and route, report
make -C synth check                      # fails if the 12 MHz target is not met
make -C synth netlist                    # netlist for the gate-level simulation
# then, in a terminal with the cocotb virtual environment and without the suite:
make -C synth gatesim
```

## Reproducing the numbers

Every figure above can be reproduced. Use three different terminals, because the cocotb
virtual environment and the OSS CAD Suite bring their own Python and must not be mixed.

```
# 1. Tests and functional coverage (virtual environment active)
make -C tb RANDOM_SEED=5

# 2. Code coverage (virtual environment first in the PATH, then the OSS CAD Suite)
cd tb
export PATH="$VIRTUAL_ENV/bin:$HOME/oss-cad-suite/bin:$PATH"
make clean
make SIM=verilator EXTRA_ARGS="--coverage" RANDOM_SEED=5
verilator_coverage --annotate annotated --annotate-min 1 coverage.dat
make clean

# 3a. Mutations caught by simulation (virtual environment active)
python3 tools/mutate.py --mode sim

# 3b. Mutations caught by formal (OSS CAD Suite loaded, virtual environment NOT active)
source ~/oss-cad-suite/environment
python3 tools/mutate.py --mode formal
```

Do the code-coverage step (2) in its own terminal, or close it afterwards: it puts the OSS CAD Suite in the `PATH`, and with it in the `PATH` a plain `make` fails with `Unable to open lib ... libpython3.12`. `tools/mutate.py` removes the suite from the `PATH` by itself, but `make` does not.

`tools/mutate.py` first runs the unmodified design and stops if it does not pass. A mutant
that breaks the harness is reported as `ERROR`, never as "survives". The simulation run takes
a few minutes; use `--jobs` to change the parallelism and `--only M3,M10` to pick mutants.
In formal mode, M5 and M6 are expected to survive (data-path errors).

## What verification found

These are real issues found while building the project, not planted ones.

1. **The specified SCLK limit was wrong.** The spec allowed `f_clk/6`, but MISO needs 3 clock cycles after a falling SCLK edge, so reads came back shifted by one bit (`0x61` instead of `0xC3`). The limit is now `f_clk/8`.
2. **A pin held high through reset produced a false interrupt.** The spec did not say what should happen. The design now tracks the pins during reset (`REQ-REG-07`), and formal proves the boundary: a pin stable for 3 cycles before the release creates no event.
3. **A testbench weakness caught by mutation.** A counter that wraps around passed the first version of the long-frame test, because the padding made the wrapped frame harmless. The driver now repeats the command.
4. **A gap in the environment.** The input latency check was missing and a one-flop synchronizer survived; a directed test now covers it.

## Repository layout

```
rtl/       RTL (spi_slave, hub_regs, hub_top, sync2); formal properties inside `ifdef FORMAL
fpga/      iCE40 top level (reset synchronizer, GPIO pads)
synth/     Yosys + nextpnr flow, report and gate-level simulation
tools/     mutate.py: mutation analysis (simulation and formal)
tb/        testbench: hubenv/ (environment), test_*.py, README.md
formal/    SymbiYosys files
docs/      spec.md and vplan.md
.github/   CI: simulation, code coverage, formal proofs, synthesis, gate-level simulation
```

## How to run

```
pip install -r requirements.txt          # cocotb and cocotb-coverage
sudo apt install iverilog
make -C tb                               # full testbench, writes tb/coverage.yml
make -C tb RANDOM_SEED=123               # reproduce a run
```

Formal verification and code coverage need Verilator 5.036 or later and SymbiYosys; use the Linux [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build). See [`tb/README.md`](tb/README.md) and [`formal/README.md`](formal/README.md).

## Status

RTL simulation, formal verification, synthesis and place and route for the iCE40 UP5k, and gate-level simulation are done. **Not done yet:** pin constraints for a board, a PCB, MCU firmware and hardware validation. Nothing in this repository has been tested on real hardware.

## License

MIT. See [LICENSE](LICENSE).