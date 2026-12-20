// Register block: ID, VERSION, SCRATCH, GPIO (DIR/OUT/IN) and interrupts (STATUS/ENABLE).
// Spec: REQ-ACC-01..04, REQ-REG-01..07, REQ-RST-01/02/04.
`default_nettype none

module hub_regs #(
    parameter [7:0] ID_VALUE      = 8'hA5,
    parameter [7:0] VERSION_VALUE = 8'h01
) (
    input  wire       clk,
    input  wire       rst_n,

    // Write / read interface from the SPI slave
    input  wire       wr_en,
    input  wire [6:0] wr_addr,
    input  wire [7:0] wr_data,
    input  wire [6:0] rd_addr,
    output reg  [7:0] rd_data,

    // GPIO (gpio_in_s is already synchronized to clk)
    input  wire [7:0] gpio_in_s,
    output wire [7:0] gpio_out,
    output wire [7:0] gpio_oe,

    // Interrupt to the MCU (active high, level)
    output wire       irq
);
    localparam [6:0] ADDR_ID         = 7'h00;
    localparam [6:0] ADDR_VERSION    = 7'h01;
    localparam [6:0] ADDR_SCRATCH    = 7'h02;
    localparam [6:0] ADDR_GPIO_DIR   = 7'h03;
    localparam [6:0] ADDR_GPIO_OUT   = 7'h04;
    localparam [6:0] ADDR_GPIO_IN    = 7'h05;
    localparam [6:0] ADDR_IRQ_STATUS = 7'h06;
    localparam [6:0] ADDR_IRQ_ENABLE = 7'h07;

    reg [7:0] scratch;
    reg [7:0] gpio_dir;
    reg [7:0] gpio_out_r;
    reg [7:0] irq_status;
    reg [7:0] irq_enable;
    reg [7:0] gpio_prev;

    // Rising-edge detection on the synchronized inputs (REQ-REG-03).
    wire [7:0] rise = gpio_in_s & ~gpio_prev;

    // W1C: bits written with 1 are cleared (REQ-REG-04).
    wire [7:0] clear_mask = (wr_en && wr_addr == ADDR_IRQ_STATUS) ? wr_data : 8'h00;

    always @(posedge clk) begin
        if (!rst_n) begin
            scratch    <= 8'h00;
            gpio_dir   <= 8'h00;
            gpio_out_r <= 8'h00;
            irq_status <= 8'h00;
            irq_enable <= 8'h00;
            // Keep tracking the pins so that a pin already high at reset release
            // does not look like a rising edge (REQ-REG-07).
            gpio_prev  <= gpio_in_s;   // track pins during reset
        end else begin
            gpio_prev  <= gpio_in_s;

            // A new edge wins over a simultaneous clear (REQ-REG-05).
            irq_status <= (irq_status & ~clear_mask) | rise;

            // Writes: RO and undefined addresses are ignored.
            if (wr_en) begin
                case (wr_addr)
                    ADDR_SCRATCH:    scratch    <= wr_data;
                    ADDR_GPIO_DIR:   gpio_dir   <= wr_data;
                    ADDR_GPIO_OUT:   gpio_out_r <= wr_data;
                    ADDR_IRQ_ENABLE: irq_enable <= wr_data;
                    default: ;
                endcase
            end
        end
    end

    assign gpio_oe  = gpio_dir;       // REQ-REG-01
    assign gpio_out = gpio_out_r;     // REQ-REG-01
    assign irq      = |(irq_status & irq_enable);   // REQ-REG-06

    // Reads: combinational; undefined addresses return 0x00 (REQ-ACC-02).
    always @* begin
        case (rd_addr)
            ADDR_ID:         rd_data = ID_VALUE;
            ADDR_VERSION:    rd_data = VERSION_VALUE;
            ADDR_SCRATCH:    rd_data = scratch;
            ADDR_GPIO_DIR:   rd_data = gpio_dir;
            ADDR_GPIO_OUT:   rd_data = gpio_out_r;
            ADDR_GPIO_IN:    rd_data = gpio_in_s;
            ADDR_IRQ_STATUS: rd_data = irq_status;
            ADDR_IRQ_ENABLE: rd_data = irq_enable;
            default:         rd_data = 8'h00;
        endcase
    end

`ifdef FORMAL
    // ------------------------------------------------------------------
    // Formal properties (docs/vplan.md, section 5). Ignored by simulation.
    // ------------------------------------------------------------------
    reg [1:0] f_age;
    initial f_age = 2'd0;
    always @(posedge clk) if (f_age != 2'd3) f_age <= f_age + 2'd1;

    initial assume (!rst_n);
    always @* if (f_age == 2'd0) assume (!rst_n);

    // P1 (REQ-ACC-01): the read-only registers always show their fixed value.
    always @* begin
        if (rd_addr == ADDR_ID)      assert (rd_data == ID_VALUE);
        if (rd_addr == ADDR_VERSION) assert (rd_data == VERSION_VALUE);
        if (rd_addr == ADDR_GPIO_IN) assert (rd_data == gpio_in_s);
    end

    // P2 (REQ-REG-06): irq is exactly the masked status.
    always @* assert (irq == |(irq_status & irq_enable));

    // P5 (REQ-REG-01): the pins are driven by the registers.
    always @* begin
        assert (gpio_oe  == gpio_dir);
        assert (gpio_out == gpio_out_r);
    end

    // P4 (REQ-RST-02): after a reset every register holds its reset value, and the
    // edge detector has followed the pins (REQ-REG-07).
    always @(posedge clk) begin
        if (f_age != 2'd0 && !$past(rst_n)) begin
            assert (scratch    == 8'h00);
            assert (gpio_dir   == 8'h00);
            assert (gpio_out_r == 8'h00);
            assert (irq_status == 8'h00);
            assert (irq_enable == 8'h00);
            assert (gpio_prev  == $past(gpio_in_s));
        end
    end

    // Read/write registers store what is written to their own address and hold otherwise.
    always @(posedge clk) begin
        if (f_age != 2'd0 && $past(rst_n)) begin
            if ($past(wr_en) && $past(wr_addr) == ADDR_SCRATCH)    assert (scratch    == $past(wr_data));
            else                                                   assert (scratch    == $past(scratch));
            if ($past(wr_en) && $past(wr_addr) == ADDR_GPIO_DIR)   assert (gpio_dir   == $past(wr_data));
            else                                                   assert (gpio_dir   == $past(gpio_dir));
            if ($past(wr_en) && $past(wr_addr) == ADDR_GPIO_OUT)   assert (gpio_out_r == $past(wr_data));
            else                                                   assert (gpio_out_r == $past(gpio_out_r));
            if ($past(wr_en) && $past(wr_addr) == ADDR_IRQ_ENABLE) assert (irq_enable == $past(wr_data));
            else                                                   assert (irq_enable == $past(irq_enable));
        end
    end

    // P6 (REQ-REG-03/04/05): per bit, an edge is never lost, a clear works, and
    // otherwise the bit holds. The expressions are written independently of the RTL.
    reg [7:0] f_rise;     // value of "rise" in the previous cycle
    reg [7:0] f_clear;    // bits cleared by a W1C write in the previous cycle
    always @(posedge clk) begin
        f_rise  <= gpio_in_s & ~gpio_prev;
        f_clear <= (wr_en && wr_addr == ADDR_IRQ_STATUS) ? wr_data : 8'h00;
    end

    genvar gi;
    generate
        for (gi = 0; gi < 8; gi = gi + 1) begin : f_status_bit
            always @(posedge clk) begin
                if (f_age != 2'd0 && $past(rst_n)) begin
                    if (f_rise[gi])       assert (irq_status[gi]);            // the edge wins (REQ-REG-05)
                    else if (f_clear[gi]) assert (!irq_status[gi]);           // W1C
                    else                  assert (irq_status[gi] == $past(irq_status[gi]));
                end
            end
        end
    endgenerate

    // P7a (REQ-REG-07): the first cycle after reset shows no event when the
    // synchronized pins did not change around the release.
    always @(posedge clk) begin
        if (f_age == 2'd3 && $past(rst_n, 1) && !$past(rst_n, 2)
                && $past(gpio_in_s, 1) == $past(gpio_in_s, 2))
            assert (irq_status == 8'h00);
    end

    // Covers: the scenarios of the properties are reachable.
    always @* if (f_age == 2'd3) cover (irq);
    always @(posedge clk) if (f_age == 2'd3) cover (|f_rise && |f_clear && |(f_rise & f_clear));
    always @(posedge clk) if (f_age == 2'd3) cover ($past(rst_n, 1) && !$past(rst_n, 2) && $past(gpio_in_s, 1) != 8'h00
                                                    && $past(gpio_in_s, 1) == $past(gpio_in_s, 2));
`endif
endmodule

`default_nettype wire