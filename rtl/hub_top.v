// Top level of the MCU <-> FPGA peripheral hub (step 1: SPI + ID/VERSION/SCRATCH).
`default_nettype none

module hub_top (
    input  wire clk,
    input  wire rst_n,
    input  wire spi_sclk,
    input  wire spi_cs_n,
    input  wire spi_mosi,
    output wire spi_miso
);
    wire       wr_en;
    wire [6:0] wr_addr;
    wire [7:0] wr_data;
    wire [6:0] rd_addr;
    wire [7:0] rd_data;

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
        .rd_addr(rd_addr), .rd_data(rd_data)
    );
endmodule

`default_nettype wire
