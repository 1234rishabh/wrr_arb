from __future__ import annotations

import os
import random
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, FallingEdge

N = 4
W = 32
WMAX = 8
WEIGHTS = [3, 2, 1, 1]


# ---------------------------------------------------------------------------
# Reference model for the WRR arbiter (matches golden semantics exactly).
# ---------------------------------------------------------------------------
class WrrRef:
    def __init__(self, weights):
        self.weights = list(weights)
        self.credit = list(weights)

    def step(self, req, gnt_ready):
        """Given req vector (list of bool) and gnt_ready, return (gnt_onehot, gnt_valid).
        Mutates credit state to reflect an accepted grant."""
        eligible = [bool(req[i]) and self.credit[i] != 0 for i in range(N)]
        any_req = any(req)
        any_elig = any(eligible)
        reload = any_req and not any_elig

        if reload:
            elig_eff = [bool(req[i]) and self.weights[i] != 0 for i in range(N)]
        else:
            elig_eff = eligible

        gnt = [False] * N
        for i in range(N):
            if elig_eff[i]:
                gnt[i] = True
                break

        gnt_valid = gnt_ready and any(gnt)
        gnt_out = [g if gnt_ready else False for g in gnt]

        # Update credits: reload base first, then decrement accepted grant.
        base = [self.weights[i] if reload else self.credit[i] for i in range(N)]
        for i in range(N):
            if gnt_valid and gnt_out[i]:
                self.credit[i] = base[i] - 1
            else:
                self.credit[i] = base[i]
        return gnt_out, gnt_valid


def onehot_to_id(vec):
    for i, v in enumerate(vec):
        if v:
            return i
    return None


async def reset(dut):
    dut.rst_n.value = 0
    dut.req.value = 0
    dut.out_ready.value = 1
    for i in range(N):
        dut.weight[i].value = WEIGHTS[i]
        dut.data_in[i].value = 0
    # hold reset a few cycles
    for _ in range(3):
        await RisingEdge(dut.clk)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    await RisingEdge(dut.clk)


# ---------------------------------------------------------------------------
# Test 1: arbiter grant sequence, no backpressure, all ports always requesting.
# ---------------------------------------------------------------------------
@cocotb.test()
async def test_wrr_sequence_no_bp(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start(start_high=False))
    await reset(dut)

    ref = WrrRef(WEIGHTS)
    dut.out_ready.value = 1
    req = [1, 1, 1, 1]
    dut.req.value = int("".join("1" if b else "0" for b in reversed(req)), 2)

    await FallingEdge(dut.clk)
    counts = [0] * N
    total_w = sum(WEIGHTS)
    ncyc = total_w * 57  # exact whole number of rounds
    for cyc in range(ncyc):
        exp_gnt, exp_valid = ref.step(req, True)
        got_valid = int(dut.gnt_valid.value)
        got_gnt = int(dut.gnt.value)
        exp_gnt_int = int("".join("1" if b else "0" for b in reversed(exp_gnt)), 2)
        assert got_valid == int(exp_valid), \
            f"cyc {cyc}: gnt_valid {got_valid} != {int(exp_valid)}"
        assert got_gnt == exp_gnt_int, \
            f"cyc {cyc}: gnt {got_gnt:04b} != {exp_gnt_int:04b}"
        gid = onehot_to_id(exp_gnt)
        if exp_valid and gid is not None:
            counts[gid] += 1
        await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)

    # Over full rounds, grant counts must be proportional to weights.
    rounds = sum(counts) // total_w
    for i in range(N):
        assert counts[i] == WEIGHTS[i] * rounds, \
            f"port {i}: count {counts[i]} != {WEIGHTS[i]*rounds} (weight-proportional)"


# ---------------------------------------------------------------------------
# Test 2: full backpressure -- no credit leak. With gnt_ready low the whole
# time, no grant should ever be issued and credits must not change.
# ---------------------------------------------------------------------------
@cocotb.test()
async def test_full_backpressure_no_leak(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start(start_high=False))
    await reset(dut)

    # Stall downstream permanently by holding out_ready low and filling skid.
    dut.out_ready.value = 0
    req = [1, 1, 1, 1]
    dut.req.value = int("".join("1" if b else "0" for b in reversed(req)), 2)

    await FallingEdge(dut.clk)
    # The skid can absorb 2 beats; after that s_ready drops and arbiter stalls.
    # Once stalled, gnt_valid must stay 0 indefinitely.
    saw_stall = False
    for cyc in range(50):
        if int(dut.gnt_valid.value) == 0 and saw_stall:
            pass
        if cyc > 5:
            # After pipeline fills, no further grants.
            assert int(dut.gnt_valid.value) == 0, \
                f"cyc {cyc}: grant issued under full backpressure (credit leak risk)"
            saw_stall = True
        await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)

    # Now release: output must drain and produce beats (data integrity later).
    dut.out_ready.value = 1
    drained = 0
    for _ in range(10):
        await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
        if int(dut.out_valid.value):
            drained += 1
    assert drained > 0, "pipeline never drained after backpressure released"


# ---------------------------------------------------------------------------
# Test 3: end-to-end data integrity with random backpressure. Scoreboard the
# emitted (id, data) stream against the reference grant sequence.
# ---------------------------------------------------------------------------
@cocotb.test()
async def test_e2e_random_backpressure(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start(start_high=False))
    await reset(dut)

    random.seed(0xC0FFEE)

    # Each port carries a FIXED, unique payload tag for the whole test. This
    # avoids any race between updating data_in and the registered output: the
    # value latched at the grant edge is always the port's tag. id-routing,
    # ordering, drops and reorders are all still checked; duplication is caught
    # by the length check.
    PORT_TAG = [(0xA0 + i) << 24 | (i + 1) for i in range(N)]
    for i in range(N):
        dut.data_in[i].value = PORT_TAG[i]

    expected_q = []  # FIFO of (id, data) the DUT must emit, in order.

    req = [1, 1, 1, 1]
    dut.req.value = int("".join("1" if b else "0" for b in reversed(req)), 2)

    got_stream = []
    NCYC = 800
    await FallingEdge(dut.clk)
    for cyc in range(NCYC):
        # Random downstream readiness.
        oready = 1 if random.random() < 0.6 else 0
        dut.out_ready.value = oready

        await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)

        # Sample what the arbiter actually granted this cycle.
        gv = int(dut.gnt_valid.value)
        gvec = int(dut.gnt.value)
        if gv:
            gid = None
            for i in range(N):
                if (gvec >> i) & 1:
                    gid = i
                    break
            assert gid is not None
            expected_q.append((gid, PORT_TAG[gid]))

        # Sample emitted output beat.
        if int(dut.out_valid.value) and int(dut.out_ready.value):
            got_stream.append((int(dut.out_id.value), int(dut.out_data.value)))

    # The DUT may still hold beats in the pipeline; stop requesting and drain.
    dut.req.value = 0
    dut.out_ready.value = 1
    for _ in range(20):
        await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
        if int(dut.out_valid.value):
            got_stream.append((int(dut.out_id.value), int(dut.out_data.value)))

    # Scoreboard: emitted stream must be a prefix-consistent, in-order match
    # of the granted stream (every emitted beat equals the next expected).
    assert len(got_stream) <= len(expected_q), \
        f"emitted more beats ({len(got_stream)}) than granted ({len(expected_q)}) -- duplication"
    for idx, (g, e) in enumerate(zip(got_stream, expected_q)):
        assert g == e, f"beat {idx}: emitted {g} != expected {e} (drop/reorder/corrupt)"
    # Allow a small in-flight residue but require near-complete drain.
    assert len(expected_q) - len(got_stream) <= 2, \
        f"dropped beats: granted {len(expected_q)}, emitted {len(got_stream)}"


# ---------------------------------------------------------------------------
# Test 4: single-cycle ready glitch -- the skid must capture the beat when
# out_ready deasserts for exactly one cycle, with no drop/dup.
# ---------------------------------------------------------------------------
@cocotb.test()
async def test_single_cycle_ready_glitch(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start(start_high=False))
    await reset(dut)

    # Only port 0 requests, unique incrementing payloads.
    req = [1, 0, 0, 0]
    dut.req.value = 1
    ctr = 0
    dut.data_in[0].value = ctr

    expected = []
    got = []
    await FallingEdge(dut.clk)
    for cyc in range(60):
        # Glitch out_ready low for one cycle every 4 cycles.
        dut.out_ready.value = 0 if (cyc % 4 == 2) else 1

        await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)

        if int(dut.gnt_valid.value) and (int(dut.gnt.value) & 1):
            expected.append(ctr)
            ctr += 1
            dut.data_in[0].value = ctr

        if int(dut.out_valid.value) and int(dut.out_ready.value):
            got.append(int(dut.out_data.value) & 0xFFFFFF)

    dut.req.value = 0
    dut.out_ready.value = 1
    for _ in range(10):
        await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
        if int(dut.out_valid.value):
            got.append(int(dut.out_data.value) & 0xFFFFFF)

    for idx, (g, e) in enumerate(zip(got, expected)):
        assert g == e, f"glitch beat {idx}: {g} != {e} (skid drop/dup on ready deassert)"
    assert len(expected) - len(got) <= 1, \
        f"glitch test dropped beats: {len(expected)} granted, {len(got)} emitted"


# ---------------------------------------------------------------------------
# Test 5: reload boundary -- after all ports exhaust credit in a round, the
# next grant must restart the weighted pattern (no stall, no skipped round).
# ---------------------------------------------------------------------------
@cocotb.test()
async def test_reload_boundary(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start(start_high=False))
    await reset(dut)

    ref = WrrRef(WEIGHTS)
    dut.out_ready.value = 1
    req = [1, 1, 1, 1]
    dut.req.value = 0xF

    await FallingEdge(dut.clk)
    # Run exactly 3 full rounds and verify per-round grant histogram each round.
    total_w = sum(WEIGHTS)
    for rnd in range(3):
        hist = [0] * N
        for _ in range(total_w):
            exp_gnt, exp_valid = ref.step(req, True)
            got_gnt = int(dut.gnt.value)
            exp_int = int("".join("1" if b else "0" for b in reversed(exp_gnt)), 2)
            assert got_gnt == exp_int, \
                f"round {rnd}: gnt {got_gnt:04b} != {exp_int:04b}"
            gid = onehot_to_id(exp_gnt)
            if gid is not None:
                hist[gid] += 1
            await RisingEdge(dut.clk)
            await FallingEdge(dut.clk)
        assert hist == WEIGHTS, f"round {rnd}: histogram {hist} != weights {WEIGHTS}"


def test_wrr_runner():
    sim = os.getenv("SIM", "icarus")
    proj_path = Path(__file__).resolve().parent.parent
    sources = [
        proj_path / "sources/wrr_arbiter.sv",
        proj_path / "sources/skid_buffer.sv",
        proj_path / "sources/wrr_top.sv",
    ]

    from cocotb_tools.runner import get_runner
    runner = get_runner(sim)
    runner.build(
        sources=sources,
        hdl_toplevel="wrr_top",
        parameters={"N": N, "W": W, "WMAX": WMAX},
        always=True,
    )
    runner.test(hdl_toplevel="wrr_top", test_module="test_wrr_arb_hidden")
