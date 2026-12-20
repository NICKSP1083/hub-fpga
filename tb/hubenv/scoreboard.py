"""Scoreboard: compares what the monitor sees on the SPI bus with the reference model."""
import cocotb
from cocotb.triggers import ClockCycles, FallingEdge

from . import coverage as cov
from .config import ADDR_IRQ_STATUS


class Scoreboard:
    def __init__(self, dut, model):
        self.dut = dut
        self.model = model
        self.errors = []
        self.frames = 0
        self.reads_checked = 0
        self.discard_next = False   # set by the test when a reset hits the next frame

    def _fail(self, msg):
        self.dut._log.error(msg)
        self.errors.append(msg)

    def on_frame(self, f):
        """Called by the monitor when CS rises."""
        self.frames += 1
        cov.sample_frame(f)

        # REQ-SPI-05: MISO is 0 during the first 8 bits of every frame.
        if any(f.miso[:8]):
            self._fail(f"MISO not 0 during the header: {f.miso[:8]}")

        # REQ-SPI-05: MISO is 0 no later than 3 clk cycles after CS rises.
        cocotb.start_soon(self._check_idle_miso())

        if self.discard_next:                     # a reset hit this frame (REQ-RST-03)
            self.discard_next = False
            return
        if f.nbits != 16:                         # REQ-SPI-03: no effect
            return

        cov.sample_valid_frame(f)
        if f.rw:                                  # read
            expected = self.model.read(f.addr)
            self.reads_checked += 1
            if f.rdata != expected:
                self._fail(f"read {f.addr:#04x}: got {f.rdata:#04x}, expected {expected:#04x}")
        else:                                     # write, committed when CS rises
            cov.sample_write_data(f)
            if f.addr == ADDR_IRQ_STATUS:
                hit = (f.data & self.model.irq_status) != 0
                cov.sample_irq_scenario("clear_set_bit" if hit else "clear_unset_bit")
            self.model.write(f.addr, f.data)

    async def _check_idle_miso(self):
        await ClockCycles(self.dut.clk, 3)
        await FallingEdge(self.dut.clk)
        if int(self.dut.spi_miso.value) != 0:
            self._fail("MISO still 1 more than 3 clk cycles after CS rose (REQ-SPI-05)")

    async def check_outputs(self):
        """Compare the output pins with the model (call when the design is idle)."""
        await FallingEdge(self.dut.clk)
        m = self.model
        got = {"gpio_oe": int(self.dut.gpio_oe.value), "gpio_out": int(self.dut.gpio_out.value),
               "irq": int(self.dut.irq.value)}
        exp = {"gpio_oe": m.gpio_oe, "gpio_out": m.gpio_out, "irq": m.irq}
        for k in got:
            if got[k] != exp[k]:
                self._fail(f"{k}: got {got[k]:#04x}, expected {exp[k]:#04x}")
        cov.sample_irq_state(cov.classify_irq_state(m.irq_status, m.irq_enable))

    def assert_clean(self):
        assert not self.errors, f"{len(self.errors)} scoreboard error(s); first: {self.errors[0]}"
