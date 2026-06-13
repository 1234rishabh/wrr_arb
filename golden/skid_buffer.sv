`timescale 1ns/1ps

// Two-deep skid buffer. Standard valid/ready on both sides.
module skid_buffer #(
    parameter int W = 32
) (
    input  logic         clk,
    input  logic         rst_n,

    input  logic         s_valid,
    input  logic [W-1:0] s_data,
    output logic         s_ready,

    output logic         m_valid,
    output logic [W-1:0] m_data,
    input  logic         m_ready
);

    // Primary register (output) + skid register (overflow).
    logic         d0_v, d1_v;
    logic [W-1:0] d0,   d1;

    // Ready to accept if either slot is free.
    assign s_ready = !(d0_v && d1_v);

    assign m_valid = d0_v;
    assign m_data  = d0;

    logic s_fire, m_fire;
    assign s_fire = s_valid && s_ready;
    assign m_fire = m_valid && m_ready;

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            d0_v <= 1'b0;
            d1_v <= 1'b0;
            d0   <= '0;
            d1   <= '0;
        end else begin
            unique case ({s_fire, m_fire})
                // No input, output drains: shift skid into primary.
                2'b01: begin
                    if (d1_v) begin
                        d0   <= d1;
                        d0_v <= 1'b1;
                        d1_v <= 1'b0;
                    end else begin
                        d0_v <= 1'b0;
                    end
                end
                // Input arrives, output stalls: fill empty slot.
                2'b10: begin
                    if (!d0_v) begin
                        d0   <= s_data;
                        d0_v <= 1'b1;
                    end else begin
                        d1   <= s_data;
                        d1_v <= 1'b1;
                    end
                end
                // Simultaneous in+out.
                2'b11: begin
                    if (d1_v) begin
                        // primary drains, skid -> primary, new -> skid
                        d0   <= d1;
                        d1   <= s_data;
                    end else begin
                        // primary drains, new -> primary
                        d0   <= s_data;
                        d0_v <= 1'b1;
                    end
                end
                default: ; // 2'b00 hold
            endcase
        end
    end

endmodule
