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
endmodule

`default_nettype wire