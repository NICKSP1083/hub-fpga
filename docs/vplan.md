# MCU ↔ FPGA Peripheral Hub: Verification Plan v0.7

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
| REQ-RST-01/02 | Values after reset | Read all registers after reset; reset with previous non-zero values; `GPIO_IN` follows the pins during and after reset | D, F |
| REQ-RST-03 | Reset in the middle of a frame | Reset at every bit position of a write frame; check that no write occurs | D |
| REQ-REG-07 | Pins held high through reset | Several pin patterns held high through resets of 1, 3 and 7 cycles: no event after release; pin changes 0 to 6 cycles before release (no event from 3 cycles on, edge reported for 0 and 1); a later rising edge is detected normally | D, R, F |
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
| Reset length | 1 cycle, 3 cycles, longer |
| Pin level at reset release | All low, all high, mixed pattern, change shortly before release |

**Goals:** 100% of the defined bins; at least 95% line and toggle coverage of the RTL, with documented and justified exclusions.

## 5. Formal properties (SymbiYosys)

- **P1:** reading `ID`, `VERSION` and `GPIO_IN` always returns the fixed value (`GPIO_IN`: the synchronized pins). `ID` and `VERSION` have no storage, so a write cannot change them; the side effects of a write to a read-only address are covered by P8.
- **P2:** `irq == |(IRQ_STATUS & IRQ_ENABLE)` on every cycle outside reset.
- **P3:** no register write occurs if the edge count of the frame is not 16.
- **P3b:** the edge counter saturates at 17 and never wraps around, so the count that P3 checks is the real number of edges. P3 alone would not catch a counter that wraps: a 48-edge frame would end with a count of 16.
- **P4:** after reset, all registers hold their reset values.
- **P5:** `gpio_oe == GPIO_DIR` and `gpio_out == GPIO_OUT`.
- **P6:** a W1C clear affects only the bits written with 1, and a simultaneous edge is never lost.
- **P7a** (in `hub_regs`): in the first cycle after reset, `IRQ_STATUS` is 0 if the synchronized pins did not change around the release.
- **P8** (in `hub_regs`): a read/write register (`SCRATCH`, `GPIO_DIR`, `GPIO_OUT`, `IRQ_ENABLE`) takes the value written to its own address and holds its value otherwise. A write to any other address, including a read-only one, never changes it.
- **P7b** (in `hub_top`): the GPIO synchronizer is never reset, so the synchronized value is the pin delayed by 2 cycles. P7a and P7b together prove `REQ-REG-07`: a pin stable for 3 cycles before the release creates no event.

Note: SVA support in open-source tools is limited. The properties are written as immediate `assert` and `cover` statements with `$past`, within the subset that Yosys supports, inside `ifdef FORMAL` blocks of the RTL. See `formal/README.md`.

## 6. Bug injection (mutations)

One error at a time is introduced in a copy of the RTL, and at least one test or property must fail.

| # | Mutation | Expected to be caught by |
|---|---|---|
| M1 | A write to `VERSION` (read-only) is not ignored: it corrupts `SCRATCH` | REQ-ACC-01 / P8 |
| M2 | `IRQ_STATUS` behaves as W1S instead of W1C | REQ-REG-04 |
| M3 | In the set/clear race, the clear wins | REQ-REG-05 / P6 |
| M4 | The write is committed with 15 edges | REQ-SPI-03 / P3 |
| M5 | Address decoding with a one-bit error | REQ-ACC-02/03 |
| M6 | MISO shifted by one bit | REQ-SPI-04 |
| M7 | Wrong reset value in one register | REQ-RST-02 / P4 |
| M8 | `irq` does not apply the `IRQ_ENABLE` mask | REQ-REG-06 / P2 |
| M9 | A read frame is also committed as a write (reads have side effects, for example a read of `IRQ_STATUS` that clears bits) | REQ-SPI-06 / P3 |
| M10 | The edge counter does not saturate and wraps around | REQ-SPI-03 / P3b |
| M11 | `gpio_oe` takes `GPIO_OUT` instead of `GPIO_DIR` | REQ-REG-01 / P5 |
| M12 | The edge detector reacts to falling edges | REQ-REG-03 / P6 |
| M13 | The GPIO input synchronizer has a single flip-flop | REQ-REG-02 / P7b |
| M14 | Reset does not clear `IRQ_ENABLE` | REQ-RST-02 / P4 |
| M15 | A write to `GPIO_IN` (read-only) corrupts `GPIO_DIR` | REQ-ACC-01 / P8 |
| M16 | The edge detector resets to 0 instead of tracking the pins | REQ-REG-07 / P4 |
| M17 | The GPIO synchronizer is reset to 0 | REQ-REG-07 / P7b |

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

## 9. Results (v0.4)

Measured with Icarus Verilog 12.0, cocotb 2.1.0, cocotb-coverage 2.0, Verilator 5.055 and SymbiYosys 0.71 on Ubuntu 24.04. Reproduce them with the commands in the repository README.

| Item | Goal (section 7) | Result |
|---|---|---|
| Directed and random tests | All pass across several seeds | 31 of 31 tests pass, on Icarus and on Verilator |
| Functional coverage | 100% of the defined bins | 93 of 93 bins (100%) |
| Code coverage | At least 95% of lines and toggles | Lines 97.8%, toggles 100%, branches 97.7%, expressions 94.3% |
| Formal properties | Proven | P1 to P6, P7a and P7b proven by k-induction; the cover scenarios are reachable |
| Mutations | All detected | M1 to M17: 17 of 17 detected by the simulation environment, 15 of 17 by formal alone |
| Synthesis (iCE40 UP5k) | Timing target met; resources reported | 200 of 5280 logic cells (3.8%), 15 I/O pins, 59.8 MHz maximum against a 12 MHz target |
| Gate-level simulation | Same tests pass on the netlist | 28 pass, 2 skipped (they probe an internal signal), 0 fail |

Notes:

- The design has no read strobe, so a literal "read clears the register" bug cannot be injected with a one-line change. M9 models the way that bug appears in practice here: the read/write check is dropped and a read frame is also committed as a write, using the MOSI bits that a read must ignore. The environment sends random data on MOSI during reads, and property P3 asserts that a write strobe never comes from a read frame.
- The formal depth must exceed the shortest path to a violation. With depth 30, M10 was only reported as inconclusive (the base case passed and the induction could not conclude), because 18 SCLK edges need more than 30 cycles; depth 50 produces the counterexample.
- Reproduce the mutation numbers with `tools/mutate.py` (`--mode sim` and `--mode formal`).
- The property named next to each mutation in section 6 is the one whose assertion actually fails in the formal run (checked against the failing assertions that SymbiYosys reports), not the one that was expected in advance. M5 and M6 are not caught by formal.
- Formal does not detect M5 (address decoding error) or M6 (MISO shifted by one bit). Both are data-path errors; simulation detects them. The two techniques complement each other.
- Code coverage gaps: the only partial points are lines 21 to 23 of `sync2.v`, where the condition depends on the constant parameter `USE_RESET` (the GPIO instance never takes the reset branch by construction). It is structural, not a missing test. The dead bit `tx_shift[0]` was removed from the RTL, which brought toggle coverage to 100%.
- Synthesis, place and route and gate-level simulation are done for the iCE40 UP5k (see the README). The pins are not constrained yet because the board is not chosen, so input and output timing is not analyzed.
- Not done yet: pin constraints for a board and hardware validation. Everything else is RTL simulation, formal and synthesis results.

## 10. Revision history

| Version | Change |
|---|---|
| v0.7 | Consistency audit of the mutation table against `tools/mutate.py` and the formal runs. M1 now says what the mutant does (a write to the read-only `VERSION` corrupts `SCRATCH`). The properties attributed to M1, M10, M12, M13, M15, M16 and M17 were corrected. Added P3b (counter invariant) and P8 (read/write registers hold unless written); P1 reworded, since `ID` and `VERSION` have no storage. |
| v0.6 | Added synthesis, place-and-route and gate-level simulation results. |
| v0.5 | M9 redefined and implemented (a read frame also committed as a write). Results updated: 17 mutations, toggle coverage 100% after removing the dead `tx_shift[0]` bit. |
| v0.4 | Formal properties implemented (P7 split into P7a and P7b). Added the results section. |
| v0.3 | Added `REQ-REG-07` (pins held high through reset): scenarios, coverage, property P7 and mutations M16 and M17. Added mutations M11 to M15, already exercised against the bring-up tests. |
| v0.2 | Aligned with spec v0.2 (`f_clk/8`, MISO latency after CS rises). Added wrap-around frame lengths to scenarios and coverage, and mutation M10. |
| v0.1 | Initial draft. |