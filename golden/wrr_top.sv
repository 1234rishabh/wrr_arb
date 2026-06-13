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

    localparam int IDW = $clog2(N);

    // The skid buffer's s_ready is the backpressure signal into the arbiter:
    // a grant may only be issued (and credit consumed) when the pipeline can
    // accept the resulting beat.
    logic skid_s_ready;

    wrr_arbiter #(.N(N), .WMAX(WMAX)) u_arb (
        .clk       (clk),
        .rst_n     (rst_n),
        .weight    (weight),
        .req       (req),
        .gnt_ready (skid_s_ready),
        .gnt       (gnt),
        .gnt_valid (gnt_valid)
    );

    // Mux granted payload + id.
    logic [W-1:0]   gnt_data;
    logic [IDW-1:0] gnt_id;
    always_comb begin
        gnt_data = '0;
        gnt_id   = '0;
        for (int i = 0; i < N; i++) begin
            if (gnt[i]) begin
                gnt_data = data_in[i];
                gnt_id   = IDW'(i);
            end
        end
    end

    // Skid carries {id, data}. 1-cycle registered latency is inherent to the
    // skid's output register.
    localparam int SW = IDW + W;
    logic [SW-1:0] skid_in, skid_out;
    assign skid_in = {gnt_id, gnt_data};

    skid_buffer #(.W(SW)) u_skid (
        .clk     (clk),
        .rst_n   (rst_n),
        .s_valid (gnt_valid),
        .s_data  (skid_in),
        .s_ready (skid_s_ready),
        .m_valid (out_valid),
        .m_data  (skid_out),
        .m_ready (out_ready)
    );

    assign out_id   = skid_out[SW-1 -: IDW];
    assign out_data = skid_out[W-1:0];

endmodule
