# MCU ↔ FPGA Peripheral Hub: Verification Plan v0.2
 
> Written **before** the RTL. Every requirement in `spec.md` must appear here with at least one verification method. Any change to the specification requires a review of this document.
 
## 1. Strategy
 
- **Simulation:** cocotb on Icarus Verilog (local, WSL2). Verilator is added in CI for code coverage.
- **Reference model (golden model):** a register and interrupt model in Python, independent of the RTL.
- **Stimulus:** directed tests for corner cases and constrained-random sequences for volume.
- **Coverage:** functional (`cocotb-coverage`) and code (lines and toggles).
- **Formal:** SymbiYosys properties for invariants of the register block and the protocol.
- **Testbench robustness:** bug injection (mutations) to show that the testbench detects them.
- **CI:** GitHub Actions runs the tests, coverage and formal checks on every commit.
 
Method legend: **D** = directed, **R** = constrained random, **F** = formal.
 
## 2. Testbench architecture
 
| Component | Function |
|---|---|
| SPI driver (master model) | Generates frames with configurable SCLK, random phase relative to `clk`, and CS control |
| SPI monitor | Reconstructs the frames observed on the bus (MOSI and MISO) |
| GPIO driver | Applies patterns and edges to `gpio_in` |
| Output monitor | Observes `gpio_out`, `gpio_oe` and `irq` |
| Reference model | Predicts register contents and expected outputs |
| Scoreboard | Compares observed against predicted values on every transaction and at every relevant cycle |
| Coverage collector | Samples the coverage points in section 4 |
 
## 3. Verification matrix
 
| Requirement | What is verified | Main scenarios | Method |
|---|---|---|---|
| REQ-RST-01/02 | Values after reset | Read all registers after reset; reset with previous non-zero values | D, F |
| REQ-RST-03 | Reset in the middle of a frame | Reset at every bit position of a write frame; check that no write occurs | D |
| REQ-SPI-01/02 | Valid frame and commit | Write and read every defined address; write committed only when CS rises | D, R |
| REQ-SPI-03 | Invalid frames | CS rises after 1 to 15 edges; frames with more than 16 edges, including 32, 33 and 48 to catch a counter that wraps around; no effect in any case | D, R, F |
| REQ-SPI-04/05 | MISO timing | Reads with SCLK at different frequencies up to `f_clk/8`; random phases between SCLK and `clk`; MISO at 0 outside the data bits and within 3 cycles after CS rises | D, R |
| REQ-SPI-06 | Side-effect-free reads | Repeated reads of `IRQ_STATUS` and `GPIO_IN`; state does not change | R |
| REQ-CLK-02/03 | Speed limits | SCLK at the maximum allowed (`f_clk/8`); back-to-back frames with CS high for exactly 3 cycles | D |
| REQ-ACC-01 | Write to RO | Write `ID`, `VERSION` and `GPIO_IN`; read back; no change | D, F |
| REQ-ACC-02/03/04 | Undefined addresses | Full sweep from 0x08 to 0x7F: reads return 0x00, writes have no effect | D |
| REQ-REG-01 | GPIO | For each bit, combinations of DIR and OUT; `gpio_oe` and `gpio_out` match | D, R, F |
| REQ-REG-02 | `GPIO_IN` | 2-cycle latency; independence from DIR; random patterns | R |
| REQ-REG-03 | Edge detection | Rising edge per bit; no event on a falling edge or a constant level | D, R |
| REQ-REG-04 | W1C | Writing 1 clears only that bit; writing 0 changes nothing; combinations of several bits | D, R, F |
| REQ-REG-05 | Set/clear race | Edge and W1C clear in the same cycle; the edge wins | D |
| REQ-REG-06 | Interrupt | `irq` matches `\|(STATUS & ENABLE)` at all times; ENABLE changes while STATUS is active | R, F |
| REQ-CLK-01 | Synchronization | Design review; in simulation, inputs with random phase (metastability cannot be simulated at RTL) | D |
 
## 4. Functional coverage
 
| Coverage point | Bins |
|---|---|
| Address accessed | Each defined register (8), low reserved, high reserved, 0x7F |
| Operation | Read, write |
| Address × operation cross | All valid pairs |
| Data written | 0x00, 0xFF, a single bit set (all 8 cases), random values |
| Frame length | Fewer than 16, exactly 16, more than 16, wrap-around (32 or more) |
| Length × operation cross | All pairs |
| SCLK divider | Minimum, intermediate, maximum (`f_clk/8`) |
| SCLK phase relative to `clk` | Several phases per frequency |
| Interrupt | Event only, clear only, event and clear simultaneously, clear of a bit with no event |
| ENABLE × STATUS cross | Combinations of masked and active bits |
| Reset | Idle, mid-frame, with pending interrupts |
 
**Goals:** 100% of the defined bins; at least 95% line and toggle coverage of the RTL, with documented and justified exclusions.
 
## 5. Formal properties (SymbiYosys)
 
- **P1:** no write modifies `ID` or `VERSION`.
- **P2:** `irq == |(IRQ_STATUS & IRQ_ENABLE)` on every cycle outside reset.
- **P3:** no register write occurs if the edge count of the frame is not 16.
- **P4:** after reset, all registers hold their reset values.
- **P5:** `gpio_oe == GPIO_DIR` and `gpio_out == GPIO_OUT`.
- **P6:** a W1C clear affects only the bits written with 1, and a simultaneous edge is never lost.
 
Note: SVA support in open-source tools is limited. The properties are written as immediate or concurrent `assert` statements within the subset that Yosys supports, guarded by an `ifdef FORMAL`.
 
## 6. Bug injection (mutations)
 
One error at a time is introduced in a copy of the RTL, and at least one test or property must fail.
 
| # | Mutation | Expected to be caught by |
|---|---|---|
| M1 | A write to an RO register does modify it | REQ-ACC-01 / P1 |
| M2 | `IRQ_STATUS` behaves as W1S instead of W1C | REQ-REG-04 |
| M3 | In the set/clear race, the clear wins | REQ-REG-05 / P6 |
| M4 | The write is committed with 15 edges | REQ-SPI-03 / P3 |
| M5 | Address decoding with a one-bit error | REQ-ACC-02/03 |
| M6 | MISO shifted by one bit | REQ-SPI-04 |
| M7 | Wrong reset value in one register | REQ-RST-02 / P4 |
| M8 | `irq` does not apply the `IRQ_ENABLE` mask | REQ-REG-06 / P2 |
| M9 | Reading `IRQ_STATUS` clears bits | REQ-SPI-06 |
| M10 | The edge counter does not saturate and wraps around | REQ-SPI-03 / P3 |
 
**Goal:** 100% of mutations detected. Any surviving mutation points to a gap in the testbench and is fixed before closing the phase.
 
## 7. Exit criteria for core verification
 
1. All directed and random tests pass across several seeds.
2. The coverage goals in section 4 are met.
3. The formal properties in section 5 are proven.
4. All mutations in section 6 are detected.
5. CI is green and reproducible from a clean clone of the repository.
6. Results documented in the README: coverage, bugs found and lessons learned.
 
## 8. Risks
 
- **Clock domain crossing (SCLK against `clk`):** a typical source of subtle bugs. Mitigation: random phases and design review.
- **Functional coverage scope:** it can grow faster than the available time. Mitigation: prioritize the crosses in section 4 and trim low-value bins.
- **Simulator differences:** CI on Linux may reveal problems that do not show up locally. Mitigation: run the same flow in CI from day one.
 
## 9. Revision history
 
| Version | Change |
|---|---|
| v0.2 | Aligned with spec v0.2 (`f_clk/8`, MISO latency after CS rises). Added wrap-around frame lengths to scenarios and coverage, and mutation M10. |
| v0.1 | Initial draft. |
 