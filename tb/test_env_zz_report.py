"""Last test of the run: prints the functional coverage and checks that it is closed.

It must run after the other test_env_* modules (COCOTB_TEST_MODULES keeps the order).
"""
import cocotb
from cocotb_coverage.coverage import coverage_db

from hubenv import coverage as cov


@cocotb.test()
async def zz_coverage_report(dut):
    covered, total, holes = cov.summary()
    coverage_db.export_to_yaml(filename="coverage.yml")
    dut._log.info(f"FUNCTIONAL COVERAGE: {covered}/{total} bins ({100.0 * covered / total:.1f} %)")
    for hole in holes:
        dut._log.error(f"uncovered: {hole}")
    assert not holes, f"{len(holes)} uncovered bin(s)"
