"""Transaction-level reference model (golden model) of the hub registers.

Independent of the RTL. It follows docs/spec.md: register map, access rules,
W1C, edge detection and irq. Pin changes are applied instantaneously, so the
environment only changes pins while the SPI bus is idle (races have their own
directed test).
"""
from .config import (ADDR_ID, ADDR_VERSION, ADDR_SCRATCH, ADDR_GPIO_DIR, ADDR_GPIO_OUT,
                     ADDR_GPIO_IN, ADDR_IRQ_STATUS, ADDR_IRQ_ENABLE, ID_VALUE, VERSION_VALUE)


class HubModel:
    def __init__(self):
        self.pins = 0
        self.reset(0)

    def reset(self, pins):
        """REQ-RST-02 / REQ-REG-07: registers clear, the pins keep being tracked."""
        self.scratch = 0
        self.gpio_dir = 0
        self.gpio_out = 0
        self.irq_status = 0
        self.irq_enable = 0
        self.pins = pins & 0xFF

    def pin_change(self, new):
        """REQ-REG-03: rising edges set STATUS bits. Returns the set of new events."""
        new &= 0xFF
        rise = new & ~self.pins & 0xFF
        self.irq_status |= rise
        self.pins = new
        return rise

    def read(self, addr):
        """REQ-ACC-02: undefined addresses read as 0."""
        return {
            ADDR_ID: ID_VALUE,
            ADDR_VERSION: VERSION_VALUE,
            ADDR_SCRATCH: self.scratch,
            ADDR_GPIO_DIR: self.gpio_dir,
            ADDR_GPIO_OUT: self.gpio_out,
            ADDR_GPIO_IN: self.pins,
            ADDR_IRQ_STATUS: self.irq_status,
            ADDR_IRQ_ENABLE: self.irq_enable,
        }.get(addr, 0)

    def write(self, addr, data):
        """REQ-ACC-01/03: RO and undefined addresses ignore writes. REQ-REG-04: W1C."""
        data &= 0xFF
        if addr == ADDR_SCRATCH:
            self.scratch = data
        elif addr == ADDR_GPIO_DIR:
            self.gpio_dir = data
        elif addr == ADDR_GPIO_OUT:
            self.gpio_out = data
        elif addr == ADDR_IRQ_ENABLE:
            self.irq_enable = data
        elif addr == ADDR_IRQ_STATUS:
            self.irq_status &= ~data & 0xFF

    @property
    def gpio_oe(self):
        return self.gpio_dir

    @property
    def irq(self):
        return int((self.irq_status & self.irq_enable) != 0)
