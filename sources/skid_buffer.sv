`timescale 1ns/1ps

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

    // Complete the implementation.

endmodule
