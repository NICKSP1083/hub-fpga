"""Constants shared by the environment (values come from docs/spec.md)."""

CLK_PERIOD_NS = 10.0

ADDR_ID = 0x00
ADDR_VERSION = 0x01
ADDR_SCRATCH = 0x02
ADDR_GPIO_DIR = 0x03
ADDR_GPIO_OUT = 0x04
ADDR_GPIO_IN = 0x05
ADDR_IRQ_STATUS = 0x06
ADDR_IRQ_ENABLE = 0x07

ID_VALUE = 0xA5
VERSION_VALUE = 0x01

# REQ-CLK-02: f_sclk <= f_clk / 8  ->  half period >= 4 clk cycles
MIN_HALF_NS = 4 * CLK_PERIOD_NS
# REQ-CLK-03: CS high for at least 3 clk cycles between frames
MIN_CS_GAP_NS = 3 * CLK_PERIOD_NS

# A pin change reaches IRQ_STATUS and irq in 3 clk cycles; wait longer to be safe.
SETTLE_CYCLES = 6
