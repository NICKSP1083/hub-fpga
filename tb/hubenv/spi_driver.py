"""Timed SPI master (mode 0, MSB first).

Unlike spi_master.py (clk-synchronous, used for bring-up), every delay here is in
nanoseconds, so SCLK and CS can have any phase relative to clk. Delays may be
fractional, which makes SCLK edges drift across the clk period inside a frame.
"""
from cocotb.triggers import Timer

from .config import MIN_HALF_NS, MIN_CS_GAP_NS


async def delay(ns):
    ps = round(ns * 1000)
    if ps > 0:
        await Timer(ps, "ps")


class SpiDriver:
    def __init__(self, dut):
        self.dut = dut

    def idle(self):
        self.dut.spi_sclk.value = 0
        self.dut.spi_cs_n.value = 1
        self.dut.spi_mosi.value = 0

    async def send(self, rw, addr, data=0, nbits=16, half_ns=2 * MIN_HALF_NS,
                   phase_ns=0.0, tail_ns=0.0, gap_ns=2 * MIN_CS_GAP_NS,
                   at_cs_rise=None, on_bit=None):
        """Send one frame and return the 8 bits seen on MISO in frame bits 7:0.

        nbits != 16 gives a short or long (invalid) frame; frames longer than 16
        bits repeat the command so that a wrapping counter would still see a
        plausible frame.
        half_ns    half period of SCLK (>= MIN_HALF_NS to respect REQ-CLK-02)
        phase_ns   extra delay before the first rising edge (phase vs clk)
        tail_ns    delay between the last falling edge and CS rising
        gap_ns     CS high time after the frame (>= MIN_CS_GAP_NS, REQ-CLK-03)
        at_cs_rise called in the same time step in which CS goes high
        on_bit     called as on_bit(k) after k bits have been sent (k = 0 right
                   after CS falls), in the same time step
        """
        frame = ((rw & 1) << 15) | ((addr & 0x7F) << 8) | (data & 0xFF)
        miso_bits = []

        self.dut.spi_cs_n.value = 0
        if on_bit is not None:
            on_bit(0)

        for i in range(nbits):
            self.dut.spi_mosi.value = (frame >> (15 - (i % 16))) & 1
            await delay(half_ns + (phase_ns if i == 0 else 0.0))
            miso_bits.append(int(self.dut.spi_miso.value))   # right before the rising edge
            self.dut.spi_sclk.value = 1
            await delay(half_ns)
            self.dut.spi_sclk.value = 0
            if on_bit is not None:
                on_bit(i + 1)

        await delay(tail_ns)
        self.dut.spi_cs_n.value = 1
        if at_cs_rise is not None:
            at_cs_rise()
        await delay(gap_ns)

        value = 0
        for b in miso_bits[8:16]:
            value = (value << 1) | b
        return value
