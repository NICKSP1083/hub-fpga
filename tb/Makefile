SIM ?= icarus
TOPLEVEL_LANG ?= verilog
VERILOG_SOURCES = $(CURDIR)/../rtl/sync2.v $(CURDIR)/../rtl/spi_slave.v $(CURDIR)/../rtl/hub_regs.v $(CURDIR)/../rtl/hub_top.v
COCOTB_TOPLEVEL = hub_top
COCOTB_TEST_MODULES ?= test_hub_smoke,test_hub_gpio_irq,test_env_directed,test_env_random,test_env_zz_report
include $(shell cocotb-config --makefiles)/Makefile.sim
