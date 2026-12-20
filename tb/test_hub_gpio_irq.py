"""Bring-up tests for GPIO (DIR/OUT/IN) and interrupts (STATUS/ENABLE).

Like test_hub_smoke.py, this is NOT the full verification environment (see
vplan.md). It checks that the new registers are alive and covers the main
corner case of the spec: the set/clear race (REQ-REG-05).
"""
import os
import random

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge

from test_hub_smoke import setup, ADDR_ID, ADDR_VERSION, ADDR_SCRATCH, ID_VALUE, VERSION_VALUE

ADDR_GPIO_DIR = 0x03
ADDR_GPIO_OUT = 0x04
ADDR_GPIO_IN = 0x05
ADDR_IRQ_STATUS = 0x06
ADDR_IRQ_ENABLE = 0x07

GATE_LEVEL = os.environ.get("HUB_GATELEVEL") == "1"   # set by synth/Makefile: the netlist has no gpio_in_s

# A pin change reaches IRQ_STATUS and irq in 3 clk cycles; wait longer to be safe.
SETTLE = 6


async def pin_write(dut, value):
    """Drive gpio_in and wait until the change has propagated."""
    dut.gpio_in.value = value
    await ClockCycles(dut.clk, SETTLE)


async def sample(dut, signal):
    """Sample a signal after the last rising edge has taken effect."""
    await FallingEdge(dut.clk)
    return int(signal.value)


@cocotb.test()
async def reset_values(dut):
    spi = await setup(dut)
    for addr in (ADDR_GPIO_DIR, ADDR_GPIO_OUT, ADDR_IRQ_STATUS, ADDR_IRQ_ENABLE):
        assert await spi.read(addr) == 0x00, f"addr {addr:#04x}"
    assert await sample(dut, dut.gpio_oe) == 0x00
    assert await sample(dut, dut.gpio_out) == 0x00
    assert await sample(dut, dut.irq) == 0


@cocotb.test()
async def dir_and_out_drive_the_pins(dut):
    """REQ-REG-01: gpio_oe == GPIO_DIR and gpio_out == GPIO_OUT."""
    spi = await setup(dut)
    for value in (0x00, 0xFF, 0xA5, 0x5A, 0x01, 0x80):
        await spi.write(ADDR_GPIO_DIR, value)
        await spi.write(ADDR_GPIO_OUT, value ^ 0xFF)
        assert await spi.read(ADDR_GPIO_DIR) == value
        assert await spi.read(ADDR_GPIO_OUT) == value ^ 0xFF
        assert await sample(dut, dut.gpio_oe) == value
        assert await sample(dut, dut.gpio_out) == value ^ 0xFF
    for _ in range(50):
        d, o = random.randint(0, 255), random.randint(0, 255)
        await spi.write(ADDR_GPIO_DIR, d)
        await spi.write(ADDR_GPIO_OUT, o)
        assert await sample(dut, dut.gpio_oe) == d
        assert await sample(dut, dut.gpio_out) == o


@cocotb.test(skip=GATE_LEVEL)
async def gpio_in_latency_is_two_cycles(dut):
    """REQ-REG-02: the synchronized input follows the pin after 2 clk cycles."""
    await setup(dut)
    dut.gpio_in.value = 0xFF
    await ClockCycles(dut.clk, 1)
    assert await sample(dut, dut.gpio_in_s) == 0x00, "visible after only 1 cycle"
    await ClockCycles(dut.clk, 1)
    assert await sample(dut, dut.gpio_in_s) == 0xFF, "not visible after 2 cycles"


@cocotb.test()
async def gpio_in_reads_pins_regardless_of_dir(dut):
    spi = await setup(dut)
    for pattern in (0x00, 0xFF, 0xA5, 0x5A, random.randint(0, 255)):
        for direction in (0x00, 0xFF, 0x0F):
            await spi.write(ADDR_GPIO_DIR, direction)
            await pin_write(dut, pattern)
            assert await spi.read(ADDR_GPIO_IN) == pattern
    await spi.write(ADDR_GPIO_IN, 0x00)       # RO: ignored
    assert await spi.read(ADDR_GPIO_IN) == pattern


@cocotb.test()
async def rising_edge_sets_status(dut):
    """REQ-REG-03: only rising edges set a bit; falling edges and levels do not."""
    spi = await setup(dut)
    for bit in range(8):
        await pin_write(dut, 1 << bit)                 # 0 -> 1
        assert await spi.read(ADDR_IRQ_STATUS) == 1 << bit
        await spi.write(ADDR_IRQ_STATUS, 0xFF)
        await pin_write(dut, 1 << bit)                 # constant level
        assert await spi.read(ADDR_IRQ_STATUS) == 0x00
        await pin_write(dut, 0)                        # 1 -> 0
        assert await spi.read(ADDR_IRQ_STATUS) == 0x00


@cocotb.test()
async def status_is_write_one_to_clear(dut):
    """REQ-REG-04."""
    spi = await setup(dut)
    await pin_write(dut, 0b00000101)
    assert await spi.read(ADDR_IRQ_STATUS) == 0b00000101
    await spi.write(ADDR_IRQ_STATUS, 0x01)
    assert await spi.read(ADDR_IRQ_STATUS) == 0b00000100
    await spi.write(ADDR_IRQ_STATUS, 0x00)             # writing 0 changes nothing
    assert await spi.read(ADDR_IRQ_STATUS) == 0b00000100
    await spi.write(ADDR_IRQ_STATUS, 0xFB)             # clears bits that are 0 already
    assert await spi.read(ADDR_IRQ_STATUS) == 0b00000100
    await spi.write(ADDR_IRQ_STATUS, 0x04)
    assert await spi.read(ADDR_IRQ_STATUS) == 0x00
    await spi.write(ADDR_IRQ_STATUS, 0xFF)             # writing 1 never sets a bit
    assert await spi.read(ADDR_IRQ_STATUS) == 0x00


@cocotb.test()
async def irq_follows_status_and_enable(dut):
    """REQ-REG-06: irq == |(STATUS & ENABLE), level-based."""
    spi = await setup(dut)
    await pin_write(dut, 0b00000100)
    assert await sample(dut, dut.irq) == 0             # ENABLE = 0
    await spi.write(ADDR_IRQ_ENABLE, 0b00000100)
    assert await sample(dut, dut.irq) == 1
    await spi.write(ADDR_IRQ_ENABLE, 0b00000011)       # masked
    assert await sample(dut, dut.irq) == 0
    await spi.write(ADDR_IRQ_ENABLE, 0xFF)
    assert await sample(dut, dut.irq) == 1
    await spi.write(ADDR_IRQ_STATUS, 0x04)
    assert await sample(dut, dut.irq) == 0


@cocotb.test()
async def set_vs_clear_race(dut):
    """REQ-REG-05: an edge and a W1C clear in the same cycle -> the edge wins.

    The pin is driven in the same time step in which CS rises, so the edge and
    the commit of the clear reach hub_regs in the same clk cycle.
    """
    spi = await setup(dut)

    async def delayed_edge(delay):
        await ClockCycles(dut.clk, delay)
        dut.gpio_in.value = 0x01

    for delay in (None, 0, 1, 2):
        await pin_write(dut, 0x00)
        await spi.write(ADDR_IRQ_STATUS, 0xFF)
        await pin_write(dut, 0x01)                     # STATUS[0] = 1
        await pin_write(dut, 0x00)                     # pin low again, STATUS[0] stays 1
        assert await spi.read(ADDR_IRQ_STATUS) == 0x01

        if delay is None:
            hook = None                                # plain clear
        elif delay == 0:
            hook = lambda: setattr(dut.gpio_in, "value", 0x01)
        else:
            hook = lambda d=delay: cocotb.start_soon(delayed_edge(d))
        await spi.write(ADDR_IRQ_STATUS, 0x01, at_cs_rise=hook)

        expected = 0x00 if delay is None else 0x01
        got = await spi.read(ADDR_IRQ_STATUS)
        assert got == expected, f"delay={delay}: STATUS = {got:#04x}, expected {expected:#04x}"


@cocotb.test()
async def reset_clears_everything(dut):
    spi = await setup(dut)
    await spi.write(ADDR_GPIO_DIR, 0xFF)
    await spi.write(ADDR_GPIO_OUT, 0xAA)
    await spi.write(ADDR_IRQ_ENABLE, 0xFF)
    await pin_write(dut, 0xFF)
    assert await spi.read(ADDR_IRQ_STATUS) == 0xFF
    await pin_write(dut, 0x00)                         # no pin held high during reset
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 3)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 6)
    for addr in (ADDR_GPIO_DIR, ADDR_GPIO_OUT, ADDR_IRQ_STATUS, ADDR_IRQ_ENABLE):
        assert await spi.read(addr) == 0x00, f"addr {addr:#04x}"
    assert await sample(dut, dut.gpio_oe) == 0x00
    assert await sample(dut, dut.irq) == 0


async def do_reset(dut, cycles):
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, cycles)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, SETTLE)


@cocotb.test()
async def pin_high_through_reset_causes_no_event(dut):
    """REQ-REG-07: a pin high and stable at reset release is not an edge."""
    spi = await setup(dut)
    patterns = (0xFF, 0x01, 0x80, 0xA5, random.randint(1, 255))
    for pattern in patterns:
        for cycles in (1, 3, 7):                       # reset length does not matter
            await pin_write(dut, pattern)              # pins high, then held
            await do_reset(dut, cycles)
            assert await spi.read(ADDR_IRQ_STATUS) == 0x00, \
                f"pattern {pattern:#04x}, reset {cycles} cycles"
            assert await spi.read(ADDR_GPIO_IN) == pattern  # GPIO_IN follows the pins
            assert await sample(dut, dut.irq) == 0
            await pin_write(dut, 0x00)


@cocotb.test()
async def edges_after_reset_are_detected(dut):
    """REQ-REG-07 must not hide real edges: they are detected normally after reset."""
    spi = await setup(dut)
    await pin_write(dut, 0x0F)
    await do_reset(dut, 3)
    assert await spi.read(ADDR_IRQ_STATUS) == 0x00
    await pin_write(dut, 0xFF)                         # bits 7:4 rise, bits 3:0 stay high
    assert await spi.read(ADDR_IRQ_STATUS) == 0xF0
    await spi.write(ADDR_IRQ_STATUS, 0xFF)
    await pin_write(dut, 0x00)
    await pin_write(dut, 0x0F)                         # bits 3:0 rise again
    assert await spi.read(ADDR_IRQ_STATUS) == 0x0F


@cocotb.test()
async def pin_change_near_reset_release(dut):
    """REQ-REG-07: stable for 3+ cycles before release -> no event; a rising edge
    in the last 1-2 cycles must not be hidden. `lead` is the number of clk cycles
    between the pin change and the release of reset (lead = 2 is not specified)."""
    spi = await setup(dut)
    for lead in range(0, 7):
        await pin_write(dut, 0x00)
        dut.rst_n.value = 0
        await ClockCycles(dut.clk, 6 - lead)
        dut.gpio_in.value = 0xFF
        await ClockCycles(dut.clk, lead)
        dut.rst_n.value = 1
        await ClockCycles(dut.clk, SETTLE)
        status = await spi.read(ADDR_IRQ_STATUS)
        if lead >= 3:
            assert status == 0x00, f"lead={lead}: unexpected event {status:#04x}"
        elif lead <= 1:
            assert status == 0xFF, f"lead={lead}: edge was hidden ({status:#04x})"
        await spi.write(ADDR_IRQ_STATUS, 0xFF)


@cocotb.test()
async def random_register_traffic(dut):
    """Random accesses and pin changes, checked against a Python model.

    Pins only change while the SPI bus is idle, so the model needs no cycle
    accuracy (the race has its own directed test).
    """
    spi = await setup(dut)
    model = {ADDR_SCRATCH: 0, ADDR_GPIO_DIR: 0, ADDR_GPIO_OUT: 0,
             ADDR_IRQ_STATUS: 0, ADDR_IRQ_ENABLE: 0}
    pins = 0

    for _ in range(300):
        op = random.choice(("write", "read", "pins"))
        if op == "pins":
            new = random.randint(0, 255)
            model[ADDR_IRQ_STATUS] |= new & ~pins & 0xFF
            pins = new
            await pin_write(dut, new)
        elif op == "write":
            addr = random.randint(0x00, 0x0F)          # includes RO and undefined
            data = random.randint(0, 255)
            await spi.write(addr, data)
            if addr == ADDR_IRQ_STATUS:
                model[addr] &= ~data & 0xFF
            elif addr in model:
                model[addr] = data
        else:
            addr = random.randint(0x00, 0x0F)
            got = await spi.read(addr)
            fixed = {ADDR_ID: ID_VALUE, ADDR_VERSION: VERSION_VALUE, ADDR_GPIO_IN: pins}
            expected = fixed.get(addr, model.get(addr, 0))
            assert got == expected, f"read {addr:#04x}: {got:#04x}, expected {expected:#04x}"

        assert await sample(dut, dut.gpio_oe) == model[ADDR_GPIO_DIR]
        assert int(dut.gpio_out.value) == model[ADDR_GPIO_OUT]
        expected_irq = int((model[ADDR_IRQ_STATUS] & model[ADDR_IRQ_ENABLE]) != 0)
        assert int(dut.irq.value) == expected_irq