"""Constrained-random test of the verification environment.

Random SPI traffic (valid and invalid frames), pin changes, interrupt handling and
resets, with random SCLK speed and phase. Everything is checked by the scoreboard
against the reference model. Reproduce a run with `make RANDOM_SEED=<seed>`; change
the length with `make HUB_OPS=<n>`.
"""
import os
import random

import cocotb

from hubenv.config import (ADDR_GPIO_DIR, ADDR_GPIO_OUT, ADDR_IRQ_STATUS, ADDR_IRQ_ENABLE)
from hubenv.env import HubEnv, random_timing

INVALID_LENGTHS = list(range(1, 16)) + list(range(17, 25)) + [32, 33, 48]


def rand_addr():
    r = random.random()
    if r < 0.60:
        return random.randint(0x00, 0x07)           # defined registers
    if r < 0.85:
        return random.randint(0x08, 0x7E)           # reserved
    return 0x7F


def rand_data():
    r = random.random()
    if r < 0.15:
        return 0x00
    if r < 0.30:
        return 0xFF
    if r < 0.50:
        return 1 << random.randint(0, 7)
    return random.randint(0, 255)


def rand_pins(current):
    if random.random() < 0.7:                       # a few bits flip: edge-heavy
        value = current
        for _ in range(random.randint(1, 3)):
            value ^= 1 << random.randint(0, 7)
        return value
    return random.randint(0, 255)


@cocotb.test()
async def constrained_random(dut):
    n_ops = int(os.environ.get("HUB_OPS", "800"))
    env = HubEnv(dut)
    await env.start()
    env.timing = random_timing

    for i in range(n_ops):
        r = random.random()
        if r < 0.30:
            await env.write(rand_addr(), rand_data())
        elif r < 0.55:
            await env.read(rand_addr())
        elif r < 0.63:
            await env.invalid_frame(rand_addr(), rand_data(), random.choice(INVALID_LENGTHS),
                                    rw=random.randint(0, 1))
        elif r < 0.78:
            await env.set_pins(rand_pins(env.model.pins))
        elif r < 0.86:                              # W1C aimed at bits that are (or not) set
            mask = env.model.irq_status | random.randint(0, 255) * random.randint(0, 1)
            await env.write(ADDR_IRQ_STATUS, mask & 0xFF)
        elif r < 0.92:
            await env.write(ADDR_IRQ_ENABLE, rand_data())
        elif r < 0.97:
            await env.write(random.choice([ADDR_GPIO_DIR, ADDR_GPIO_OUT]), rand_data())
        else:
            await env.reset(random.choice([1, 2, 3, 7]))
        await env.check()

    dut._log.info(f"random test: {n_ops} operations, {env.sb.frames} frames, "
                  f"{env.sb.reads_checked} reads checked")
