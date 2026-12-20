// Two-flip-flop synchronizer for asynchronous inputs (REQ-CLK-01).
`default_nettype none

module sync2 #(
    parameter WIDTH       = 1,
    parameter RESET_VALUE = 1'b0
) (
    input  wire             clk,
    input  wire             rst_n,
    input  wire [WIDTH-1:0] d,
    output wire [WIDTH-1:0] q
);
    reg [WIDTH-1:0] s1;
    reg [WIDTH-1:0] s2;

    always @(posedge clk) begin
        if (!rst_n) begin
            s1 <= {WIDTH{RESET_VALUE}};
            s2 <= {WIDTH{RESET_VALUE}};
        end else begin
            s1 <= d;
            s2 <= s1;
        end
    end

    assign q = s2;
endmodule

`default_nettype wire
