// SPI slave, mode 0, 16-bit frame: {R/W, ADDR[6:0], DATA[7:0]}.
// SCLK is sampled with clk (never used as a clock).
// Spec: REQ-SPI-01..06, REQ-CLK-01, REQ-RST-03.
`default_nettype none

module spi_slave (
    input  wire       clk,
    input  wire       rst_n,

    // SPI pins (asynchronous to clk)
    input  wire       spi_sclk,
    input  wire       spi_cs_n,
    input  wire       spi_mosi,
    output wire       spi_miso,

    // Register interface
    output wire       wr_en,      // one-cycle pulse: commit a write
    output wire [6:0] wr_addr,
    output wire [7:0] wr_data,
    output wire [6:0] rd_addr,    // address for the (combinational) read
    input  wire [7:0] rd_data
);
    // ---------------------------------------------------------------
    // Synchronization and edge detection
    // ---------------------------------------------------------------
    wire sclk_s, cs_n_s, mosi_s;

    sync2 #(.WIDTH(1), .RESET_VALUE(1'b0)) u_sync_sclk (
        .clk(clk), .rst_n(rst_n), .d(spi_sclk), .q(sclk_s));
    sync2 #(.WIDTH(1), .RESET_VALUE(1'b1)) u_sync_cs (
        .clk(clk), .rst_n(rst_n), .d(spi_cs_n), .q(cs_n_s));
    sync2 #(.WIDTH(1), .RESET_VALUE(1'b0)) u_sync_mosi (
        .clk(clk), .rst_n(rst_n), .d(spi_mosi), .q(mosi_s));

    reg sclk_prev, cs_n_prev;

    always @(posedge clk) begin
        if (!rst_n) begin
            sclk_prev <= 1'b0;
            cs_n_prev <= 1'b1;
        end else begin
            sclk_prev <= sclk_s;
            cs_n_prev <= cs_n_s;
        end
    end

    wire sclk_rise = ~sclk_prev &  sclk_s;
    wire sclk_fall =  sclk_prev & ~sclk_s;
    wire cs_rise   =  cs_n_s & ~cs_n_prev;
    wire active    = ~cs_n_s;

    // ---------------------------------------------------------------
    // Receive: bit counter (saturates at 17 = "too many edges") and shifter
    // ---------------------------------------------------------------
    reg [4:0]  bit_cnt;
    reg [15:0] shift_in;

    always @(posedge clk) begin
        if (!rst_n || !active) begin
            bit_cnt  <= 5'd0;
            shift_in <= 16'd0;
        end else if (sclk_rise) begin
            shift_in <= {shift_in[14:0], mosi_s};
            if (bit_cnt != 5'd17)
                bit_cnt <= bit_cnt + 5'd1;
        end
    end

    // After 8 rising edges shift_in[7:0] = {R/W, ADDR}; after 16, the full frame.
    wire        is_read_hdr = shift_in[7];
    assign rd_addr = shift_in[6:0];

    // ---------------------------------------------------------------
    // Commit: only on CS rising edge, after exactly 16 edges, for writes
    // ---------------------------------------------------------------
    wire frame_ok = (bit_cnt == 5'd16);

    assign wr_en   = cs_rise && frame_ok && !shift_in[15];
    assign wr_addr = shift_in[14:8];
    assign wr_data = shift_in[7:0];

    // ---------------------------------------------------------------
    // Transmit: MISO changes only on falling edges of SCLK
    // ---------------------------------------------------------------
    reg       miso_r;
    reg [6:0] tx_shift;      // the 7 data bits that follow the one already on MISO

    always @(posedge clk) begin
        if (!rst_n || !active) begin
            miso_r   <= 1'b0;
            tx_shift <= 7'd0;
        end else if (sclk_fall) begin
            if (bit_cnt == 5'd8) begin
                // header received: load data (reads) or zeros (writes)
                miso_r   <= is_read_hdr ? rd_data[7] : 1'b0;
                tx_shift <= is_read_hdr ? rd_data[6:0] : 7'd0;
            end else if (bit_cnt > 5'd8 && bit_cnt < 5'd16) begin
                miso_r   <= tx_shift[6];
                tx_shift <= {tx_shift[5:0], 1'b0};
            end else begin
                miso_r   <= 1'b0;
            end
        end
    end

    assign spi_miso = miso_r;

`ifdef FORMAL
    // ------------------------------------------------------------------
    // Formal properties (docs/vplan.md, section 5). Ignored by simulation.
    // ------------------------------------------------------------------
    reg f_past_valid;
    initial f_past_valid = 1'b0;
    always @(posedge clk) f_past_valid <= 1'b1;

    // The design starts in reset, in the base case and in the induction step.
    initial assume (!rst_n);
    always @* if (!f_past_valid) assume (!rst_n);

    // Helper invariant: the edge counter saturates and never wraps around (REQ-SPI-03).
    always @* if (f_past_valid) assert (bit_cnt <= 5'd17);

    // P3 (REQ-SPI-02/03): a write is committed only when CS rises, after exactly 16
    // edges, and only for a write frame.
    always @* begin
        if (wr_en) begin
            assert (cs_rise);
            assert (bit_cnt == 5'd16);
            assert (!shift_in[15]);
        end
    end

    // REQ-RST-03: after a reset the receiver and the transmitter are clear.
    always @(posedge clk) begin
        if (f_past_valid && !$past(rst_n)) begin
            assert (bit_cnt == 5'd0);
            assert (miso_r == 1'b0);
        end
    end

    // REQ-SPI-05: MISO is 0 after any cycle in which CS was inactive.
    always @(posedge clk) begin
        if (f_past_valid && $past(rst_n) && !$past(active))
            assert (miso_r == 1'b0);
    end

    // REQ-SPI-04: MISO only changes after a falling edge of SCLK (or when the slave
    // goes idle or is reset).
    always @(posedge clk) begin
        if (f_past_valid && $past(rst_n) && $past(active) && !$past(sclk_fall))
            assert (miso_r == $past(miso_r));
    end

    // Reads have no side effects (REQ-SPI-06): the write strobe never fires for a read.
    always @* if (wr_en) assert (!shift_in[15]);

    // Cover: the interesting events are reachable (the properties are not vacuous).
    // (guarded with f_past_valid: step 0 has an arbitrary state, so it proves nothing)
    always @* if (f_past_valid) cover (wr_en);
    always @* if (f_past_valid) cover (miso_r);
    always @* if (f_past_valid) cover (bit_cnt == 5'd17);
`endif
endmodule

`default_nettype wire
