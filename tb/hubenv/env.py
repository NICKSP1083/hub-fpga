"""Top of the environment: ties driver, monitor, model and scoreboard together."""
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles

from . import coverage as cov
from .config import CLK_PERIOD_NS, MIN_HALF_NS, MIN_CS_GAP_NS, SETTLE_CYCLES
from .ref_model import HubModel
from .scoreboard import Scoreboard
from .spi_driver import SpiDriver
from .spi_monitor import SpiMonitor


def comfortable_timing():
    """Deterministic, well inside the limits of the spec."""
    return dict(half_ns=50.0, phase_ns=0.0, tail_ns=10.0, gap_ns=60.0)


def random_timing():
    """Random speed and phase. Never leaves the limits of the spec (REQ-CLK-02/03)."""
    r = random.random()
    if r < 0.25:
        half = MIN_HALF_NS                              # the maximum rate, exactly
    elif r < 0.60:
        half = random.uniform(MIN_HALF_NS, 100.0)
    elif r < 0.90:
        half = random.uniform(100.0, 160.0)
    else:
        half = random.uniform(160.0, 400.0)
    return dict(
        half_ns=half,
        phase_ns=random.uniform(0.0, CLK_PERIOD_NS),
        tail_ns=random.choice([0.0, CLK_PERIOD_NS, random.uniform(0.0, half)]),
        gap_ns=random.choice([MIN_CS_GAP_NS, random.uniform(MIN_CS_GAP_NS, 120.0)]),
    )


class HubEnv:
    def __init__(self, dut):
        self.dut = dut
        self.model = HubModel()
        self.sb = Scoreboard(dut, self.model)
        self.drv = SpiDriver(dut)
        self.mon = SpiMonitor(dut, self.sb.on_frame)
        self.timing = comfortable_timing      # callable that returns the frame timing

    async def start(self, reset_cycles=5):
        cocotb.start_soon(Clock(self.dut.clk, CLK_PERIOD_NS, "ns").start())
        self.drv.idle()
        self.dut.gpio_in.value = 0
        self.dut.rst_n.value = 0
        await ClockCycles(self.dut.clk, reset_cycles)
        self.dut.rst_n.value = 1
        await ClockCycles(self.dut.clk, SETTLE_CYCLES)
        self.model.reset(0)
        self.mon.start()

    # --- SPI accesses (the scoreboard checks them through the monitor) ------------
    async def write(self, addr, data, nbits=16, **kw):
        t = {**self.timing(), **kw}
        await self.drv.send(0, addr, data, nbits=nbits, **t)

    async def read(self, addr, **kw):
        t = {**self.timing(), **kw}
        # MOSI bits 7:0 are ignored in a read: send random ones to prove it
        return await self.drv.send(1, addr, random.randint(0, 255), **t)

    async def invalid_frame(self, addr, data, nbits, rw=0, **kw):
        assert nbits != 16
        t = {**self.timing(), **kw}
        await self.drv.send(rw, addr, data, nbits=nbits, **t)

    # --- pins and reset -----------------------------------------------------------
    async def set_pins(self, value):
        rise = self.model.pin_change(value)
        if rise:
            cov.sample_irq_scenario("event")
        self.dut.gpio_in.value = value
        await ClockCycles(self.dut.clk, SETTLE_CYCLES)

    async def reset(self, cycles, ctx="idle"):
        """Reset between frames, with the pins stable for a long time before."""
        if ctx == "idle" and self.model.irq_status:
            ctx = "irq_pending"
        cov.sample_reset(cycles, ctx, self.model.pins)
        self.dut.rst_n.value = 0
        await ClockCycles(self.dut.clk, cycles)
        self.dut.rst_n.value = 1
        await ClockCycles(self.dut.clk, SETTLE_CYCLES)
        self.model.reset(self.model.pins)

    async def check(self):
        await self.sb.check_outputs()
        self.sb.assert_clean()
