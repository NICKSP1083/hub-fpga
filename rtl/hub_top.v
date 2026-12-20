// Top level of the MCU <-> FPGA peripheral hub.
// SPI slave + register block (ID/VERSION/SCRATCH, GPIO, interrupts).
`default_nettype none

module hub_top (
    input  wire       clk,
    input  wire       rst_n,

    input  wire       spi_sclk,
    input  wire       spi_cs_n,
    input  wire       spi_mosi,
    output wire       spi_miso,

    input  wire [7:0] gpio_in,    // asynchronous pin inputs
    output wire [7:0] gpio_out,
    output wire [7:0] gpio_oe,

    output wire       irq
);
    wire       wr_en;
    wire [6:0] wr_addr;
    wire [7:0] wr_data;
    wire [6:0] rd_addr;
    wire [7:0] rd_data;
    wire [7:0] gpio_in_s;

    // REQ-CLK-01 / REQ-REG-02: two-flop synchronizer, 2 clk cycles of latency.
    // USE_RESET = 0: it keeps tracking the pins during reset (REQ-REG-07).
    sync2 #(.WIDTH(8), .RESET_VALUE(1'b0), .USE_RESET(0)) u_sync_gpio (
        .clk(clk), .rst_n(rst_n), .d(gpio_in), .q(gpio_in_s));

    spi_slave u_spi (
        .clk(clk), .rst_n(rst_n),
        .spi_sclk(spi_sclk), .spi_cs_n(spi_cs_n),
        .spi_mosi(spi_mosi), .spi_miso(spi_miso),
        .wr_en(wr_en), .wr_addr(wr_addr), .wr_data(wr_data),
        .rd_addr(rd_addr), .rd_data(rd_data)
    );

    hub_regs u_regs (
        .clk(clk), .rst_n(rst_n),
        .wr_en(wr_en), .wr_addr(wr_addr), .wr_data(wr_data),
        .rd_addr(rd_addr), .rd_data(rd_data),
        .gpio_in_s(gpio_in_s), .gpio_out(gpio_out), .gpio_oe(gpio_oe),
        .irq(irq)
    );

`ifdef FORMAL
    // ------------------------------------------------------------------
    // Formal properties (docs/vplan.md, section 5). Ignored by simulation.
    // ------------------------------------------------------------------
    reg [2:0] f_age;
    initial f_age = 3'd0;
    always @(posedge clk) if (f_age != 3'd7) f_age <= f_age + 3'd1;

    initial assume (!rst_n);
    always @* if (f_age == 3'd0) assume (!rst_n);

    // P7b (REQ-REG-07): the GPIO synchronizer is never reset, so it is a pure
    // two-cycle delay of the pin. Together with P7a (in hub_regs) this proves that
    // a pin stable for 3 cycles before reset release does not create an event.
    always @(posedge clk) begin
        if (f_age >= 3'd4) begin
            assert ($past(gpio_in_s, 1) == $past(gpio_in, 3));
            assert ($past(gpio_in_s, 2) == $past(gpio_in, 4));
        end
    end
`endif
endmodule

`default_nettype wire