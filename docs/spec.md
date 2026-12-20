# MCU ↔ FPGA Peripheral Hub: Specification v0.4

> Status: draft approved to start the RTL. Any change to this specification must be reflected in `vplan.md`.

## 1. Purpose and scope

A digital block for an FPGA (iCE40UP5k as the target) that exposes a set of registers to an MCU over SPI. In v0.1 the block provides:

- A slave SPI interface with access to 8-bit registers.
- 8 GPIO lines with configurable direction.
- Rising-edge detection on the inputs, with an interrupt to the MCU.

**Out of scope for v0.1:** UART, timer/PWM, timestamped event logger, burst transfers, multiple slaves on the same bus, and a high-impedance MISO.

## 2. External interface

| Port | Dir. | Width | Description |
|---|---|---|---|
| `clk` | in | 1 | System clock (assumed 12 MHz, to be confirmed with the board) |
| `rst_n` | in | 1 | Synchronous reset, active low |
| `spi_sclk` | in | 1 | SPI clock (sampled with `clk`, not used as a clock) |
| `spi_cs_n` | in | 1 | Chip select, active low |
| `spi_mosi` | in | 1 | Data from master to slave |
| `spi_miso` | out | 1 | Data from slave to master |
| `gpio_in` | in | 8 | Pin inputs (asynchronous to `clk`) |
| `gpio_out` | out | 8 | Pin output value |
| `gpio_oe` | out | 8 | Per-pin output enable (1 = the pin is an output) |
| `irq` | out | 1 | Interrupt to the MCU, active high, level-based |

The physical control of the bidirectional pins (the FPGA I/O buffers) is outside this block: it exposes `gpio_in`, `gpio_out` and `gpio_oe` separately.

## 3. Clock and speed

- **REQ-CLK-01:** all asynchronous inputs (`spi_sclk`, `spi_cs_n`, `spi_mosi`, `gpio_in`) go through a two-flip-flop synchronizer before use.
- **REQ-CLK-02:** the design must work correctly for `f_sclk ≤ f_clk / 8`. At 12 MHz, that means SCLK ≤ 1.5 MHz. Rationale: MISO is valid 3 `clk` cycles after a falling edge of SCLK (two for the synchronizer and one for the output register), so the master needs at least 4 `clk` cycles between that edge and the next rising edge.
- **REQ-CLK-03:** between two consecutive frames, `spi_cs_n` must stay high for at least 3 `clk` cycles.

## 4. SPI protocol

### 4.1 Configuration

- Mode 0 (CPOL = 0, CPHA = 0): data is sampled on the rising edge of SCLK and changes on the falling edge.
- MSB first.
- `spi_cs_n` low for the whole frame.

### 4.2 Frame format (16 bits)

| Bit | 15 | 14:8 | 7:0 |
|---|---|---|---|
| Field | R/W | ADDR | DATA |
| Meaning | 1 = read, 0 = write | Register address (0 to 127) | Data |

- **Write:** the master sends the data on MOSI in bits 7:0.
- **Read:** the slave returns the data on MISO in bits 7:0 of the same frame. MOSI bits 7:0 are ignored during a read.

### 4.3 Requirements

- **REQ-SPI-01:** a frame is valid if `spi_cs_n` goes low, exactly 16 rising edges of SCLK are counted, and then `spi_cs_n` goes high.
- **REQ-SPI-02:** a write is committed (applied to the register) when `spi_cs_n` goes high after a valid frame.
- **REQ-SPI-03:** if `spi_cs_n` goes high with a number of edges other than 16, the frame is discarded and has no effect.
- **REQ-SPI-04:** during a read, the first data bit must be present on MISO before the rising edge of the ninth SCLK pulse. MISO changes only on falling edges of SCLK.
- **REQ-SPI-05:** MISO is 0 during the first 8 bits of the frame and while `spi_cs_n` is high, no later than 3 `clk` cycles after `spi_cs_n` rises.
- **REQ-SPI-06:** reads have no side effects.

## 5. Register access rules

- **REQ-ACC-01:** writing to a read-only (RO) register is ignored; the value read back afterwards does not change.
- **REQ-ACC-02:** reading an undefined address returns `0x00`.
- **REQ-ACC-03:** writing to an undefined address is ignored.
- **REQ-ACC-04:** addresses 0x08 to 0x7F are reserved in v0.1.

## 6. Register map

| Addr. | Name | Type | Reset | Function |
|---|---|---|---|---|
| 0x00 | `ID` | RO | 0xA5 | Fixed design identifier |
| 0x01 | `VERSION` | RO | 0x01 | Design version |
| 0x02 | `SCRATCH` | RW | 0x00 | Test register with no hardware effect |
| 0x03 | `GPIO_DIR` | RW | 0x00 | Per-pin direction: 1 = output, 0 = input |
| 0x04 | `GPIO_OUT` | RW | 0x00 | Value driven on the pins configured as outputs |
| 0x05 | `GPIO_IN` | RO | n/a | Synchronized state of the `gpio_in` pins |
| 0x06 | `IRQ_STATUS` | W1C | 0x00 | Bit i = 1 if a rising edge occurred on `GPIO_IN[i]` |
| 0x07 | `IRQ_ENABLE` | RW | 0x00 | Per-bit interrupt mask |

### 6.1 Behavior

- **REQ-REG-01:** `gpio_oe` equals `GPIO_DIR` and `gpio_out` equals `GPIO_OUT`.
- **REQ-REG-02:** `GPIO_IN` reflects the synchronized value of `gpio_in`, regardless of `GPIO_DIR`. Its latency with respect to the pin is 2 `clk` cycles.
- **REQ-REG-03:** bit i of `IRQ_STATUS` is set to 1 when a rising edge is detected on the synchronized input `GPIO_IN[i]`.
- **REQ-REG-04:** `IRQ_STATUS` is W1C: writing a 1 to a bit clears it to 0; writing a 0 leaves it unchanged.
- **REQ-REG-05:** if a rising edge and a W1C clear occur in the same cycle on the same bit, **the edge wins** and the bit stays at 1.
- **REQ-REG-06:** `irq = |(IRQ_STATUS & IRQ_ENABLE)`. It is a level signal with no additional latching.
- **REQ-REG-07:** the synchronizers and the edge detector of the GPIO inputs keep tracking the pins while `rst_n` is low. A pin that is high and stable for at least 3 `clk` cycles before `rst_n` is released does not set its `IRQ_STATUS` bit after the release. A rising edge in the last 1 to 2 cycles before the release is not hidden: it is reported as a normal edge.

## 7. Reset

- **REQ-RST-01:** `rst_n` is synchronous and active low.
- **REQ-RST-02:** during reset and immediately after it, all registers take the value in the Reset column of the map, `irq` is 0 and `spi_miso` is 0. `GPIO_IN` is the exception: it keeps following the pins (see REQ-REG-07).
- **REQ-RST-03:** a reset in the middle of a frame cancels it and produces no write.

## 8. Assumptions and open decisions

- Actual `clk` and SCLK frequencies: these depend on the chosen board and MCU.
- The `ID` (0xA5) and `VERSION` (0x01) values are provisional.
- FPGA top level (`fpga/ice40_top.v`, iCE40 specific): it synchronizes the external reset pin with two flip-flops (the pin must be held low for at least 2 `clk` cycles) and wraps each GPIO in a tri-state pad (`SB_IO`) driven by `gpio_oe`, `gpio_out` and `gpio_in`. The flip-flops start at 0 after configuration, which gives a power-on reset.
- If later phases need values wider than 8 bits (for example, 32-bit timestamps), this will be handled with several 8-bit registers and a coherent capture rule, or with a burst extension. It will be decided when that peripheral is defined.

## 9. Revision history

| Version | Change |
|---|---|
| v0.4 | Documented the FPGA top level (reset synchronizer and GPIO pads). No change to the requirements. |
| v0.3 | Added `REQ-REG-07`: a pin already high at reset release no longer produces a false interrupt event. `REQ-RST-02` notes that `GPIO_IN` keeps following the pins during reset. |
| v0.2 | `REQ-CLK-02` changed from `f_clk/6` to `f_clk/8`: RTL bring-up showed that MISO needs 3 `clk` cycles after a falling SCLK edge, so reads fail at `f_clk/6`. `REQ-SPI-05` now states the 3-cycle latency after CS rises. |
| v0.1 | Initial draft. |