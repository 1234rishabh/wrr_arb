# Append to src/hud_controller/problems/basic.py
# Replace REPO_URL in the Dockerfile with this task repo's git URL, and replace
# the branch prefix below with your actual repo name if different.

PROBLEM_REGISTRY.append(
    ProblemSpec(
        id="wrr_arb",  # must match branch prefix (wrr_arb_baseline/_test/_golden)
        description="""Implement a parameterizable weighted round-robin (WRR) arbiter feeding a registered, back-pressured 2-deep skid-buffered output stage. Complete sources/wrr_arbiter.sv, sources/skid_buffer.sv, and sources/wrr_top.sv per prompt.txt. WRR allowance restarts only when no active requester has remaining allowance; allowance is consumed only by accepted grants; the output is registered (1-cycle latency) and must never drop or duplicate beats under backpressure.""",
        difficulty="hard",
        base="wrr_arb_baseline",
        test="wrr_arb_test",
        golden="wrr_arb_golden",
        test_files=["tests/test_wrr_arb_hidden.py"],
    )
)
