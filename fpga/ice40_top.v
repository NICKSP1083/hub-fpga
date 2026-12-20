// iCE40 top level around hub_top: reset synchronizer and bidirectional GPIO pads.
// This file is specific to the iCE40 (SB_IO); the generic design is hub_top.
`default_nettype none

module ice40_top (
    input  wire       clk,         // 12 MHz board oscillator
    input  wire       rst_n_pin,   // asynchronous reset input (button or pin), active low

    input  wire       spi_sclk,
    input  wire       spi_cs_n,
    input  wire       spi_mosi,
    output wire       spi_miso,

    inout  wire [7:0] gpio,
    output wire       irq
);
    // ------------------------------------------------------------------
    // Reset: hub_top uses a synchronous reset, so the pin is synchronized in
    // both directions. The flops start at 0 after configuration, which gives
    // a power-on reset of at least 2 cycles for free.
    // ------------------------------------------------------------------
    reg [1:0] rst_sync = 2'b00;
    always @(posedge clk) rst_sync <= {rst_sync[0], rst_n_pin};
    wire rst_n = rst_sync[1];

    // ------------------------------------------------------------------
    // GPIO pads: tri-state output (gpio_oe) plus input.
    // ------------------------------------------------------------------
    wire [7:0] gpio_in;
    wire [7:0] gpio_out;
    wire [7:0] gpio_oe;

    genvar i;
    generate
        for (i = 0; i < 8; i = i + 1) begin : g_gpio
            SB_IO #(
                .PIN_TYPE(6'b1010_01),     // output with tri-state, simple input
                .PULLUP(1'b0)
            ) u_pad (
                .PACKAGE_PIN(gpio[i]),
                .OUTPUT_ENABLE(gpio_oe[i]),
                .D_OUT_0(gpio_out[i]),
                .D_IN_0(gpio_in[i])
            );
        end
    endgenerate

    hub_top u_hub (
        .clk(clk), .rst_n(rst_n),
        .spi_sclk(spi_sclk), .spi_cs_n(spi_cs_n),
        .spi_mosi(spi_mosi), .spi_miso(spi_miso),
        .gpio_in(gpio_in), .gpio_out(gpio_out), .gpio_oe(gpio_oe),
        .irq(irq)
    );
endmodule

`default_nettype wire
