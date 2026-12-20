"""Bring-up smoke tests for the SPI slave + ID/VERSION/SCRATCH registers.

This is NOT the full verification environment (see vplan.md): it only checks
that the RTL is alive before the real testbench is built.
"""
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

from spi_master import SpiMaster

ID_VALUE = 0xA5
VERSION_VALUE = 0x01
ADDR_ID, ADDR_VERSION, ADDR_SCRATCH = 0x00, 0x01, 0x02


async def setup(dut, half=4, cs_gap=4):
    cocotb.start_soon(Clock(dut.clk, 10, "ns").start())
    spi = SpiMaster(dut, half=half, cs_gap=cs_gap)
    spi.idle()
    dut.gpio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)
    return spi


@cocotb.test()
async def reset_values(dut):
    spi = await setup(dut)
    assert await spi.read(ADDR_ID) == ID_VALUE
    assert await spi.read(ADDR_VERSION) == VERSION_VALUE
    assert await spi.read(ADDR_SCRATCH) == 0x00


@cocotb.test()
async def scratch_write_read(dut):
    spi = await setup(dut)
    for value in (0x00, 0xFF, 0xAB, 0x55, 0x01, 0x80):
        await spi.write(ADDR_SCRATCH, value)
        assert await spi.read(ADDR_SCRATCH) == value
    for _ in range(50):
        value = random.randint(0, 255)
        await spi.write(ADDR_SCRATCH, value)
        assert await spi.read(ADDR_SCRATCH) == value


@cocotb.test()
async def write_to_ro_is_ignored(dut):
    spi = await setup(dut)
    await spi.write(ADDR_ID, 0x00)
    await spi.write(ADDR_VERSION, 0xFF)
    assert await spi.read(ADDR_ID) == ID_VALUE
    assert await spi.read(ADDR_VERSION) == VERSION_VALUE


@cocotb.test()
async def undefined_addresses(dut):
    spi = await setup(dut)
    await spi.write(ADDR_SCRATCH, 0x5A)
    for addr in range(0x08, 0x80):
        assert await spi.read(addr) == 0x00, f"addr {addr:#04x}"
    for addr in range(0x08, 0x80):
        await spi.write(addr, 0xFF)
    assert await spi.read(ADDR_SCRATCH) == 0x5A


@cocotb.test()
async def invalid_frames_are_discarded(dut):
    spi = await setup(dut)
    await spi.write(ADDR_SCRATCH, 0x11)
    for nbits in list(range(1, 16)) + [17, 18, 24, 32, 33, 48]:
        await spi.write(ADDR_SCRATCH, 0x22, nbits=nbits)
        assert await spi.read(ADDR_SCRATCH) == 0x11, f"nbits={nbits}"


@cocotb.test()
async def miso_is_zero_after_cs_rises(dut):
    """REQ-SPI-05: MISO is 0 no later than 3 clk cycles after CS rises."""
    spi = await setup(dut, cs_gap=0)
    await spi.write(ADDR_SCRATCH, 0xFF)  # data with trailing 1s
    for addr in (ADDR_ID, ADDR_VERSION, ADDR_SCRATCH):
        await spi.read(addr)             # returns right after CS rises
        await ClockCycles(dut.clk, 3)
        await FallingEdge(dut.clk)       # sample after the 3rd rising edge
        assert int(dut.spi_miso.value) == 0, f"addr {addr:#04x}"


@cocotb.test()
async def back_to_back_min_cs_gap(dut):
    spi = await setup(dut, cs_gap=3)  # REQ-CLK-03
    for i in range(20):
        await spi.write(ADDR_SCRATCH, i)
        assert await spi.read(ADDR_SCRATCH) == i


@cocotb.test()
async def sclk_speed_sweep(dut):
    # half=4 -> f_sclk = f_clk/8, the maximum allowed by REQ-CLK-02
    for half in (4, 5, 8, 16):
        spi = await setup(dut, half=half)
        await spi.write(ADDR_SCRATCH, 0xC3)
        got = await spi.read(ADDR_SCRATCH)
        assert got == 0xC3, f"half={half}: read {got:#04x}"
        got = await spi.read(ADDR_ID)
        assert got == ID_VALUE, f"half={half}: ID read {got:#04x}"


@cocotb.test()
async def max_rate_random_traffic(dut):
    """Random reads and writes at the maximum SCLK rate (REQ-CLK-02)."""
    spi = await setup(dut, half=4, cs_gap=3)
    shadow = 0x00
    for _ in range(200):
        if random.random() < 0.5:
            shadow = random.randint(0, 255)
            await spi.write(ADDR_SCRATCH, shadow)
        else:
            assert await spi.read(ADDR_SCRATCH) == shadow
            assert await spi.read(ADDR_ID) == ID_VALUE