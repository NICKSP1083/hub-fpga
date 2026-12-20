// Register block, step 1: ID, VERSION, SCRATCH.
// Addresses 0x03..0x07 (GPIO / IRQ) are added in the next step and read as 0x00 for now.
// Spec: REQ-ACC-01..04, REQ-RST-01/02.
`default_nettype none

module hub_regs #(
    parameter [7:0] ID_VALUE      = 8'hA5,
    parameter [7:0] VERSION_VALUE = 8'h01
) (
    input  wire       clk,
    input  wire       rst_n,

    input  wire       wr_en,
    input  wire [6:0] wr_addr,
    input  wire [7:0] wr_data,
    input  wire [6:0] rd_addr,
    output reg  [7:0] rd_data
);
    localparam [6:0] ADDR_ID      = 7'h00;
    localparam [6:0] ADDR_VERSION = 7'h01;
    localparam [6:0] ADDR_SCRATCH = 7'h02;

    reg [7:0] scratch;

    // Writes: RO and undefined addresses are ignored.
    always @(posedge clk) begin
        if (!rst_n) begin
            scratch <= 8'h00;
        end else if (wr_en && wr_addr == ADDR_SCRATCH) begin
            scratch <= wr_data;
        end
    end

    // Reads: combinational; undefined addresses return 0x00.
    always @* begin
        case (rd_addr)
            ADDR_ID:      rd_data = ID_VALUE;
            ADDR_VERSION: rd_data = VERSION_VALUE;
            ADDR_SCRATCH: rd_data = scratch;
            default:      rd_data = 8'h00;
        endcase
    end
endmodule

`default_nettype wire
