`timescale 1ns/1ps

module wrr_top #(
    parameter int N = 4,
    parameter int W = 32,
    parameter int WMAX = 8
) (
    input  logic                     clk,
    input  logic                     rst_n,

    input  logic [$clog2(WMAX+1)-1:0] weight [N],

    input  logic [N-1:0]             req,
    input  logic [W-1:0]             data_in [N],

    output logic [N-1:0]             gnt,
    output logic                     gnt_valid,

    output logic                     out_valid,
    output logic [W-1:0]             out_data,
    output logic [$clog2(N)-1:0]     out_id,
    input  logic                     out_ready
);

    // Complete the implementation.

endmodule
