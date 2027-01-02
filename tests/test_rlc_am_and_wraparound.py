# Layer-0 combined invariant check (stdlib only).
# Covers:
#   1. LTE System Frame Number (SFN) 10-bit rollover (0..1023) & circular IQ ring-buffer bounds
#   2. RLC AM 16-slot NACK/retx queue limits (NoModem PR #116), live Band 2 traces,
#      and fail-closed status_at holdoff/overflow fencing

SFN_MOD = 1024  # 10-bit LTE SFN (0..1023)
S3_LTE_RLC_RETX_QUEUE = 16
S3_LTE_RLC_MAX_NACKS = 16


# --- Section 1: Wraparound & Ring-Buffer Fencing ---

def _check_int(val: int, name: str) -> None:
    if isinstance(val, bool) or not isinstance(val, int):
        raise ValueError(f"{name} must be an int, got {type(val).__name__}")


def mod_delta(prev_idx: int, curr_idx: int, mod: int) -> int:
    """
    Compute signed shortest forward/backward distance on a ring of size `mod`.
    Fails closed (ValueError) on non-ints/bools, invalid/odd mod, out-of-bounds
    indices, or an ambiguous half-ring delta (== mod // 2).
    """
    _check_int(prev_idx, "prev_idx")
    _check_int(curr_idx, "curr_idx")
    _check_int(mod, "mod")
    if mod <= 0 or mod % 2 != 0:
        raise ValueError(f"mod must be a positive even int, got {mod}")
    if not (0 <= prev_idx < mod and 0 <= curr_idx < mod):
        raise ValueError(f"index out of bounds for mod={mod}: {prev_idx}, {curr_idx}")
    raw = (curr_idx - prev_idx) % mod
    if raw == mod // 2:
        raise ValueError(f"ambiguous half-ring delta ({raw}) for mod={mod}")
    return raw if raw < mod // 2 else raw - mod


def ring_used(head: int, tail: int, cap: int) -> int:
    """Bytes/samples currently queued in a circular buffer of capacity `cap`."""
    _check_int(head, "head")
    _check_int(tail, "tail")
    _check_int(cap, "cap")
    if cap <= 0:
        raise ValueError(f"cap must be > 0, got {cap}")
    if not (0 <= head < cap and 0 <= tail < cap):
        raise ValueError(f"head/tail out of bounds for cap={cap}: {head}, {tail}")
    return (head - tail) % cap


def test_sfn_rollover_forward_and_back():
    assert mod_delta(1022, 1, SFN_MOD) == 3
    assert mod_delta(1, 1022, SFN_MOD) == -3
    assert mod_delta(0, 0, SFN_MOD) == 0


def test_sfn_ambiguous_half_ring_fails_closed():
    try:
        mod_delta(0, 512, SFN_MOD)
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError on ambiguous half-ring delta")


def test_ring_buffer_wraparound():
    cap = 4096
    assert ring_used(100, 4000, cap) == 196
    assert ring_used(500, 500, cap) == 0
    assert ring_used(501, 500, cap) == 1


def test_out_of_bounds_and_bad_types_fail_closed():
    for bad_prev, bad_curr in ((-1, 0), (0, 1024), (True, 0)):
        try:
            mod_delta(bad_prev, bad_curr, SFN_MOD)
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for mod_delta({bad_prev!r}, {bad_curr!r})")
    for bad_head, bad_tail, bad_cap in ((-1, 0, 16), (16, 0, 16), (0, 0, 0)):
        try:
            ring_used(bad_head, bad_tail, bad_cap)
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for ring_used({bad_head}, {bad_tail}, {bad_cap})")


# --- Section 2: RLC AM Queue & Holdoff Fencing (PR #116) ---

def queue_nacks(nack_sns: list[int], queue_cap: int = S3_LTE_RLC_RETX_QUEUE) -> dict:
    """
    Simulate queuing simultaneous NACKed SNs with fail-closed overflow tracking.
    Only allows latching status_at holdoff if at least one SN was queued AND
    none were dropped due to a full queue.
    """
    if queue_cap <= 0:
        raise ValueError(f"queue_cap must be > 0, got {queue_cap}")
    queued = []
    dropped_full = False
    for sn in nack_sns:
        if len(queued) < queue_cap:
            queued.append(sn)
        else:
            dropped_full = True
    queued_any = len(queued) > 0
    return {
        "queued": len(queued),
        "dropped_full": dropped_full,
        "latch_status_at": queued_any and not dropped_full,
    }


def test_live_band2_traces_no_truncation():
    # Live ESP32-S3 traces: ack=6 nack=5 q=5 and ack=7 nack=5 q=5 (old cap=4 truncated)
    for nacks in ([1, 2, 3, 4, 5], [2, 3, 4, 5, 6]):
        res = queue_nacks(nacks)
        assert res["queued"] == 5
        assert res["dropped_full"] is False
        assert res["latch_status_at"] is True


def test_exact_ceiling_and_overflow_block_holdoff_latch():
    assert S3_LTE_RLC_MAX_NACKS == S3_LTE_RLC_RETX_QUEUE
    exact = queue_nacks(list(range(S3_LTE_RLC_RETX_QUEUE)))
    assert exact["queued"] == 16 and exact["dropped_full"] is False and exact["latch_status_at"] is True

    # 17 simultaneous NACKs exceed the 16-slot queue: must NOT latch holdoff
    overflow = queue_nacks(list(range(17)))
    assert overflow["queued"] == S3_LTE_RLC_RETX_QUEUE
    assert overflow["dropped_full"] is True
    assert overflow["latch_status_at"] is False


def test_empty_nacks_no_holdoff():
    res = queue_nacks([])
    assert res["queued"] == 0
    assert res["dropped_full"] is False
    assert res["latch_status_at"] is False


if __name__ == "__main__":
    test_sfn_rollover_forward_and_back()
    test_sfn_ambiguous_half_ring_fails_closed()
    test_ring_buffer_wraparound()
    test_out_of_bounds_and_bad_types_fail_closed()
    test_live_band2_traces_no_truncation()
    test_exact_ceiling_and_overflow_block_holdoff_latch()
    test_empty_nacks_no_holdoff()
    print("ALL 7 COMBINED CHECKS PASSED (SFN 1024, ring buffer, RLC AM cap=16, fail-closed)")
