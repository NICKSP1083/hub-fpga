# Testbench

Everything runs from this folder with the virtual environment active:

```
source ~/venv-dv/bin/activate
cd ~/proyectos/hub-fpga/tb
```

## Suites

| Module | What it is |
|---|---|
| `test_hub_smoke.py`, `test_hub_gpio_irq.py` | Bring-up tests: fast, simple, clock-synchronous SPI master (`spi_master.py`) |
| `test_env_directed.py` | Directed tests of the verification environment (corner cases of the spec) |
| `test_env_random.py` | Constrained-random test with scoreboard and reference model |
| `test_env_zz_report.py` | Last test: prints the functional coverage and fails if a bin is uncovered |

The environment itself is the `hubenv/` package:

| File | Role |
|---|---|
| `ref_model.py` | Transaction-level reference model (golden model) |
| `spi_driver.py` | Timed SPI master: any SCLK speed and phase relative to `clk` |
| `spi_monitor.py` | Passive monitor that rebuilds frames from the pins |
| `scoreboard.py` | Compares the monitor with the model, checks MISO rules and the outputs |
| `coverage.py` | Functional coverage (`cocotb-coverage`) |
| `env.py` | Ties everything together and defines the timing policies |

## Commands

```
make                                   # everything (Icarus)
make RANDOM_SEED=123                   # reproduce a run
make HUB_OPS=3000                      # longer random test
make COCOTB_TEST_MODULES=test_env_directed,test_env_random   # only the environment
make COCOTB_TEST_FILTER=set_vs_clear   # one test
make clean
```

A run writes `coverage.yml` with the functional coverage. It is a generated file.

## Code coverage and Verilator (needs Verilator 5.036 or later)

Ubuntu's Verilator is too old for cocotb 2.x. Use the one from the Linux OSS CAD Suite,
with the virtual environment first in the PATH so that its Python is the one used:

```
export PATH="$VIRTUAL_ENV/bin:$HOME/oss-cad-suite/bin:$PATH"
make SIM=verilator EXTRA_ARGS="--coverage"
verilator_coverage --annotate annotated --annotate-min 1 coverage.dat
```

Lines that start with `%00` in `annotated/` are uncovered points.

Do this in its own terminal. With the OSS CAD Suite in the `PATH`, a plain `make` (Icarus) fails with
`Unable to open lib ... libpython3.12`, because it picks up the suite's `vvp`. Open a new terminal for
the normal runs, or check `which iverilog`: it must be `/usr/bin/iverilog`.
