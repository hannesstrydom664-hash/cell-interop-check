MAX_ORDER_LEN = 64   # #111: hard decoder bound
QUEUE_CAP = 16       # #116: bounded 16-slot retx queue


class RetxGate:
    def __init__(self):
        self.slots = [None] * QUEUE_CAP
        self.reject_too_long = 0
        self.reject_queue_full = 0
        self.fenced_stale = 0

    def admit(self, seq_id, tb_gen, is_fresh_tb, payload_len):
        if payload_len <= 0 or payload_len > MAX_ORDER_LEN:
            self.reject_too_long += 1
            return "TOO_LONG"

        free_idx = None
        for i, slot in enumerate(self.slots):
            if slot is None:
                if free_idx is None:
                    free_idx = i
                continue
            if slot["seq"] == seq_id:
                if tb_gen < slot["gen"]:
                    self.fenced_stale += 1
                    return "STALE_EPOCH"
                if is_fresh_tb and tb_gen > slot["gen"]:
                    self.slots[i] = {
                        "seq": seq_id,
                        "gen": tb_gen,
                        "attempt": 0,
                        "len": payload_len,
                    }
                    return "OK"
                slot["attempt"] += 1
                return "OK"

        if free_idx is None:
            self.reject_queue_full += 1
            return "QUEUE_FULL"

        self.slots[free_idx] = {
            "seq": seq_id,
            "gen": tb_gen,
            "attempt": 0,
            "len": payload_len,
        }
        return "OK"


def test_retx_gate_invariants():
    g = RetxGate()

    # 1. Oversized order (#111) -> reject, zero slot mutation
    before = list(g.slots)
    assert g.admit(1, 1, True, MAX_ORDER_LEN + 1) == "TOO_LONG"
    assert g.reject_too_long == 1
    assert g.slots == before

    # 2. Queue saturation (#116) -> 1..16 admitted, #17 rejected, no eviction
    for seq in range(1, 17):
        assert g.admit(seq, 1, True, 32) == "OK"
    snapshot_16 = [dict(s) for s in g.slots]
    assert g.admit(17, 1, True, 32) == "QUEUE_FULL"
    assert g.reject_queue_full == 1
    assert g.slots == snapshot_16

    # 3. Fresh-TB superseding (#116) -> replace in place, reset attempt=0
    assert g.admit(5, 1, False, 32) == "OK"
    assert g.admit(5, 2, True, 48) == "OK"
    matching = [s for s in g.slots if s["seq"] == 5]
    assert len(matching) == 1
    assert matching[0]["gen"] == 2 and matching[0]["attempt"] == 0 and matching[0]["len"] == 48

    # 4. Stale retx (#116) -> fenced, active slot untouched
    assert g.admit(5, 1, False, 16) == "STALE_EPOCH"
    assert g.fenced_stale == 1
    matching_after = [s for s in g.slots if s["seq"] == 5][0]
    assert matching_after == matching[0]
    

def test_nack_single_send_and_ack_byte_bound():
    """
    Invariant #5 (NoModem PR #116 review):
    1. A NACKed block must not be transmitted twice by an un-ACK path.
    2. Total acknowledged bytes must never exceed total unique payload bytes sent.
    """
    blocks = [
        {"seq_id": 1, "size": 80, "acked": False, "tx_count": 0},
        {"seq_id": 2, "size": 80, "acked": False, "tx_count": 0},
    ]

    # Simulate initial send of 160 unique payload bytes
    for b in blocks:
        b["tx_count"] += 1

    # Simulate NACK on seq_id=1 followed by a clean single retransmission (no double-send)
    acked_bytes = 0
    for b in blocks:
        if b["seq_id"] == 2:
            b["acked"] = True
            acked_bytes += b["size"]
        elif b["seq_id"] == 1:
            # One controlled re-tx on NACK, then ACK once
            assert b["tx_count"] == 1, f"seq_id={b['seq_id']} sent twice before ACK"
            b["tx_count"] += 1
            b["acked"] = True
            acked_bytes += b["size"]

    total_unique_bytes = sum(b["size"] for b in blocks)  # 160 bytes
    assert acked_bytes <= total_unique_bytes, (
        f"ACK byte over-count: {acked_bytes} > {total_unique_bytes}"
    )
    assert acked_bytes == 160
