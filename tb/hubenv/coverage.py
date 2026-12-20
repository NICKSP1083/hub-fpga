"""Functional coverage (vplan.md, section 4), built with cocotb-coverage."""
from cocotb_coverage.coverage import CoverPoint, CoverCross, coverage_db

ADDR_NAMES = ["ID", "VERSION", "SCRATCH", "GPIO_DIR", "GPIO_OUT", "GPIO_IN",
              "IRQ_STATUS", "IRQ_ENABLE", "rsv_low", "rsv_high", "max"]


def _addr_class(a):
    if a < 8:
        return ADDR_NAMES[a]
    if a == 0x7F:
        return "max"
    return "rsv_low" if a < 0x40 else "rsv_high"


def _len_class(n):
    if n < 16:
        return "lt16"
    if n == 16:
        return "eq16"
    return "wrap" if n >= 32 else "gt16"


def _div_class(half_ns):
    if half_ns is None:
        return None
    if half_ns <= 41.0:
        return "max_rate"          # f_clk/8, the limit of REQ-CLK-02
    return "mid" if half_ns <= 160.0 else "slow"


def _data_class(d):
    if d == 0x00:
        return "zero"
    if d == 0xFF:
        return "ones"
    return "onehot" if bin(d).count("1") == 1 else "other"


def _pin_class(p):
    return "all_low" if p == 0x00 else "all_high" if p == 0xFF else "mixed"


# --- every frame seen on the bus ------------------------------------------------
@CoverPoint("hub.len", xf=lambda f: _len_class(f.nbits), bins=["lt16", "eq16", "gt16", "wrap"])
@CoverPoint("hub.frame_op", xf=lambda f: ("R" if f.rw else "W") if f.nbits else None, bins=["R", "W"])
@CoverCross("hub.len_x_op", items=["hub.len", "hub.frame_op"])
@CoverPoint("hub.div", xf=lambda f: _div_class(f.half_ns), bins=["max_rate", "mid", "slow"])
@CoverPoint("hub.phase", xf=lambda f: None if f.phase is None else min(3, int(f.phase * 4)),
            bins=[0, 1, 2, 3])
@CoverCross("hub.div_x_phase", items=["hub.div", "hub.phase"])
def sample_frame(f):
    pass


# --- valid 16-bit frames --------------------------------------------------------
@CoverPoint("hub.addr", xf=lambda f: _addr_class(f.addr), bins=ADDR_NAMES)
@CoverPoint("hub.op", xf=lambda f: "R" if f.rw else "W", bins=["R", "W"])
@CoverCross("hub.addr_x_op", items=["hub.addr", "hub.op"])
def sample_valid_frame(f):
    pass


@CoverPoint("hub.wdata", xf=lambda f: _data_class(f.data), bins=["zero", "ones", "onehot", "other"])
def sample_write_data(f):
    pass


# --- interrupts -----------------------------------------------------------------
@CoverPoint("hub.irq_scn", xf=lambda s: s,
            bins=["event", "clear_set_bit", "clear_unset_bit", "race_same_cycle", "edge_after_clear"])
def sample_irq_scenario(s):
    pass


def classify_irq_state(status, enable):
    if status == 0 and enable == 0:
        return "idle"
    if enable == 0:
        return "status_only"
    if status == 0:
        return "enable_only"
    return "active" if status & enable else "masked"


@CoverPoint("hub.irq_state", xf=lambda s: s,
            bins=["idle", "status_only", "enable_only", "masked", "active"])
def sample_irq_state(s):
    pass


# --- reset ----------------------------------------------------------------------
@CoverPoint("hub.rst_len", xf=lambda length, ctx, pins: length if length < 4 else "gt3",
            bins=[1, 2, 3, "gt3"])
@CoverPoint("hub.rst_ctx", xf=lambda length, ctx, pins: ctx,
            bins=["idle", "mid_frame", "irq_pending"])
@CoverPoint("hub.rst_pins", xf=lambda length, ctx, pins: pins if isinstance(pins, str) else _pin_class(pins),
            bins=["all_low", "all_high", "mixed", "late_change"])
def sample_reset(length, ctx, pins):
    pass


def summary():
    """Returns (covered_bins, total_bins, list of uncovered 'item: bin')."""
    covered = total = 0
    holes = []
    for name in sorted(coverage_db):
        item = coverage_db[name]
        if not isinstance(item, (CoverPoint, CoverCross)):
            continue                    # skip the "hub" group item (it aggregates the others)
        covered += item.coverage
        total += item.size
        for b in item.detailed_coverage:
            if item.detailed_coverage[b] < item.at_least:
                holes.append(f"{name}: {b}")
    return covered, total, holes
