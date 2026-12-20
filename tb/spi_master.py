"""Minimal SPI master model (mode 0, MSB first) used for RTL bring-up.

All timing is expressed in clk cycles. `half` is half of the SCLK period,
so f_sclk = f_clk / (2 * half).
"""
from cocotb.triggers import ClockCycles


class SpiMaster:
    def __init__(self, dut, half=4, cs_gap=4):
        self.dut = dut
        self.half = half
        self.cs_gap = cs_gap  # clk cycles with CS high after each frame

    def idle(self):
        self.dut.spi_sclk.value = 0
        self.dut.spi_cs_n.value = 1
        self.dut.spi_mosi.value = 0

    async def xfer(self, rw, addr, data=0, nbits=16, at_cs_rise=None):
        """Send one frame. Returns the 8 bits seen on MISO in frame bits 7:0.

        nbits != 16 produces a short or long (invalid) frame.
        at_cs_rise, if given, is called in the same time step in which CS goes high
        (used to create races with other inputs).
        """
        frame = ((rw & 1) << 15) | ((addr & 0x7F) << 8) | (data & 0xFF)
        miso_bits = []

        self.dut.spi_cs_n.value = 0
        await ClockCycles(self.dut.clk, self.half)

        for i in range(nbits):
            # Frames longer than 16 bits repeat the command, so a counter that
            # wraps around would still see a plausible write.
            bit = (frame >> (15 - (i % 16))) & 1
            self.dut.spi_mosi.value = bit
            await ClockCycles(self.dut.clk, self.half)
            # The master samples MISO right before the rising edge.
            miso_bits.append(int(self.dut.spi_miso.value))
            self.dut.spi_sclk.value = 1
            await ClockCycles(self.dut.clk, self.half)
            self.dut.spi_sclk.value = 0

        self.dut.spi_cs_n.value = 1
        if at_cs_rise is not None:
            at_cs_rise()
        await ClockCycles(self.dut.clk, self.cs_gap)

        value = 0
        for b in miso_bits[8:16]:
            value = (value << 1) | b
        return value

    async def write(self, addr, data, nbits=16, at_cs_rise=None):
        await self.xfer(0, addr, data, nbits, at_cs_rise)

    async def read(self, addr):
        return await self.xfer(1, addr)