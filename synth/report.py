#!/usr/bin/env python3
"""Summarize a synthesis + place-and-route run (reads the Yosys and nextpnr outputs).

    python3 report.py build 12          # print the summary
    python3 report.py build 12 --check  # also exit with 1 if the timing target is not met
"""
import json
import re
import sys
from pathlib import Path

build = Path(sys.argv[1])
target = float(sys.argv[2])
check = "--check" in sys.argv

log = (build / "nextpnr.log").read_text()
stat = (build / "stat.txt").read_text()
report = json.loads((build / "nextpnr.json").read_text())

# Fmax: take the last line of the nextpnr log (after place and route).
fmax = re.findall(r"Max frequency for clock\s+'([^']+)':\s+([\d.]+) MHz \((PASS|FAIL) at ([\d.]+) MHz\)", log)
util = report["utilization"]

def cell_count(name):
    m = re.search(rf"^\s+(\d+)\s+{name}\s*$", stat, re.M)
    return int(m.group(1)) if m else 0

print(f"Target: iCE40 UP5k SG48, clock target {target:g} MHz")
print()
print("Resources (after place and route)")
for key, label in (("ICESTORM_LC", "logic cells"), ("SB_IO", "I/O pins"),
                   ("ICESTORM_RAM", "block RAM"), ("SB_GB", "global buffers")):
    if key in util:
        u = util[key]
        print(f"  {label:14s} {u['used']:4d} / {u['available']:<5d} ({100.0 * u['used'] / u['available']:.1f} %)")
print()
print("Cells after synthesis (Yosys)")
for name in ("SB_LUT4", "SB_CARRY", "SB_DFF", "SB_DFFSR", "SB_DFFESR", "SB_DFFE", "SB_DFFR", "SB_DFFS", "SB_IO"):
    n = cell_count(name)
    if n:
        print(f"  {name:10s} {n:4d}")
print()
print("Timing (nextpnr)")
if fmax:
    clk, f, status, tgt = fmax[-1]
    print(f"  clock '{clk}': {f} MHz maximum, {status} at {tgt} MHz target")
    print(f"  margin over the target: {float(f) / float(tgt):.1f}x")
else:
    print("  no timing line found in the log")
ok = bool(fmax) and fmax[-1][2] == "PASS"
if check and not ok:
    print("\nTIMING CHECK FAILED")
    sys.exit(1)
