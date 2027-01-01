# cell-interop-check

Host-side deterministic verification harnesses for constrained cellular/RF edge devices—zero radio or hardware board required.

## Included Checks

* **`tests/test_retx_gate.py`** — Combined invariant test covering fail-closed decoder bounds (#111) and bounded 16-slot RLC/HARQ retransmission fencing (#116):
  1. Oversized order (`MAX_ORDER_LEN + 1`) rejected (`TOO_LONG`) with zero queue mutation.
  2. Queue saturation (17 distinct active `seq_id`s) admits 1–16 and rejects #17 (`QUEUE_FULL`) with zero eviction.
  3. Fresh-TB superseding (`tb_gen` incremented) replaces matching `seq_id` in place and resets `attempt = 0`.
  4. Stale retransmission (`tb_gen < slot.tb_gen`) fenced (`STALE_EPOCH`) without mutating the active slot.

## Running Locally

```bash
pytest -v tests/
```

## License

MIT
