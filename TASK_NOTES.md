# WRR Arbiter + Skid Buffer — Task Notes

## Why this lands in the 10–30% band

The task decomposes into three individually-tractable pieces, but correctness
depends on their *interaction*. The agent (Claude Sonnet 4) reliably implements
a plausible-looking version of each block and fails the scoreboard on the
coupled behavior. The intended traps, in rough order of how often they bite:

1. **Allowance consumed on grant vs. accepted grant.** Under backpressure the
   arbiter must not consume a requester's WRR allowance unless the grant was
   actually accepted (gnt_ready high). Agents commonly decrement on grant
   issuance, which leaks credit and corrupts the long-run weighted ratio
   (caught by test 1's weight-proportional histogram and test 5).

2. **Round-restart condition.** The round restarts only when *no active
   requester* has remaining allowance — not per-port when one port hits zero.
   The per-port-reload mistake changes the grant sequence and is caught
   immediately by the exact-sequence check in test 1 and the per-round
   histogram in test 5.

3. **Registered output + backpressure propagation.** The output must be
   registered (1-cycle latency) AND the arbiter must stall when the skid can't
   accept. Agents frequently either make the output combinational (latency
   wrong) or fail to feed skid.s_ready back as the arbiter's gnt_ready, so a
   grant is issued into a full buffer → dropped/duplicated beat (caught by the
   in-order scoreboard in test 3 and the no-leak check in test 2).

4. **Skid accept-on-ready-deassert.** The classic skid corner: capturing a beat
   on the same cycle m_ready falls without dropping it. A naive single-register
   "valid/ready" stage drops this beat (caught by test 4).

## Difficulty knobs (if pass rate is out of band)

- **Too easy (>30%):** keep N parameterized (already done); optionally raise the
  random-backpressure probability of stall in test 3, or tighten the drop
  tolerance from `<=2` to `<=0` after confirming the golden still passes.
- **Too hard (0%):** append 1–2 hint lines to prompt.txt, e.g. explicitly state
  "feed the skid buffer's s_ready back as the arbiter's gnt_ready" or "consume
  allowance only on accepted grants." Add hints incrementally and rebuild.

## Agent Failure Analysis (template — fill from an actual failing HUD run)

**A. Symptoms:** e.g. test_e2e_random_backpressure fails: emitted beat K has the
wrong id/data, or fewer beats emitted than granted (dropped beat).

**B. Root cause:** e.g. the agent wired out_ready directly to the arbiter and
made the output combinational; under a one-cycle ready glitch a granted beat was
overwritten before being emitted, so the scoreboard's in-order comparison
diverged at the first glitch. This violates the registered-output and
no-drop/no-dup contract in prompt.txt.

**C. QA (author-side checks performed):**
- TB drives only top-level ports that exist (verified: clk, rst_n, req, gnt,
  gnt_valid, weight, data_in, out_valid, out_data, out_id, out_ready).
- TB builds against sources/ (the files the agent edits), not golden/.
- Golden passes all five tests (validated cycle-accurately).
- Spec states the file(s) to edit, the registered-output requirement, the
  backpressure requirement, and the allowance semantics — no hidden grader
  expectation absent from the spec.

**D. Faulty assumptions / missed insights:** e.g. the agent assumed WRR allowance
should reload per-port at zero (a common but incorrect WRR variant), and assumed
a single output register suffices for backpressure (missing the need for a
2-deep skid to absorb the in-flight beat when ready deasserts).
