`timescale 1ns/1ps

module wrr_arbiter #(
    parameter int N = 4,
    parameter int WMAX = 8
) (
    input  logic                 clk,
    input  logic                 rst_n,

    input  logic [$clog2(WMAX+1)-1:0] weight [N],

    input  logic [N-1:0]         req,
    input  logic                 gnt_ready,

    output logic [N-1:0]         gnt,
    output logic                 gnt_valid
);

    // Complete the implementation.

endmodule
