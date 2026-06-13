`timescale 1ns/1ps

// Weighted Round-Robin arbiter with credit accounting.
// One grant per cycle to the highest-index-priority eligible requester.
// Grants must be qualified by `gnt_ready` (downstream can accept).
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

    localparam int CW = $clog2(WMAX+1);

    logic [CW-1:0] credit [N];
    logic [CW-1:0] weight_q [N];

    // eligible[i] = requesting AND has credit remaining
    logic [N-1:0] eligible;
    always_comb begin
        for (int i = 0; i < N; i++)
            eligible[i] = req[i] && (credit[i] != '0);
    end

    // Reload condition: there is at least one requester, but none of the
    // requesters are eligible (all requesting ports have exhausted credit).
    // On reload, credits are restored to configured weight and eligibility
    // is recomputed THIS cycle from the reloaded credits.
    logic any_req;
    logic any_elig;
    always_comb begin
        any_req  = |req;
        any_elig = |eligible;
    end

    logic reload;
    assign reload = any_req && !any_elig;

    // Effective eligibility this cycle (post-reload if reloading).
    logic [N-1:0] elig_eff;
    always_comb begin
        for (int i = 0; i < N; i++) begin
            if (reload)
                elig_eff[i] = req[i] && (weight_q[i] != '0);
            else
                elig_eff[i] = eligible[i];
        end
    end

    // Fixed priority: lowest index wins among eligible.
    logic [N-1:0] gnt_c;
    always_comb begin
        gnt_c = '0;
        for (int i = 0; i < N; i++) begin
            if (elig_eff[i] && (gnt_c == '0))
                gnt_c[i] = 1'b1;
        end
    end

    // A grant is issued only if downstream can accept it.
    assign gnt       = gnt_ready ? gnt_c : '0;
    assign gnt_valid = gnt_ready && (|gnt_c);

    // Credit / weight state
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            for (int i = 0; i < N; i++) begin
                weight_q[i] <= (weight[i] == '0) ? CW'(1) : weight[i];
                credit[i]   <= (weight[i] == '0) ? CW'(1) : weight[i];
            end
        end else begin
            // Apply reload first, then the decrement for the accepted grant.
            for (int i = 0; i < N; i++) begin
                logic [CW-1:0] base;
                base = reload ? weight_q[i] : credit[i];
                // Decrement only the port that actually received an accepted grant.
                if (gnt_valid && gnt[i])
                    credit[i] <= base - CW'(1);
                else
                    credit[i] <= base;
            end
        end
    end

endmodule
