SIM ?= icarus
TOPLEVEL_LANG ?= verilog
VERILOG_SOURCES = $(PWD)/../rtl/sync2.v $(PWD)/../rtl/spi_slave.v $(PWD)/../rtl/hub_regs.v $(PWD)/../rtl/hub_top.v
COCOTB_TOPLEVEL = hub_top
COCOTB_TEST_MODULES = test_hub_smoke
include $(shell cocotb-config --makefiles)/Makefile.sim
