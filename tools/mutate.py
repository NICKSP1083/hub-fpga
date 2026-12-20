#!/usr/bin/env python3
"""Mutation analysis of the RTL.

Each mutant is one deliberate bug. The script applies it to a temporary copy of the
repository and checks that the verification catches it.

    python3 tools/mutate.py --mode sim      # needs the cocotb virtual environment
    python3 tools/mutate.py --mode formal   # needs SymbiYosys (OSS CAD Suite), no venv

Before any mutant it runs the unmodified design: if that fails, nothing else means
anything, so the script stops. A mutant that breaks the harness (no test summary, a
solver error) is reported as ERROR, never as "survives".
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# (tag, description, file, text to replace, replacement). Numbers follow docs/vplan.md.
MUTANTS = [
    ("M1", "A write to an RO register modifies another register", "rtl/hub_regs.v",
     "ADDR_SCRATCH:    scratch    <= wr_data;", "ADDR_SCRATCH, ADDR_VERSION: scratch    <= wr_data;"),
    ("M2", "IRQ_STATUS behaves as W1S", "rtl/hub_regs.v",
     "irq_status <= (irq_status & ~clear_mask) | rise;", "irq_status <= (irq_status | clear_mask) | rise;"),
    ("M3", "The clear wins the set/clear race", "rtl/hub_regs.v",
     "irq_status <= (irq_status & ~clear_mask) | rise;", "irq_status <= (irq_status | rise) & ~clear_mask;"),
    ("M4", "A write is committed with 15 edges", "rtl/spi_slave.v",
     "wire frame_ok = (bit_cnt == 5'd16);", "wire frame_ok = (bit_cnt == 5'd16) || (bit_cnt == 5'd15);"),
    ("M5", "Address decoding with a one-bit error", "rtl/spi_slave.v",
     "assign rd_addr = shift_in[6:0];", "assign rd_addr = {shift_in[6:1], 1'b0};"),
    ("M6", "MISO shifted by one bit", "rtl/spi_slave.v",
     "if (bit_cnt == 5'd8) begin", "if (bit_cnt == 5'd9) begin"),
    ("M7", "Wrong reset value in SCRATCH", "rtl/hub_regs.v",
     "            scratch    <= 8'h00;", "            scratch    <= 8'hFF;"),
    ("M8", "irq without the ENABLE mask", "rtl/hub_regs.v",
     "assign irq      = |(irq_status & irq_enable);", "assign irq      = |irq_status;"),
    ("M9", "A read frame is also committed as a write (reads have side effects)", "rtl/spi_slave.v",
     "assign wr_en   = cs_rise && frame_ok && !shift_in[15];", "assign wr_en   = cs_rise && frame_ok;"),
    ("M10", "The edge counter does not saturate", "rtl/spi_slave.v",
     "            if (bit_cnt != 5'd17)\n                bit_cnt <= bit_cnt + 5'd1;",
     "            bit_cnt <= bit_cnt + 5'd1;"),
    ("M11", "gpio_oe takes GPIO_OUT instead of GPIO_DIR", "rtl/hub_regs.v",
     "assign gpio_oe  = gpio_dir; ", "assign gpio_oe  = gpio_out_r; "),
    ("M12", "The edge detector reacts to falling edges", "rtl/hub_regs.v",
     "wire [7:0] rise = gpio_in_s & ~gpio_prev;", "wire [7:0] rise = ~gpio_in_s & gpio_prev;"),
    ("M13", "The GPIO synchronizer has a single flip-flop", "rtl/sync2.v",
     "s2 <= s1;", "s2 <= d;"),
    ("M14", "Reset does not clear IRQ_ENABLE", "rtl/hub_regs.v",
     "            irq_enable <= 8'h00;\n            // Keep tracking", "            // Keep tracking"),
    ("M15", "A write to GPIO_IN corrupts GPIO_DIR", "rtl/hub_regs.v",
     "ADDR_GPIO_DIR:   gpio_dir   <= wr_data;", "ADDR_GPIO_DIR, ADDR_GPIO_IN:   gpio_dir   <= wr_data;"),
    ("M16", "The edge detector resets to 0 instead of tracking the pins", "rtl/hub_regs.v",
     "gpio_prev  <= gpio_in_s;   // track pins during reset", "gpio_prev  <= 8'h00;"),
    ("M17", "The GPIO synchronizer is reset to 0", "rtl/hub_top.v",
     ".USE_RESET(0)", ".USE_RESET(1)"),
]

# Data-path errors: formal does not look at data values, simulation does.
FORMAL_EXPECTED_SURVIVORS = {"M5", "M6"}

IGNORE = shutil.ignore_patterns(".git", ".venv", "sim_build", "__pycache__", "results.xml",
                                "coverage.yml", "coverage.dat", "annotated", "*_prove", "*_cover")


def tail(text, n=10):
    lines = [l.rstrip() for l in text.strip().splitlines() if l.strip()]
    return "\n".join("            | " + l[:160] for l in lines[-n:])


def clean_env(drop):
    """Copy of the environment without the PATH entries for which drop(entry) is true."""
    env = dict(os.environ)
    parts = [p for p in env.get("PATH", "").split(os.pathsep) if p and not drop(p)]
    env["PATH"] = os.pathsep.join(parts)
    return env


def run_sim(workdir, args):
    # Simulation uses Ubuntu's Icarus and the cocotb virtual environment. If the OSS CAD
    # Suite is in the PATH (for example after the code-coverage step), its vvp cannot load
    # the Python library of the virtual environment, so it is removed from the PATH here.
    env = clean_env(lambda p: "oss-cad-suite" in p)
    env["PWD"] = str(workdir / "tb")
    r = subprocess.run(["make", "-C", "tb", f"COCOTB_TEST_MODULES={args.modules}",
                        f"RANDOM_SEED={args.seed}"],
                       cwd=workdir, env=env, capture_output=True, text=True)
    out = r.stdout + r.stderr
    summary = re.search(r"TESTS=(\d+) PASS=(\d+) FAIL=(\d+)", out)
    if not summary:
        return "ERROR", "no test summary (compile or import error?). Last lines of make:\n" + tail(out)
    failed = re.findall(r"\*\* (\S+)\s+FAIL", out)
    if int(summary.group(3)) > 0:
        return "DETECTED", ", ".join(sorted({f.split(".")[-1] for f in failed}))
    return "SURVIVES", ""


def is_venv_bin(entry):
    """True for the bin folder of a Python virtual environment (it has a pyvenv.cfg next to it).

    VIRTUAL_ENV is not used on purpose: the environment script of the OSS CAD Suite also sets it,
    pointing at the suite itself.
    """
    return "oss-cad-suite" not in entry and (Path(entry).parent / "pyvenv.cfg").exists()


def run_formal(workdir, args):
    # The suite brings its own Python: the cocotb virtual environment must not shadow it.
    env = clean_env(is_venv_bin)
    failed, errors = [], []
    for task in ("spi_slave", "hub_regs", "hub_top"):
        r = subprocess.run(["sby", "-f", f"{task}.sby", "prove"], cwd=workdir / "formal",
                           env=env, capture_output=True, text=True)
        out = r.stdout + r.stderr
        if "DONE (PASS" in out:
            continue
        if "DONE (FAIL" in out:
            m = re.search(r"Assert failed in \w+: (\S+?)-", out)
            failed.append(task + (f" [{m.group(1)}]" if m else ""))
        else:
            errors.append((task, out))
    if failed:
        return "DETECTED", ", ".join(failed)
    if errors:
        return "ERROR", "solver or tool error in " + ", ".join(t for t, _ in errors) + ". Last lines:\n" + tail(errors[0][1])
    return "SURVIVES", ""


def evaluate(mutant, args):
    tag, desc, path, old, new = mutant
    with tempfile.TemporaryDirectory(prefix=f"mut_{tag}_") as tmp:
        work = Path(tmp) / "repo"
        shutil.copytree(ROOT, work, ignore=IGNORE)
        if mutant is not None and old is not None:
            f = work / path
            text = f.read_text()
            if text.count(old) != 1:
                return tag, desc, "ERROR", f"pattern found {text.count(old)} times in {path}"
            f.write_text(text.replace(old, new))
        runner = run_sim if args.mode == "sim" else run_formal
        status, detail = runner(work, args)
    return tag, desc, status, detail


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mode", choices=["sim", "formal"], required=True)
    p.add_argument("--seed", default="1", help="random seed for the simulation mode")
    p.add_argument("--modules", default="test_env_directed,test_env_random",
                   help="cocotb test modules for the simulation mode")
    p.add_argument("--only", default="", help="comma-separated mutants, e.g. M3,M10")
    p.add_argument("--jobs", type=int, default=min(4, os.cpu_count() or 1))
    args = p.parse_args()

    need = "cocotb-config" if args.mode == "sim" else "sby"
    if shutil.which(need) is None:
        sys.exit(f"'{need}' not found in PATH. "
                 + ("Activate the cocotb virtual environment." if args.mode == "sim"
                    else "Load the OSS CAD Suite (and deactivate the virtual environment)."))

    selected = [m for m in MUTANTS if not args.only or m[0] in args.only.split(",")]

    print(f"Baseline (unmodified design, mode {args.mode}) ...", flush=True)
    base = evaluate(("baseline", "unmodified design", None, None, None), args)
    expected = "SURVIVES"                       # nothing detected = the baseline passes
    if base[2] != expected:
        sys.exit(f"The baseline does not pass ({base[2]}): {base[3]}\nFix it first.")
    print("Baseline passes.\n", flush=True)

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(lambda m: evaluate(m, args), selected))

    killed = errors = unexpected = 0
    for tag, desc, status, detail in results:
        note = ""
        if status == "SURVIVES" and args.mode == "formal" and tag in FORMAL_EXPECTED_SURVIVORS:
            note = "  (expected: data-path error, simulation catches it)"
        elif status == "SURVIVES":
            unexpected += 1
        killed += status == "DETECTED"
        errors += status == "ERROR"
        print(f"{status:9s} {tag:4s} {desc}{note}")
        if detail:
            print(f"          -> {detail}")
    print(f"\nMutation score ({args.mode}): {killed} of {len(results)} detected"
          + (f", {errors} harness error(s)" if errors else ""))
    sys.exit(1 if errors or unexpected else 0)


if __name__ == "__main__":
    main()
