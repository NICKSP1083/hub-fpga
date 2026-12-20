# Synthesis and place-and-route for the iCE40 UP5k (SG48 package).
# Needs the OSS CAD Suite: source ~/oss-cad-suite/environment
#
#   make          synthesis + place and route + report
#   make check    fail if the timing target is not met
#   make flops    show how the GPIO synchronizer and a reset register are mapped
#   make netlist  write the synthesized netlist (OSS CAD Suite terminal)
#   make gatesim  run the testbench on that netlist (cocotb virtual environment terminal)

FREQ      ?= 12
DEVICE    ?= --up5k --package sg48
RTL       := ../rtl/sync2.v ../rtl/spi_slave.v ../rtl/hub_regs.v ../rtl/hub_top.v
BUILD     := build

.PHONY: all check flops netlist gatesim clean
all: $(BUILD)/report.txt

$(BUILD)/ice40.json: $(RTL) ../fpga/ice40_top.v
	@mkdir -p $(BUILD)
	yosys -q -l $(BUILD)/yosys.log -p "read_verilog $(RTL) ../fpga/ice40_top.v; synth_ice40 -top ice40_top -json $@; tee -o $(BUILD)/stat.txt stat"

# No pin constraints yet (the board is not chosen): the pins are placed freely, so the
# result is valid for utilization and for the internal clock paths.
$(BUILD)/ice40.asc: $(BUILD)/ice40.json
	nextpnr-ice40 $(DEVICE) --freq $(FREQ) --json $< --asc $@ \
	    --pcf-allow-unconstrained --report $(BUILD)/nextpnr.json --log $(BUILD)/nextpnr.log -q

$(BUILD)/report.txt: $(BUILD)/ice40.asc
	python3 report.py $(BUILD) $(FREQ) | tee $@

check: $(BUILD)/ice40.asc
	python3 report.py $(BUILD) $(FREQ) --check

flops:
	yosys -q -p "read_verilog ../rtl/sync2.v; chparam -set WIDTH 8 -set USE_RESET 0 sync2; synth_ice40 -top sync2; tee -o /dev/stdout stat" | grep -E "SB_|cells" ; echo "--- USE_RESET = 1 ---"; \
	yosys -q -p "read_verilog ../rtl/sync2.v; chparam -set WIDTH 8 -set USE_RESET 1 sync2; synth_ice40 -top sync2; tee -o /dev/stdout stat" | grep -E "SB_|cells"

# Post-synthesis (gate-level) simulation: the same testbench on the netlist.
# Step 1 needs the OSS CAD Suite; step 2 needs the cocotb virtual environment and NOT the suite,
# because the suite's vvp cannot load the virtual environment's Python library.
netlist:
	@mkdir -p $(BUILD)
	yosys -q -p "read_verilog $(RTL); synth_ice40 -top hub_top; write_verilog -noattr $(BUILD)/hub_top_syn.v"
	cp "$$(yosys-config --datdir)/ice40/cells_sim.v" $(BUILD)/cells_sim.v

# The tests that probe an internal signal (gpio_in_s) cannot run on the netlist: HUB_GATELEVEL=1 skips them.
gatesim:
	@test -f $(BUILD)/hub_top_syn.v || { echo "Run 'make netlist' first, in the OSS CAD Suite terminal."; exit 1; }
	HUB_GATELEVEL=1 $(MAKE) -C ../tb SIM_BUILD=sim_build_gate \
	    VERILOG_SOURCES="$(abspath $(BUILD)/hub_top_syn.v) $(abspath $(BUILD)/cells_sim.v)" \
	    COCOTB_TEST_MODULES=test_hub_smoke,test_hub_gpio_irq,test_env_directed,test_env_random

clean:
	rm -rf $(BUILD) ../tb/sim_build_gate
