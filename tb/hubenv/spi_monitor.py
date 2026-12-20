"""Passive SPI monitor: rebuilds frames from the pins, independent of the driver."""
from dataclasses import dataclass, field

import cocotb
from cocotb.triggers import First, FallingEdge, RisingEdge
from cocotb.utils import get_sim_time

from .config import CLK_PERIOD_NS


@dataclass
class Frame:
    mosi: list = field(default_factory=list)
    miso: list = field(default_factory=list)
    rise_times_ns: list = field(default_factory=list)
    end_time_ns: float = 0.0

    @property
    def nbits(self):
        return len(self.mosi)

    @property
    def rw(self):
        return self.mosi[0] if self.mosi else 0

    @property
    def addr(self):
        return self._int(self.mosi[1:8])

    @property
    def data(self):
        return self._int(self.mosi[8:16])

    @property
    def rdata(self):
        return self._int(self.miso[8:16])

    @property
    def half_ns(self):
        """Estimated half period (needs at least 2 SCLK edges)."""
        if len(self.rise_times_ns) < 2:
            return None
        n = len(self.rise_times_ns) - 1
        return (self.rise_times_ns[-1] - self.rise_times_ns[0]) / n / 2.0

    @property
    def phase(self):
        """Position of the first rising edge inside the clk period, 0.0 to 1.0."""
        if not self.rise_times_ns:
            return None
        return (self.rise_times_ns[0] % CLK_PERIOD_NS) / CLK_PERIOD_NS

    @staticmethod
    def _int(bits):
        value = 0
        for b in bits:
            value = (value << 1) | b
        return value


class SpiMonitor:
    def __init__(self, dut, on_frame):
        self.dut = dut
        self.on_frame = on_frame
        self._task = None

    def start(self):
        self._task = cocotb.start_soon(self._run())

    def stop(self):
        if self._task is not None:
            self._task.cancel()
            self._task = None

    async def _run(self):
        dut = self.dut
        while True:
            await FallingEdge(dut.spi_cs_n)
            frame = Frame()
            while True:
                fired = await First(RisingEdge(dut.spi_sclk), RisingEdge(dut.spi_cs_n))
                if int(dut.spi_cs_n.value) == 1:
                    break
                frame.mosi.append(int(dut.spi_mosi.value))
                frame.miso.append(int(dut.spi_miso.value))
                frame.rise_times_ns.append(get_sim_time("ns"))
            frame.end_time_ns = get_sim_time("ns")
            self.on_frame(frame)
