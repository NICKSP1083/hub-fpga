"""Directed tests of the verification environment (vplan.md, section 3).

They cover the corner cases that random stimulus rarely reaches: reset in the
middle of a frame, the set/clear race, reset with pins held high, and traffic at
the limits of REQ-CLK-02/03.
"""
import os
import random

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge

from hubenv import coverage as cov
from hubenv.config import (ADDR_SCRATCH, ADDR_GPIO_IN, ADDR_IRQ_STATUS, ADDR_IRQ_ENABLE,
                           ADDR_GPIO_DIR, ADDR_GPIO_OUT, SETTLE_CYCLES, MIN_HALF_NS,
                           MIN_CS_GAP_NS, CLK_PERIOD_NS)
from hubenv.env import HubEnv, random_timing


GATE_LEVEL = os.environ.get("HUB_GATELEVEL") == "1"   # set by synth/Makefile: the netlist has no gpio_in_s


@cocotb.test()
async def reset_in_the_middle_of_a_frame(dut):
    """REQ-RST-03: reset at every bit position of a write frame; no write happens."""
    env = HubEnv(dut)
    await env.start()
    for k in range(0, 17):
        await env.write(ADDR_SCRATCH, 0x11)

        async def pulse_reset():
            dut.rst_n.value = 0
            await ClockCycles(dut.clk, 2)
            dut.rst_n.value = 1

        def on_bit(i, k=k):
            if i == k:
                cocotb.start_soon(pulse_reset())

        cov.sample_reset(2, "mid_frame", env.model.pins)
        env.model.reset(env.model.pins)       # the model resets at the same moment
        if k > 0:
            env.sb.discard_next = True        # a reset hits the frame: it must have no effect
        # k == 0: the reset ends before the first SCLK edge, so the frame is a valid write
        await env.drv.send(0, ADDR_SCRATCH, 0x77, on_bit=on_bit, **env.timing())
        await ClockCycles(dut.clk, SETTLE_CYCLES)
        expected = 0x77 if k == 0 else 0x00
        assert await env.read(ADDR_SCRATCH) == expected, f"reset at bit {k}"
        await env.check()


@cocotb.test()
async def set_vs_clear_race(dut):
    """REQ-REG-05: an edge and a W1C clear in the same cycle -> the edge wins."""
    env = HubEnv(dut)
    await env.start()

    async def delayed_edge(delay_ns):
        await ClockCycles(dut.clk, round(delay_ns / CLK_PERIOD_NS))
        dut.gpio_in.value = 0x01

    for delay in (None, 0, 1, 2):
        await env.set_pins(0x00)
        await env.write(ADDR_IRQ_STATUS, 0xFF)
        await env.set_pins(0x01)               # STATUS[0] = 1
        await env.set_pins(0x00)               # pin low again, STATUS[0] stays 1
        await env.read(ADDR_IRQ_STATUS)

        if delay is None:
            hook = None
        elif delay == 0:
            hook = lambda: setattr(dut.gpio_in, "value", 0x01)
        else:
            hook = lambda d=delay: cocotb.start_soon(delayed_edge(d * CLK_PERIOD_NS))
        await env.write(ADDR_IRQ_STATUS, 0x01, at_cs_rise=hook)   # model: clear
        if delay is not None:
            env.model.pin_change(0x01)                              # model: then the edge wins
            cov.sample_irq_scenario("race_same_cycle" if delay == 0 else "edge_after_clear")
        await ClockCycles(dut.clk, SETTLE_CYCLES)
        await env.read(ADDR_IRQ_STATUS)        # the scoreboard compares with the model
        await env.check()


@cocotb.test()
async def pins_held_through_reset(dut):
    """REQ-REG-07: no event for a pin held high through reset, for any reset length."""
    env = HubEnv(dut)
    await env.start()
    for pattern in (0xFF, 0x01, 0x80, 0xA5, random.randint(1, 254)):
        for cycles in (1, 2, 3, 7):
            await env.set_pins(pattern)
            await env.reset(cycles)
            await env.read(ADDR_IRQ_STATUS)    # expected 0 (the model resets, no event)
            await env.read(ADDR_GPIO_IN)       # GPIO_IN shows the pins
            await env.check()
            await env.set_pins(0x00)


@cocotb.test()
async def pin_change_just_before_reset_release(dut):
    """REQ-REG-07: stable 3+ cycles -> no event; a change in the last 0-1 cycles is an edge."""
    env = HubEnv(dut)
    await env.start()
    for lead in (0, 1, 3, 4, 5):               # lead = 2 is not specified
        await env.set_pins(0x00)
        cov.sample_reset(6, "idle", "late_change")
        dut.rst_n.value = 0
        await ClockCycles(dut.clk, 6 - lead)
        dut.gpio_in.value = 0xFF
        await ClockCycles(dut.clk, lead)
        dut.rst_n.value = 1
        await ClockCycles(dut.clk, SETTLE_CYCLES)
        if lead <= 1:
            env.model.reset(0x00)
            env.model.pin_change(0xFF)         # the edge is reported
        else:
            env.model.reset(0xFF)              # tracked during reset: no event
        await env.read(ADDR_IRQ_STATUS)
        await env.read(ADDR_GPIO_IN)
        await env.check()
        await env.write(ADDR_IRQ_STATUS, 0xFF)


@cocotb.test()
async def maximum_rate_and_minimum_gap(dut):
    """REQ-CLK-02/03 at their limits, with random SCLK phase."""
    env = HubEnv(dut)
    await env.start()
    env.timing = lambda: dict(half_ns=MIN_HALF_NS, phase_ns=random.uniform(0, CLK_PERIOD_NS),
                              tail_ns=random.choice([0.0, CLK_PERIOD_NS]), gap_ns=MIN_CS_GAP_NS)
    for _ in range(150):
        addr = random.randint(0, 7)
        if random.random() < 0.5:
            await env.write(addr, random.randint(0, 255))
        else:
            await env.read(addr)
        await env.check()


@cocotb.test()
async def invalid_frame_lengths(dut):
    """REQ-SPI-03: frames with a length other than 16 have no effect, including long
    ones that would look like 16 to a counter that wraps around (32 + 16 = 48)."""
    env = HubEnv(dut)
    await env.start()
    await env.write(ADDR_SCRATCH, 0x11)
    for nbits in list(range(1, 16)) + list(range(17, 25)) + [31, 32, 33, 47, 48, 49]:
        for rw in (0, 1):
            await env.invalid_frame(ADDR_SCRATCH, random.randint(0, 255), nbits, rw=rw)
            await env.read(ADDR_SCRATCH)       # the scoreboard expects 0x11
    await env.check()


@cocotb.test(skip=GATE_LEVEL)
async def gpio_in_latency_is_two_cycles(dut):
    """REQ-REG-02: the synchronized input follows the pin after exactly 2 clk cycles."""
    env = HubEnv(dut)
    await env.start()
    for value in (0xFF, 0x00, 0xA5, 0x5A):
        before = int(dut.gpio_in_s.value)
        env.model.pin_change(value)
        dut.gpio_in.value = value
        await ClockCycles(dut.clk, 1)
        await FallingEdge(dut.clk)
        assert int(dut.gpio_in_s.value) == before, "visible after only 1 cycle"
        await ClockCycles(dut.clk, 1)
        await FallingEdge(dut.clk)
        assert int(dut.gpio_in_s.value) == value, "not visible after 2 cycles"
        await ClockCycles(dut.clk, SETTLE_CYCLES)
        await env.read(ADDR_GPIO_IN)
        await env.check()