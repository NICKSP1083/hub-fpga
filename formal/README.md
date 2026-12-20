# Formal verification

SymbiYosys proves the properties of `docs/vplan.md`, section 5. The properties live in
the RTL, inside `` `ifdef FORMAL `` blocks that simulation never sees.

```
cd formal
sby -f spi_slave.sby prove     # P3, REQ-SPI-04/05, counter invariants
sby -f hub_regs.sby prove      # P1, P2, P4, P5, P6, P7a, register hold/write rules
sby -f hub_top.sby prove       # P7b, plus everything above in context
sby -f spi_slave.sby cover     # the scenarios are reachable (properties are not vacuous)
sby -f hub_regs.sby cover
```

`prove` runs a bounded check and an unbounded k-induction, so a PASS is a proof for all
cycle counts, not only for the first 30. Needs SymbiYosys and a solver: use the Linux
OSS CAD Suite (`source ~/oss-cad-suite/environment`).

Each run writes a work folder (`*_prove`, `*_cover`) with the log and, on a failure, a
waveform of the counterexample (`engine_0/trace.vcd`).
